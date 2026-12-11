#!/usr/bin/env python3
"""Concurrent ASGI request benchmark against disposable synthetic data only."""
import argparse
from concurrent.futures import ThreadPoolExecutor
import hashlib
import json
import math
from pathlib import Path
import statistics
import sys
import tempfile
import time
import uuid

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from fastapi.testclient import TestClient
from portal.app import create_app, COOKIE
from portal.search import index_document


def review_fixture(store, u, size, threads, commented):
    """Production-like review inbox: real generated documents, one distinct file per
    commented artifact, anchors that stay exact, move or disappear."""
    from portal.workflows import outline

    sources = sorted((ROOT / "examples" / "generated").glob("*.html"))
    reviewer = store.user("reviewer@example.invalid", "Synthetic reviewer")
    plain = '<meta name="nota-documento" content="synthetic"><main><p id="evidence">Synthetic capacity evidence.</p></main>'
    plain_sha = hashlib.sha256(plain.encode()).hexdigest()
    (store.files / (plain_sha + ".html")).write_text(plain)
    parsed = {}
    with store.db() as db:
        rows = []
        for i in range(size):
            aid, vid, now = uuid.uuid4().hex, uuid.uuid4().hex, 1700000000 + i
            html, sha = plain, plain_sha
            if i < commented:
                base = sources[i % len(sources)].read_text()
                end = base.lower().rfind("</main>")
                end = end if end >= 0 else len(base)
                html = base[:end] + '<p id="unique-' + str(i) + '">Fixture ' + str(i) + "</p>" + base[end:]
                sha = hashlib.sha256(html.encode()).hexdigest()
                (store.files / (sha + ".html")).write_text(html)
                if sources[i % len(sources)] not in parsed:
                    ids = [(k, v) for k, v in outline(base).ids.items() if len(v) > 60]
                    parsed[sources[i % len(sources)]] = ids or [("evidence", "Synthetic capacity evidence.")]
                rows.append((aid, vid, parsed[sources[i % len(sources)]]))
            db.execute(
                "INSERT INTO artifacts(id,owner,title,space,document_id,updated,visibility) VALUES(?,?,?,?,?,?,?)",
                (aid, u["id"], "Synthetic " + str(i), "Synthetic", "fixture-" + str(i), now, "public"),
            )
            db.execute("INSERT INTO versions VALUES(?,?,?,?)", (vid, aid, sha, now))
            db.execute("INSERT INTO version_meta VALUES(?,?,?,?,?)", (vid, "published", "Synthetic " + str(i), "Synthetic", '{"agent":"benchmark"}'))
            db.execute("UPDATE artifacts SET current_version=? WHERE id=?", (vid, aid))
        for n in range(threads):
            aid, vid, ids = rows[n % len(rows)]
            key, text = ids[(n * 7) % len(ids)]
            words = text.split()
            quote = " ".join(words[2:9]) if n % 3 != 2 else "texto que ya no existe " + str(n)
            reference = key if n % 3 == 0 else "seccion-movida"
            when = 1700000000000 + n * 10
            thread = "t" + uuid.uuid4().hex
            actor = reviewer if n % 2 else u
            event = {"id": thread, "thread": thread, "kind": "create", "author": actor["name"], "time": when, "version": vid,
                     "actor": actor["id"], "verified": True, "text": "Comentario sintético " + str(n) + " " + "detalle " * 30,
                     "entry_type": "comment", "session": "",
                     "anchor": {"reference": reference, "tag": "p", "text": text[:600], "quote": quote, "page": "",
                                "section": "Sección", "prefix": "", "suffix": "", "x": 0.5, "y": 0.5}}
            db.execute("INSERT INTO events VALUES(?,?,?,?,?,?,?)", (thread, aid, vid, actor["id"], "x", json.dumps(event), when))
            if n % 4 == 0:
                reply = {"id": "r" + thread, "thread": thread, "kind": "reply", "author": u["name"], "time": when + 1,
                         "version": vid, "actor": u["id"], "verified": True, "text": "Respuesta sintética"}
                db.execute("INSERT INTO events VALUES(?,?,?,?,?,?,?)", ("r" + thread, aid, vid, u["id"], "x", json.dumps(reply), when + 1))
            if n % 5 == 0:
                done = {"id": "s" + thread, "thread": thread, "kind": "resolve", "author": u["name"], "time": when + 2,
                        "version": vid, "actor": u["id"], "verified": True, "resolved": True}
                db.execute("INSERT INTO events VALUES(?,?,?,?,?,?,?)", ("s" + thread, aid, vid, u["id"], "x", json.dumps(done), when + 2))
    return rows[0][0]


