"""«Entrar con Colmena»: ingreso OIDC, vínculo explícito entre cuentas y vista previa de enlaces.

El correo que afirma Colmena no prueba de quién es una cuenta de aquí: cada empresa configura su propio ingreso.
Por eso la identidad es (issuer, sub), nunca el correo, y sólo se une a una cuenta con un clic de su dueño.
Sin BOTTIFACT_COLMENA_ISSUER y BOTTIFACT_COLMENA_CLIENT, todas estas rutas responden 404.
"""
import base64
import hashlib
import hmac
import json
import os
import re
import secrets
import time
import urllib.parse
from datetime import datetime, timezone
from functools import lru_cache

import jwt
from fastapi import APIRouter, Depends, HTTPException, Request
from fastapi.responses import HTMLResponse, JSONResponse, RedirectResponse

from portal import auth
from portal.core import ROOT, digest, permissions, snapshot, threads
from portal.review_identity import identity_text
from portal.settings import validate_origin
from portal.workflows import version_state

LINK_COOKIE = '__Host-bottifact-colmena'
# La lee access.js para recordar el espacio en localStorage; no es una credencial.
SPACE_COOKIE = '__Host-margen-colmena-espacio'
SPACE = re.compile(r'[a-z0-9-]{1,63}')
PERSON = re.compile(r'persona:[^\s:]{1,200}')
NO_STORE = {'Cache-Control': 'no-store'}


def migrate(db):
    db.execute('''CREATE TABLE IF NOT EXISTS external_identities(issuer TEXT NOT NULL,subject TEXT NOT NULL,
      user_id TEXT NOT NULL REFERENCES users(id),created INTEGER NOT NULL,PRIMARY KEY(issuer,subject))''')


def configured():
    issuer, client = os.environ.get('BOTTIFACT_COLMENA_ISSUER', '').rstrip('/'), os.environ.get('BOTTIFACT_COLMENA_CLIENT', '')
    return (issuer, client) if issuer and client else None


def required():
    if not configured(): raise HTTPException(404)


@lru_cache(maxsize=4)
def signing_keys(issuer):
    # Cloudflare rechaza con 403 el agente por defecto de urllib.
    return jwt.PyJWKClient(issuer + '/jwks', cache_keys=True, lifespan=300, timeout=10, headers={'User-Agent': 'Margen/1.0'})


def verified_claims(token, preview=False):
    """Reclamos de un token de Colmena. Los de entrar y los de vista previa nunca se intercambian."""
    issuer, client = configured()
    if not token or len(token) > 8192 or jwt.get_unverified_header(token).get('alg') != 'RS256':
        raise jwt.InvalidTokenError('Unsupported token')
    claims = jwt.decode(token, signing_keys(issuer).get_signing_key_from_jwt(token).key, algorithms=['RS256'], audience=client, issuer=issuer,
                        leeway=15, options={'require': ['iss', 'aud', 'sub', 'iat', 'exp', *([] if preview else ['nonce', 'ws'])], 'strict_aud': True})
    if not PERSON.fullmatch(claims['sub']): raise jwt.InvalidTokenError('Not a person')
    if (claims.get('uso') != 'vista') if preview else ('uso' in claims): raise jwt.InvalidTokenError('Wrong purpose')
    return claims


