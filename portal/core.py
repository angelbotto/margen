"""Almacén SQLite, permisos y utilidades que comparten las rutas del portal.

SQLite reside en disco local del NAS, nunca en un montaje SMB/NFS. Un proceso
de aplicación; transacciones y bloqueo cubren cambios de permisos y comentarios.
"""
import hashlib
import re
import os
import secrets
import sqlite3
import threading
import time
import uuid
from contextlib import contextmanager, nullcontext
from pathlib import Path

from fastapi import HTTPException
from portal.workflows import migrate, version_state, visible_events
from portal.review_identity import identity_text
from portal.search import index_document
from portal.domain_access import owner_aliases, explicit_role, personal_shelf

ROOT = Path(__file__).parent
COOKIE = '__Host-bottifact'
MAX_BODY = 22 * 1024 * 1024
EMAIL = re.compile(r'^[^\s@]{1,64}@[^\s@.]+(?:\.[^\s@.]+)+$')
ID = re.compile(r'^[a-zA-Z0-9_-]{1,120}$')
PORTAL_CSP = "default-src 'self'; script-src 'self'; style-src 'self'; img-src 'self' data:; font-src 'self' data:; connect-src 'self'; frame-src 'self'; object-src 'none'; base-uri 'none'; frame-ancestors 'none'; form-action 'self'"
# Prefijos exactos de los reproductores que el lector puede montar; ver docs/atlas-embed-compatibility.md.
MEDIA_FRAMES = ('https://www.youtube-nocookie.com/embed/', 'https://www.instagram.com/p/', 'https://www.instagram.com/reel/')


def admin_emails():
    return [e.strip().lower() for e in os.environ.get("BOTTIFACT_ADMIN_EMAILS", "").split(",") if e.strip()]


def is_admin(user):
    # Una llave limitada nunca hereda la administración de su cuenta.
    return bool(user and user["verified"] and not user.get("access") and user.get("email") in admin_emails())


def digest(value):
    return hashlib.sha256(value.encode()).hexdigest()


def clean(value, maximum=200, empty=False):
    if not isinstance(value, str) or len(value) > maximum or (not empty and not value.strip()):
        raise HTTPException(422, 'Texto ausente o demasiado largo.')
    return value.strip()


async def payload(request):
    try:
        value = await request.json()
    except (ValueError, UnicodeError):
        raise HTTPException(422, 'JSON inválido.') from None
    if not isinstance(value, dict):
        raise HTTPException(422, 'Se esperaba un objeto JSON.')
    return value


