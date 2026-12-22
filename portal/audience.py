"""Quién ve cada documento: lecturas y acceso de todos en una sola llamada, el registro de cambios y lo que
una llave `manage` puede cambiar.

Esa llave cierra, o comparte con personas para ver o comentar. No abre a cualquiera, no nombra editores y no agrega
dominios: invitar a gmail.com sería casi publicarlo. Sí puede reponer lo que ella misma quitó en el último cambio.
"""
import json
import time
from collections import defaultdict
from datetime import date, timedelta

from fastapi import APIRouter, HTTPException, Request

from portal.analytics import enabled
from portal.domain_access import state_revision
from portal.readership import JOINS, NAMED, PERIODS, RETENTION_DAYS, since, today

FIELDS = {'visibility', 'grants', 'domain_grants', 'expected_access'}
READER_LIMIT = 100
CHANGE_LIMIT = 100


def migrate(db):
    db.executescript('''
    CREATE TABLE IF NOT EXISTS access_changes(id INTEGER PRIMARY KEY,artifact TEXT NOT NULL REFERENCES artifacts(id),actor TEXT NOT NULL,
      key TEXT,label TEXT,before TEXT NOT NULL,after TEXT NOT NULL,at INTEGER NOT NULL);
    CREATE INDEX IF NOT EXISTS access_changes_artifact ON access_changes(artifact,id);
    ''')


def check_request(body):
    """El pedido de una llave dice todo lo que quiere dejar: nada se borra ni se abre por omisión."""
    if body.get('visibility') not in ('private', 'invited'):
        raise HTTPException(403, 'Esta llave solo puede dejarlo privado o con invitados. Para abrirlo a cualquiera, entra al portal.')
    if set(body) != FIELDS or not isinstance(body['expected_access'], str):
        raise HTTPException(422, 'Envía exactamente visibility, grants, domain_grants y expected_access.')


def check_change(db, aid, key, before, visibility, people, domains):
    if visibility == 'private': return
    known = [before]
    last = db.execute('SELECT key,before,after FROM access_changes WHERE artifact=? ORDER BY id DESC LIMIT 1', (aid,)).fetchone()
    # Deshacer: solo su propio cambio, y solo si nadie tocó los permisos después.
    if last and last['key'] == key and json.loads(last['after']) == before: known.append(json.loads(last['before']))
    editors = {g['email'] for state in known for g in state['grants'] if g['role'] == 'editor'}
    allowed = {(g['domain'], role) for state in known for g in state['domains'] for role in ('viewer', g['role'])}
    if any(role == 'editor' and email not in editors for email, role in people.items()):
        raise HTTPException(403, 'Esta llave no puede dar permiso de edición. Hazlo desde el portal.')
    if any(grant not in allowed for grant in domains.items()):
        raise HTTPException(403, 'Esta llave no puede abrirlo a un dominio. Hazlo desde el portal.')


def record(db, user, aid, before, after):
    if before != after:
        db.execute('INSERT INTO access_changes(artifact,actor,key,label,before,after,at) VALUES(?,?,?,?,?,?,?)',
                   (aid, user['id'], user['key'], user.get('agent_label'), json.dumps(before), json.dumps(after), int(time.time())))


def grouped(rows):
    out = defaultdict(list)
    for r in rows:
        r = dict(r)
        out[r.pop('artifact')].append(r)
    return out


