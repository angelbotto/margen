"""Dependencias que comparten las rutas del portal; create_app arma una por aplicación."""
import re
import time
from collections import OrderedDict
from dataclasses import dataclass, field

from fastapi import HTTPException

from portal import core, keys
from portal.companies import SESSION
from portal.core import COOKIE, digest


@dataclass
class Ctx:
    store: core.Store
    origin: str
    origins: set
    issuer: str
    audience: str
    jwks: object
    metrics: object
    asset_versions: dict
    asset_revision: str
    render_cache: OrderedDict = field(default_factory=OrderedDict)
    umami_reports: object = None

    email = core.EMAIL
    clean = staticmethod(core.clean)
    payload = staticmethod(core.payload)
    is_admin = staticmethod(core.is_admin)
    permissions = staticmethod(core.permissions)
    artifact_for = staticmethod(core.artifact_for)
    snapshot = staticmethod(core.snapshot)
    threads = staticmethod(core.threads)

    def who(self, request):
        auth = request.headers.get('authorization', '')
        with self.store.db(read=True) as db:
            if auth.startswith('Bearer '):
                hashed = digest(auth[7:])
                row = db.execute('SELECT u.*,t.label AS agent_label FROM tokens t JOIN users u ON u.id=t.user_id WHERE t.hash=?', (hashed,)).fetchone() or keys.find(db, hashed)
                if not row: raise HTTPException(401, 'Conexión del agente inválida o revocada.')
                # El middleware ya lo mira; aquí otra vez, para lo que no pase por él (p. ej. un websocket).
                return keys.check({**dict(row), 'agent': True, 'key': keys.public_id(hashed)}, request.scope.get('method', ''), request.scope['path'])
            session = request.cookies.get(COOKIE, '')
            row = db.execute('SELECT u.* FROM sessions s JOIN users u ON u.id=s.user_id WHERE s.hash=? AND s.expires>?',
                             (digest(session), int(time.time()))).fetchone() if session else None
            return {**dict(row), 'agent': False, 'key': None} if row else None

    def account(self, request, browser=False):
        u = self.who(request)
        if not u or not u['verified']: raise HTTPException(401, 'Inicia sesión con tu correo.')
        if browser and u['agent']: raise HTTPException(403, 'Esta acción requiere tu sesión en el portal.')
        return u

    def set_session(self, response, uid, origin=None):
        response.set_cookie(COOKIE, self.store.session(uid, origin), max_age=SESSION if origin else 86400 * 14, secure=True, httponly=True, samesite='lax', path='/')
        return response

    def versioned(self, html):
        # Pages name each asset by content hash, so /static/* may be cached as immutable.
        return re.sub(r'((?:href|src)=")/static/(?!fonts/)([^"?#]+)"',
                      lambda m: m[1] + '/static/' + m[2] + ('?v=' + self.asset_versions[m[2]] if m[2] in self.asset_versions else '') + '"', html)

    async def publish(self, request, aid=None, body=None):
        from portal.routes.artifacts import publish
        return await publish(self, request, aid, body)
