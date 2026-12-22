"""Portal del NAS: autorización en cada lectura/escritura y HTML aislado.

SQLite reside en disco local del NAS, nunca en un montaje SMB/NFS. Un proceso
de aplicación; transacciones y bloqueo cubren cambios de permisos y comentarios.
"""
import hashlib
import json
import os

import jwt
from fastapi import FastAPI

from portal.core import (
    COOKIE, EMAIL, ID, MAX_BODY, MEDIA_FRAMES, PORTAL_CSP, ROOT, Store,
    admin_emails, artifact_for, clean, digest, is_admin, payload, permissions, role, snapshot, threads)
from portal.context import Ctx
from portal.observability import init as init_observability
from portal.settings import validate_origin
from portal.telemetry import Metrics
from portal import (analytics, audience as audience_routes, auth, channel_hooks, colmena, context_graph, creator, developers, editor, middleware, reader_actions,
                    reader_preferences, readership, uploads, workspace)
from portal.routes import accounts, admin, artifacts, library, pages, render, review

# Scripts, tests and the worker import these from portal.app.
__all__ = ['COOKIE', 'EMAIL', 'ID', 'MAX_BODY', 'MEDIA_FRAMES', 'PORTAL_CSP', 'ROOT', 'Store', 'admin_emails',
           'artifact_for', 'clean', 'digest', 'is_admin', 'payload', 'permissions', 'role', 'snapshot', 'threads',
           'app', 'create_app']


def create_app(data=None, origin=None, issuer=None, audience=None):
    app = FastAPI(docs_url=None, redoc_url=None, openapi_url=None)
    store = app.state.store = Store(data or os.environ.get('BOTTIFACT_DATA', '/tmp/bottifact-portal'))
    store.merge_admin_aliases()
    store.refresh_search()
    origin = validate_origin((origin or os.environ.get('BOTTIFACT_ORIGIN', 'http://localhost:8788')).rstrip('/'))
    issuer = (issuer or os.environ.get('BOTTIFACT_ISSUER', '')).rstrip('/')
    audience = audience or os.environ.get('BOTTIFACT_AUDIENCE', '')
    metrics = Metrics(store.root)
    app.router.on_shutdown.append(metrics.flush)
    asset_versions = {p.relative_to(ROOT / 'static').as_posix(): hashlib.sha256(p.read_bytes()).hexdigest()[:12]
                      for p in (ROOT / 'static').rglob('*') if p.is_file()}
    ctx = app.state.ctx = Ctx(
        store=store, origin=origin, issuer=issuer, audience=audience, metrics=metrics,
        origins={origin, *filter(None, os.environ.get('BOTTIFACT_EXTRA_ORIGINS', '').split(','))},
        jwks=jwt.PyJWKClient(issuer + '/cdn-cgi/access/certs', cache_keys=True, lifespan=300) if issuer and audience else None,
        asset_versions=asset_versions, asset_revision=digest(json.dumps(asset_versions, sort_keys=True)))
    app.state.render_cache = ctx.render_cache

    middleware.install(app, ctx)

    # Registration order matters: earlier paths win, so keep the routers in this sequence.
    for domain in (analytics, readership, audience_routes, auth, colmena, channel_hooks, accounts, admin, library, artifacts, review, workspace, reader_actions,
                   reader_preferences, developers, context_graph, creator, editor, uploads, render, pages):
        app.include_router(domain.router(ctx))
    app.state.umami_reports = ctx.umami_reports
    pages.mount_static(app)
    return app


init_observability('portal')
app = create_app()
