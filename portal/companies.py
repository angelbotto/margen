"""Empresas de Colmena: cuáles entran, de cuál es cada artefacto y qué credenciales nacieron de cada identidad.

La empresa siempre es el par (emisor, espacio) de un token ya verificado, nunca un dato del pedido. Un artefacto sin
fila en `artifact_spaces` es Personal: en Colmena sólo se le muestra a su dueño.
"""
import os
import re
import time

from fastapi import HTTPException

from portal.core import COOKIE, digest, permissions
from portal.domain_access import on_record, personal_shelf

SPACE, CLIENT = re.compile(r'[a-z0-9-]{1,63}'), re.compile(r'[A-Za-z0-9._-]{1,200}')
SESSION = 12 * 3600
DAY = 86400
REQUESTS_BY_PERSON, REQUESTS_BY_OWNER = 10, 30


class Left(HTTPException):
    """La persona salió de la empresa mientras entraba."""
    def __init__(self): super().__init__(410, 'Tu acceso desde Colmena se cerró mientras entrabas. Vuelve a abrir Margen desde Colmena.')


def migrate(db):
    """Sólo tablas nuevas. Se deshace con portal/migraciones/1306_vuelta.sql."""
    db.executescript('''
    CREATE TABLE IF NOT EXISTS identity_spaces(issuer TEXT NOT NULL,subject TEXT NOT NULL,space TEXT NOT NULL,created INTEGER NOT NULL,PRIMARY KEY(issuer,subject,space));
    CREATE TABLE IF NOT EXISTS artifact_spaces(artifact TEXT PRIMARY KEY REFERENCES artifacts(id),issuer TEXT NOT NULL,space TEXT NOT NULL);
    CREATE TABLE IF NOT EXISTS colmena_sessions(hash TEXT PRIMARY KEY,issuer TEXT NOT NULL,subject TEXT NOT NULL,space TEXT NOT NULL,checked INTEGER NOT NULL,
      membership_token TEXT);
    CREATE TABLE IF NOT EXISTS colmena_logouts(jti TEXT PRIMARY KEY,expires INTEGER NOT NULL);
    CREATE TABLE IF NOT EXISTS access_requests(id INTEGER PRIMARY KEY,artifact TEXT NOT NULL REFERENCES artifacts(id),user TEXT NOT NULL REFERENCES users(id),
      created INTEGER NOT NULL,seen INTEGER NOT NULL DEFAULT 0,UNIQUE(artifact,user));
    CREATE TABLE IF NOT EXISTS identity_checks(issuer TEXT NOT NULL,subject TEXT NOT NULL,space TEXT NOT NULL,checked INTEGER NOT NULL,membership_token TEXT,
      PRIMARY KEY(issuer,subject,space));
    CREATE TABLE IF NOT EXISTS identity_exits(issuer TEXT NOT NULL,subject TEXT NOT NULL,space TEXT NOT NULL,client TEXT NOT NULL,n INTEGER NOT NULL,
      PRIMARY KEY(issuer,subject,space,client));
    ''')
    # Las membresías de antes de BOT-1761 empiezan con lo último que supo una de sus sesiones; sin ninguna, se pregunta en el próximo pedido.
    db.execute('''INSERT OR IGNORE INTO identity_checks SELECT s.issuer,s.subject,s.space,COALESCE(MAX(c.checked),0),c.membership_token
      FROM identity_spaces s LEFT JOIN colmena_sessions c ON c.issuer=s.issuer AND c.subject=s.subject AND c.space=s.space GROUP BY s.issuer,s.subject,s.space''')
    # La vuelta atrás deja como invitadas a las cuentas nacidas de Colmena; al volver a subir recuperan su estado.
    db.execute('UPDATE users SET verified=1 WHERE verified=0 AND email IS NULL AND id IN (SELECT user_id FROM external_identities)')


def listed():
    """{espacio: app} de BOTTIFACT_COLMENA_SPACES («uno,dos=app-de-dos»). Quien no dice su app usa BOTTIFACT_COLMENA_CLIENT."""
    out = {}
    for entry in os.environ.get('BOTTIFACT_COLMENA_SPACES', '').split(','):
        if not entry.strip(): continue
        space, own, client = (part.strip() for part in entry.partition('='))
        if not SPACE.fullmatch(space) or space in out or (own and not CLIENT.fullmatch(client)):
            raise ValueError('BOTTIFACT_COLMENA_SPACES: cada empresa va una vez, como espacio o espacio=app')
        out[space] = client or os.environ.get('BOTTIFACT_COLMENA_CLIENT', '')
    return out


