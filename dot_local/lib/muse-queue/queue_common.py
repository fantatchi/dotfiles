"""Shared filesystem protocol for muse-submit and muse-queue-tick."""
import json
import os
import re
import tempfile
from datetime import datetime, timezone
from pathlib import Path

HOME = Path.home()
QUEUE = Path(os.environ.get("MUSE_QUEUE_HOME") or HOME / "muse-queue").expanduser()
AGENTS = {"claude", "codex", "agy"}
PROJECT = re.compile(r"[A-Za-z0-9_][A-Za-z0-9._-]*")
JOB_ID = re.compile(r"[0-9]{8}T[0-9]{6}-[a-z0-9]{4}")


def now():
    return datetime.now(timezone.utc)


def timestamp(value):
    result = datetime.fromisoformat(value)
    if result.tzinfo is None:
        raise ValueError("timestamp must include a timezone")
    return result


def atomic_text(path, content, *, exclusive=False):
    with tempfile.NamedTemporaryFile(mode="w", encoding="utf-8", dir=path.parent,
                                     delete=False) as stream:
        temporary = Path(stream.name)
        try:
            stream.write(content)
            stream.flush()
            if exclusive:
                os.link(temporary, path)
            else:
                temporary.replace(path)
        finally:
            temporary.unlink(missing_ok=True)


def write_json(path, data):
    atomic_text(path, json.dumps(data, ensure_ascii=False) + "\n")


def audit(job, status, **details):
    event = {key: job.get(key) for key in ("id", "project", "agent", "from")}
    event.update(ts=now().isoformat(), status=status, **details)
    line = (json.dumps(event, ensure_ascii=False) + "\n").encode()
    fd = os.open(QUEUE / "audit.jsonl", os.O_WRONLY | os.O_APPEND | os.O_CREAT, 0o600)
    try:
        os.write(fd, line)
    finally:
        os.close(fd)


def overview():
    for state in ("inbox", "running"):
        files = sorted((QUEUE / state).glob("*.json"))
        print(f"{state}: {len(files)}")
        for path in files:
            print(f"  {path.stem}")
    print("recent results:")
    results = []
    for path in (QUEUE / "results").glob("*.json"):
        try:
            results.append((path.stat().st_mtime, path))
        except FileNotFoundError:
            continue
    for _, path in sorted(results, reverse=True)[:5]:
        try:
            result = json.loads(path.read_text(encoding="utf-8"))
            print(f"  {path.stem} {result['status']}")
        except (OSError, ValueError, KeyError, TypeError):
            continue



if __name__ == "__main__" and QUEUE.is_dir():
    print("\n== queue ==")
    overview()
