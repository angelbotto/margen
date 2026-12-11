"""Páginas del portal, instaladores, descargas y archivos estáticos."""
import html
import os
from pathlib import Path

from fastapi import APIRouter, HTTPException, Request
from fastapi.responses import FileResponse, HTMLResponse, RedirectResponse, Response
from fastapi.staticfiles import StaticFiles

from portal.core import MEDIA_FRAMES, PORTAL_CSP, ROOT


def router(ctx):
    router = APIRouter()
    origin, who, versioned = ctx.origin, ctx.who, ctx.versioned
    login_html=versioned((ROOT/'static/login.html').read_text())
    install_html=versioned((ROOT/'static/install.html').read_text()).replace('https://artifacts.botto.is',html.escape(origin,quote=True))
    index_html=versioned((ROOT/'static/index.html').read_text())

    @router.get('/login')
    def login_page(): return HTMLResponse(login_html)

    @router.get('/install')
    def install_page(): return HTMLResponse(install_html)

    @router.get('/install.sh')
    def shell_installer():
        path=ROOT/'install.sh' if (ROOT/'install.sh').exists() else ROOT.parent/'scripts/install.sh'
        return Response(path.read_text().replace('https://artifacts.botto.is',origin),media_type='text/plain')

    @router.get('/install.ps1')
    def powershell_installer():
        path=ROOT/'install.ps1' if (ROOT/'install.ps1').exists() else ROOT.parent/'scripts/install.ps1'
        return Response(path.read_text(encoding='utf-8').replace('https://artifacts.botto.is',origin),media_type='text/plain')

    @router.get('/install.py')
    def installer():
        path=ROOT/'install.py' if (ROOT/'install.py').exists() else ROOT.parent/'scripts/update.py'
        return Response(path.read_text().replace("ORIGIN = 'https://artifacts.botto.is'",'ORIGIN = '+repr(origin)),media_type='text/x-python')

    @router.get('/downloads/{name}')
    def download(name: str):
        if name not in ('bottifact-portable.zip','bottifact-portable.sha256','stable.json','stable.json.sig','preview.json','preview.json.sig','bottifact-preview.zip','bottifact-preview.sha256'): raise HTTPException(404)
        path=Path(os.environ.get('BOTTIFACT_RELEASES','/releases'))/name
        if not path.is_file(): raise HTTPException(503,'Paquete pendiente de publicación.')
        return FileResponse(path, filename=name)

    @router.get('/')
    @router.get('/a/{aid}')
    def page(request: Request, aid: str=''):
        if not aid and request.query_params.get('view') not in {'themes', 'components', 'developers'} and not (who(request) or {}).get('verified'): return RedirectResponse('/login', status_code=303)
        content=index_html
        if not aid:return HTMLResponse(content)
        content=content.replace('<body class="portal-app">','<body class="portal-app reading">').replace('<section id="library">','<section id="library" hidden>')
        # Sólo el lector monta reproductores (portal/static/media-embeds.js), y sólo en estas rutas exactas.
        # El render del artefacto conserva su propia CSP y su sandbox opaco.
        return HTMLResponse(content,headers={'Content-Security-Policy':PORTAL_CSP.replace("frame-src 'self';","frame-src 'self' "+' '.join(MEDIA_FRAMES)+';')})

    return router


class FontFiles(StaticFiles):
    # Rendered documents run in an opaque sandbox origin; font fetches are CORS requests.
    async def get_response(self, path, scope):
        response=await super().get_response(path,scope)
        response.headers['Access-Control-Allow-Origin']='*'
        return response


def mount_static(app):
    app.mount('/static/fonts',FontFiles(directory=ROOT/'static/fonts'),name='fonts')
    app.mount('/static',StaticFiles(directory=ROOT/'static'),name='static')