def allowed():
    """Los espacios de Colmena que esta instalación atiende. Sin la variable, ninguno."""
    return set(listed())


def client_of(space):
    """La app de Colmena de esa empresa."""
    return listed().get(space) or os.environ.get('BOTTIFACT_COLMENA_CLIENT', '')


def clients():
    return {os.environ.get('BOTTIFACT_COLMENA_CLIENT', ''), *listed().values()} - {''}


def spaces_of(db, issuer, subject, client):
    """Las empresas de esa persona que entran por esa app, también las que tienen una conexión a medias."""
    rows = db.execute('''SELECT space FROM colmena_sessions WHERE issuer=:i AND subject=:s
      UNION SELECT space FROM identity_spaces WHERE issuer=:i AND subject=:s
      UNION SELECT json_extract(extra,'$.espacio') FROM auth_challenges WHERE kind='colmena-link'
        AND json_extract(extra,'$.issuer')=:i AND json_extract(extra,'$.subject')=:s''', {'i': issuer, 's': subject}).fetchall()
    return [r['space'] for r in rows if client_of(r['space']) == client]


def seen(db, issuer, subject, space, membership_token=None, checked=None):
    """Colmena dijo, en `checked`, que está en esa empresa. Un Colmena que no entrega pase no borra el que había."""
    now = int(time.time())
    db.execute('INSERT OR IGNORE INTO identity_spaces VALUES(?,?,?,?)', (issuer, subject, space, now))
    db.execute('''INSERT INTO identity_checks VALUES(?,?,?,?,?) ON CONFLICT(issuer,subject,space) DO UPDATE SET
      checked=MAX(checked,excluded.checked),membership_token=COALESCE(excluded.membership_token,membership_token)''',
               (issuer, subject, space, now if checked is None else checked, membership_token))
    # Sus llaves de agente no pueden volver a entrar solas: siguen con el pase de la última entrada.
    if membership_token: db.execute('UPDATE colmena_sessions SET membership_token=? WHERE issuer=? AND subject=? AND space=?', (membership_token, issuer, subject, space))


def confirmed(db, origin, now):
    """Colmena respondió que sigue. Nunca crea la fila: si salió mientras se preguntaba, sigue afuera."""
    db.execute('UPDATE identity_checks SET checked=MAX(checked,?) WHERE issuer=? AND subject=? AND space=?', (now, origin['issuer'], origin['subject'], origin['space']))


def known(db, origin):
    """Lo que se sabe de esa membresía. Cambia con cada ingreso y cada confirmación."""
    row = db.execute('SELECT checked,membership_token FROM identity_checks WHERE issuer=? AND subject=? AND space=?', (origin['issuer'], origin['subject'], origin['space'])).fetchone()
    return tuple(row) if row else None


def due(db, user_id, issuer, before):
    """Las membresías de esa cuenta sin confirmar desde `before` de las que depende algo que le compartieron como `persona:`.
    CROSS JOIN fija el orden: primero las identidades de la cuenta, no todas las del emisor."""
    return [dict(r) for r in db.execute('''SELECT s.issuer,s.subject,s.space,COALESCE(c.checked,0) AS checked,c.membership_token
      FROM external_identities e CROSS JOIN identity_spaces s ON s.issuer=e.issuer AND s.subject=e.subject
      LEFT JOIN identity_checks c ON c.issuer=s.issuer AND c.subject=s.subject AND c.space=s.space
      WHERE e.user_id=? AND e.issuer=? AND COALESCE(c.checked,0)<=? AND EXISTS(SELECT 1 FROM grants g JOIN artifact_spaces h ON h.artifact=g.artifact
        JOIN artifacts d ON d.id=g.artifact WHERE g.email=s.subject AND h.issuer=s.issuer AND h.space=s.space AND NOT personal_shelf(d.space))''', (user_id, issuer, before))]


def holder(db, hashed):
    """La cuenta dueña de una credencial vigente, sea sesión, llave o conector."""
    row = db.execute('''SELECT user_id FROM sessions WHERE hash=:h AND expires>:now UNION SELECT user_id FROM tokens WHERE hash=:h
      UNION SELECT user_id FROM limited_keys WHERE hash=:h UNION SELECT owner FROM creator_connectors WHERE token_hash=:h AND revoked=0''',
                     {'h': hashed, 'now': int(time.time())}).fetchone()
    return row[0] if row else None


