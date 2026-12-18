"""Lecturas por persona: quién abrió cada documento, cuándo y cuántas veces.

Una fila por documento, lector y día (UTC). El lector es el id de la cuenta o, sin sesión
o con «Ocultar mis lecturas», un id aleatorio de primera parte guardado en una cookie
HttpOnly; nunca IP ni huella del navegador. Las cuentas que ocultan sus lecturas también se
muestran como visitantes sin cuenta en lo que ya habían leído: suman a los únicos, sin nombre.
`artifact_visits` (aperturas agregadas) sigue aparte y sin cambios.
"""
import re
import secrets
import time
from datetime import date, timedelta

from fastapi import APIRouter, HTTPException, Request

COOKIE = '__Host-margen-lector'
COOKIE_AGE = 400 * 86400
ANON = 'v:'
TOKEN = re.compile(r'^[A-Za-z0-9_-]{22,64}$')
RETENTION_DAYS = 365
TOP = 10
DETAIL_LIMIT = 100
OWNER_LIMIT = 50
PERIODS = {'7': 7, '30': 30, 'all': None}
# Una cuenta cuenta con nombre salvo que oculte sus lecturas; el resto es «sin cuenta».
NAMED = "u.id IS NOT NULL AND coalesce(p.hide_reads,0)=0"
JOINS = "LEFT JOIN users u ON u.id=v.viewer LEFT JOIN reader_privacy p ON p.user=v.viewer"


def migrate(db):
    db.executescript('''
    CREATE TABLE IF NOT EXISTS artifact_views(artifact TEXT NOT NULL REFERENCES artifacts(id),viewer TEXT NOT NULL,day TEXT NOT NULL,
      first_seen INTEGER NOT NULL,last_seen INTEGER NOT NULL,views INTEGER NOT NULL,PRIMARY KEY(artifact,viewer,day)) WITHOUT ROWID;
    CREATE INDEX IF NOT EXISTS artifact_views_day ON artifact_views(day,artifact,viewer,views,last_seen);
    CREATE INDEX IF NOT EXISTS artifact_views_viewer ON artifact_views(viewer,day,artifact,views,last_seen);
    CREATE TABLE IF NOT EXISTS reader_privacy(user TEXT PRIMARY KEY REFERENCES users(id),hide_reads INTEGER NOT NULL);
    ''')


def merge(db, uid, old):
    """Une las lecturas de un alias en la cuenta canónica sumando por día."""
    db.execute('''INSERT INTO artifact_views SELECT artifact,?,day,first_seen,last_seen,views FROM artifact_views WHERE viewer=?
      ON CONFLICT(artifact,viewer,day) DO UPDATE SET first_seen=min(first_seen,excluded.first_seen),last_seen=max(last_seen,excluded.last_seen),views=views+excluded.views''', (uid, old))
    db.execute('DELETE FROM artifact_views WHERE viewer=?', (old,))
    db.execute('UPDATE OR IGNORE reader_privacy SET user=? WHERE user=?', (uid, old))
    db.execute('DELETE FROM reader_privacy WHERE user=?', (old,))


def hides_reads(db, user):
    row = db.execute('SELECT hide_reads FROM reader_privacy WHERE user=?', (user['id'],)).fetchone()
    return bool(row and row['hide_reads'])


def record(db, aid, user, request, now=None):
    """Suma una apertura. Devuelve el id anónimo nuevo si hay que guardarlo en la cookie."""
    now = int(now or time.time())
    issued = None
    if user and not hides_reads(db, user):
        viewer = user['id']
    else:
        token = request.cookies.get(COOKIE, '')
        if not TOKEN.fullmatch(token):
            token = issued = secrets.token_urlsafe(24)
        viewer = ANON + token
    day = time.strftime('%Y-%m-%d', time.gmtime(now))
    db.execute('''INSERT INTO artifact_views VALUES(?,?,?,?,?,1)
      ON CONFLICT(artifact,viewer,day) DO UPDATE SET last_seen=excluded.last_seen,views=views+1''', (aid, viewer, day, now, now))
    db.execute('DELETE FROM artifact_views WHERE day<?', (time.strftime('%Y-%m-%d', time.gmtime(now - RETENTION_DAYS * 86400)),))
    return issued


