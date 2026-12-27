"""«Entrar con Colmena»: ingreso OIDC, vínculo explícito entre cuentas, salida de una empresa y vista previa de enlaces.

El correo que afirma Colmena no prueba de quién es una cuenta de aquí: cada empresa configura su propio ingreso.
Por eso la identidad es (issuer, sub), nunca el correo, y sólo se une a una cuenta con un clic de su dueño.
Lo que depende de la empresa (quién entra, de quién es cada artefacto) está en portal/companies.py.
Sin BOTTIFACT_COLMENA_ISSUER y BOTTIFACT_COLMENA_CLIENT, todas estas rutas responden 404.
"""
import base64
import hashlib
import hmac
import http.client
import json
import logging
import os
import re
import secrets
import threading
import time
import urllib.error
import urllib.parse
import uuid
from datetime import datetime, timezone
from functools import lru_cache

import jwt
from fastapi import APIRouter, Depends, HTTPException, Request
from fastapi.responses import HTMLResponse, JSONResponse, RedirectResponse, Response
from starlette.concurrency import run_in_threadpool

from portal import auth, companies
from portal.core import ROOT, digest, permissions, snapshot, threads
from portal.domain_access import GRACE, PERSON, on_record
from portal.observability import report
from portal.preview import standalone
from portal.review_identity import identity_text
from portal.settings import validate_origin
from portal.workflows import version_state

log = logging.getLogger('margen.colmena')
LINK_COOKIE = '__Host-bottifact-colmena'
# La lee access.js para recordar el espacio en localStorage; no es una credencial.
SPACE_COOKIE = '__Host-margen-colmena-espacio'
SPACE = companies.SPACE
LOGOUT = '/auth/colmena/backchannel-logout'
LOGOUT_BODY = 16 * 1024  # un token firmado cabe en la mitad
BEARER = re.compile(r'[A-Za-z0-9._~+/=-]{1,1024}')
LOGOUT_EVENT = 'http://schemas.openid.net/event/backchannel-logout'
# Cada cuánto se le pregunta a Colmena si la persona sigue en la empresa, y cuánto se aguanta sin respuesta.
RECHECK, RETRY = 300, 30  # GRACE está en domain_access.py: también lo usan los permisos
# Cada cuánto, como mucho, una llave desconocida hace bajar otra vez el JWKS.
REFRESH = 60
PAGE_LIMIT = 1_500_000
PAGE_CSP = "sandbox; default-src 'none'; style-src 'unsafe-inline'; img-src data:; base-uri 'none'; form-action 'none'"
NO_STORE = {'Cache-Control': 'no-store'}


def migrate(db):
    db.execute('''CREATE TABLE IF NOT EXISTS external_identities(issuer TEXT NOT NULL,subject TEXT NOT NULL,
      user_id TEXT NOT NULL REFERENCES users(id),created INTEGER NOT NULL,PRIMARY KEY(issuer,subject))''')
    db.execute('CREATE INDEX IF NOT EXISTS external_identity_user ON external_identities(user_id,issuer)')


def configured():
    issuer, client = os.environ.get('BOTTIFACT_COLMENA_ISSUER', '').rstrip('/'), os.environ.get('BOTTIFACT_COLMENA_CLIENT', '')
    return (issuer, client) if issuer and client else None


def required():
    if not configured(): raise HTTPException(404)


@lru_cache(maxsize=4)
def signing_keys(issuer):
    # Cloudflare rechaza con 403 el agente por defecto de urllib.
    # El `kid` lo escribe quien manda el token: uno desconocido vuelve a bajar el JWKS sólo cada REFRESH segundos.
    # Sin caché por llave: una llave que Colmena retira deja de servir cuando vence el JWKS guardado (lifespan), sin reiniciar.
    return jwt.PyJWKClient(issuer + '/jwks', cache_keys=False, lifespan=300, timeout=10, cooldown_duration=REFRESH, headers={'User-Agent': 'Margen/1.0'})


