"""Llaves con permisos: conexiones que sólo hacen lo que su lista dice, y que vencen.

Viven en su propia tabla y no en `tokens`. Una versión anterior del portal no la conoce y responde 401: volver
atrás nunca convierte una llave limitada en una completa.
"""
import re
import secrets
import time

from fastapi import HTTPException

from portal.core import digest

AID = r'/api/artifacts/[^/]+'
# Lo que no está en la lista se niega, también las rutas que se agreguen después.
READ = [('GET', '/api/session'), ('GET', '/api/artifacts'), ('GET', AID), ('GET', AID + '/render'), ('GET', AID + '/review'),
        ('GET', '/api/inbox'), ('GET', '/api/notifications')]
ACCESS = {
    'read': {'routes': READ, 'kinds': ()},  # no escribe nada: para un equipo donde corren agentes
    'review': {'routes': READ + [('POST', AID + '/review'), ('POST', '/api/notifications/read'), ('POST', AID + '/seen')],
               'kinds': ('create', 'reply', 'resolve')},
}
# Lo de `review`, más saber quién leyó y cerrar o reabrir a invitados. Los límites del cambio están en portal/audience.py.
ACCESS['manage'] = {'routes': ACCESS['review']['routes'] + [('GET', '/api/creator/audience'), ('PUT', AID + '/access')],
                    'kinds': ACCESS['review']['kinds']}
DAYS = 90
MAX_DAYS = 365
# Para contar o listar todas las conexiones de una cuenta, completas y limitadas.
ALL_KEYS = '(SELECT hash,user_id,label,created FROM tokens UNION ALL SELECT hash,user_id,label,created FROM limited_keys)'


def migrate(db):
    db.execute('''CREATE TABLE IF NOT EXISTS limited_keys(hash TEXT PRIMARY KEY,user_id TEXT NOT NULL REFERENCES users(id),
      label TEXT NOT NULL,access TEXT NOT NULL,created INTEGER NOT NULL,expires INTEGER NOT NULL)''')


def public_id(hashed):
    """Identifica la llave en cada comentario sin publicar el hash con el que se revoca."""
    return digest('margen-key:' + hashed)[:16]


def count(db, user_id):
    """Las que ocupan el tope de la cuenta: una vencida ya no sirve y no estorba."""
    return db.execute('SELECT (SELECT count(*) FROM tokens WHERE user_id=?)+(SELECT count(*) FROM limited_keys WHERE user_id=? AND expires>?)',
                      (user_id, user_id, int(time.time()))).fetchone()[0]


def create(store, user_id, label, access, days=DAYS):
    if not isinstance(access, str) or access not in ACCESS: raise HTTPException(422, 'Permiso desconocido.')
    if not isinstance(days, int) or isinstance(days, bool) or not 1 <= days <= MAX_DAYS:
        raise HTTPException(422, f'La llave dura entre 1 y {MAX_DAYS} días.')
    token, now = 'bf_' + secrets.token_urlsafe(40), int(time.time())
    with store.db() as db:
        if count(db, user_id) >= 50:
            raise HTTPException(409, 'Máximo 50 conexiones por cuenta.')
        db.execute('INSERT INTO limited_keys(hash,user_id,label,access,created,expires) VALUES(?,?,?,?,?,?)',
                   (digest(token), user_id, label, access, now, now + days * 86400))
    return {'token': token, 'access': access, 'expires': now + days * 86400}


def find(db, hashed):
    row = db.execute('SELECT u.*,k.label AS agent_label,k.access,k.expires FROM limited_keys k JOIN users u ON u.id=k.user_id WHERE k.hash=?', (hashed,)).fetchone()
    if row and row['expires'] <= int(time.time()): raise HTTPException(401, 'La llave venció.')
    return dict(row) if row else None


def permits(access, method, path):
    return any(method == m and re.fullmatch(p, path) for m, p in ACCESS.get(access, {}).get('routes', ()))


def check(user, method, path):
    """Una llave limitada fuera de su lista no es nadie: también para quien no pase por el middleware."""
    if user.get('access') and not permits(user['access'], method, path): raise HTTPException(403, 'Esta llave no tiene permiso para eso.')
    return user


def refused(store, method, path, authorization):
    """La única puerta de una llave limitada: None si puede seguir, o (estado, motivo, qué llave)."""
    if not authorization.startswith('Bearer '): return None
    hashed = digest(authorization[7:])
    try:
        with store.db(read=True) as db: check(find(db, hashed) or {}, method, path)
    except HTTPException as e: return e.status_code, e.detail, public_id(hashed)
    return None
