"""Lectura aislada: vista previa estática, adjuntos y render del documento con caché y ETag."""
import hashlib
import json
import os
import re
import threading
import uuid
from functools import lru_cache
from urllib.parse import quote

from fastapi import APIRouter, HTTPException, Request
from fastapi.responses import FileResponse, HTMLResponse, Response

from portal.context_graph import cited_version_readable
from portal.core import ROOT, digest
from portal.preview import preview_html
from portal.reader_style import without_embedded_flow, refresh_editorial_reference, with_initial_theme, head_insertion_point, hosted_fonts
from portal.workflows import version_state


def router(ctx):
    router = APIRouter()
    store, who, artifact_for, permissions, asset_revision = ctx.store, ctx.who, ctx.artifact_for, ctx.permissions, ctx.asset_revision
    shared_styles=store.root/'preview-styles'
    shared_styles.mkdir(exist_ok=True,mode=0o700)
    core_style=re.compile(r'<style data-nota-fuente="packages/core/styles/[a-z0-9-]+\.css">(.*?)</style>',re.S)

    def shared_style(match):
        # The same core stylesheet (~330 KB) repeats in every document; thumbnails link one
        # content-addressed copy the browser caches once instead of downloading it per card.
        css=match[1]
        if len(css)<4096:return match[0]
        sha=hashlib.sha256(css.encode()).hexdigest();path=shared_styles/(sha+'.css')
        if not path.exists():
            partial=path.with_suffix('.tmp'+uuid.uuid4().hex[:8]);partial.write_text(css);partial.replace(path)
        return '<link rel="stylesheet" href="/api/preview-styles/'+sha+'.css">'

    @lru_cache(maxsize=32)
    def static_preview(sha,title):
        return core_style.sub(shared_style,preview_html((store.files/(sha+'.html')).read_text(),title)).encode()

    preview_csp="sandbox; default-src 'none'; style-src 'self' 'unsafe-inline'; img-src data:; font-src 'none'; script-src 'none'; object-src 'none'; base-uri 'none'; form-action 'none'; frame-ancestors 'self'"

    @router.get('/api/artifacts/{aid}/preview')
    def preview(aid: str, request: Request):
        with store.db(read=True) as db:
            a=artifact_for(db,aid,who(request))
            v=db.execute('SELECT sha FROM versions WHERE id=? AND artifact=?',(a['current_version'],aid)).fetchone()
        # Permissions are checked before any 304; a short private max-age keeps a new version visible within minutes.
        etag='"p'+digest(aid+a['current_version']+v['sha']+a['title']+asset_revision)[:32]+'"'
        headers={'Content-Security-Policy':preview_csp,'Cache-Control':'private, max-age=300','ETag':etag}
        if etag in request.headers.get('if-none-match',''):return Response(status_code=304,headers=headers)
        return Response(static_preview(v['sha'],a['title']),media_type='text/html; charset=utf-8',headers=headers)

    @router.get('/api/preview-styles/{name}')
    def preview_style(name: str):
        if not re.fullmatch(r'[0-9a-f]{64}\.css',name) or not (shared_styles/name).is_file():raise HTTPException(404)
        return FileResponse(shared_styles/name,media_type='text/css',headers={'Cache-Control':'public, max-age=31536000, immutable'})

    @router.get('/api/artifacts/{aid}/attachments/{vid}/{path:path}')
    def attachment(aid: str, vid: str, path: str, request: Request):
        with store.db(read=True) as db:
            a=artifact_for(db,aid,who(request))
            if version_state(db,vid)=='draft' and not permissions(db,a,who(request))['edit']:raise HTTPException(404)
            if not db.execute('SELECT 1 FROM versions WHERE id=? AND artifact=?',(vid,aid)).fetchone(): raise HTTPException(404)
        root=(store.files/'attachments'/vid).resolve();file=(root/path).resolve()
        if not file.is_relative_to(root) or not file.is_file(): raise HTTPException(404)
        return FileResponse(file,filename=file.name,media_type='application/octet-stream',headers={'Content-Security-Policy':"sandbox; default-src 'none'"})

    static_text={name:(ROOT/'static'/name).read_text() for name in ('editorial-reference.css','editorial-code.js','editorial-pieces.js','bridge.js','review.js','reader-controls.js','interface.js','review-additions.css','review-mount.html','runtime-refresh.json','fonts/manifest.json')}
    reader_script='<script>'+static_text['interface.js']+'\n'+static_text['bridge.js']+'\n'+static_text['reader-controls.js']+'</script><style>'+static_text['review-additions.css']+'</style><style>@media screen{:where(html[data-margen-surface]:not([data-trama])){background-color:var(--papel)}}</style>'
    render_csp="sandbox allow-scripts allow-downloads; default-src 'none'; script-src 'unsafe-inline' https://cdnjs.cloudflare.com https://cdn.jsdelivr.net; style-src 'self' 'unsafe-inline'; img-src data: blob:; font-src 'self' data:; media-src data:; connect-src 'none'; object-src 'none'; base-uri 'none'; form-action 'none'; frame-ancestors 'self'"

    render_cache=ctx.render_cache
    render_cache_lock=threading.Lock()
    render_budget=int(float(os.environ.get('MARGEN_RENDER_CACHE_MB','64'))*1024*1024)

    def rendered(aid,vid,sha):
        # LRU bounded by total bytes; large documents are rebuilt instead of evicting everything else.
        key=(aid,vid,sha)
        with render_cache_lock:
            if key in render_cache:
                render_cache.move_to_end(key)
                return render_cache[key]
        result=build_render(aid,vid,sha)
        if len(result)<=min(8*1024*1024,render_budget):
            with render_cache_lock:
                render_cache[key]=result
                while sum(map(len,render_cache.values()))>render_budget:render_cache.popitem(last=False)
        return result

    review_module='<script data-nota-modulo="packages/core/components/review.js">'
    def with_review(content):
        # Documents with their own design get the same in-place comments (C, pins, threads) as Margen ones.
        if re.search(r'<script\s+data-nota-modulo=["\'](?:revision|packages/core/components/review)\.js',content) or not re.search(r'<main[\s>]',content,re.I):return content
        mount=static_text['review-mount.html']+review_module+static_text['review.js']+'</script>'
        end=content.lower().rfind('</body>')
        return content[:end]+mount+content[end:] if end>=0 else content+mount

    def build_render(aid,vid,sha):
        content=(store.files/(sha+'.html')).read_text()
        # The shared reader supplies current rhythm; remove only its old marked CSS block.
        # Stored source, revisions, custom CSS and permissions remain unchanged.
        content=with_initial_theme(without_embedded_flow(content))
        content=hosted_fonts(content,json.loads(static_text['fonts/manifest.json']))
        content=refresh_editorial_reference(content,static_text['editorial-reference.css'],static_text['editorial-code.js'],
            static_text['editorial-pieces.js'],json.loads(static_text['runtime-refresh.json']))
        content=re.sub(r'href="([^"]+)" data-margen-original="([^"]+)"',lambda m:'data-bottifact-link href="/api/artifacts/'+aid+'/attachments/'+vid+'/'+quote(m[2],safe='')+'"',content)
        # Actualiza sólo el adaptador de revisión de la vista; conserva el HTML fuente en disco.
        content=re.sub(r'(<script\s+data-nota-modulo=[\"\'](?:revision|packages/core/components/review)\.js[\"\'][^>]*>).*?</script>',
                       lambda m:m[1]+static_text['review.js']+'</script>',content,flags=re.S)
        content=with_review(content)
        position=head_insertion_point(content)
        return (content[:position]+reader_script+content[position:]).encode()

    @router.get('/api/artifacts/{aid}/render')
    def render(aid: str, request: Request):
        u=who(request)
        with store.db(read=True) as db:
            a=artifact_for(db,aid,u);vid=request.query_params.get('version') or a['current_version']
            if not cited_version_readable(db,a,vid,u,permissions):raise HTTPException(404,'Versión no disponible.')
            v=db.execute('SELECT * FROM versions WHERE id=? AND artifact=?',(vid,aid)).fetchone()
            if not v: raise HTTPException(404,'Versión no encontrada.')
        # El iframe y la cabecera CSP fuerzan origen opaco, incluso al abrir esta URL fuera del portal.
        etag='"'+digest(aid+vid+v['sha']+asset_revision)[:32]+'"'
        headers={'Content-Security-Policy':render_csp,'Cache-Control':'private, no-cache','ETag':etag}
        if etag in request.headers.get('if-none-match',''):return Response(status_code=304,headers=headers)
        return Response(rendered(aid,vid,v['sha']),media_type='text/html; charset=utf-8',headers=headers)

    return router
