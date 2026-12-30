import json, sqlite3, time, uuid
from contextlib import contextmanager
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
RUNTIME = ROOT / "runtime"
RUNTIME.mkdir(exist_ok=True)
DB = RUNTIME / "studio.sqlite3"


@contextmanager
def connection():
    c = sqlite3.connect(DB, timeout=30)
    c.row_factory = sqlite3.Row
    c.execute("PRAGMA journal_mode=WAL")
    c.execute("PRAGMA busy_timeout=30000")
    try:
        with c:
            yield c
    finally:
        c.close()


def initialize():
    with connection() as c:
        c.execute(
            "CREATE TABLE IF NOT EXISTS jobs (id TEXT PRIMARY KEY, request_key TEXT UNIQUE, state TEXT, step TEXT, payload TEXT, result TEXT, error TEXT, created REAL, updated REAL)"
        )
        c.execute(
            "CREATE TABLE IF NOT EXISTS projects (id TEXT PRIMARY KEY, name TEXT, snapshot TEXT, updated REAL)"
        )
        c.execute(
            "CREATE TABLE IF NOT EXISTS events (id INTEGER PRIMARY KEY, project_id TEXT, kind TEXT, details TEXT, created REAL)"
        )
        c.execute(
            "UPDATE jobs SET state='failed',error='Máy chủ khởi động lại khi đang xử lý. Tạo lại tác vụ; kết quả đã lưu vẫn còn.',updated=? WHERE state='running'",
            (time.time(),),
        )


def row_dict(row):
    if not row:
        return None
    d = dict(row)
    for k in ["payload", "result", "snapshot", "details"]:
        if d.get(k):
            d[k] = json.loads(d[k])
    return d


def job_create(payload, request_key):
    with connection() as c:
        existing = c.execute("SELECT * FROM jobs WHERE request_key=?", (request_key,)).fetchone()
        if existing:
            return row_dict(existing)
        count = c.execute(
            "SELECT count(*) FROM jobs WHERE state IN ('queued','running')"
        ).fetchone()[0]
        if count >= 8:
            raise ValueError("Hàng đợi đang đầy (8 tác vụ). Vui lòng đợi tác vụ hiện tại.")
        jid = uuid.uuid4().hex[:16]
        now = time.time()
        c.execute(
            "INSERT INTO jobs VALUES (?,?,?,?,?,?,?,?,?)",
            (
                jid,
                request_key,
                "queued",
                "Đang chờ xử lý",
                json.dumps(payload, ensure_ascii=False),
                None,
                None,
                now,
                now,
            ),
        )
    return job_get(jid)


def job_get(jid):
    with connection() as c:
        return row_dict(c.execute("SELECT * FROM jobs WHERE id=?", (jid,)).fetchone())


def job_update(jid, state=None, step=None, result=None, error=None):
    with connection() as c:
        for key, value in [
            ("state", state),
            ("step", step),
            ("result", json.dumps(result, ensure_ascii=False) if result is not None else None),
            ("error", error),
        ]:
            if value is not None:
                c.execute(
                    f"UPDATE jobs SET {key}=?,updated=? WHERE id=?", (value, time.time(), jid)
                )


def next_job():
    with connection() as c:
        return row_dict(
            c.execute("SELECT * FROM jobs WHERE state='queued' ORDER BY created LIMIT 1").fetchone()
        )


def save_project(project, kind="render", details=None):
    pid = project["id"]
    out = RUNTIME / "projects" / pid
    out.mkdir(parents=True, exist_ok=True)
    snapshot = json.dumps(project, ensure_ascii=False, indent=2)
    (out / f'revision-{project["revision"]:03d}.json').write_text(snapshot, encoding="utf-8")
    with connection() as c:
        c.execute(
            "INSERT OR REPLACE INTO projects VALUES (?,?,?,?)",
            (pid, project["book"]["subtitle"], snapshot, time.time()),
        )
        c.execute(
            "INSERT INTO events (project_id,kind,details,created) VALUES (?,?,?,?)",
            (pid, kind, json.dumps(details or {}, ensure_ascii=False), time.time()),
        )
    return project


def project_get(pid):
    with connection() as c:
        row = c.execute("SELECT snapshot FROM projects WHERE id=?", (pid,)).fetchone()
        return json.loads(row[0]) if row else None


def projects_list():
    with connection() as c:
        return [
            json.loads(r[0])
            for r in c.execute("SELECT snapshot FROM projects ORDER BY updated DESC")
        ]


def events(pid):
    with connection() as c:
        return [
            row_dict(r)
            for r in c.execute("SELECT * FROM events WHERE project_id=? ORDER BY id", (pid,))
        ]