def router(ctx):
    router = APIRouter(dependencies=[Depends(required)])
    store, origin, who, account, payload = ctx.store, ctx.origin, ctx.who, ctx.account, ctx.payload
    if configured():
        parsed = urllib.parse.urlsplit(configured()[0])
        validate_origin(parsed.scheme + '://' + parsed.netloc)
    link_html = ctx.versioned((ROOT / 'static/colmena.html').read_text())

    def failed(destination):
        return RedirectResponse('/login?' + urllib.parse.urlencode({'error': 'colmena_session', 'next': destination}), status_code=303)

    def remember(response, space):
        response.set_cookie(SPACE_COOKIE, space, secure=True, samesite='lax', max_age=600, path='/')
        return response

    def challenge(db, kind, cid, browser):
        row = db.execute('SELECT * FROM auth_challenges WHERE id=? AND kind=?', (cid, kind)).fetchone()
        return row if row and row['expires'] > time.time() and hmac.compare_digest(row['binding'], digest(browser)) else None

    def pending(db, request):
        browser = request.cookies.get(LINK_COOKIE, '')
        return challenge(db, 'colmena-link', digest(browser), browser)

    @router.get('/auth/colmena')
    def start(request: Request):
        space = request.query_params.get('espacio', '')
        if not SPACE.fullmatch(space): raise HTTPException(422, 'Falta el espacio de Colmena desde el que entras.')
        issuer, client = configured()
        auth.limit(store, 'colmena:' + auth.client_ip(request), 30, 600)
        state, browser, nonce, verifier = [secrets.token_urlsafe(32) for _ in range(4)]
        proof = base64.urlsafe_b64encode(hashlib.sha256(verifier.encode()).digest()).rstrip(b'=').decode()
        with store.db() as db:
            db.execute('DELETE FROM auth_challenges WHERE expires<=?', (int(time.time()),))
            db.execute('INSERT INTO auth_challenges VALUES(?,?,?,?,?,?,0,?,?)', (digest(state), 'colmena', '', nonce, digest(browser), int(time.time()) + 600,
                       auth.target(request.query_params.get('next')), json.dumps({'verifier': verifier, 'espacio': space})))
        params = dict(response_type='code', client_id=client, redirect_uri=origin + '/auth/colmena/callback', scope='openid email profile', state=state,
                      nonce=nonce, code_challenge=proof, code_challenge_method='S256', espacio=space)
        return auth.bind(RedirectResponse(issuer + '/authorize?' + urllib.parse.urlencode(params), status_code=303), browser)

    @router.get('/auth/colmena/callback')
    def finish(request: Request):
        cid = digest(request.query_params.get('state', ''))
        with store.db() as db:
            row = challenge(db, 'colmena', cid, request.cookies.get(auth.AUTH_COOKIE, ''))
            if row: db.execute('DELETE FROM auth_challenges WHERE id=?', (cid,))
        if not row: return failed('/')
        issuer, client = configured()
        extra = json.loads(row['extra'])
        try:
            if request.query_params.get('error'): raise ValueError('Cancelled')
            token = auth.remote_json(issuer + '/token', dict(grant_type='authorization_code', code=request.query_params.get('code', ''),
                                     redirect_uri=origin + '/auth/colmena/callback', client_id=client, code_verifier=extra['verifier']), form=True)['id_token']
            claims = verified_claims(token)
            if not hmac.compare_digest(claims['nonce'], row['proof']) or claims['ws'] != extra['espacio']: raise ValueError('Unverified')
        except Exception:
            return failed(row['next'])
        with store.db() as db:
            linked = db.execute('SELECT user_id FROM external_identities WHERE issuer=? AND subject=?', (issuer, claims['sub'])).fetchone()
            if not linked:
                browser = secrets.token_urlsafe(32)
                shown = {'issuer': issuer, 'subject': claims['sub'], 'espacio': extra['espacio'],
                         'name': identity_text(claims.get('name'), '')[:80], 'email': identity_text(claims.get('email'), '')[:254]}
                db.execute('INSERT INTO auth_challenges VALUES(?,?,?,?,?,?,0,?,?)', (digest(browser), 'colmena-link', '', '', digest(browser),
                           int(time.time()) + 600, row['next'], json.dumps(shown)))
        if linked: return remember(auth.enter(ctx, linked['user_id'], row['next']), extra['espacio'])
        response = auth.bind(RedirectResponse(auth.COLMENA_LINK, status_code=303), browser, LINK_COOKIE)
        response.delete_cookie(auth.AUTH_COOKIE, secure=True, httponly=True, samesite='lax', path='/')
        return response

    @router.get(auth.COLMENA_LINK)
    def link_page(): return HTMLResponse(link_html)

    @router.get('/api/auth/colmena/pending')
    def link_pending(request: Request):
        u = who(request)
        with store.db(read=True) as db: row = pending(db, request)
        if not row: raise HTTPException(404, 'Esta conexión venció o ya se usó. Vuelve a abrir Margen desde Colmena.')
        extra = json.loads(row['extra'])
        return {'id': row['id'], 'next': row['next'], **{k: extra[k] for k in ('name', 'email', 'espacio')},
                'account': {k: u[k] for k in ('id', 'name', 'email')} if u and u['verified'] else None}

    @router.post('/api/auth/colmena/link')
    async def link(request: Request):
        u = account(request, True); body = await payload(request)
        with store.db() as db:
            db.execute('BEGIN IMMEDIATE')
            row = pending(db, request)
            if not row or body.get('id') != row['id']: raise HTTPException(410, 'Esta conexión venció o ya se usó. Vuelve a abrir Margen desde Colmena.')
            # Se conecta la cuenta que la persona vio en pantalla, no la que otra pestaña haya abierto después.
            if body.get('account') != u['id']: raise HTTPException(409, 'Cambiaste de cuenta en otra pestaña. Recarga esta página y revisa antes de conectar.')
            extra = json.loads(row['extra'])
            found = db.execute('SELECT user_id FROM external_identities WHERE issuer=? AND subject=?', (extra['issuer'], extra['subject'])).fetchone()
            if found and found['user_id'] != u['id']: raise HTTPException(409, 'Esa cuenta de Colmena ya está conectada a otra cuenta de Margen.')
            db.execute('INSERT OR IGNORE INTO external_identities VALUES(?,?,?,?)', (extra['issuer'], extra['subject'], u['id'], int(time.time())))
            db.execute('DELETE FROM auth_challenges WHERE id=?', (row['id'],))
            db.execute('INSERT INTO audit(actor,action,artifact,at) VALUES(?,?,NULL,?)', (u['id'], 'link-identity', int(time.time())))
        response = remember(JSONResponse({'next': row['next']}), extra['espacio'])
        response.delete_cookie(LINK_COOKIE, secure=True, httponly=True, samesite='lax', path='/')
        return response

    def identity_id(row): return digest(row['issuer'] + '\n' + row['subject'])[:32]

    @router.get('/api/me/identities')
    def identities(request: Request):
        u = account(request, True)
        with store.db(read=True) as db:
            rows = db.execute('SELECT * FROM external_identities WHERE user_id=? ORDER BY created,subject', (u['id'],)).fetchall()
        return {'identities': [{'id': identity_id(r), 'server': urllib.parse.urlsplit(r['issuer']).hostname, 'person': r['subject'].removeprefix('persona:'), 'created': r['created']} for r in rows]}

    @router.delete('/api/me/identities/{key}')
    def unlink(key: str, request: Request):
        u = account(request, True)
        with store.db() as db:
            row = next((r for r in db.execute('SELECT * FROM external_identities WHERE user_id=?', (u['id'],)).fetchall() if identity_id(r) == key), None)
            if not row: raise HTTPException(404, 'Esa conexión ya no existe.')
            db.execute('DELETE FROM external_identities WHERE issuer=? AND subject=?', (row['issuer'], row['subject']))
            db.execute('INSERT INTO audit(actor,action,artifact,at) VALUES(?,?,NULL,?)', (u['id'], 'unlink-identity', int(time.time())))
        return {'ok': True}

    @router.get('/api/colmena/preview')
    def preview(request: Request):
        """Ficha de un enlace para quien lo mira en Colmena. No usa cookies, no abre sesión y no cuenta como lectura."""
        rejected = 'colmena-preview:' + auth.client_ip(request)
        auth.limit(store, rejected, 30, 60, count=False)
        scheme, _, token = request.headers.get('authorization', '').partition(' ')
        try:
            if scheme != 'Bearer': raise jwt.InvalidTokenError('Missing token')
            claims = verified_claims(token, preview=True)
        except jwt.PyJWKClientConnectionError:
            raise HTTPException(503, 'No pudimos comprobar el token en este momento.', headers=NO_STORE) from None
        except jwt.PyJWTError:
            auth.limit(store, rejected, 30, 60)
            raise HTTPException(401, 'Token inválido.', headers=NO_STORE) from None
        # Todas las consultas llegan desde el servidor de Colmena: el límite va por persona, no por dirección.
        auth.limit(store, 'colmena-preview-person:' + claims['iss'] + claims['sub'], 120, 60)
        found = readable(claims, request.query_params.get('url', ''))
        if not found: raise HTTPException(404, 'Artefacto no disponible.', headers=NO_STORE)
        return JSONResponse(found, headers=NO_STORE)

    def readable(claims, url):
        try: parts = urllib.parse.urlsplit(url[:2000])
        except ValueError: return None
        path = re.fullmatch(r'/a/([a-f0-9]{32})/?', parts.path)
        if not path or parts.scheme + '://' + parts.netloc.lower() not in ctx.origins: return None
        with store.db(read=True) as db:
            user = db.execute('SELECT u.* FROM external_identities e JOIN users u ON u.id=e.user_id WHERE e.issuer=? AND e.subject=? AND u.verified=1',
                              (claims['iss'], claims['sub'])).fetchone()
            a = db.execute('SELECT * FROM artifacts WHERE id=?', (path[1],)).fetchone()
            if not user or not a: return None
            user, a = dict(user), dict(a)
            if not permissions(db, a, user)['read'] or version_state(db, a['current_version']) != 'published': return None
            text = db.execute('SELECT substr(body,1,260) FROM artifact_fts WHERE artifact=?', (a['id'],)).fetchone()
            number = db.execute('''SELECT count(*) FROM versions v LEFT JOIN version_meta m ON m.version=v.id WHERE v.artifact=?
              AND COALESCE(m.state,'published')='published' AND v.rowid<=(SELECT rowid FROM versions WHERE id=?)''', (a['id'], a['current_version'])).fetchone()[0]
            # Las notas privadas no son comentarios, aunque quien mira sea quien las escribió.
            comments = sum(not t['resolved'] and t.get('entry_type') != 'note' for t in threads(snapshot(db, a, user)['events']))
        return {'title': a['title'], 'description': text[0] if text else '', 'version': number, 'open_comments': comments,
                'updated': datetime.fromtimestamp(a['updated'], timezone.utc).isoformat().replace('+00:00', 'Z')}

    return router
