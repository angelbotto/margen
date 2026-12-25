"""Avisos a un canal de Colmena: un espacio de tus artefactos, un webhook y una cola con reintentos.

Cada aviso manda sólo lo de su espacio; se comprueba al encolar y otra vez al enviar. El mensaje lleva qué pasó, el
título y el enlace, nunca el comentario. La dirección del webhook es un secreto: no sale en respuestas, registros ni errores.
"""
import http.client
import ipaddress
import json
import re
import socket
import sqlite3
import ssl
import threading
import time
import uuid

from fastapi import APIRouter, Depends, HTTPException, Request
from starlette.concurrency import run_in_threadpool

from portal.auth import limit
from portal.colmena import configured, required
from portal.observability import report
from portal.workflows import version_state

WEBHOOK = re.compile(r'https://([a-z0-9](?:[a-z0-9.-]{0,251}[a-z0-9])?)(?::443)?((?:/[\w-]+){0,3}/api/hooks/[\w-]{1,100}/([\w.~-]{16,200}))', re.ASCII | re.IGNORECASE)
WAITS = (60, 300, 1800, 7200, 21600)
DEADLINE = 15
MAX_HOOKS = 20
MAX_PENDING = 200
KEEP = 30 * 86400
TEXTS = {'version': 'Versión nueva publicada: «{}»', 'create': 'Comentario nuevo en «{}»', 'reply': 'Respuesta nueva en «{}»'}


def migrate(db):
    db.executescript('''
    CREATE TABLE IF NOT EXISTS channel_hooks(id TEXT PRIMARY KEY,owner TEXT NOT NULL REFERENCES users(id),space TEXT NOT NULL,url TEXT NOT NULL,
      paused TEXT NOT NULL DEFAULT '',error TEXT NOT NULL DEFAULT '',last_sent INTEGER,created INTEGER NOT NULL);
    CREATE INDEX IF NOT EXISTS channel_hooks_owner ON channel_hooks(owner,space);
    CREATE TABLE IF NOT EXISTS channel_deliveries(id TEXT PRIMARY KEY,hook TEXT NOT NULL REFERENCES channel_hooks(id) ON DELETE CASCADE,
      artifact TEXT NOT NULL REFERENCES artifacts(id),kind TEXT NOT NULL,ref TEXT NOT NULL,state TEXT NOT NULL DEFAULT 'pending',
      attempts INTEGER NOT NULL DEFAULT 0,next_at INTEGER NOT NULL,created INTEGER NOT NULL,UNIQUE(hook,kind,ref));
    CREATE INDEX IF NOT EXISTS channel_deliveries_due ON channel_deliveries(state,next_at);
    ''')


# ---------- Salida a la red ----------

class NotPublic(Exception):
    pass


def public_addresses(host):
    """Direcciones del servidor; ninguna puede ser de una red interna, ni siquiera escrita dentro de una IPv6."""
    try: found = list(dict.fromkeys(info[4][0] for info in socket.getaddrinfo(host, 443, type=socket.SOCK_STREAM)))
    except UnicodeError: raise OSError('Invalid host name') from None  # a..b no llega a buscarse
    for value in found:
        ip = ipaddress.ip_address(value.split('%')[0])
        inner = [ip]
        if ip.version == 6:
            inner += [v for v in (ip.ipv4_mapped, ip.sixtofour) if v]
            if ip in ipaddress.ip_network('64:ff9b::/96'): inner.append(ipaddress.IPv4Address(int(ip) & 0xffffffff))
        if any(not i.is_global or i.is_multicast for i in inner): raise NotPublic
    if not found: raise NotPublic
    return found[:2]


def tls():
    return ssl.create_default_context()


class Pinned(http.client.HTTPSConnection):
    """Se conecta a la dirección ya revisada: un segundo DNS no puede cambiarla. Sin proxies ni redirecciones."""
    def __init__(self, host, addresses):
        super().__init__(host, 443, timeout=5, context=tls())
        self.addresses = addresses

    def connect(self):
        for i, address in enumerate(self.addresses):
            try:
                raw = socket.create_connection((address, self.port), self.timeout)
                break
            except OSError:
                if i == len(self.addresses) - 1: raise
        self.sock = self._context.wrap_socket(raw, server_hostname=self.host, do_handshake_on_connect=False)
        self.sock.settimeout(10)
        self.sock.do_handshake()

    def abort(self):
        # Un servidor que contesta letra por letra renueva el tiempo de espera: aquí se corta de verdad.
        try:
            if self.sock: socket.socket.shutdown(self.sock, socket.SHUT_RDWR)
        except OSError: pass