class Store:
    def __init__(self, root):
        self.root = Path(root)
        self.root.mkdir(parents=True, exist_ok=True, mode=0o700)
        self.files = self.root / 'files'
        self.files.mkdir(exist_ok=True, mode=0o700)
        self.lock = threading.RLock()
        with self.db() as db:
            db.executescript('''
            PRAGMA journal_mode=WAL;
            CREATE TABLE IF NOT EXISTS users(id TEXT PRIMARY KEY,email TEXT UNIQUE,name TEXT NOT NULL,verified INTEGER NOT NULL);
            CREATE TABLE IF NOT EXISTS sessions(hash TEXT PRIMARY KEY,user_id TEXT NOT NULL REFERENCES users(id),expires INTEGER NOT NULL);
            CREATE TABLE IF NOT EXISTS tokens(hash TEXT PRIMARY KEY,user_id TEXT NOT NULL REFERENCES users(id),label TEXT NOT NULL,created INTEGER NOT NULL);
            CREATE TABLE IF NOT EXISTS logins(hash TEXT PRIMARY KEY,user_id TEXT NOT NULL REFERENCES users(id),expires INTEGER NOT NULL);
            CREATE TABLE IF NOT EXISTS artifacts(id TEXT PRIMARY KEY,owner TEXT NOT NULL REFERENCES users(id),title TEXT NOT NULL,
              space TEXT NOT NULL,document_id TEXT NOT NULL,visibility TEXT NOT NULL DEFAULT 'private',
              comments TEXT NOT NULL DEFAULT 'reviewers',guests INTEGER NOT NULL DEFAULT 0,current_version TEXT,updated INTEGER NOT NULL);
            CREATE TABLE IF NOT EXISTS versions(id TEXT PRIMARY KEY,artifact TEXT NOT NULL REFERENCES artifacts(id),sha TEXT NOT NULL,created INTEGER NOT NULL);
            CREATE TABLE IF NOT EXISTS grants(artifact TEXT NOT NULL REFERENCES artifacts(id),email TEXT NOT NULL,role TEXT NOT NULL,PRIMARY KEY(artifact,email));
            CREATE TABLE IF NOT EXISTS domain_grants(artifact TEXT NOT NULL REFERENCES artifacts(id),domain TEXT NOT NULL,role TEXT NOT NULL CHECK(role IN ('viewer','commenter')),PRIMARY KEY(artifact,domain));
            CREATE INDEX IF NOT EXISTS domain_grants_domain_artifact ON domain_grants(domain,artifact);
            CREATE TABLE IF NOT EXISTS events(id TEXT PRIMARY KEY,artifact TEXT NOT NULL REFERENCES artifacts(id),version TEXT NOT NULL REFERENCES versions(id),
              actor TEXT NOT NULL REFERENCES users(id),request_hash TEXT NOT NULL,event TEXT NOT NULL,time INTEGER NOT NULL);
            CREATE INDEX IF NOT EXISTS events_artifact ON events(artifact,time);
            CREATE TABLE IF NOT EXISTS bookmarks(id TEXT PRIMARY KEY,owner TEXT NOT NULL REFERENCES users(id),title TEXT NOT NULL,url TEXT NOT NULL,space TEXT NOT NULL,created INTEGER NOT NULL,UNIQUE(owner,url));
            CREATE TABLE IF NOT EXISTS bookmark_migrations(bookmark TEXT PRIMARY KEY,artifact TEXT NOT NULL REFERENCES artifacts(id));
            CREATE TABLE IF NOT EXISTS audit(id INTEGER PRIMARY KEY,actor TEXT NOT NULL,action TEXT NOT NULL,artifact TEXT,at INTEGER NOT NULL);
            CREATE VIRTUAL TABLE IF NOT EXISTS artifact_fts USING fts5(artifact UNINDEXED,version UNINDEXED,title,space,body,tokenize='unicode61 remove_diacritics 2');
            ''')
            migrate(db)
            from portal.keys import migrate as migrate_keys
            migrate_keys(db)
            from portal.editor import migrate as migrate_editor
            migrate_editor(db)
            from portal.library_query import migrate as migrate_library
            migrate_library(db)
            from portal.reader_actions import migrate as migrate_reader_actions
            migrate_reader_actions(db)
            from portal.readership import migrate as migrate_readership
            migrate_readership(db)
            from portal.colmena import migrate as migrate_colmena
            migrate_colmena(db)
            from portal.companies import migrate as migrate_companies
            migrate_companies(db)
            from portal.channel_hooks import migrate as migrate_channel_hooks
            migrate_channel_hooks(db)
            from portal.audience import migrate as migrate_audience
            migrate_audience(db)

    def refresh_search(self):
        with self.db() as db:
            revision=db.execute("SELECT value FROM operation_status WHERE key='search_revision'").fetchone()
            if not revision or revision['value']!='2':
                db.execute('DELETE FROM artifact_fts')
                db.execute("INSERT OR REPLACE INTO operation_status VALUES('search_revision','2')")
            pending=db.execute('SELECT a.*,v.sha FROM artifacts a JOIN versions v ON v.id=a.current_version LEFT JOIN artifact_fts f ON f.artifact=a.id WHERE f.artifact IS NULL OR f.version<>a.current_version OR f.title<>a.title OR f.space<>a.space').fetchall()
            for artifact in pending:
                index_document(db,artifact,(self.files/(artifact['sha']+'.html')).read_text())

    def merge_admin_aliases(self):
        """Conserva sesiones, conexiones y autoría al unir alias verificados."""
        aliases = owner_aliases()
        if not aliases: return
        with self.db() as db:
            known = [r for r in db.execute('SELECT * FROM users WHERE verified=1') if r['email'] in aliases]
            if not known: return
            canonical = db.execute('SELECT * FROM users WHERE email=? AND verified=1', (aliases[0],)).fetchone()
            if not canonical:
                uid = uuid.uuid4().hex
                db.execute('INSERT INTO users VALUES(?,?,?,1)', (uid, aliases[0], known[0]['name']))
            else: uid = canonical['id']
            for old in known:
                if old['id'] == uid: continue
                changed_before = db.total_changes
                for table, column in [('sessions','user_id'), ('tokens','user_id'), ('limited_keys','user_id'), ('logins','user_id'), ('artifacts','owner'), ('events','actor'), ('audit','actor'), ('access_changes','actor'), ('creator_jobs','owner'), ('creator_decisions','owner'), ('creator_rules','owner'), ('creator_connectors','owner'), ('creator_decision_history','actor'), ('review_threads','actor'), ('editor_drafts','owner'), ('editor_sources','actor'), ('external_identities','user_id'), ('channel_hooks','owner')]:
                    db.execute(f'UPDATE {table} SET {column}=? WHERE {column}=?', (uid, old['id']))
                for table in ['review_reads','thread_reads','notifications','notification_settings','reader_saves','reader_likes','access_requests']:
                    # Las claves únicas del usuario canónico prevalecen; el historial original queda auditable.
                    db.execute(f'UPDATE OR IGNORE {table} SET user=? WHERE user=?',(uid,old['id']))
                # Account actions represent one person, not historical alias activity.
                # Only duplicate rows remain after UPDATE OR IGNORE above.
                for table in ['reader_saves', 'reader_likes', 'access_requests']:
                    db.execute(f'DELETE FROM {table} WHERE user=?', (old['id'],))
                # The canonical account keeps its own preferences; an alias's move over only if it has none.
                if db.execute("SELECT 1 FROM sqlite_master WHERE name='reader_preferences'").fetchone():
                    db.execute('UPDATE OR IGNORE reader_preferences SET owner=? WHERE owner=?', (uid,old['id']))
                    db.execute('DELETE FROM reader_preferences WHERE owner=?', (old['id'],))
                db.execute('UPDATE delivery_batches SET user=? WHERE user=?',(uid,old['id']))
                from portal.readership import merge as merge_readership
                merge_readership(db, uid, old['id'])
                # Los duplicados se conservan con su dueño histórico; la administración los ve.
                db.execute('UPDATE bookmarks SET owner=? WHERE owner=? AND url NOT IN (SELECT url FROM bookmarks WHERE owner=?)', (uid,old['id'],uid))
                if db.total_changes > changed_before:
                    db.execute('INSERT INTO audit(actor,action,artifact,at) VALUES(?,?,?,?)', (uid,'merge-alias',old['id'],int(time.time())))

    @contextmanager
    def db(self, read=False):
        # WAL lets readers run beside the single writer; only writes serialize here.
        with nullcontext() if read else self.lock:
            db = sqlite3.connect(self.root / 'bottifact.sqlite3', timeout=30)
            db.row_factory = sqlite3.Row
            db.execute('PRAGMA foreign_keys=ON')
            if read: db.execute('PRAGMA query_only=ON')
            from portal.search import normalized
            db.create_function('norm',1,lambda v:normalized(str(v or '')),deterministic=True)
            db.create_function('personal_shelf',1,personal_shelf,deterministic=True)
            try:
                yield db
                db.commit()
            except BaseException:
                db.rollback()
                raise
            finally:
                db.close()

    def user(self, email, name):
        email = clean(email, 254).lower()
        aliases = owner_aliases()
        if email in aliases: email = aliases[0]
        if not EMAIL.fullmatch(email):
            raise HTTPException(422, 'Correo inválido.')
        with self.db() as db:
            found = db.execute('SELECT * FROM users WHERE email=?', (email,)).fetchone()
            if found:
                return dict(found)
            uid = uuid.uuid4().hex
            db.execute('INSERT INTO users VALUES(?,?,?,1)', (uid, email, clean(name, 80)))
            return dict(db.execute('SELECT * FROM users WHERE id=?', (uid,)).fetchone())

    def session(self, user_id, origin=None):
        """Sesión nueva. `origin` es la identidad de Colmena de la que nace: dura poco y se cierra con ella."""
        from portal.companies import SESSION, Left, tag
        token = secrets.token_urlsafe(32)
        with self.db() as db:
            db.execute('DELETE FROM sessions WHERE expires<?', (int(time.time()),))
            db.execute('INSERT INTO sessions VALUES(?,?,?)', (digest(token), user_id, int(time.time()) + (SESSION if origin else 86400 * 14)))
            if origin and not tag(db, digest(token), origin): raise Left()
        return token

    def token(self, user_id, label='Agente'):
        token = 'bf_' + secrets.token_urlsafe(40)
        with self.db() as db:
            from portal.keys import count
            if count(db,user_id)>=50: raise HTTPException(409,'Máximo 50 conexiones por cuenta.')
            db.execute('INSERT INTO tokens VALUES(?,?,?,?)', (digest(token), user_id, label, int(time.time())))
        return token

    def login_once(self, user_id):
        token = secrets.token_urlsafe(40)
        with self.db() as db:
            db.execute('DELETE FROM logins WHERE expires<?', (int(time.time()),))
            db.execute('INSERT INTO logins VALUES(?,?,?)', (digest(token), user_id, int(time.time()) + 300))
        return token


