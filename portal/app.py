"""Portal del NAS: autorización en cada lectura/escritura y HTML aislado.

SQLite reside en disco local del NAS, nunca en un montaje SMB/NFS. Un proceso
de aplicación; transacciones y bloqueo cubren cambios de permisos y comentarios.
"""
import hashlib
import json
import os

import jwt
from fastapi import FastAPI

from portal.core import (  # noqa: F401  Re-exported: scripts, tests and worker import them from portal.app.
    COOKIE, EMAIL, ID, MAX_BODY, MEDIA_FRAMES, PORTAL_CSP, ROOT, Store,
    admin_emails, artifact_for, clean, digest, is_admin, payload, permissions, role, snapshot, threads)
from portal.context import Ctx
from portal.observability import init as init_observability
from portal.settings import validate_origin
from portal.telemetry import Metrics
from portal import middleware
from portal.routes import accounts, admin, artifacts, library, pages, render, review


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

    # Registration order matters: earlier paths win, so keep each router in this sequence.
    from portal.analytics import mount as mount_analytics
    from portal.auth import mount_auth
    mount_analytics(app, store, ctx.account, ctx.who, artifact_for, payload, snapshot, threads)
    mount_auth(app, store, origin, ctx.set_session, payload, clean, EMAIL)
    app.include_router(accounts.router(ctx))
    app.include_router(admin.router(ctx))
    app.include_router(library.router(ctx))
    app.include_router(artifacts.router(ctx))
    app.include_router(review.router(ctx))

    from portal.workspace import mount_workspace
    from portal.reader_actions import mount as mount_reader_actions
    from portal.reader_preferences import mount as mount_reader_preferences
    from portal.developers import mount as mount_developers
    from portal.context_graph import mount as mount_context
    from portal.creator import mount as mount_creator
    from portal.editor import mount as mount_editor
    from portal.uploads import mount as mount_uploads
    who, account, publish = ctx.who, ctx.account, ctx.publish
    mount_workspace(app,store,origin,who,account,payload,clean,artifact_for,permissions,threads,snapshot,is_admin)
    mount_reader_actions(app,store,who,account,payload,artifact_for,permissions)
    mount_reader_preferences(app,store,account,payload)
    mount_developers(app,store,who,account,payload,clean,is_admin,artifact_for,publish)
    mount_context(app,store,origin,account,payload,clean,artifact_for,permissions)
    mount_creator(app,store,origin,account,payload,clean,artifact_for,permissions,threads,snapshot)
    mount_editor(app,store,origin,account,payload,artifact_for,permissions)
    mount_uploads(app,store,account,payload,clean,artifact_for,publish)

    app.include_router(render.router(ctx))
    app.include_router(pages.router(ctx))
    pages.mount_static(app)
    return app


init_observability('portal')
app = create_app()