def remember(response, token):
    if token:
        response.set_cookie(COOKIE, token, max_age=COOKIE_AGE, secure=True, httponly=True, samesite='lax', path='/')


def since(days):
    return '' if days is None else time.strftime('%Y-%m-%d', time.gmtime(time.time() - (days - 1) * 86400))


def today():
    return time.strftime('%Y-%m-%d', time.gmtime())


def totals(db, start):
    # Per-viewer first: the account join runs once per person, not once per row.
    row = db.execute(f'''SELECT count(*) AS visitors,coalesce(sum(v.views),0) AS views,
      coalesce(sum({NAMED}),0) AS accounts,coalesce(sum(NOT ({NAMED})),0) AS anonymous_visitors,
      coalesce(sum(CASE WHEN NOT ({NAMED}) THEN v.views END),0) AS anonymous_views
      FROM (SELECT viewer,sum(views) AS views FROM artifact_views WHERE day>=? GROUP BY viewer) v {JOINS}''', (start,)).fetchone()
    documents = db.execute('SELECT count(DISTINCT artifact) FROM artifact_views WHERE day>=?', (start,)).fetchone()[0]
    return {**dict(row), 'documents': documents}


def series(db, start):
    """Una fila por día del período: lectores únicos y vistas (artifact_views) y aperturas (artifact_visits)."""
    end = today()
    reads = {r['day']: r for r in db.execute('''SELECT day,count(DISTINCT viewer) AS visitors,sum(views) AS views
      FROM artifact_views WHERE day>=? AND day<=? GROUP BY day''', (start, end))}
    opens = dict(db.execute('SELECT day,sum(views) FROM artifact_visits WHERE day>=? AND day<=? GROUP BY day', (start, end)).fetchall())
    day = date.fromisoformat(start or min([*reads, *opens, end]))
    out = []
    while (label := day.isoformat()) <= end:
        r = reads.get(label)
        out.append({'day': label, 'visitors': r['visitors'] if r else 0, 'views': r['views'] if r else 0, 'opens': opens.get(label, 0)})
        day += timedelta(days=1)
    return out


def hidden_accounts(db):
    return db.execute('SELECT count(*) FROM reader_privacy WHERE hide_reads=1').fetchone()[0]


def top_documents(db, start, limit=TOP):
    return [dict(r) for r in db.execute('''SELECT v.artifact AS id,a.title,a.space,a.visibility,o.name AS owner,
      count(DISTINCT v.viewer) AS visitors,count(*) AS visits,sum(v.views) AS views,max(v.last_seen) AS last_seen
      FROM artifact_views v JOIN artifacts a ON a.id=v.artifact JOIN users o ON o.id=a.owner
      WHERE v.day>=? GROUP BY v.artifact ORDER BY visitors DESC,views DESC,a.title LIMIT ?''', (start, limit))]


def readers(db, aid, start, limit):
    """Quién leyó un documento: cuentas con nombre y un grupo de visitantes sin cuenta."""
    rows = db.execute(f'''SELECT v.viewer,{NAMED} AS named,u.name,u.email,u.verified,count(*) AS days,sum(v.views) AS views,
      min(v.first_seen) AS first_seen,max(v.last_seen) AS last_seen FROM artifact_views v {JOINS}
      WHERE v.artifact=? AND v.day>=? GROUP BY v.viewer''', (aid, start)).fetchall()
    named = sorted((r for r in rows if r['named']), key=lambda r: (-r['last_seen'], -r['views']))
    anonymous = [r for r in rows if not r['named']]
    return {
        'visitors': len(rows),
        'visits': sum(r['days'] for r in rows),
        'views': sum(r['views'] for r in rows),
        'last_seen': max((r['last_seen'] for r in rows), default=None),
        'reader_count': len(named),
        'readers': [{'id': r['viewer'], 'name': r['name'], 'email': r['email'], 'verified': bool(r['verified']),
                     'views': r['views'], 'days': r['days'], 'first_seen': r['first_seen'], 'last_seen': r['last_seen']} for r in named[:limit]],
        'reader_limit': limit,
        'anonymous': {'visitors': len(anonymous), 'views': sum(r['views'] for r in anonymous)},
    }