def summary(db, uid, days):
    """Todo lo propio en una lectura. Nunca cuenta al dueño."""
    length, start = PERIODS[days], since(PERIODS[days])
    prior = (date.fromisoformat(start) - timedelta(days=length)).isoformat() if length else None
    mine = 'JOIN artifacts a ON a.id=v.artifact WHERE a.owner=?'
    opens = {r['artifact']: r for r in db.execute(f'''SELECT v.artifact,sum(CASE WHEN v.day>=? THEN v.views ELSE 0 END) AS now,
      sum(CASE WHEN v.day<? THEN v.views ELSE 0 END) AS before,max(v.day) AS last_day
      FROM artifact_visits v {mine} AND v.day>=? GROUP BY v.artifact''', (start, start, uid, prior or ''))}
    people = grouped(db.execute(f'''SELECT v.*,{NAMED} AS named,u.name,u.email FROM (SELECT v.artifact,v.viewer,
      sum(CASE WHEN v.day>=? THEN v.views ELSE 0 END) AS views,sum(CASE WHEN v.day<? THEN 1 ELSE 0 END) AS prior,max(v.last_seen) AS last_seen
      FROM artifact_views v {mine} AND v.viewer<>a.owner AND v.day>=? GROUP BY v.artifact,v.viewer) v {JOINS}
      ORDER BY v.last_seen DESC''', (start, start, uid, prior or '')))
    grants = grouped(db.execute('SELECT g.artifact,g.email,g.role FROM grants g JOIN artifacts a ON a.id=g.artifact WHERE a.owner=? ORDER BY g.email', (uid,)))
    domains = grouped(db.execute('SELECT g.artifact,g.domain,g.role FROM domain_grants g JOIN artifacts a ON a.id=g.artifact WHERE a.owner=? ORDER BY g.domain', (uid,)))
    out = {}
    for a in db.execute('SELECT id,visibility,comments,guests FROM artifacts WHERE owner=?', (uid,)):
        aid = a['id']; seen = [r for r in people.get(aid, []) if r['views']]; named = [r for r in seen if r['named']]; o = opens.get(aid)
        state = {**{k: a[k] for k in ('visibility', 'comments', 'guests')}, 'grants': grants.get(aid, []), 'domains': domains.get(aid, [])}
        out[aid] = {
            'opens': o['now'] if o else 0, 'last_open_day': o['last_day'] if o and o['now'] else None,
            'visitors': len(seen), 'anonymous': len(seen) - len(named), 'reader_count': len(named),
            'readers': [{k: r[k] for k in ('name', 'email', 'views', 'last_seen')} for r in named[:READER_LIMIT]],
            'before': {'opens': o['before'] if o else 0, 'visitors': sum(bool(r['prior']) for r in people.get(aid, []))} if prior else None,
            'access': {**state, 'revision': state_revision(state)},
        }
    return start, prior, out


def router(ctx):
    router = APIRouter()
    store, account = ctx.store, ctx.account

    @router.get('/api/creator/audience')
    def audience(request: Request):
        u = account(request)
        days = request.query_params.get('days', '30')
        if days not in PERIODS: raise HTTPException(422, 'Período inválido. Usa 7, 30 o all.')
        with store.db(read=True) as db:
            start, prior, artifacts = summary(db, u['id'], days)
            opens_since, names_since = (db.execute(f'SELECT min(v.day) FROM {t} v JOIN artifacts a ON a.id=v.artifact WHERE a.owner=?', (u['id'],)).fetchone()[0]
                                        for t in ('artifact_visits', 'artifact_views'))
            changes = [{**dict(r), 'before': json.loads(r['before']), 'after': json.loads(r['after'])} for r in db.execute(
                '''SELECT c.id,c.artifact,c.at,u.name AS actor,c.key,c.label,c.before,c.after FROM access_changes c JOIN artifacts a ON a.id=c.artifact
                   LEFT JOIN users u ON u.id=c.actor WHERE a.owner=? ORDER BY c.id DESC LIMIT ?''', (u['id'], CHANGE_LIMIT))]
            on = enabled(db, u['id'])
        return {'days': days, 'since': start or None, 'before_since': prior, 'until': today(), 'timezone': 'UTC', 'enabled': on,
                'opens_since': opens_since, 'names_since': names_since, 'retention_days': RETENTION_DAYS,
                'artifacts': artifacts, 'reader_limit': READER_LIMIT, 'changes': changes, 'change_limit': CHANGE_LIMIT}

    return router
