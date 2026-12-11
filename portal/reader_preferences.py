"""Preferencias de lectura por cuenta: las mismas en cualquier documento y dispositivo.

Sólo existen las claves que el lector cambió; el portal aplica el resto desde el documento.
Lectura y escritura exigen una cuenta verificada; la escritura además la sesión de navegador
(cookie `__Host-` + Origin del portal, que valida el middleware) y la cabecera propia
`X-Margen-Reader-Action`, que un formulario o un iframe opaco no pueden enviar.
El cuerpo nunca elige la cuenta.
"""

import json
import re
import time

from fastapi import APIRouter, HTTPException, Request

HEADER = "x-margen-reader-action"
SLUG = re.compile(r"^[a-z0-9-]{1,40}$")
CHOICES = {
    "mode": ("light", "dark", "system"),
    "size": ("s", "m", "l", "xl"),
    "measure": ("narrow", "normal", "wide"),
    "leading": ("tight", "normal", "loose"),
    "contrast": ("normal", "high"),
}


def clean(body):
    """Valida el objeto completo; una clave desconocida o un valor fuera de rango es un error."""
    result = {}
    for key, value in body.items():
        if key in CHOICES:
            ok = value in CHOICES[key]
        elif key in ("theme", "typography"):
            ok = isinstance(value, str) and bool(SLUG.match(value))
        elif key == "sound":
            ok = isinstance(value, bool)
        elif key == "volume":
            ok = isinstance(value, (int, float)) and not isinstance(value, bool) and 0 <= value <= 1
        elif key == "favorites":
            ok = isinstance(value, list) and len(value) <= 40 and all(isinstance(s, str) and SLUG.match(s) for s in value)
        else:
            raise HTTPException(422, "Preferencia desconocida: " + key[:40])
        if not ok:
            raise HTTPException(422, "Valor inválido para " + key + ".")
        result[key] = value
    return result


def migrate(db):
    db.execute("CREATE TABLE IF NOT EXISTS reader_preferences(owner TEXT PRIMARY KEY REFERENCES users(id),json TEXT NOT NULL,updated INTEGER NOT NULL)")


def router(ctx):
    router = APIRouter()
    store, account, payload = ctx.store, ctx.account, ctx.payload
    with store.db() as db:
        migrate(db)

    @router.get("/api/me/preferences")
    def read(request: Request):
        u = account(request)
        with store.db(read=True) as db:
            row = db.execute("SELECT json FROM reader_preferences WHERE owner=?", (u["id"],)).fetchone()
        return {"preferences": json.loads(row["json"]) if row else {}}

    @router.put("/api/me/preferences")
    async def write(request: Request):
        if request.headers.get(HEADER) != "1":
            raise HTTPException(403, "Preferencias sin confirmar desde el portal.")
        u = account(request, browser=True)
        body = await payload(request)
        if set(body) != {"preferences"} or not isinstance(body["preferences"], dict):
            raise HTTPException(422, "Envía {preferences: {...}}.")
        value = clean(body["preferences"])
        with store.db() as db:
            db.execute(
                "INSERT INTO reader_preferences VALUES(?,?,?) ON CONFLICT(owner) DO UPDATE SET json=excluded.json,updated=excluded.updated",
                (u["id"], json.dumps(value, separators=(",", ":")), int(time.time())),
            )
        return {"preferences": value}
    return router