def signed(token, *needed):
    """Reclamos de un token firmado por Colmena para esta aplicación sobre una persona. Quien llama revisa para qué sirve.
    Cada empresa registra su propia app: un token sólo vale para la empresa que nombra si es para la app de esa empresa."""
    issuer = configured()[0]
    if not token or len(token) > 8192: raise jwt.InvalidTokenError('Unsupported token')
    # Lo que dice sin comprobar sólo escoge qué app exigir; la firma cubre los dos datos.
    try: head, said = jwt.get_unverified_header(token), jwt.decode(token, options={'verify_signature': False})
    except RecursionError: raise jwt.InvalidTokenError('Nested token') from None
    if head.get('alg') != 'RS256': raise jwt.InvalidTokenError('Unsupported token')
    space, client = said.get('ws'), said.get('aud')
    if space is not None: client = companies.client_of(space) if isinstance(space, str) else None
    elif not isinstance(client, str) or client not in companies.clients(): client = None
    if not client: raise jwt.InvalidAudienceError('Unknown app')
    claims = jwt.decode(token, signing_keys(issuer).get_signing_key_from_jwt(token).key, algorithms=['RS256'], audience=client, issuer=issuer,
                        leeway=15, options={'require': ['iss', 'aud', 'sub', 'iat', 'exp', *needed], 'strict_aud': True})
    if not PERSON.fullmatch(claims['sub']): raise jwt.InvalidTokenError('Not a person')
    if 'ws' in claims and not (isinstance(claims['ws'], str) and SPACE.fullmatch(claims['ws'])): raise jwt.InvalidTokenError('Not a space')
    return claims


def verified_claims(token, preview=False):
    """Los de entrar y los de vista previa nunca se intercambian. La empresa sale sólo de `ws`."""
    claims = signed(token, 'ws', *([] if preview else ['nonce']))
    if (claims.get('uso') != 'vista') if preview else ('uso' in claims): raise jwt.InvalidTokenError('Wrong purpose')
    return claims


def membership(origin):
    """Si la persona sigue en esa empresa: True o False; None si Colmena no contesta; 'invalid' si la respuesta no cuadra
    o si Colmena rechaza el pase con el que Margen se identifica, el que entregó cuando entró esa persona."""
    if not configured() or configured()[0] != origin['issuer']: return None
    issuer = configured()[0]
    query = urllib.parse.urlencode({'client_id': companies.client_of(origin['space']), 'sub': origin['subject'], 'ws': origin['space']})
    # Sin pase no va la cabecera: vacía, Colmena la rechaza.
    proof = {'Authorization': 'Bearer ' + origin['membership_token']} if origin['membership_token'] else None
    try: answer = auth.remote(issuer + '/membership?' + query, headers=proof, timeout=5)
    except urllib.error.HTTPError as error: return 'invalid' if error.code == 401 else None
    except (OSError, http.client.HTTPException): return None
    try: claims = signed(json.loads(answer)['token'], 'ws')
    except jwt.PyJWKClientConnectionError: return None
    except (jwt.PyJWTError, ValueError, KeyError, TypeError): return 'invalid'
    same = claims.get('uso') == 'membresia' and claims['sub'] == origin['subject'] and claims['ws'] == origin['space']
    return claims['active'] if same and isinstance(claims.get('active'), bool) else 'invalid'


_checking = [threading.Lock() for _ in range(64)]
_tried = {}


def expel(store, origin, before):
    """Colmena contestó que ya no está. Si entró de nuevo mientras se preguntaba, esa respuesta es vieja: se descarta y se vuelve a preguntar después."""
    with store.db() as db:
        db.execute('BEGIN IMMEDIATE')
        if companies.known(db, origin) == before: companies.revoke(db, origin['issuer'], origin['subject'], origin['space'])


