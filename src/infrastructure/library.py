"""SQLite is the authority for session, publication and revocation.

Files and vector indexes are materialized resources. Retire them through an
outbox in the same transaction that removes the last readable reference.
"""

import hashlib
import json
import secrets
import shutil
import sqlite3
import time
import uuid
from collections.abc import Iterator
from contextlib import contextmanager
from dataclasses import asdict, dataclass
from pathlib import Path

from src.domain import Chunk, Extraction, Region


class Missing(LookupError):
    """Missing and unauthorized resources have identical behavior."""


class Busy(RuntimeError):
    pass


@dataclass(frozen=True)
class Job:
    workspace: str
    document: str
    version: str
    name: str
    attempts: int


_SCHEMA = """
CREATE TABLE IF NOT EXISTS sessions (
    id TEXT PRIMARY KEY, expires REAL NOT NULL
);
CREATE TABLE IF NOT EXISTS documents (
    id TEXT PRIMARY KEY, owner TEXT NOT NULL REFERENCES sessions ON DELETE CASCADE,
    active TEXT, latest TEXT NOT NULL
);
CREATE INDEX IF NOT EXISTS by_owner ON documents(owner);
CREATE TABLE IF NOT EXISTS versions (
    id TEXT PRIMARY KEY, doc TEXT NOT NULL REFERENCES documents ON DELETE CASCADE,
    name TEXT NOT NULL, status TEXT NOT NULL, created REAL NOT NULL,
    attempts INTEGER DEFAULT 0, pages INTEGER DEFAULT 0, chunks INTEGER DEFAULT 0,
    warnings TEXT DEFAULT '[]', ocr_pages TEXT DEFAULT '[]', error TEXT,
    indexed_by TEXT DEFAULT ''
);
CREATE TABLE IF NOT EXISTS passages (
    version TEXT REFERENCES versions ON DELETE CASCADE, pos INTEGER,
    id TEXT UNIQUE NOT NULL, text TEXT NOT NULL, heading TEXT, kind TEXT, regions TEXT,
    PRIMARY KEY (version, pos)
);
CREATE TABLE IF NOT EXISTS garbage (
    owner TEXT, version TEXT PRIMARY KEY, indexed_by TEXT NOT NULL, retries INTEGER DEFAULT 0
);
PRAGMA user_version=1;
"""


def _digest(token: str) -> str:
    return hashlib.sha256(token.encode()).hexdigest()


