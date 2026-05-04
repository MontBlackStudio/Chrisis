#!/usr/bin/env python3
"""
Memory Search MVP for Chrisis Sprint 2.

- Reads JSONL conversation logs from ~/chrisis/logs/conversations/
- Builds a simple SQLite vector index using Ollama embeddings
- Searches memories semantically with cosine similarity

Model: nomic-embed-text:latest
"""

from __future__ import annotations

import json
import math
import sqlite3
import sys
from datetime import datetime
from pathlib import Path
from typing import Any

import requests


HOME = Path.home()
CHRISIS_ROOT = HOME / "chrisis"
LOGS_DIR = CHRISIS_ROOT / "logs" / "conversations"
MEMORY_DIR = CHRISIS_ROOT / "workspace" / "02_MEMORY"
DB_PATH = MEMORY_DIR / "memory_index.sqlite3"

OLLAMA_URL = "http://127.0.0.1:11434"
EMBED_MODEL = "nomic-embed-text:latest"


def ensure_db() -> None:
    MEMORY_DIR.mkdir(parents=True, exist_ok=True)

    with sqlite3.connect(DB_PATH) as conn:
        conn.execute(
            """
            CREATE TABLE IF NOT EXISTS memory_chunks (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                source_file TEXT NOT NULL,
                line_number INTEGER NOT NULL,
                timestamp TEXT,
                role TEXT,
                content TEXT NOT NULL,
                embedding TEXT NOT NULL,
                indexed_at TEXT NOT NULL,
                UNIQUE(source_file, line_number)
            )
            """
        )
        conn.commit()


def embed_text(text: str) -> list[float]:
    payload = {
        "model": EMBED_MODEL,
        "prompt": text,
    }

    response = requests.post(
        f"{OLLAMA_URL}/api/embeddings",
        json=payload,
        timeout=60,
    )
    response.raise_for_status()

    data = response.json()
    embedding = data.get("embedding")

    if not embedding:
        raise RuntimeError(f"No embedding returned by Ollama: {data}")

    return embedding


def cosine_similarity(a: list[float], b: list[float]) -> float:
    if not a or not b or len(a) != len(b):
        return 0.0

    dot = sum(x * y for x, y in zip(a, b))
    norm_a = math.sqrt(sum(x * x for x in a))
    norm_b = math.sqrt(sum(y * y for y in b))

    if norm_a == 0 or norm_b == 0:
        return 0.0

    return dot / (norm_a * norm_b)


def parse_jsonl_line(raw: str) -> dict[str, Any] | None:
    raw = raw.strip()
    if not raw:
        return None

    try:
        data = json.loads(raw)
    except json.JSONDecodeError:
        return None

    return data if isinstance(data, dict) else None


def extract_content(data: dict[str, Any]) -> tuple[str | None, str | None, str]:
    timestamp = (
        data.get("timestamp")
        or data.get("time")
        or data.get("created_at")
        or data.get("ts")
    )

    role = (
        data.get("role")
        or data.get("speaker")
        or data.get("author")
        or data.get("from")
    )

    content = (
        data.get("content")
        or data.get("message")
        or data.get("text")
        or data.get("response")
        or ""
    )

    if isinstance(content, list):
        content = " ".join(str(x) for x in content)

    return (
        str(timestamp) if timestamp else None,
        str(role) if role else None,
        str(content).strip(),
    )


def index_logs(limit_files: int | None = None) -> None:
    ensure_db()

    files = sorted(LOGS_DIR.glob("*.jsonl"))
    if limit_files:
        files = files[-limit_files:]

    indexed = 0
    skipped = 0

    with sqlite3.connect(DB_PATH) as conn:
        for file_path in files:
            with file_path.open("r", encoding="utf-8") as f:
                for line_number, raw in enumerate(f, start=1):
                    data = parse_jsonl_line(raw)
                    if not data:
                        skipped += 1
                        continue

                    timestamp, role, content = extract_content(data)

                    if len(content) < 20:
                        skipped += 1
                        continue

                    exists = conn.execute(
                        """
                        SELECT 1 FROM memory_chunks
                        WHERE source_file = ? AND line_number = ?
                        """,
                        (str(file_path), line_number),
                    ).fetchone()

                    if exists:
                        skipped += 1
                        continue

                    try:
                        embedding = embed_text(content)
                    except Exception as exc:
                        print(f"[warn] embedding failed {file_path}:{line_number}: {exc}")
                        skipped += 1
                        continue

                    conn.execute(
                        """
                        INSERT OR IGNORE INTO memory_chunks
                        (source_file, line_number, timestamp, role, content, embedding, indexed_at)
                        VALUES (?, ?, ?, ?, ?, ?, ?)
                        """,
                        (
                            str(file_path),
                            line_number,
                            timestamp,
                            role,
                            content,
                            json.dumps(embedding),
                            datetime.utcnow().isoformat(),
                        ),
                    )

                    indexed += 1

        conn.commit()

    print(f"[memory_search] indexed={indexed} skipped={skipped} db={DB_PATH}")


def search_memory(query: str, top_k: int = 5) -> list[dict[str, Any]]:
    ensure_db()

    query_embedding = embed_text(query)
    results: list[dict[str, Any]] = []

    with sqlite3.connect(DB_PATH) as conn:
        rows = conn.execute(
            """
            SELECT source_file, line_number, timestamp, role, content, embedding
            FROM memory_chunks
            """
        ).fetchall()

    for source_file, line_number, timestamp, role, content, embedding_raw in rows:
        try:
            embedding = json.loads(embedding_raw)
            score = cosine_similarity(query_embedding, embedding)
        except Exception:
            continue

        results.append(
            {
                "score": score,
                "source_file": source_file,
                "line_number": line_number,
                "timestamp": timestamp,
                "role": role,
                "content": content,
            }
        )

    results.sort(key=lambda item: item["score"], reverse=True)
    return results[:top_k]


def print_results(results: list[dict[str, Any]]) -> None:
    if not results:
        print("No memory results found.")
        return

    for i, item in enumerate(results, start=1):
        print("=" * 80)
        print(f"#{i} score={item['score']:.4f}")
        print(f"source={item['source_file']}:{item['line_number']}")
        if item.get("timestamp"):
            print(f"time={item['timestamp']}")
        if item.get("role"):
            print(f"role={item['role']}")
        print("-" * 80)
        print(item["content"][:1200])


def main() -> None:
    if len(sys.argv) < 2:
        print("Usage:")
        print("  python memory_search.py index")
        print("  python memory_search.py search 'your query'")
        raise SystemExit(1)

    command = sys.argv[1]

    if command == "index":
        index_logs()
        return

    if command == "search":
        query = " ".join(sys.argv[2:]).strip()
        if not query:
            print("Missing query.")
            raise SystemExit(1)

        results = search_memory(query)
        print_results(results)
        return

    print(f"Unknown command: {command}")
    raise SystemExit(1)


if __name__ == "__main__":
    main()
