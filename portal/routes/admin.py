"""Administración: resumen, documentos, personas, agentes, sistema y actividad.

Todo es de sólo lectura y para administración. Cada GET abre la base en modo lectura y pagina
o limita lo que devuelve; las cuentas que ocultan sus lecturas no muestran qué leyeron.
"""
import json
import threading
import time

from fastapi import APIRouter, HTTPException, Request

from portal.core import admin_emails
from portal import readership
from portal.keys import ALL_KEYS

PAGE = 50
FRESH = {'backup': 172800, 'restore': 172800, 'external': 172800, 'worker': 300}
SORTS = {'updated': 'a.updated DESC,a.id', 'oldest': 'a.updated ASC,a.id', 'title': 'lower(a.title),a.id'}
ACCESS = ('private', 'invited', 'unlisted', 'public')
ACTIVITY = {
    'versions': "(a.action='publish' OR a.action LIKE 'release:%' OR a.action LIKE 'editor-%')",
    'access': "a.action LIKE 'access:%'",
    'names': "a.action='rename'",
    'organization': "a.action='organize'",
}
STORAGE_TTL = 600
DOCUMENT_ROUTE = '/api/artifacts/{aid}/render'


def migrate(db):
    db.executescript('''
    CREATE INDEX IF NOT EXISTS tokens_user ON tokens(user_id,created);
    CREATE INDEX IF NOT EXISTS artifacts_updated ON artifacts(updated DESC,id);
    CREATE INDEX IF NOT EXISTS artifact_visits_day ON artifact_visits(day,views);
    ''')


def like(text):
    return '%' + text.replace('\\', '\\\\').replace('%', '\\%').replace('_', '\\_') + '%'


def offset_of(request):
    try:
        value = int(request.query_params.get('offset', '0'))
    except ValueError:
        raise HTTPException(422, 'Posición inválida.') from None
    if value < 0 or value > 100000:
        raise HTTPException(422, 'Posición inválida.')
    return value


def query_text(request):
    q = request.query_params.get('q', '').strip()
    if len(q) > 120:
        raise HTTPException(422, 'Búsqueda demasiado larga.')
    return q


def operations(db, now):
    result = {}
    for r in db.execute("SELECT key,value FROM operation_status WHERE key IN ('backup','restore','external','worker')"):
        value = json.loads(r['value'])
        value['fresh'] = bool(value.get('ok') and now - (value.get('at') or 0) < FRESH[r['key']])
        result[r['key']] = value
    return result


def document_counts(db):
    counts = {name: db.execute('SELECT count(*) FROM ' + name).fetchone()[0] for name in ('artifacts', 'versions')}
    counts['drafts'] = db.execute("SELECT count(*) FROM version_meta WHERE state='draft'").fetchone()[0]
    counts['archived'] = db.execute('SELECT count(*) FROM artifact_meta WHERE archived=1').fetchone()[0]
    visibility = dict.fromkeys(ACCESS, 0)
    visibility.update({r['visibility']: r['total'] for r in db.execute('SELECT visibility,count(*) AS total FROM artifacts GROUP BY visibility')})
    return counts, visibility


def people_counts(db):
    admins = admin_emails()
    row = db.execute('SELECT coalesce(sum(verified=1),0) AS verified,coalesce(sum(verified=0),0) AS guests FROM users').fetchone()
    return {'verified': row['verified'], 'guests': row['guests'],
            'admins': db.execute('SELECT count(*) FROM users WHERE verified=1 AND email IN (SELECT value FROM json_each(?))', (json.dumps(admins),)).fetchone()[0],
            'hidden': readership.hidden_accounts(db),
            'with_agents': db.execute(f'SELECT count(DISTINCT user_id) FROM {ALL_KEYS}').fetchone()[0]}