class Library:
    def __init__(self, root: Path, max_documents: int = 20):
        self.max_documents = max_documents
        self.files = root / "pdf"
        self.files.mkdir(parents=True, exist_ok=True, mode=0o700)
        self.path = root / "library.sqlite"
        with self.db() as conn:
            conn.commit()
            conn.execute("PRAGMA journal_mode=WAL")
            if conn.execute("PRAGMA user_version").fetchone()[0] > 1:
                raise RuntimeError("Incompatible workspace database version")
            conn.executescript(_SCHEMA)

    @contextmanager
    def db(self, write: bool = False) -> Iterator[sqlite3.Connection]:
        db = sqlite3.connect(self.path, timeout=10)
        db.row_factory = sqlite3.Row
        try:
            db.execute("PRAGMA foreign_keys=ON")
            db.execute("PRAGMA secure_delete=ON")
            if write:
                db.execute("BEGIN IMMEDIATE")
            else:
                db.execute("BEGIN")
            yield db
            db.commit()
        finally:
            db.close()

    def file(self, version: str) -> Path:
        return self.files / f"{uuid.UUID(version)}.pdf"

    def issue(self, hours: int) -> str:
        token = secrets.token_urlsafe(32)
        with self.db(True) as db:
            db.execute(
                "INSERT INTO sessions VALUES(?,?)", (_digest(token), time.time() + 3600 * hours)
            )
        return token

    def authenticate(self, token: str) -> str:
        owner = _digest(token)
        with self.db() as db:
            if not db.execute(
                "SELECT 1 FROM sessions WHERE id=? AND expires>?", (owner, time.time())
            ).fetchone():
                raise Missing
        return owner

    def enqueue(self, owner: str, version: str, name: str, replace: str | None = None) -> str:
        if not self.file(version).is_file():
            raise Missing
        with self.db(True) as db:
            if not db.execute(
                "SELECT 1 FROM sessions WHERE id=? AND expires>?", (owner, time.time())
            ).fetchone():
                raise Missing
            if replace:
                row = db.execute(
                    "SELECT active,latest FROM documents WHERE owner=? AND id=?", (owner, replace)
                ).fetchone()
                if not row:
                    raise Missing
                if row["latest"] != row["active"]:
                    status = db.execute(
                        "SELECT status FROM versions WHERE id=?", (row["latest"],)
                    ).fetchone()[0]
                    if status != "failed":
                        raise Busy("Tệp đang được xử lý.")
                    db.execute("DELETE FROM versions WHERE id=?", (row["latest"],))
                doc = replace
                db.execute("UPDATE documents SET latest=? WHERE id=?", (version, doc))
            else:
                if (
                    db.execute("SELECT count(*) FROM documents WHERE owner=?", (owner,)).fetchone()[
                        0
                    ]
                    >= self.max_documents
                ):
                    raise Busy("Đã đạt giới hạn số tài liệu của phiên.")
                doc = str(uuid.uuid4())
                db.execute("INSERT INTO documents VALUES(?,?,NULL,?)", (doc, owner, version))
            db.execute(
                "INSERT INTO versions(id,doc,name,status,created) VALUES(?,?,?,'queued',?)",
                (version, doc, name, time.time()),
            )
        return doc

    def documents(self, owner: str) -> list[dict]:
        with self.db() as db:
            rows = db.execute(
                """
            SELECT d.id, v.name,v.id AS version,v.status,v.pages,v.chunks,v.ocr_pages,
                   v.warnings,v.error,l.error AS last_error
            FROM documents d JOIN versions l ON d.latest=l.id JOIN versions v ON
            v.id=CASE WHEN l.status='failed' AND d.active IS NOT NULL THEN d.active ELSE d.latest END
            WHERE d.owner=? ORDER BY l.created DESC""",
                (owner,),
            ).fetchall()
        result = []
        for row in rows:
            doc = dict(row)
            doc["warnings"] = json.loads(doc["warnings"])
            doc["ocr_pages"] = json.loads(doc["ocr_pages"])
            last = doc.pop("last_error")
            if last and not doc["error"]:
                doc["warnings"].append(f"Thay tệp thất bại. Vẫn dùng bản trước. {last}")
                doc["status"] = "partial"
            result.append(doc)
        return result

    def recover(self) -> None:
        """Called once by the exclusive worker on boot."""
        with self.db(True) as db:
            db.execute("UPDATE versions SET status='queued' WHERE status='processing'")
            known = {
                r[0]
                for r in db.execute("SELECT id FROM versions UNION SELECT version FROM garbage")
            }
        for path in self.files.glob("*.pdf"):
            try:
                identifier = uuid.UUID(path.stem)
            except ValueError:
                continue
            if identifier.version == 4 and str(identifier) == path.stem and path.stem not in known:
                path.unlink(missing_ok=True)
        for path in self.files.glob(".vegrag-parse-*"):
            if path.is_dir() and not path.is_symlink():
                shutil.rmtree(path)

    def claim(self, profile: str) -> Job | None:
        with self.db(True) as db:
            row = db.execute("""SELECT d.owner,d.id,v.id,v.name,v.attempts FROM documents d
              JOIN versions v ON d.latest=v.id WHERE v.status='queued' ORDER BY v.created LIMIT 1""").fetchone()
            if not row:
                return None
            db.execute(
                "UPDATE versions SET status='processing',attempts=attempts+1,indexed_by=? WHERE id=?",
                (profile, row[2]),
            )
            return Job(row[0], row[1], row[2], row[3], row[4] + 1)

    @staticmethod
    def _retire(db: sqlite3.Connection, owner: str, version: str) -> None:
        db.execute(
            """INSERT OR IGNORE INTO garbage(owner,version,indexed_by)
                    SELECT ?,id,indexed_by FROM versions WHERE id=?""",
            (owner, version),
        )

    def fail(self, job: Job, message: str, retry: bool = False) -> None:
        with self.db(True) as db:
            if not retry:
                self._retire(db, job.workspace, job.version)
            db.execute(
                "UPDATE versions SET status=?,error=? WHERE id=? AND status='processing'",
                ("queued" if retry else "failed", None if retry else message, job.version),
            )

    def publish(self, job: Job, extracted: Extraction, chunks: list[Chunk]) -> None:
        if not chunks or len(chunks) != len(extracted.passages):
            raise ValueError("Không có đủ nội dung để lập chỉ mục.")
        with self.db(True) as db:
            row = db.execute(
                """SELECT active FROM documents WHERE owner=? AND id=? AND latest=?""",
                (job.workspace, job.document, job.version),
            ).fetchone()
            if not row:
                raise Missing
            db.executemany(
                "INSERT INTO passages VALUES(?,?,?,?,?,?,?)",
                (
                    (
                        job.version,
                        i,
                        c.id,
                        c.text,
                        c.heading,
                        c.kind,
                        json.dumps([asdict(r) for r in c.regions], ensure_ascii=False),
                    )
                    for i, c in enumerate(chunks)
                ),
            )
            db.execute(
                "UPDATE versions SET status=?,pages=?,chunks=?,warnings=?,ocr_pages=?,error=NULL WHERE id=?",
                (
                    "partial" if extracted.warnings else "ready",
                    extracted.pages,
                    len(chunks),
                    json.dumps(extracted.warnings),
                    json.dumps(extracted.ocr_pages),
                    job.version,
                ),
            )
            db.execute("UPDATE documents SET active=? WHERE id=?", (job.version, job.document))
            if row["active"]:
                self._retire(db, job.workspace, row["active"])
                db.execute("DELETE FROM versions WHERE id=?", (row["active"],))

    def snapshot(self, owner: str, ids: list[str]) -> dict[str, str]:
        if not ids:
            raise Missing
        with self.db() as db:
            rows = db.execute(
                """SELECT d.id,d.active FROM documents d JOIN sessions s ON s.id=d.owner
                WHERE d.owner=? AND s.expires>? AND d.active IS NOT NULL""",
                (owner, time.time()),
            ).fetchall()
        versions = dict(rows)
        if not set(ids) <= versions.keys():
            raise Missing
        return {i: versions[i] for i in sorted(set(ids))}

    def chunks(self, owner: str, versions: dict[str, str]) -> list[Chunk]:
        result: list[Chunk] = []
        with self.db() as db:
            for doc, version in versions.items():
                rows = db.execute(
                    """SELECT p.*,v.name FROM passages p JOIN versions v ON v.id=p.version
                JOIN documents d ON d.active=v.id WHERE d.owner=? AND d.id=? AND v.id=? ORDER BY pos""",
                    (owner, doc, version),
                ).fetchall()
                if not rows:
                    raise Missing
                result.extend(
                    Chunk(
                        r["id"],
                        doc,
                        version,
                        r["name"],
                        r["pos"],
                        r["text"],
                        tuple(
                            Region(x["page"], tuple(x["rect"]), x["ocr"], x["label"])
                            for x in json.loads(r["regions"])
                        ),
                        r["heading"],
                        r["kind"],
                    )
                    for r in rows
                )
        return result

    def revoke(self, owner: str, document: str | None = None) -> list[str]:
        with self.db(True) as db:
            rows = db.execute(
                """SELECT v.id FROM versions v JOIN documents d ON d.id=v.doc
                            WHERE d.owner=? AND (? IS NULL OR d.id=?)""",
                (owner, document, document),
            ).fetchall()
            if document and not rows:
                raise Missing
            for row in rows:
                self._retire(db, owner, row[0])
            if document:
                db.execute("DELETE FROM documents WHERE id=? AND owner=?", (document, owner))
            else:
                db.execute("DELETE FROM sessions WHERE id=?", (owner,))
            return [r[0] for r in rows]

    def expire(self) -> None:
        with self.db() as db:
            owners = db.execute(
                "SELECT id FROM sessions WHERE expires<=?", (time.time(),)
            ).fetchall()
        for row in owners:
            self.revoke(row[0])

    def pending(self) -> list[tuple[str, str, str]]:
        with self.db() as db:
            return [
                (r[0], r[1], r[2])
                for r in db.execute("SELECT owner,version,indexed_by FROM garbage ORDER BY retries")
            ]

    def collected(self, version: str, success: bool) -> None:
        with self.db(True) as db:
            sql = (
                "DELETE FROM garbage WHERE version=?"
                if success
                else "UPDATE garbage SET retries=retries+1 WHERE version=?"
            )
            db.execute(sql, (version,))

    def bind(self, profile: str) -> None:
        """Different vector schemas need a fresh workspace or an explicit re-import."""
        with self.db(True) as db:
            if db.execute(
                """SELECT 1 FROM (
                    SELECT indexed_by FROM versions
                    UNION ALL SELECT indexed_by FROM garbage
                ) WHERE indexed_by NOT IN ('',?) LIMIT 1""",
                (profile,),
            ).fetchone():
                raise RuntimeError(
                    "Index settings changed. Use a new VEGRAG_DATA_DIR and re-import your PDFs."
                )
