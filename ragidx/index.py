"""Build and query a keyword index over a directory of plain-text notes."""

from __future__ import annotations

import hashlib
import math
import re
import sqlite3
from dataclasses import dataclass
from pathlib import Path

TOKEN_RE = re.compile(r"[a-z0-9]+")
STOPWORDS = frozenset(
    "a an and are as at be but by for from has if in into is it its of on or "
    "that the their then there these this to was were will with".split()
)
NOTE_SUFFIXES = frozenset({".md", ".markdown", ".rst", ".txt"})
MAX_BYTES = 512 * 1024
SNIPPET_CHARS = 180

SCHEMA = """
CREATE TABLE IF NOT EXISTS documents (
    id INTEGER PRIMARY KEY,
    path TEXT NOT NULL UNIQUE,
    title TEXT NOT NULL,
    digest TEXT NOT NULL,
    n_terms INTEGER NOT NULL,
    body TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS postings (
    term TEXT NOT NULL,
    doc_id INTEGER NOT NULL,
    tf INTEGER NOT NULL,
    PRIMARY KEY (term, doc_id)
) WITHOUT ROWID;
CREATE INDEX IF NOT EXISTS postings_by_doc ON postings(doc_id);
CREATE TABLE IF NOT EXISTS meta (
    key TEXT PRIMARY KEY,
    value TEXT NOT NULL
);
"""


@dataclass(frozen=True)
class BuildReport:
    added: int
    updated: int
    skipped: int
    removed: int

    def summary(self) -> str:
        return (
            f"added={self.added} updated={self.updated} "
            f"skipped={self.skipped} removed={self.removed}"
        )


@dataclass(frozen=True)
class Hit:
    path: str
    title: str
    score: float
    snippet: str

    def as_dict(self) -> dict:
        return {
            "path": self.path,
            "title": self.title,
            "score": round(self.score, 4),
            "snippet": self.snippet,
        }


def connect(db_path) -> sqlite3.Connection:
    conn = sqlite3.connect(str(db_path))
    conn.row_factory = sqlite3.Row
    conn.executescript(SCHEMA)
    return conn


def tokenize(text: str) -> list[str]:
    words = TOKEN_RE.findall(text.lower())
    return [word for word in words if len(word) > 1 and word not in STOPWORDS]


def note_title(path: Path, text: str) -> str:
    for line in text.splitlines():
        stripped = line.strip()
        if stripped.startswith("#"):
            heading = stripped.lstrip("#").strip()
            if heading:
                return heading[:120]
    return path.stem.replace("_", " ").replace("-", " ")[:120]


def read_note(path: Path):
    try:
        if path.stat().st_size > MAX_BYTES:
            return None
        return path.read_text(encoding="utf-8")
    except (OSError, UnicodeDecodeError):
        return None


def iter_notes(root):
    root = Path(root)
    for candidate in sorted(root.rglob("*")):
        if candidate.is_file() and candidate.suffix.lower() in NOTE_SUFFIXES:
            yield candidate


def digest(text: str) -> str:
    return hashlib.sha256(text.encode("utf-8")).hexdigest()


def snippet(text: str, terms) -> str:
    flat = " ".join(text.split())
    lowered = flat.lower()
    position = -1
    for term in terms:
        found = lowered.find(term)
        if found != -1 and (position == -1 or found < position):
            position = found
    if position == -1:
        return flat[:SNIPPET_CHARS]
    start = max(0, position - SNIPPET_CHARS // 3)
    return flat[start : start + SNIPPET_CHARS]


def build(root, db_path, rebuild: bool = False) -> BuildReport:
    root = Path(root)
    conn = connect(db_path)
    if rebuild:
        conn.execute("DELETE FROM postings")
        conn.execute("DELETE FROM documents")
        conn.commit()
    added = updated = skipped = 0
    seen = set()
    for path in iter_notes(root):
        text = read_note(path)
        if text is None:
            skipped += 1
            continue
        rel = path.relative_to(root).as_posix()
        seen.add(rel)
        fingerprint = digest(text)
        row = conn.execute(
            "SELECT id, digest FROM documents WHERE path = ?", (rel,)
        ).fetchone()
        if row is not None and row["digest"] == fingerprint:
            skipped += 1
            continue
        tokens = tokenize(text)
        counts: dict[str, int] = {}
        for token in tokens:
            counts[token] = counts.get(token, 0) + 1
        title = note_title(path, text)
        if row is None:
            cursor = conn.execute(
                "INSERT INTO documents(path, title, digest, n_terms, body)"
                " VALUES (?, ?, ?, ?, ?)",
                (rel, title, fingerprint, len(tokens), text),
            )
            doc_id = cursor.lastrowid
            added += 1
        else:
            doc_id = row["id"]
            conn.execute("DELETE FROM postings WHERE doc_id = ?", (doc_id,))
            conn.execute(
                "UPDATE documents SET title = ?, digest = ?, n_terms = ?, body = ?"
                " WHERE id = ?",
                (title, fingerprint, len(tokens), text, doc_id),
            )
            updated += 1
        conn.executemany(
            "INSERT OR REPLACE INTO postings(term, doc_id, tf) VALUES (?, ?, ?)",
            [(term, doc_id, tf) for term, tf in counts.items()],
        )
    removed = 0
    for row in conn.execute("SELECT id, path FROM documents").fetchall():
        if row["path"] not in seen:
            conn.execute("DELETE FROM postings WHERE doc_id = ?", (row["id"],))
            conn.execute("DELETE FROM documents WHERE id = ?", (row["id"],))
            removed += 1
    conn.execute(
        "INSERT OR REPLACE INTO meta(key, value) VALUES ('built_at', datetime('now'))"
    )
    conn.commit()
    conn.close()
    return BuildReport(added, updated, skipped, removed)


def search(db_path, query: str, limit: int = 5) -> list[Hit]:
    terms = tokenize(query)
    if not terms or limit < 1:
        return []
    conn = connect(db_path)
    total = conn.execute("SELECT COUNT(*) AS n FROM documents").fetchone()["n"]
    if total == 0:
        conn.close()
        return []
    scores: dict[int, float] = {}
    matched: dict[int, set[str]] = {}
    for term in sorted(set(terms)):
        rows = conn.execute(
            "SELECT doc_id, tf FROM postings WHERE term = ?", (term,)
        ).fetchall()
        if not rows:
            continue
        weight = math.log(1 + total / len(rows))
        for row in rows:
            doc_id = row["doc_id"]
            scores[doc_id] = scores.get(doc_id, 0.0) + (1 + math.log(row["tf"])) * weight
            matched.setdefault(doc_id, set()).add(term)
    hits = []
    for doc_id, score in scores.items():
        row = conn.execute(
            "SELECT path, title, body FROM documents WHERE id = ?", (doc_id,)
        ).fetchone()
        hits.append(
            Hit(
                path=row["path"],
                title=row["title"],
                score=score,
                snippet=snippet(row["body"], matched[doc_id]),
            )
        )
    conn.close()
    hits.sort(key=lambda hit: (-hit.score, hit.path))
    return hits[:limit]


def stats(db_path) -> dict:
    conn = connect(db_path)
    documents = conn.execute("SELECT COUNT(*) AS n FROM documents").fetchone()["n"]
    terms = conn.execute("SELECT COUNT(DISTINCT term) AS n FROM postings").fetchone()["n"]
    postings = conn.execute("SELECT COUNT(*) AS n FROM postings").fetchone()["n"]
    conn.close()
    return {"documents": documents, "terms": terms, "postings": postings}