def submissions(db):
    """Aportes de la comunidad: cuántos esperan revisión y cuántos están publicados."""
    rows = dict(db.execute("SELECT status,count(*) FROM developer_submissions WHERE status IN ('pending','approved') GROUP BY status").fetchall())
    authors = [r[0] for r in db.execute("""SELECT u.name FROM developer_submissions s JOIN users u ON u.id=s.owner
      WHERE s.status='pending' GROUP BY s.owner ORDER BY min(s.created) LIMIT 3""")]
    return {'pending': rows.get('pending', 0), 'approved': rows.get('approved', 0), 'authors': authors}


def router(ctx):
    router = APIRouter()
    store, account, is_admin, metrics = ctx.store, ctx.account, ctx.is_admin, ctx.metrics
    with store.db() as db:
        migrate(db)
    storage = {'at': 0, 'value': None}
    storage_lock = threading.Lock()

    def admin(request, browser=False):
        u = account(request, browser)
        if not is_admin(u):
            raise HTTPException(403, 'Sólo administración.')
        return u

    def period(request):
        days = request.query_params.get('days', '30')
        if days not in readership.PERIODS:
            raise HTTPException(422, 'Período inválido.')
        return days, readership.since(readership.PERIODS[days])

    @router.get('/api/operations/performance')
    def performance(request: Request):
        admin(request, True)
        return metrics.report()

    @router.get('/api/admin/summary')
    def summary(request: Request):
        admin(request)
        days, start = period(request)
        now = int(time.time())
        with store.db(read=True) as db:
            counts, _ = document_counts(db)
            people = people_counts(db)
            ops = operations(db, now)
            reads = readership.totals(db, start)
            daily = readership.series(db, start)
            top = readership.top_documents(db, start, 5)
            community = submissions(db)
        speed = metrics.route(DOCUMENT_ROUTE)
        attention = []
        for key in FRESH:
            state = ops.get(key)
            if not state or not state['fresh']:
                attention.append({'kind': 'operation', 'tone': 'bad', 'operation': key, 'section': 'sistema',
                                  'state': 'missing' if not state else 'failed' if not state.get('ok') else 'stale',
                                  'at': state.get('at') if state else None})
        if community['pending']:
            attention.append({'kind': 'submissions', 'tone': 'warn', 'section': 'agentes', 'count': community['pending'], 'authors': community['authors']})
        if counts['drafts']:
            attention.append({'kind': 'drafts', 'tone': 'info', 'section': 'documentos', 'count': counts['drafts']})
        return {'days': days, 'since': start or None, 'until': readership.today(), 'now': now,
                'counts': counts, 'people': people, 'readers': reads, 'series': daily, 'top': top,
                'operations': ops, 'attention': attention, 'submissions': community, 'speed': speed}

    @router.get('/api/admin/documents')
    def documents(request: Request):
        admin(request)
        q, offset = query_text(request), offset_of(request)
        access, state = request.query_params.get('access', ''), request.query_params.get('state', '')
        sort = request.query_params.get('sort', 'updated')
        if access and access not in ACCESS or state not in ('', 'archived', 'draft') or sort not in SORTS:
            raise HTTPException(422, 'Filtro inválido.')
        where, args = ['1=1'], []
        if q:
            where.append("(a.title LIKE ? ESCAPE '\\' OR o.name LIKE ? ESCAPE '\\' OR o.email LIKE ? ESCAPE '\\')")
            args += [like(q)] * 3
        if access:
            where.append('a.visibility=?')
            args.append(access)
        if state == 'archived':
            where.append('m.archived=1')
        elif state == 'draft':
            where.append("EXISTS(SELECT 1 FROM versions dv JOIN version_meta dm ON dm.version=dv.id WHERE dv.artifact=a.id AND dm.state='draft')")
        base = f'FROM artifacts a JOIN users o ON o.id=a.owner LEFT JOIN artifact_meta m ON m.artifact=a.id WHERE {" AND ".join(where)}'
        with store.db(read=True) as db:
            total = db.execute('SELECT count(*) ' + base, args).fetchone()[0]
            rows = [dict(r) for r in db.execute(f'''SELECT a.id,a.title,a.space,a.visibility,a.updated,o.id AS owner_id,o.name AS owner,
              o.email AS owner_email,coalesce(m.archived,0) AS archived,
              (SELECT count(*) FROM versions v WHERE v.artifact=a.id) AS versions,
              (SELECT count(*) FROM versions v JOIN version_meta vm ON vm.version=v.id WHERE v.artifact=a.id AND vm.state='draft') AS drafts
              {base} ORDER BY {SORTS[sort]} LIMIT {PAGE} OFFSET ?''', [*args, offset])]
            extra = {}
            if not offset:
                counts, visibility = document_counts(db)
                extra = {'counts': counts, 'visibility': visibility}
        for r in rows:
            r['archived'] = bool(r['archived'])
        return {**extra, 'items': rows, 'total': total, 'offset': offset, 'limit': PAGE}

    @router.get('/api/admin/people')
    def people(request: Request):
        admin(request)
        q, offset = query_text(request), offset_of(request)
        kind = request.query_params.get('kind', '')
        admins = json.dumps(admin_emails())
        filters = {'': '1=1', 'verified': 'u.verified=1', 'guest': 'u.verified=0',
                   'admin': 'u.verified=1 AND u.email IN (SELECT value FROM json_each(:admins))',
                   'hidden': 'coalesce(p.hide_reads,0)=1', 'agents': f'EXISTS(SELECT 1 FROM {ALL_KEYS} t WHERE t.user_id=u.id)'}
        if kind not in filters:
            raise HTTPException(422, 'Filtro inválido.')
        where = [filters[kind]]
        args = {'admins': admins, 'offset': offset}
        if q:
            where.append("(u.name LIKE :q ESCAPE '\\' OR u.email LIKE :q ESCAPE '\\')")
            args['q'] = like(q)
        base = f'FROM users u LEFT JOIN reader_privacy p ON p.user=u.id WHERE {" AND ".join(where)}'
        with store.db(read=True) as db:
            total = db.execute('SELECT count(*) ' + base, args).fetchone()[0]
            rows = [dict(r) for r in db.execute(f'''SELECT u.id,u.name,u.email,u.verified,coalesce(p.hide_reads,0) AS hidden,
              u.verified=1 AND u.email IN (SELECT value FROM json_each(:admins)) AS admin,
              (SELECT count(*) FROM {ALL_KEYS} t WHERE t.user_id=u.id) AS tokens,
              (SELECT count(DISTINCT v.artifact) FROM artifact_views v WHERE v.viewer=u.id) AS documents,
              (SELECT max(v.last_seen) FROM artifact_views v WHERE v.viewer=u.id) AS last_seen
              {base} ORDER BY u.verified DESC,lower(u.name),u.id LIMIT {PAGE} OFFSET :offset''', args)]
            counts = people_counts(db) if not offset else None
        for r in rows:
            for key in ('verified', 'hidden', 'admin'):
                r[key] = bool(r[key])
            if r['hidden']:
                r['documents'] = r['last_seen'] = None
        return {**({'counts': counts} if counts else {}), 'items': rows, 'total': total, 'offset': offset, 'limit': PAGE}

    @router.get('/api/admin/people/{uid}')
    def person(uid: str, request: Request):
        admin(request)
        with store.db(read=True) as db:
            u = db.execute('SELECT u.id,u.name,u.email,u.verified,coalesce(p.hide_reads,0) AS hidden FROM users u LEFT JOIN reader_privacy p ON p.user=u.id WHERE u.id=?', (uid,)).fetchone()
            if not u:
                raise HTTPException(404, 'Persona no disponible.')
            tokens = [dict(r) for r in db.execute(f'SELECT label,created FROM {ALL_KEYS} WHERE user_id=? ORDER BY created DESC LIMIT 20', (uid,))]
            token_count = db.execute(f'SELECT count(*) FROM {ALL_KEYS} WHERE user_id=?', (uid,)).fetchone()[0]
            owned = db.execute('SELECT count(*) FROM artifacts WHERE owner=?', (uid,)).fetchone()[0]
            reads = None
            if not u['hidden']:
                stats = db.execute('SELECT count(DISTINCT artifact) AS documents,coalesce(sum(views),0) AS views,max(last_seen) AS last_seen FROM artifact_views WHERE viewer=?', (uid,)).fetchone()
                recent = [dict(r) for r in db.execute('''SELECT v.artifact AS id,a.title,sum(v.views) AS views,max(v.last_seen) AS last_seen
                  FROM artifact_views v JOIN artifacts a ON a.id=v.artifact WHERE v.viewer=? GROUP BY v.artifact ORDER BY last_seen DESC LIMIT 6''', (uid,))]
                reads = {**dict(stats), 'recent': recent}
        return {'user': {'id': u['id'], 'name': u['name'], 'email': u['email'], 'verified': bool(u['verified']),
                         'admin': bool(u['verified'] and u['email'] in admin_emails()), 'hidden': bool(u['hidden'])},
                'tokens': tokens, 'token_count': token_count, 'owned': owned, 'reads': reads}

    @router.get('/api/admin/agents')
    def agents(request: Request):
        admin(request)
        with store.db(read=True) as db:
            connections = [{'label': r['label'], 'created': r['created'], 'user': {'id': r['uid'], 'name': r['name'], 'email': r['email']}}
                           for r in db.execute(f'''SELECT t.label,t.created,u.id AS uid,u.name,u.email FROM {ALL_KEYS} t JOIN users u ON u.id=t.user_id
                             ORDER BY t.created DESC LIMIT 200''')]
            total = db.execute(f'SELECT count(*) FROM {ALL_KEYS}').fetchone()[0]
            people_with = db.execute(f'SELECT count(DISTINCT user_id) FROM {ALL_KEYS}').fetchone()[0]
            community = submissions(db)
            pending = [dict(r) for r in db.execute("""SELECT s.id,s.revision,s.created,s.version,json_extract(s.package,'$.title') AS title,
              json_extract(s.package,'$.kind') AS kind,u.name AS author FROM developer_submissions s JOIN users u ON u.id=s.owner
              WHERE s.status='pending' ORDER BY s.created LIMIT 50""")] if community['pending'] else []
        return {'counts': {'tokens': total, 'people': people_with, 'pending': community['pending'], 'approved': community['approved']},
                'connections': connections, 'pending': pending}

    @router.get('/api/admin/system')
    def system(request: Request):
        admin(request)
        now = int(time.time())
        with store.db(read=True) as db:
            ops = operations(db, now)
            versions = db.execute('SELECT count(*) FROM versions').fetchone()[0]
        # Recorrer el disco es lo único caro: se mide como mucho una vez cada diez minutos.
        with storage_lock:
            if not storage['value'] or now - storage['at'] > STORAGE_TTL:
                files = [f.stat().st_size for f in store.files.rglob('*') if f.is_file()]
                database = sum(f.stat().st_size for f in store.root.glob('bottifact.sqlite3*') if f.is_file())
                storage.update(at=now, value={'file_bytes': sum(files), 'files': len(files), 'database_bytes': database})
        return {'now': now, 'operations': ops, 'storage': {**storage['value'], 'versions': versions, 'measured': storage['at']}}

    @router.get('/api/admin/activity')
    def activity(request: Request):
        admin(request)
        kind = request.query_params.get('kind', '')
        if kind and kind not in ACTIVITY:
            raise HTTPException(422, 'Filtro inválido.')
        with store.db(read=True) as db:
            rows = [dict(r) for r in db.execute(f'''SELECT a.action,a.at,d.id AS artifact,d.title,u.name FROM audit a
              LEFT JOIN artifacts d ON d.id=a.artifact LEFT JOIN users u ON u.id=a.actor
              WHERE {ACTIVITY.get(kind, '1=1')} ORDER BY a.id DESC LIMIT 40''')]
        return {'items': rows, 'kind': kind or None, 'limit': 40}

    return router
