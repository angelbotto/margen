"""Cuentas: salud, sesión, invitados, acceso por correo, enlace de arranque y conexiones de agentes."""
import re
import time
import uuid

import jwt
from fastapi import APIRouter, HTTPException, Request
from fastapi.responses import JSONResponse, RedirectResponse

from portal.core import COOKIE, digest
from portal import companies, keys
from portal.domain_access import verified_emails
from portal.review_identity import identity_text


def router(ctx):
    router = APIRouter()
    store, who, account, set_session, payload, clean = ctx.store, ctx.who, ctx.account, ctx.set_session, ctx.payload, ctx.clean
    is_admin, artifact_for = ctx.is_admin, ctx.artifact_for
    issuer, audience, jwks = ctx.issuer, ctx.audience, ctx.jwks
    @router.get('/health')
    def health(): return {'service':'bottifact', 'status':'ok', 'storage':'nas-local'}

    @router.get('/api/session')
    def session(request: Request):
        u = who(request)
        return {'user': {**{k:u[k] for k in ('id','email','name','verified')}, 'admin':is_admin(u),
                         'emails':verified_emails(u), 'key':u['key'],
                         **({'access':u['access'],'expires':u['expires']} if u.get('access') else {})} if u else None,
                'server_time':int(time.time()*1000)}

    @router.post('/api/guest')
    async def guest(request: Request):
        if who(request): raise HTTPException(409, 'Ya tienes una sesión. Ciérrala para cambiar de persona.')
        body = await payload(request)
        aid = clean(body.get('artifact'), 120)
        with store.db() as db:
            a = artifact_for(db, aid, None)
            if not a['guests'] or a['comments'] != 'readers': raise HTTPException(403, 'El autor requiere iniciar sesión para comentar.')
            uid = uuid.uuid4().hex
            db.execute('INSERT INTO users VALUES(?,NULL,?,0)', (uid, identity_text(clean(body.get('name'), 80))))
        return set_session(JSONResponse({'ok':True}), uid)

    @router.post('/api/logout')
    def logout(request: Request):
        with store.db() as db: db.execute('DELETE FROM sessions WHERE hash=?', (digest(request.cookies.get(COOKIE, '')),))
        response = JSONResponse({'ok':True});response.delete_cookie(COOKIE, path='/', secure=True, httponly=True, samesite='lax')
        return response

    @router.get('/auth/login')
    def login(request: Request):
        if not audience: raise HTTPException(503, 'El acceso por correo está pendiente de configuración.')
        try:
            token = request.headers.get('cf-access-jwt-assertion', '')
            key = jwks.get_signing_key_from_jwt(token).key
            claims = jwt.decode(token, key, algorithms=['RS256'], audience=audience, issuer=issuer,
                                options={'require':['exp','iat','sub','email','iss','aud']}, leeway=15)
            if claims.get('type') != 'app': raise ValueError('Tipo de sesión inválido')
            u = store.user(claims['email'], claims.get('name') or claims['email'].split('@')[0])
        except Exception:
            raise HTTPException(401, 'No pudimos verificar la sesión de correo.') from None
        target = request.query_params.get('next', '/')
        if not re.fullmatch(r'/(?:a/[a-f0-9]{32})?', target): target = '/'
        return set_session(RedirectResponse(target, status_code=303), u['id'])

    @router.get('/auth/bootstrap')
    def bootstrap(request: Request):
        # Sólo puede emitir este enlace de un uso el administrador mediante SSH.
        token = request.query_params.get('code','')
        with store.db() as db:
            found = db.execute('SELECT * FROM logins WHERE hash=? AND expires>?', (digest(token), int(time.time()))).fetchone()
            if not found: raise HTTPException(401, 'Enlace vencido o utilizado.')
            db.execute('DELETE FROM logins WHERE hash=?', (digest(token),))
        return set_session(RedirectResponse('/', status_code=303), found['user_id'])

    @router.post('/api/tokens')
    async def new_token(request: Request):
        with store.db(read=True) as db: origin = companies.born(db, companies.credential(request))
        u = account(request, True);body = await payload(request)
        label = identity_text(clean(body.get('label','Agente'),80), 'Agente')
        made = keys.create(store, u['id'], label, body['access'], body.get('days', keys.DAYS)) if 'access' in body else {'token':store.token(u['id'], label)}
        # Una llave creada en una sesión de Colmena se cierra con ella: si no, sobreviviría a la salida de la empresa.
        if origin:
            with store.db() as db:
                alive = companies.tag(db, digest(made['token']), origin)
                if not alive: companies.close(db, [digest(made['token'])])
            if not alive: raise companies.Left()
        return made

    @router.get('/api/tokens')
    def tokens(request: Request):
        u = account(request, True)
        with store.db(read=True) as db:
            return {'tokens':[dict(r) for t in ('hash,label,created FROM tokens','hash,label,created,access,expires FROM limited_keys')
                              for r in db.execute(f'SELECT {t} WHERE user_id=?', (u['id'],))]}

    @router.delete('/api/tokens/{key}')
    def revoke_token(key: str, request: Request):
        u = account(request, True)
        with store.db() as db:
            for table in ('tokens','limited_keys'): db.execute(f'DELETE FROM {table} WHERE hash=? AND user_id=?', (key,u['id']))
        return {'ok':True}

    return router