def credential(request):
    """El hash de la credencial que usa este pedido, con la misma prioridad que Ctx.who."""
    bearer = request.headers.get('authorization', '')
    value = bearer[7:] if bearer.startswith('Bearer ') else request.cookies.get(COOKIE, '')
    return digest(value) if value else ''


def born(db, hashed):
    """La identidad de Colmena de la que nació una sesión, o la llave creada en ella; None si es de entrada directa."""
    row = db.execute('SELECT * FROM colmena_sessions WHERE hash=?', (hashed,)).fetchone() if hashed else None
    return dict(row) if row else None


def subject_in(db, origin):
    return db.execute('SELECT 1 FROM identity_spaces WHERE issuer=? AND subject=? AND space=?', (origin['issuer'], origin['subject'], origin['space'])).fetchone()


def tag(db, hashed, origin):
    """Une una credencial nueva a la identidad de la que nace. False si esa identidad ya salió de la empresa: quien llama no la deja viva.
    Una llave depende de que siga abierta la sesión que la crea, que la salida cierra; una sesión, de la membresía."""
    # Las que ya no existen (salió, venció, se revocó) no dejan rastro.
    db.execute('''DELETE FROM colmena_sessions WHERE hash NOT IN (SELECT hash FROM sessions UNION ALL SELECT hash FROM tokens
      UNION ALL SELECT hash FROM limited_keys UNION ALL SELECT token_hash FROM creator_connectors WHERE revoked=0)''')
    alive = born(db, origin['hash']) if 'hash' in origin else subject_in(db, origin)
    if not alive: return False
    db.execute('INSERT INTO colmena_sessions VALUES(?,?,?,?,?,?)',
               (hashed, origin['issuer'], origin['subject'], origin['space'], origin.get('checked', int(time.time())), origin.get('membership_token')))
    return True


def close(db, hashes):
    for hashed in hashes:
        for table in ('sessions', 'tokens', 'limited_keys', 'colmena_sessions'): db.execute(f'DELETE FROM {table} WHERE hash=?', (hashed,))
        db.execute('UPDATE creator_connectors SET revoked=1 WHERE token_hash=?', (hashed,))


def mark(db):
    """Hasta qué salida se sabía al empezar un ingreso. Es un contador: no depende del reloj."""
    return db.execute('SELECT COALESCE(MAX(n),0) FROM identity_exits').fetchone()[0]


def leaves(db, issuer, subject, space='', client=''):
    """Anota una salida, de una empresa o de todas las que usan una app, para que no la deshaga un ingreso que venía en camino."""
    db.execute('''INSERT INTO identity_exits VALUES(?,?,?,?,?) ON CONFLICT(issuer,subject,space,client) DO UPDATE SET n=excluded.n''',
               (issuer, subject, space, client, mark(db) + 1))


def left_since(db, issuer, subject, space, known):
    return bool(db.execute('SELECT 1 FROM identity_exits WHERE issuer=? AND subject=? AND n>? AND (space=? OR client=?)',
                           (issuer, subject, known, space, client_of(space))).fetchone())


def revoke(db, issuer, subject, space):
    """Alguien salió de una empresa. Sus otras identidades y su entrada directa no se tocan."""
    where, values = 'issuer=? AND subject=? AND space=?', (issuer, subject, space)
    pending = "kind='colmena-link' AND json_extract(extra,'$.issuer')=? AND json_extract(extra,'$.subject')=? AND json_extract(extra,'$.espacio')=?"
    close(db, [r['hash'] for r in db.execute(f'SELECT hash FROM colmena_sessions WHERE {where}', values).fetchall()])
    for table in ('identity_spaces', 'identity_checks'): db.execute(f'DELETE FROM {table} WHERE {where}', values)
    db.execute(f'DELETE FROM auth_challenges WHERE {pending}', values)
    leaves(db, issuer, subject, space)


def published(db, request, aid):
    """Un artefacto nuevo es de la empresa desde la que se publicó; sin ella, Personal."""
    origin = born(db, credential(request))
    if origin and origin['space'] in allowed():
        db.execute('INSERT INTO artifact_spaces VALUES(?,?,?)', (aid, origin['issuer'], origin['space']))