def post(url, text, key):
    """(resultado, detalle para la persona). 'retry' sólo si consta que Colmena no lo recibió: así no se repite un aviso."""
    match = WEBHOOK.fullmatch(url)
    try: addresses = public_addresses(match[1])
    except NotPublic: return 'refused', 'La dirección del webhook lleva a una red interna.'
    except OSError: return 'retry', 'No encontramos el servidor de Colmena.'
    connection, sent = Pinned(match[1], addresses), False
    timer = threading.Timer(DEADLINE, connection.abort)
    timer.daemon = True
    timer.start()
    try:
        connection.connect()
        sent = True
        connection.request('POST', match[2], json.dumps({'text': text}, ensure_ascii=False).encode(),
                           {'Content-Type': 'application/json', 'User-Agent': 'Margen/1.0', 'Idempotency-Key': key})
        status = connection.getresponse().status
    except (OSError, http.client.HTTPException):
        return ('unknown', 'Colmena no confirmó si recibió el último aviso.') if sent else ('retry', 'No pudimos conectar con Colmena.')
    finally:
        timer.cancel()
        connection.close()
    if 200 <= status < 300: return 'ok', ''
    if status in (404, 410): return 'gone', 'Colmena ya no reconoce esta dirección. Crea otra en el canal y agrégala aquí.'
    if status == 429 or status >= 500: return 'retry', f'Colmena respondió con un error ({status}).'
    return 'refused', f'Colmena rechazó el aviso ({status}).'


# ---------- Cola ----------

def enqueue(db, aid, kind, ref):
    """En la misma transacción de lo que avisa. Si falla, se reporta y la publicación sigue."""
    if not configured(): return
    now = int(time.time())
    try:
        db.execute('''INSERT OR IGNORE INTO channel_deliveries(id,hook,artifact,kind,ref,next_at,created)
          SELECT lower(hex(randomblob(16))),h.id,a.id,?,?,?,? FROM artifacts a JOIN channel_hooks h ON h.owner=a.owner AND h.space=a.space AND h.paused=''
          WHERE a.id=? AND (SELECT count(*) FROM channel_deliveries d WHERE d.hook=h.id AND d.state='pending')<?''', (kind, ref, now, now, aid, MAX_PENDING))
    except sqlite3.Error as error:
        report(error)


def enqueue_comment(db, a, event):
    """`a` es el artefacto y `event` un comentario que no es nota privada."""
    if event['kind'] in ('create', 'reply') and event['actor'] != a['owner'] and version_state(db, event['version']) != 'draft':
        enqueue(db, a['id'], event['kind'], event['id'])


def message(db, row, origin):
    # Sin < ni >: en el formato de Slack abren enlaces y menciones.
    title = ' '.join(row['title'].replace('<', '‹').replace('>', '›').split())
    url = origin + '/a/' + row['artifact']
    if row['kind'] != 'version':
        event = db.execute("SELECT json_extract(event,'$.thread') AS thread FROM events WHERE id=?", (row['ref'],)).fetchone()
        url += '?thread=' + event['thread']
    return TEXTS[row['kind']].format(title) + '\n' + url


def settle(db, hook, outcome, detail, now):
    """Lo que la persona ve en su aviso después de un envío."""
    if outcome == 'ok': db.execute("UPDATE channel_hooks SET error='',last_sent=? WHERE id=?", (now, hook))
    else: db.execute('UPDATE channel_hooks SET error=? WHERE id=?', (detail, hook))
    if outcome == 'gone':
        db.execute("UPDATE channel_hooks SET paused='gone' WHERE id=?", (hook,))
        db.execute("DELETE FROM channel_deliveries WHERE hook=? AND state='pending'", (hook,))


def recover(store):
    """Al arrancar: lo que quedó a medio enviar pudo haber llegado, así que no se repite."""
    with store.db() as db:
        db.execute("UPDATE channel_hooks SET error='Un reinicio cortó el último envío; puede que ese aviso no haya llegado.' WHERE id IN (SELECT hook FROM channel_deliveries WHERE state='sending')")
        db.execute("UPDATE channel_deliveries SET state='failed' WHERE state='sending'")


def deliver(store, origin, send=post, batch=50):
    with store.db(read=True) as db:
        due = [r['id'] for r in db.execute("SELECT id FROM channel_deliveries WHERE state='pending' AND next_at<=? ORDER BY created,rowid LIMIT ?", (int(time.time()), batch))]
    for key in due:
        now = int(time.time())
        with store.db() as db:
            db.execute('BEGIN IMMEDIATE')
            # Se vuelve a leer: mientras esperaba pudo pausarse, aplazarse o cambiar el artefacto de espacio.
            row = db.execute('''SELECT d.*,h.url,a.title,(h.paused='' AND h.owner=a.owner AND h.space=a.space) AS allowed FROM channel_deliveries d
              JOIN channel_hooks h ON h.id=d.hook JOIN artifacts a ON a.id=d.artifact WHERE d.id=? AND d.state='pending' AND d.next_at<=?''', (key, now)).fetchone()
            if not row: continue
            if not row['allowed']:
                db.execute('DELETE FROM channel_deliveries WHERE id=?', (key,)); continue
            text = message(db, row, origin)
            # Anotado antes de salir: si el proceso muere aquí, recover() no lo manda otra vez.
            db.execute("UPDATE channel_deliveries SET state='sending',attempts=attempts+1 WHERE id=?", (key,))
        outcome, detail = send(row['url'], text, key)
        now = int(time.time())
        with store.db() as db:
            retry = outcome == 'retry' and row['attempts'] < len(WAITS)
            if retry:
                # Con el servidor caído esperan todos los de ese aviso, y no estorban a los demás.
                wait = now + WAITS[row['attempts']]
                db.execute("UPDATE channel_deliveries SET state='pending',next_at=? WHERE id=?", (wait, key))
                db.execute("UPDATE channel_deliveries SET next_at=max(next_at,?) WHERE hook=? AND state='pending'", (wait, row['hook']))
            else:
                db.execute('UPDATE channel_deliveries SET state=? WHERE id=?', ('sent' if outcome == 'ok' else 'failed', key))
            settle(db, row['hook'], outcome, detail, now)
    with store.db() as db:
        db.execute("DELETE FROM channel_deliveries WHERE state IN ('sent','failed') AND created<?", (int(time.time()) - KEEP,))


