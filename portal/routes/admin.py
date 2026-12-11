"""Administración: rendimiento medido del portal."""
from fastapi import APIRouter, HTTPException, Request


def router(ctx):
    router = APIRouter()
    account, is_admin, metrics = ctx.account, ctx.is_admin, ctx.metrics
    @router.get('/api/operations/performance')
    def performance(request:Request):
        u=account(request,True)
        if not is_admin(u):raise HTTPException(403)
        return metrics.report()

    return router
