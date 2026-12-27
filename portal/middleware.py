"""Middleware HTTP del portal: origen, tamaño y ritmo de escrituras; telemetría; caché y cabeceras de seguridad."""
import json
import re
import sqlite3
import threading
import time

from fastapi.responses import JSONResponse
from starlette.concurrency import run_in_threadpool

from portal.core import MAX_BODY, PORTAL_CSP
from portal.observability import access_log
from portal import colmena, companies, keys


def install(app, ctx):
    from portal.analytics import configuration as analytics_configuration
    rate = {}
    rate_lock = threading.Lock()

    @app.middleware('http')
    async def guard(request, call_next):
        denied = await run_in_threadpool(keys.refused, ctx.store, request.method, request.scope['path'], request.headers.get('authorization', ''))
        if denied:
            # Queda qué llave fue (su identificador, no la llave) y qué quiso; sin números de documentos.
            if access_log.handlers:
                access_log.info(json.dumps({'at': round(time.time(), 3), 'method': request.method, 'denied': re.sub(r'[0-9a-f]{32}', '{aid}', request.scope['path'])[:200], 'status': denied[0], 'key': denied[2]}, separators=(',', ':')))
            return JSONResponse({'detail': denied[1]}, status_code=denied[0], headers={'Cache-Control': 'private, no-store'})
        hashed = '' if request.scope['path'].startswith('/static/') else companies.credential(request)
        if hashed and not await run_in_threadpool(colmena.still_member, ctx.store, hashed):
            return JSONResponse({'detail': 'No pudimos comprobar tu acceso con Colmena. Intenta en unos minutos.'}, status_code=503, headers={'Cache-Control': 'private, no-store'})
        if hashed: await run_in_threadpool(colmena.refresh_holder, ctx.store, hashed)
        # Cabeceras y Origin no se aceptan como prueba de identidad.
        if request.method in ('POST', 'PUT', 'DELETE', 'PATCH'):
            auth = request.headers.get('authorization', '')
            # El cierre que avisa Colmena llega de servidor a servidor y se prueba con su firma.
            notice = request.scope['path'] == colmena.LOGOUT
            if not notice and not auth.startswith('Bearer ') and request.headers.get('origin') not in ctx.origins:
                return JSONResponse({'detail': 'Origen no permitido.'}, status_code=403)
            try: size = int(request.headers.get('content-length', '0'))
            except ValueError: size = -1
            limit = colmena.LOGOUT_BODY if notice else MAX_BODY
            if size < 0 or size > limit: return JSONResponse({'detail': 'Tamaño no permitido.'}, status_code=413)
            chunks = [];received = 0
            async for chunk in request.stream():
                received += len(chunk)
                if received > limit: return JSONResponse({'detail': 'Tamaño no permitido.'}, status_code=413)
                chunks.append(chunk)
            request._body = b''.join(chunks)
            # Máximo 90 escrituras/minuto por conexión; sin guardar direcciones en disco. Los avisos de salida llegan todos de la misma
            # y no cuentan aquí: su ruta tiene su propio tope, sólo para los inválidos.
            key = request.headers.get('cf-connecting-ip') or request.client.host
            now = int(time.time() // 60)
            if not notice:
                with rate_lock:
                    for old in [k for k, v in rate.items() if v[0] != now]: rate.pop(old, None)
                    count = rate.get(key, (now, 0))[1] + 1
                    if count > 90 or len(rate) > 10000:
                        return JSONResponse({'detail': 'Demasiados cambios. Espera un minuto.'}, status_code=429, headers={'Retry-After': '60'})
                    rate[key] = (now, count)
        started = time.perf_counter()
        status = 500
        try:
            response = await call_next(request)
            status = response.status_code
        finally:
            route = getattr(request.scope.get('route'), 'path', 'other')
            ms = (time.perf_counter() - started) * 1000
            if access_log.handlers:
                access_log.info(json.dumps({'at': round(time.time(), 3), 'method': request.method, 'route': route, 'status': status, 'ms': round(ms, 1)}, separators=(',', ':')))
            if ctx.metrics.record(route, ms, status):
                try:
                    await run_in_threadpool(ctx.metrics.flush)
                except sqlite3.Error:
                    pass  # Telemetry must not prevent reading or publishing.
        path = request.url.path
        if path.startswith('/static/'):
            version = ctx.asset_versions.get(path[8:])
            # /static/fonts/ names carry their content hash; other assets carry it as ?v=.
            immutable = path.startswith('/static/fonts/') or (version and request.query_params.get('v') == version)
            response.headers['Cache-Control'] = 'public, max-age=31536000, immutable' if immutable and response.status_code in (200, 304) else 'public, no-cache'
        elif 'Cache-Control' not in response.headers:
            response.headers['Cache-Control'] = 'private, no-store'
        response.headers['X-Content-Type-Options'] = 'nosniff'
        response.headers['Referrer-Policy'] = 'no-referrer'
        response.headers['X-Robots-Tag'] = 'noindex, nofollow'
        if 'Content-Security-Policy' not in response.headers:
            response.headers['Content-Security-Policy'] = PORTAL_CSP
        analytics = analytics_configuration()
        if analytics and "sandbox" not in response.headers.get('Content-Security-Policy', ''):
            policy = response.headers.get('Content-Security-Policy', '')
            response.headers['Content-Security-Policy'] = policy.replace("script-src 'self';", "script-src 'self' " + analytics['origin'] + ";").replace("connect-src 'self';", "connect-src 'self' " + analytics['origin'] + ";")
        return response