# ---------- Rutas de la cuenta ----------

def router(ctx):
    router = APIRouter(dependencies=[Depends(required)])
    store, account, payload, clean = ctx.store, ctx.account, ctx.payload, ctx.clean

    def shown(row):
        match = WEBHOOK.fullmatch(row['url'])
        return {**{k: row[k] for k in ('id', 'space', 'paused', 'error', 'last_sent', 'created')}, 'host': match[1].lower(), 'tail': match[3][-4:]}

    def own(db, key, u):
        row = db.execute('SELECT * FROM channel_hooks WHERE id=? AND owner=?', (key, u['id'])).fetchone()
        if not row: raise HTTPException(404, 'Ese aviso ya no existe.')
        return row

    @router.get('/api/me/channel-hooks')
    def hooks(request: Request):
        u = account(request, True)
        with store.db(read=True) as db:
            return {'hooks': [shown(r) for r in db.execute('SELECT * FROM channel_hooks WHERE owner=? ORDER BY created,rowid', (u['id'],))],
                    'spaces': [r[0] for r in db.execute('SELECT DISTINCT space FROM artifacts WHERE owner=? ORDER BY norm(space)', (u['id'],))]}

    @router.post('/api/me/channel-hooks')
    async def create(request: Request):
        u = account(request, True); body = await payload(request)
        space = clean(body.get('space'), 60); url = body.get('url')
        match = WEBHOOK.fullmatch(url.strip()) if isinstance(url, str) and len(url) < 1000 else None
        if not match: raise HTTPException(422, 'Copia la dirección completa del webhook en Colmena: empieza por https:// e incluye /api/hooks/.')
        try: await run_in_threadpool(public_addresses, match[1])
        except (NotPublic, OSError): raise HTTPException(422, 'No encontramos un servidor público en esa dirección.') from None
        key = uuid.uuid4().hex
        with store.db() as db:
            if not db.execute('SELECT 1 FROM artifacts WHERE owner=? AND space=?', (u['id'], space)).fetchone(): raise HTTPException(422, 'Elige un espacio de tus artefactos.')
            mine = db.execute('SELECT space,url FROM channel_hooks WHERE owner=?', (u['id'],)).fetchall()
            if len(mine) >= MAX_HOOKS: raise HTTPException(409, f'Máximo {MAX_HOOKS} avisos por cuenta.')
            if any(r['space'] == space and r['url'] == match[0] for r in mine): raise HTTPException(409, 'Ese espacio ya avisa a ese canal.')
            db.execute('INSERT INTO channel_hooks(id,owner,space,url,created) VALUES(?,?,?,?,?)', (key, u['id'], space, match[0], int(time.time())))
            return {'hook': shown(own(db, key, u))}

    @router.post('/api/me/channel-hooks/{key}/test')
    def test(key: str, request: Request):
        u = account(request, True)
        with store.db(read=True) as db: row = own(db, key, u)
        limit(store, 'channel-test:' + u['id'], 10, 600)
        outcome, detail = post(row['url'], f'Prueba de Margen: aquí llegarán los avisos del espacio «{row["space"]}».'.replace('<', '‹').replace('>', '›'), 'test-' + uuid.uuid4().hex)
        with store.db() as db:
            settle(db, key, outcome, detail, int(time.time()))
            return {'ok': outcome == 'ok', 'detail': detail, 'hook': shown(own(db, key, u))}

    @router.patch('/api/me/channel-hooks/{key}')
    async def pause(key: str, request: Request):
        u = account(request, True); paused = (await payload(request)).get('paused')
        if not isinstance(paused, bool): raise HTTPException(422, 'Envía {paused: true|false}.')
        with store.db() as db:
            own(db, key, u)
            db.execute("UPDATE channel_hooks SET paused=?,error='' WHERE id=?", ('user' if paused else '', key))
            if paused: db.execute("DELETE FROM channel_deliveries WHERE hook=? AND state='pending'", (key,))
            return {'hook': shown(own(db, key, u))}

    @router.delete('/api/me/channel-hooks/{key}')
    def remove(key: str, request: Request):
        u = account(request, True)
        with store.db() as db:
            own(db, key, u)
            db.execute('DELETE FROM channel_hooks WHERE id=?', (key,))
        return {'ok': True}

    return router
