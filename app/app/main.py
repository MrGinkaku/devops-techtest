import logging
import os
import time
import uuid
from pathlib import Path

import psycopg
from fastapi import FastAPI, HTTPException, UploadFile
from fastapi.responses import HTMLResponse
from prometheus_fastapi_instrumentator import Instrumentator
from pydantic import BaseModel

logging.basicConfig(level=logging.INFO, format="%(asctime)s level=%(levelname)s msg=%(message)s")
log = logging.getLogger("notes")

DB_DSN = os.getenv("DATABASE_URL", "postgresql://notes:notes@db:5432/notes")
UPLOAD_DIR = Path(os.getenv("UPLOAD_DIR", "/data/uploads"))
MAX_UPLOAD = 2 * 1024 * 1024

app = FastAPI(title="Notes")
Instrumentator().instrument(app).expose(app, endpoint="/metrics")


class NoteIn(BaseModel):
    text: str


def conn():
    return psycopg.connect(DB_DSN, connect_timeout=3)


@app.on_event("startup")
def init_db():
    UPLOAD_DIR.mkdir(parents=True, exist_ok=True)
    for attempt in range(1, 21):
        try:
            with conn() as c:
                c.execute(
                    "CREATE TABLE IF NOT EXISTS notes ("
                    "id SERIAL PRIMARY KEY, text TEXT NOT NULL, "
                    "created_at TIMESTAMPTZ NOT NULL DEFAULT now())"
                )
            log.info("db ready attempt=%s", attempt)
            return
        except psycopg.OperationalError as e:
            log.warning("db not ready attempt=%s err=%s", attempt, e)
            time.sleep(2)
    log.error("db unavailable after retries")


@app.get("/healthz")
def healthz():
    return {"status": "ok"}


@app.get("/readyz")
def readyz():
    try:
        with conn() as c:
            c.execute("SELECT 1")
        return {"status": "ready"}
    except Exception as e:
        log.error("readyz failed err=%s", e)
        raise HTTPException(status_code=503, detail="db unavailable")


@app.get("/api/notes")
def list_notes():
    with conn() as c:
        rows = c.execute("SELECT id, text, created_at FROM notes ORDER BY id DESC LIMIT 50").fetchall()
    return [{"id": r[0], "text": r[1], "created_at": r[2].isoformat()} for r in rows]


@app.post("/api/notes", status_code=201)
def add_note(n: NoteIn):
    text = n.text.strip()
    if not text or len(text) > 500:
        raise HTTPException(status_code=422, detail="text must be 1-500 chars")
    with conn() as c:
        row = c.execute("INSERT INTO notes (text) VALUES (%s) RETURNING id", (text,)).fetchone()
    log.info("note created id=%s", row[0])
    return {"id": row[0]}


@app.post("/api/upload", status_code=201)
async def upload(file: UploadFile):
    data = await file.read(MAX_UPLOAD + 1)
    if len(data) > MAX_UPLOAD:
        raise HTTPException(status_code=413, detail="file too large (max 2MB)")
    name = f"{uuid.uuid4().hex}{Path(file.filename or '').suffix[:8]}"
    (UPLOAD_DIR / name).write_bytes(data)
    log.info("file uploaded name=%s size=%s", name, len(data))
    return {"stored_as": name, "size": len(data)}


PAGE = """<!doctype html><html><head><meta charset=utf-8><title>Notes</title>
<style>body{font-family:system-ui;max-width:640px;margin:40px auto;padding:0 16px}
li{margin:6px 0}input[type=text]{width:70%;padding:6px}button{padding:6px 12px}</style></head><body>
<h1>Notes</h1><p><small>FastAPI + PostgreSQL, berjalan dalam container</small></p>
<form onsubmit="add(event)"><input id=t type=text placeholder="Tulis catatan" maxlength=500 required>
<button>Tambah</button></form><ul id=l></ul>
<h3>Upload file (disimpan di volume, ikut backup)</h3>
<form onsubmit="up(event)"><input id=f type=file required><button>Upload</button></form><p id=m></p>
<script>
async function load(){const r=await fetch('/api/notes');const d=await r.json();
l.innerHTML=d.map(n=>'<li></li>').join('');[...l.children].forEach((e,i)=>e.textContent=d[i].text+' ('+d[i].created_at+')')}
async function add(e){e.preventDefault();await fetch('/api/notes',{method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify({text:t.value})});t.value='';load()}
async function up(e){e.preventDefault();const fd=new FormData();fd.append('file',f.files[0]);const r=await fetch('/api/upload',{method:'POST',body:fd});m.textContent=r.ok?'Upload OK':'Upload gagal'}
load()</script></body></html>"""


@app.get("/", response_class=HTMLResponse)
def index():
    return PAGE