def home_of(db, artifact):
    """La empresa de un artefacto; None si es Personal. Al sacarlo del estante Personal vuelve a ser de la suya.
    domain_access.py aplica la misma regla en SQL."""
    return None if personal_shelf(artifact['space']) else db.execute('SELECT * FROM artifact_spaces WHERE artifact=?', (artifact['id'],)).fetchone()


def shelf_for(db, artifact, wanted):
    """El estante que le deja una versión nueva. Un documento de empresa sólo pasa a Personal cuando su dueño lo mueve («Nombre y espacio»):
    un publicador anterior manda Personal sin que nadie lo elija, y ahí volvería a abrirse a quien ya salió."""
    return artifact['space'] if personal_shelf(wanted) and home_of(db, artifact) else wanted


def shown_in(db, artifact, user, issuer, space):
    """Si esa empresa puede saber que el artefacto existe. No dice si la persona puede leerlo."""
    home = home_of(db, artifact)
    if not home: return artifact['owner'] == user['id']
    return (home['issuer'], home['space']) == (issuer, space)


def subject_of(db, user_id, issuer, space):
    row = db.execute('''SELECT s.subject FROM identity_spaces s JOIN external_identities e ON e.issuer=s.issuer AND e.subject=s.subject
      WHERE e.user_id=? AND s.issuer=? AND s.space=? ORDER BY s.created,s.subject''', (user_id, issuer, space)).fetchone()
    return row['subject'] if row else None


def shareable(db, artifact, user):
    """Con qué se le da permiso a esa persona en ese artefacto: su correo o la identidad que tiene en la empresa del artefacto, nunca
    la de otra. None si no tiene ninguna que sirva ahí."""
    if user['email']: return user['email']
    home = home_of(db, artifact)
    if home: return subject_of(db, user['id'], home['issuer'], home['space'])
    row = db.execute('SELECT subject FROM external_identities WHERE user_id=? AND issuer=? ORDER BY created,subject',
                     (user['id'], os.environ.get('BOTTIFACT_COLMENA_ISSUER', '').rstrip('/'))).fetchone()
    return row['subject'] if row else None


def request_access(db, artifact, user):
    """Anota el pedido para su dueño. Uno repetido en 24 horas no vuelve a avisar. False si se agotó un tope."""
    now = int(time.time()); since = now - DAY
    if db.execute('SELECT 1 FROM access_requests WHERE artifact=? AND user=? AND created>?', (artifact['id'], user['id'], since)).fetchone(): return True
    mine = db.execute('SELECT count(*) FROM access_requests WHERE user=? AND created>?', (user['id'], since)).fetchone()[0]
    theirs = db.execute('SELECT count(*) FROM access_requests r JOIN artifacts a ON a.id=r.artifact WHERE a.owner=? AND r.created>?', (artifact['owner'], since)).fetchone()[0]
    if mine >= REQUESTS_BY_PERSON or theirs >= REQUESTS_BY_OWNER: return False
    db.execute('''INSERT INTO access_requests(artifact,user,created) VALUES(?,?,?)
      ON CONFLICT(artifact,user) DO UPDATE SET created=excluded.created,seen=0''', (artifact['id'], user['id'], now))
    return True


def requests_for(db, owner):
    """Quién pidió acceso a lo suyo y todavía no lo tiene. `person` es lo que se escribe en Compartir para dárselo."""
    if owner.get('access') not in (None, 'manage'): return []  # las otras llaves no ven con quién se comparte
    out = []
    for r in db.execute('''SELECT r.id AS request,r.user,r.created AS asked,r.seen,a.* FROM access_requests r JOIN artifacts a ON a.id=r.artifact
      WHERE a.owner=? ORDER BY r.created DESC LIMIT 200''', (owner['id'],)).fetchall():
        user = dict(db.execute('SELECT * FROM users WHERE id=?', (r['user'],)).fetchone())
        if permissions(db, r, on_record(user))['read']: continue
        person = shareable(db, r, user)
        if not person: continue  # salió de la empresa del documento: no hay a quién darle permiso
        out.append({'id': r['request'], 'artifact': r['id'], 'title': r['title'], 'name': user['name'],
                    'person': person, 'created': r['asked'] * 1000, 'seen': r['seen']})
    return out