def still_member(store, hashed):
    """Antes de cada pedido con una credencial nacida de Colmena. Si la persona salió, la cierra y el pedido sigue sin sesión.
    False: es una llave y no se pudo comprobar; se rechaza sin borrarla, para que una caída de Colmena no desconecte agentes."""
    def current():
        with store.db(read=True) as db: return companies.born(db, hashed)
    def known(origin):
        with store.db(read=True) as db: return companies.known(db, origin)
    origin = current()
    if not origin or time.time() - origin['checked'] < RECHECK: return True
    with _checking[int(hashed[:8], 16) % len(_checking)]:
        # Primero lo que se sabe y después con qué se pregunta: si entra entre las dos lecturas, expel lo nota.
        before, origin, now = known(origin), current(), int(time.time())
        if not origin or now - origin['checked'] < RECHECK: return True
        # Con un pase nuevo (su persona acaba de entrar) se pregunta ya, sin esperar el reintento.
        last, used = _tried.get(hashed, (0, None))
        overdue, recent = now - origin['checked'] >= GRACE, last > now - RETRY and used == origin['membership_token']
        if recent and not overdue: return True
        if len(_tried) > 10000: _tried.clear()
        if not recent: _tried[hashed] = (now, origin['membership_token'])
        answer = None if recent else membership(origin)
        if answer == 'invalid':
            # Rechazó el pase de antes, pero su persona entró mientras se preguntaba: vale el nuevo.
            newer, fresh = known(origin), current()
            if fresh and fresh['membership_token'] != origin['membership_token']: origin, before = fresh, newer; answer = membership(fresh)
        if answer is None and not overdue: return True
        if answer is False:
            expel(store, origin, before); _tried.pop(hashed, None)
            return True
        with store.db() as db:
            if answer is True:
                db.execute('UPDATE colmena_sessions SET checked=? WHERE hash=?', (now, hashed))
                companies.confirmed(db, origin, now)
            elif db.execute('SELECT 1 FROM sessions WHERE hash=?', (hashed,)).fetchone(): companies.close(db, [hashed])
            else:
                if answer: db.execute('UPDATE colmena_sessions SET checked=0 WHERE hash=?', (hashed,))  # no cuadra: sin margen de espera
                return False
        _tried.pop(hashed, None)
        return True


def refresh(store, user_id):
    """Lo compartido como `persona:` depende de seguir en la empresa, entre por donde entre: vuelve a preguntar por las membresías de
    esa cuenta que lo necesitan. Sin respuesta no cambia nada, y el permiso deja de valer solo cuando pasa GRACE."""
    if not configured(): return
    def due(now):
        with store.db(read=True) as db: return companies.due(db, user_id, configured()[0], now - RECHECK)
    who = lambda m: (m['issuer'], m['subject'], m['space'])
    for key in [who(m) for m in due(int(time.time()))]:
        with _checking[hash(key) % len(_checking)]:
            now = int(time.time())
            current = lambda: next((m for m in due(now) if who(m) == key), None)
            with store.db(read=True) as db: before = companies.known(db, dict(zip(('issuer', 'subject', 'space'), key)))
            origin = current()  # después de `before`: si entra entre las dos lecturas, expel lo nota
            if not origin: continue  # otro pedido ya preguntó
            last, used = _tried.get(key, (0, None))
            if last > now - RETRY and used == origin['membership_token']: continue
            if len(_tried) > 10000: _tried.clear()
            token = origin['membership_token']
            _tried[key] = (now, token)
            answer = membership(origin)
            if answer == 'invalid':
                # Sin margen de espera, salvo que haya entrado mientras se preguntaba: su pase nuevo ya la confirmó.
                with store.db() as db: db.execute('UPDATE identity_checks SET checked=0 WHERE issuer=? AND subject=? AND space=? AND membership_token IS ? AND checked=?', (*key, token, origin['checked']))
            elif answer:
                with store.db() as db: companies.confirmed(db, origin, now)
            elif answer is False: expel(store, origin, before)


def refresh_holder(store, hashed):
    """Antes de cada pedido con cualquier credencial, también las de entrada directa."""
    if not configured(): return
    with store.db(read=True) as db: user_id = companies.holder(db, hashed)
    if user_id: refresh(store, user_id)