def measure(size, concurrency, samples, route="library", threads=200, commented=70, page=0):
    with tempfile.TemporaryDirectory(prefix="margen-http-") as folder:
        if route == "inbox":
            app = create_app(folder, origin="https://benchmark.example.invalid")
            store = app.state.store
            u = store.user("benchmark@example.invalid", "Synthetic owner")
            aid = review_fixture(store, u, size, threads, commented)
            token = store.session(u["id"])
            sizes = []

            def request(i):
                with TestClient(app, base_url="https://benchmark.example.invalid", headers={"Cookie": COOKIE + "=" + token}) as c:
                    start = time.perf_counter()
                    r = c.get("/api/inbox", params={"limit": page} if page else None)
                    sizes.append(len(r.content))
                    return (time.perf_counter() - start) * 1000, r.status_code

            cold, _ = request(0)
            start = time.perf_counter()
            with ThreadPoolExecutor(max_workers=concurrency) as pool:
                rows = list(pool.map(request, range(samples)))
            seconds = time.perf_counter() - start
            times = sorted(ms for ms, status in rows)
            return {"route": route, "artifacts": size, "threads": threads, "commented_artifacts": commented, "page": page or None,
                    "concurrency": concurrency, "requests": samples, "cold_ms": round(cold, 2),
                    "p50_ms": round(statistics.median(times), 2), "p95_ms": round(times[math.ceil(0.95 * len(times)) - 1], 2),
                    "bytes": max(sizes), "errors": sum(status >= 400 for _, status in rows),
                    "requests_per_second": round(samples / seconds, 2)}
        app = create_app(folder, origin="https://benchmark.example.invalid")
        store = app.state.store
        u = store.user("benchmark@example.invalid", "Synthetic owner")
        html = '<meta name="nota-documento" content="synthetic"><p id="evidence">Synthetic capacity evidence for review.</p>'
        sha = hashlib.sha256(html.encode()).hexdigest()
        (store.files / (sha + ".html")).write_text(html)
        with store.db() as db:
            for i in range(size):
                aid = uuid.uuid4().hex
                vid = uuid.uuid4().hex
                now = 1700000000 + i
                db.execute(
                    "INSERT INTO artifacts(id,owner,title,space,document_id,updated,visibility) VALUES(?,?,?,?,?,?,?)",
                    (
                        aid,
                        u["id"],
                        "Synthetic " + str(i),
                        "Synthetic",
                        "fixture-" + str(i),
                        now,
                        "private",
                    ),
                )
                db.execute("INSERT INTO versions VALUES(?,?,?,?)", (vid, aid, sha, now))
                db.execute(
                    "INSERT INTO version_meta VALUES(?,?,?,?,?)",
                    (vid, "published", "Synthetic " + str(i), "Synthetic", "{}"),
                )
                db.execute(
                    "UPDATE artifacts SET current_version=? WHERE id=?", (vid, aid)
                )
                index_document(
                    db,
                    {
                        "id": aid,
                        "title": "Synthetic " + str(i),
                        "space": "Synthetic",
                        "current_version": vid,
                    },
                    html,
                )
        token = store.session(u["id"])

        def request(i):
            # Separate clients model independent readers; no real network or browser rendering.
            with TestClient(
                app,
                base_url="https://benchmark.example.invalid",
                headers={"Cookie": COOKIE + "=" + token},
            ) as c:
                start = time.perf_counter()
                if route == "render":
                    r = c.get("/api/artifacts/" + aid + "/render")
                else:
                    r = c.get(
                        "/api/artifacts",
                        params={
                            "q": "capacity" if i % 2 else "",
                            "limit": 60,
                            "view": "mine",
                        },
                    )
                return (time.perf_counter() - start) * 1000, r.status_code

        request(0)
        start = time.perf_counter()
        with ThreadPoolExecutor(max_workers=concurrency) as pool:
            rows = list(pool.map(request, range(samples)))
        seconds = time.perf_counter() - start
        times = sorted(ms for ms, status in rows)
        return {
            "route": route,
            "artifacts": size,
            "concurrency": concurrency,
            "requests": samples,
            "p50_ms": round(statistics.median(times), 2),
            "p95_ms": round(times[math.ceil(0.95 * len(times)) - 1], 2),
            "errors": sum(status >= 400 for _, status in rows),
            "requests_per_second": round(samples / seconds, 2),
        }


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--size", type=int, default=1000)
    p.add_argument("--samples", type=int, default=40)
    p.add_argument("--concurrency", type=int, nargs="+", default=[1, 4, 8])
    p.add_argument("--route", choices=["library", "render", "inbox"], default="library")
    p.add_argument("--threads", type=int, default=200)
    p.add_argument("--commented", type=int, default=70)
    p.add_argument("--page", type=int, default=0, help="inbox: ?limit= window (0 = whole inbox)")
    p.add_argument("--output", type=Path, required=True)
    a = p.parse_args()
    if (
        not 1 <= a.size <= 10000
        or not 2 <= a.samples <= 1000
        or not 1 <= a.commented <= min(a.size, 1000)
        or not 1 <= a.threads <= 5000
        or any(not 1 <= c <= 32 for c in a.concurrency)
    ):
        p.error("Use bounded synthetic inputs")
    result = {
        "scope": "Local ASGI TestClient; includes authorization, SQL and telemetry. No external network, browser, concurrent writes or production SLA.",
        "python": sys.version.split()[0],
        "at": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()),
        "results": [measure(a.size, c, a.samples, a.route, a.threads, a.commented, a.page) for c in a.concurrency],
    }
    a.output.write_text(json.dumps(result, indent=2) + "\n")
    print(json.dumps(result, indent=2))