def router(ctx):
    router = APIRouter()
    store, account, payload, is_admin = ctx.store, ctx.account, ctx.payload, ctx.is_admin

    def admin(request):
        u = account(request)
        if not is_admin(u):
            raise HTTPException(403, 'Sólo administración.')
        days = request.query_params.get('days', '30')
        if days not in PERIODS:
            raise HTTPException(422, 'Período inválido.')
        return days, since(PERIODS[days])

    @router.get('/api/me/privacy')
    def privacy(request: Request):
        u = account(request)
        with store.db(read=True) as db:
            return {'hide_reads': hides_reads(db, u)}

    @router.put('/api/me/privacy')
    async def set_privacy(request: Request):
        u = account(request, True)
        body = await payload(request)
        if set(body) != {'hide_reads'} or type(body['hide_reads']) is not bool:
            raise HTTPException(422, 'Envía {hide_reads: true|false}.')
        with store.db() as db:
            db.execute('INSERT INTO reader_privacy VALUES(?,?) ON CONFLICT(user) DO UPDATE SET hide_reads=excluded.hide_reads',
                       (u['id'], int(body['hide_reads'])))
        return {'hide_reads': body['hide_reads']}

    @router.get('/api/admin/readership')
    def overview(request: Request):
        days, start = admin(request)
        with store.db(read=True) as db:
            documents = top_documents(db, start)
            people = [dict(r) for r in db.execute(f'''SELECT v.viewer AS id,u.name,u.email,u.verified,
              count(DISTINCT v.artifact) AS documents,sum(v.views) AS views,max(v.last_seen) AS last_seen
              FROM artifact_views v {JOINS} WHERE v.day>=? AND {NAMED}
              GROUP BY v.viewer ORDER BY documents DESC,views DESC,last_seen DESC LIMIT {TOP}''', (start,))]
            summary = totals(db, start)
            daily = series(db, start)
            hidden = hidden_accounts(db)
        for p in people:
            p['verified'] = bool(p['verified'])
        return {'days': days, 'since': start or None, 'until': today(), 'timezone': 'UTC',
                'documents': documents, 'users': people, 'limit': TOP, 'totals': summary, 'series': daily,
                'hidden_accounts': hidden, 'retention_days': RETENTION_DAYS}

    @router.get('/api/admin/readership/users/{uid}')
    def person(uid: str, request: Request):
        days, start = admin(request)
        with store.db(read=True) as db:
            u = db.execute('SELECT u.id,u.name,u.email,u.verified,coalesce(p.hide_reads,0) AS hidden FROM users u LEFT JOIN reader_privacy p ON p.user=u.id WHERE u.id=?', (uid,)).fetchone()
            if not u or u['hidden']:
                raise HTTPException(404, 'Lector no disponible.')
            rows = [dict(r) for r in db.execute(f'''SELECT v.artifact AS id,a.title,a.space,count(*) AS days,sum(v.views) AS views,
              min(v.first_seen) AS first_seen,max(v.last_seen) AS last_seen FROM artifact_views v JOIN artifacts a ON a.id=v.artifact
              WHERE v.viewer=? AND v.day>=? GROUP BY v.artifact ORDER BY last_seen DESC LIMIT {DETAIL_LIMIT}''', (uid, start))]
        return {'days': days, 'user': {'id': u['id'], 'name': u['name'], 'email': u['email'], 'verified': bool(u['verified'])},
                'documents': rows, 'limit': DETAIL_LIMIT}

    @router.get('/api/admin/readership/artifacts/{aid}')
    def document(aid: str, request: Request):
        days, start = admin(request)
        with store.db(read=True) as db:
            a = db.execute('SELECT a.id,a.title,a.space,a.visibility,o.name AS owner FROM artifacts a JOIN users o ON o.id=a.owner WHERE a.id=?', (aid,)).fetchone()
            if not a:
                raise HTTPException(404, 'Documento no disponible.')
            return {'days': days, 'artifact': dict(a), **readers(db, aid, start, DETAIL_LIMIT)}

    return router