def router(ctx):
    router = APIRouter(dependencies=[Depends(required)])
    store, origin, who, account, payload = ctx.store, ctx.origin, ctx.who, ctx.account, ctx.payload
    if configured():
        parsed = urllib.parse.urlsplit(configured()[0])
        validate_origin(parsed.scheme + '://' + parsed.netloc)
        companies.listed()  # una lista mal escrita no deja arrancar
    link_html, done_html = [ctx.versioned((ROOT / 'static' / name).read_text()) for name in ('colmena.html', 'colmena-done.html')]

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

    def born_of(row):
        """La identidad de una conexión a medias. Dura diez minutos: cuenta desde que Colmena contestó, no desde el clic."""
        extra = json.loads(row['extra'])
        return {'issuer': extra['issuer'], 'subject': extra['subject'], 'space': extra['espacio'], 'membership_token': extra.get('membership_token'), 'checked': extra.get('checked', row['expires'] - 600)}

    @router.get('/auth/colmena')
    def start(request: Request):
        space = request.query_params.get('espacio', '')
        if not SPACE.fullmatch(space): raise HTTPException(422, 'Falta el espacio de Colmena desde el que entras.')
        issuer, client = configured()[0], companies.client_of(space)
        auth.limit(store, 'colmena:' + auth.client_ip(request), 30, 600)
        state, browser, nonce, verifier = [secrets.token_urlsafe(32) for _ in range(4)]
        proof = base64.urlsafe_b64encode(hashlib.sha256(verifier.encode()).digest()).rstrip(b'=').decode()
        with store.db() as db:
            db.execute('DELETE FROM auth_challenges WHERE expires<=?', (int(time.time()),))
            db.execute('INSERT INTO auth_challenges VALUES(?,?,?,?,?,?,0,?,?)', (digest(state), 'colmena', '', nonce, digest(browser), int(time.time()) + 600,
                       auth.target(request.query_params.get('next')), json.dumps({'verifier': verifier, 'espacio': space, 'mark': companies.mark(db)})))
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
        extra, asked = json.loads(row['extra']), int(time.time())
        issuer, client = configured()[0], companies.client_of(extra['espacio'])
        try:
            if request.query_params.get('error'): raise ValueError('Cancelled')
            answer = auth.remote_json(issuer + '/token', dict(grant_type='authorization_code', code=request.query_params.get('code', ''),
                                     redirect_uri=origin + '/auth/colmena/callback', client_id=client, code_verifier=extra['verifier']), form=True)
            claims = verified_claims(answer['id_token'])
            if not hmac.compare_digest(claims['nonce'], row['proof']) or claims['ws'] != extra['espacio']: raise ValueError('Unverified')
        except Exception:
            return failed(row['next'])
        # Es una llave: se queda en el servidor. Un Colmena anterior no la entrega y se sigue preguntando sin ella.
        proof = answer.get('membership_token')
        born = {'issuer': issuer, 'subject': claims['sub'], 'space': claims['ws'], 'membership_token': proof if isinstance(proof, str) and BEARER.fullmatch(proof) else None, 'checked': asked}
        with store.db() as db:
            db.execute('BEGIN IMMEDIATE')
            # Salió de la empresa después de empezar a entrar: lo que Colmena contestó antes ya no vale.
            if companies.left_since(db, issuer, claims['sub'], claims['ws'], extra.get('mark', 0)): return failed(row['next'])
            linked = db.execute('SELECT user_id FROM external_identities WHERE issuer=? AND subject=?', (issuer, claims['sub'])).fetchone()
            if linked: companies.seen(db, *born.values())
            else:
                browser = secrets.token_urlsafe(32)
                shown = {'issuer': issuer, 'subject': claims['sub'], 'espacio': claims['ws'], 'membership_token': born['membership_token'], 'checked': asked,
                         'name': identity_text(claims.get('name'), '')[:80], 'email': identity_text(claims.get('email'), '')[:254]}
                db.execute('INSERT INTO auth_challenges VALUES(?,?,?,?,?,?,0,?,?)', (digest(browser), 'colmena-link', '', '', digest(browser),
                           int(time.time()) + 600, row['next'], json.dumps(shown)))
        if linked:
            try: return remember(auth.enter(ctx, linked['user_id'], row['next'], born), claims['ws'])
            except companies.Left: return failed(row['next'])
        response = auth.bind(RedirectResponse(auth.COLMENA_LINK, status_code=303), browser, LINK_COOKIE)
        response.delete_cookie(auth.AUTH_COOKIE, secure=True, httponly=True, samesite='lax', path='/')
        return response

    @router.get(auth.COLMENA_LINK)
    def link_page(): return HTMLResponse(link_html)

    @router.get(auth.COLMENA_DONE)
    def done_page():
        """Donde termina la ventana que abre «Conectar» en Colmena. Igual para todos, con sesión o sin ella."""
        return HTMLResponse(done_html)

    @router.get('/api/auth/colmena/pending')
    def link_pending(request: Request):
        u = who(request)
        with store.db(read=True) as db: row = pending(db, request)
        if not row: raise HTTPException(404, 'Esta conexión venció o ya se usó. Vuelve a abrir Margen desde Colmena.')
        extra = json.loads(row['extra'])
        return {'id': row['id'], 'next': row['next'], **{k: extra[k] for k in ('name', 'email', 'espacio')}, 'create': extra['espacio'] in companies.allowed(),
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
            companies.seen(db, *born_of(row).values())
            db.execute('DELETE FROM auth_challenges WHERE id=?', (row['id'],))
            db.execute('INSERT INTO audit(actor,action,artifact,at) VALUES(?,?,NULL,?)', (u['id'], 'link-identity', int(time.time())))
        response = remember(JSONResponse({'next': row['next']}), extra['espacio'])
        response.delete_cookie(LINK_COOKIE, secure=True, httponly=True, samesite='lax', path='/')
        return response

    @router.post('/api/auth/colmena/create')
    async def create(request: Request):
        """Primer ingreso de quien no tiene cuenta. Nace sin correo: el que dice Colmena no está verificado aquí."""
        body = await payload(request)
        with store.db() as db:
            db.execute('BEGIN IMMEDIATE')
            row = pending(db, request)
            if not row or body.get('id') != row['id']: raise HTTPException(410, 'Esta conexión venció o ya se usó. Vuelve a abrir Margen desde Colmena.')
            extra = json.loads(row['extra'])
            if extra['espacio'] not in companies.allowed(): raise HTTPException(403, 'Tu empresa todavía no puede crear cuentas en Margen. Si ya tienes una, conéctala.')
            if db.execute('SELECT 1 FROM external_identities WHERE issuer=? AND subject=?', (extra['issuer'], extra['subject'])).fetchone():
                raise HTTPException(409, 'Esa cuenta de Colmena ya está conectada a una cuenta de Margen. Vuelve a abrir Margen desde Colmena.')
            uid, now = uuid.uuid4().hex, int(time.time())
            db.execute('INSERT INTO users VALUES(?,NULL,?,1)', (uid, extra['name'] or 'Persona de Colmena'))
            db.execute('INSERT INTO external_identities VALUES(?,?,?,?)', (extra['issuer'], extra['subject'], uid, now))
            companies.seen(db, *born_of(row).values())
            db.execute('DELETE FROM auth_challenges WHERE id=?', (row['id'],))
            db.execute('INSERT INTO audit(actor,action,artifact,at) VALUES(?,?,NULL,?)', (uid, 'create-from-identity', now))
        response = remember(ctx.set_session(JSONResponse({'next': row['next']}), uid, born_of(row)), extra['espacio'])
        response.delete_cookie(LINK_COOKIE, secure=True, httponly=True, samesite='lax', path='/')
        return response

    @router.post(LOGOUT)
    async def backchannel_logout(request: Request):
        """OpenID Connect Back-Channel Logout: Colmena avisa que alguien salió de una empresa, o de la app si no dice cuál."""
        form = urllib.parse.parse_qs((await request.body()).decode('ascii', 'replace'))
        return await run_in_threadpool(leave, form.get('logout_token', [''])[0], 'colmena-logout:' + auth.client_ip(request))

    def leave(token, rejected):
        # Sólo cuentan los inválidos: los avisos buenos llegan todos desde el servidor de Colmena.
        auth.limit(store, rejected, 30, 60, count=False)
        try:
            claims = signed(token, 'jti')
            event = claims['events'].get(LOGOUT_EVENT) if isinstance(claims.get('events'), dict) else None
            if not isinstance(event, dict) or 'nonce' in claims or 'uso' in claims or not isinstance(claims['jti'], str) or not claims['jti']:
                raise jwt.InvalidTokenError('Not a logout token')
        except jwt.PyJWKClientConnectionError:
            return JSONResponse({'error': 'temporarily_unavailable'}, status_code=503, headers=NO_STORE)
        except jwt.PyJWTError:
            auth.limit(store, rejected, 30, 60)
            return JSONResponse({'error': 'invalid_request'}, status_code=400, headers=NO_STORE)
        with store.db() as db:
            db.execute('BEGIN IMMEDIATE')
            db.execute('DELETE FROM colmena_logouts WHERE expires<?', (int(time.time()),))
            # Un aviso repetido se da por recibido y no cierra lo que la persona haya abierto después.
            if db.execute('INSERT OR IGNORE INTO colmena_logouts VALUES(?,?)', (digest(claims['iss'] + '\n' + claims['jti']), int(claims['exp']) + 60)).rowcount:
                # Sin empresa, el aviso vale para todas las que usan esa app, no para las que tienen otra.
                for space in [claims['ws']] if 'ws' in claims else companies.spaces_of(db, claims['iss'], claims['sub'], claims['aud']):
                    companies.revoke(db, claims['iss'], claims['sub'], space)
                if 'ws' not in claims: companies.leaves(db, claims['iss'], claims['sub'], client=claims['aud'])
        return Response(status_code=200, headers=NO_STORE)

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
            if not u['email'] and db.execute('SELECT count(*) FROM external_identities WHERE user_id=?', (u['id'],)).fetchone()[0] == 1:
                raise HTTPException(409, 'Es la única forma de entrar a esta cuenta. Si la quitas, no podrías volver.')
            db.execute('DELETE FROM external_identities WHERE issuer=? AND subject=?', (row['issuer'], row['subject']))
            for table in ('identity_spaces', 'identity_checks'): db.execute(f'DELETE FROM {table} WHERE issuer=? AND subject=?', (row['issuer'], row['subject']))
            db.execute('INSERT INTO audit(actor,action,artifact,at) VALUES(?,?,NULL,?)', (u['id'], 'unlink-identity', int(time.time())))
        return {'ok': True}

    def viewer(request, kind):
        """Quién mira, según su token de vista previa. No usa cookies y no abre sesión."""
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
        auth.limit(store, 'colmena-' + kind + '-person:' + claims['iss'] + claims['sub'], 120, 60)
        return claims

    def look(db, claims, url):
        """(estado, quien mira, artefacto) para esa persona en esa empresa. 404 dice lo mismo sea cual sea el motivo."""
        if claims['ws'] not in companies.allowed(): return 404, None, None
        user = db.execute('''SELECT u.* FROM external_identities e JOIN users u ON u.id=e.user_id
          JOIN identity_spaces s ON s.issuer=e.issuer AND s.subject=e.subject
          WHERE e.issuer=? AND e.subject=? AND s.space=? AND u.verified=1''', (claims['iss'], claims['sub'], claims['ws'])).fetchone()
        if not user: return 401, None, None
        try: parts = urllib.parse.urlsplit(url[:2000] if isinstance(url, str) else '')
        except ValueError: return 404, None, None
        path = re.fullmatch(r'/a/([a-f0-9]{32})/?', parts.path)
        if not path or parts.scheme + '://' + parts.netloc.lower() not in ctx.origins: return 404, None, None
        a = db.execute('SELECT * FROM artifacts WHERE id=?', (path[1],)).fetchone()
        if not a or version_state(db, a['current_version']) != 'published': return 404, None, None
        # El token de vista, recién firmado por Colmena, ya dice que sigue en esa empresa.
        user, a = on_record(dict(user)), dict(a)
        if not companies.shown_in(db, a, user, claims['iss'], claims['ws']): return 404, None, None
        return (200 if permissions(db, a, user)['read'] else 403), user, a

    def owner_of(db, claims, a):
        """Lo único que ve quien no tiene permiso: a quién pedírselo."""
        name = db.execute('SELECT name FROM users WHERE id=?', (a['owner'],)).fetchone()['name']
        return {'owner': {'name': identity_text(name), 'subject': companies.subject_of(db, a['owner'], claims['iss'], claims['ws'])}}

    def refused(status, owner=None):
        return JSONResponse({401: {'reconnect': True}, 403: owner, 404: {'detail': 'Artefacto no disponible.'}}[status], status_code=status, headers=NO_STORE)

    @lru_cache(maxsize=64)
    def page_of(sha, title):
        # El contenido no cambia para el mismo sha; el permiso se revisa antes, en cada pedido.
        page = standalone((store.files / (sha + '.html')).read_text(), title).encode()
        return page if len(page) <= PAGE_LIMIT else None

    def current_page(db, a):
        """La página, o None si no hay. La ficha también la arma entera: el tope es sobre la página ya filtrada, y el
        tamaño del archivo no lo dice. Queda guardada para el pedido de la página, que llega enseguida."""
        sha = db.execute('SELECT sha FROM versions WHERE id=?', (a['current_version'],)).fetchone()['sha']
        # Se atrapa aquí y no en page_of para que un fallo pasajero del disco no quede guardado.
        try: return page_of(sha, a['title'])
        except (OSError, UnicodeDecodeError) as error:
            log.error('No se pudo leer la versión %s de %s: %s', a['current_version'], a['id'], type(error).__name__)
            report(error)
            return None

    @router.get('/api/colmena/preview')
    def preview(request: Request):
        """Ficha de un enlace para quien lo mira en Colmena. No cuenta como lectura."""
        claims = viewer(request, 'preview')
        with store.db(read=True) as db:
            status, user, a = look(db, claims, request.query_params.get('url', ''))
            if status != 200: return refused(status, owner_of(db, claims, a) if status == 403 else None)
            return JSONResponse({**card(db, a, user), **({'page': True} if current_page(db, a) else {})}, headers=NO_STORE)

    @router.get('/api/colmena/preview/page')
    def preview_page(request: Request):
        """La primera página, quieta y autocontenida: sin scripts, sin red y sin enlaces."""
        claims = viewer(request, 'page')
        with store.db(read=True) as db:
            status, _, a = look(db, claims, request.query_params.get('url', ''))
            if status != 200: return refused(status, owner_of(db, claims, a) if status == 403 else None)
            page = current_page(db, a)
        if not page: return refused(404)
        return Response(page, media_type='text/html; charset=utf-8', headers={'Content-Security-Policy': PAGE_CSP, 'Cache-Control': 'private, no-store'})

    @router.post('/api/colmena/access-request')
    async def access_request(request: Request):
        claims = await run_in_threadpool(viewer, request, 'access')
        body = await payload(request)
        return await run_in_threadpool(ask, claims, body.get('url'))

    def ask(claims, url):
        with store.db() as db:
            db.execute('BEGIN IMMEDIATE')
            status, user, a = look(db, claims, url)
            if status != 403: return refused(404 if status == 200 else status)
            if not companies.request_access(db, a, user):
                raise HTTPException(429, 'Ya hay demasiados pedidos por hoy. Intenta mañana.', headers={**NO_STORE, 'Retry-After': '86400'})
            return JSONResponse(owner_of(db, claims, a), headers=NO_STORE)

    def card(db, a, user):
        text = db.execute('SELECT substr(body,1,260) FROM artifact_fts WHERE artifact=?', (a['id'],)).fetchone()
        number = db.execute('''SELECT count(*) FROM versions v LEFT JOIN version_meta m ON m.version=v.id WHERE v.artifact=?
          AND COALESCE(m.state,'published')='published' AND v.rowid<=(SELECT rowid FROM versions WHERE id=?)''', (a['id'], a['current_version'])).fetchone()[0]
        # Las notas privadas no son comentarios, aunque quien mira sea quien las escribió.
        comments = sum(not t['resolved'] and t.get('entry_type') != 'note' for t in threads(snapshot(db, a, user)['events']))
        return {'title': a['title'], 'description': text[0] if text else '', 'version': number, 'open_comments': comments,
                'updated': datetime.fromtimestamp(a['updated'], timezone.utc).isoformat().replace('+00:00', 'Z')}

    return router