def role(db, artifact, user):
    if not user:
        return None
    if artifact['owner'] == user['id'] or is_admin(user):
        return 'owner'
    return explicit_role(db, artifact['id'], user)


def permissions(db, artifact, user):
    r = role(db, artifact, user)
    read = bool(r) or artifact['visibility'] in ('public', 'unlisted')
    if version_state(db,artifact['current_version'])=='draft' and r not in ('owner','editor'):read=False
    review = read and (bool(r) or artifact['comments'] == 'readers')
    comment = review and bool(user) and (r in ('owner', 'editor', 'commenter') or
              (r is None and artifact['comments'] == 'readers' and (user['verified'] or artifact['guests'])))
    return {'read': read, 'review': review, 'comment': bool(comment), 'edit': r in ('owner', 'editor'), 'manage': r == 'owner', 'role': r}


def artifact_for(db, aid, user, capability='read'):
    a = db.execute('SELECT * FROM artifacts WHERE id=?', (aid,)).fetchone()
    if not a or not permissions(db, a, user)[capability]:
        raise HTTPException(404, 'Artefacto no disponible para esta cuenta.')
    return dict(a)


def snapshot(db, a, user=None):
    p=permissions(db,a,user)
    return {'format':'nota-revision','version':2,'document':a['document_id'],
            'events':visible_events(db,a,user,p['review'],p['edit'])}


def threads(events):
    result = {}
    for e in events:
        if e['kind'] == 'create':
            result[e['thread']] = {**e, 'author': identity_text(e.get('author')), 'replies': [], 'resolved': False, 'deleted': False, 'assignee': ''}
        t = result.get(e['thread'])
        if not t:
            continue
        t['updated']=e['time']
        if e['kind'] == 'reply': t['replies'].append(e)
        # Una edición de otro actor nunca se muestra con el nombre del autor original.
        if e['kind'] == 'edit' and (not e.get('actor') or not t.get('actor') or e['actor'] == t['actor']):
            t['text'] = e['text']
            t['last_edit'] = {**e, 'author': identity_text(e.get('author'))}
        if e['kind'] == 'resolve': t['resolved'] = e['resolved']
        if e['kind'] == 'assign': t['assignee'] = e['assignee']
        if e['kind'] == 'delete': t['deleted'] = True
    return [t for t in result.values() if not t['deleted']]
