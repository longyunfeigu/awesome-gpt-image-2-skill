"""Fast check whether upstream source repos have new commits.

Used by the skill at startup to decide if a resync is needed.
Compares local HEAD with remote HEAD via `git ls-remote` (no object fetch — fast).

Output: JSON to stdout with per-source status.
Exit code: 1 if any source is stale (skill should trigger resync), 0 otherwise.

Caches results for --ttl seconds (default 3600 = 1h) to avoid redundant network calls.
Pass --force to bypass the cache.
"""
from __future__ import annotations

import argparse
import json
import subprocess
import sys
import time
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent))
from sync_cases import SOURCES


CACHE_FILE = Path.home() / ".cache/gpt-image-prompt-lib/check_state.json"


def local_head(path: Path) -> str | None:
    try:
        r = subprocess.run(
            ["git", "-C", str(path), "rev-parse", "HEAD"],
            capture_output=True, text=True, check=True,
        )
        return r.stdout.strip()
    except (subprocess.CalledProcessError, FileNotFoundError):
        return None


def remote_head(path: Path, timeout: float = 15.0) -> str | None:
    try:
        r = subprocess.run(
            ["git", "-C", str(path), "ls-remote", "origin", "HEAD"],
            capture_output=True, text=True, timeout=timeout, check=True,
        )
        first_line = r.stdout.strip().split("\n")[0]
        return first_line.split("\t")[0] if "\t" in first_line else None
    except (subprocess.CalledProcessError, subprocess.TimeoutExpired, FileNotFoundError):
        return None


def _check_one(src) -> tuple[str, dict]:
    if not src.path.exists():
        return src.name, {"status": "missing", "path": str(src.path)}
    local = local_head(src.path)
    remote = remote_head(src.path)
    if local is None:
        return src.name, {"status": "error", "reason": "local HEAD unreadable"}
    if remote is None:
        return src.name, {"status": "offline", "local": local}
    return src.name, {
        "status": "stale" if local != remote else "fresh",
        "local": local,
        "remote": remote,
    }


def check_sources() -> dict:
    """Check all sources in parallel (I/O bound on git ls-remote)."""
    results = {}
    with ThreadPoolExecutor(max_workers=max(1, len(SOURCES))) as exe:
        for name, r in exe.map(_check_one, SOURCES):
            results[name] = r
    return results


def any_stale(results: dict) -> bool:
    return any(r.get("status") == "stale" for r in results.values())


def main():
    p = argparse.ArgumentParser(description="Check upstream repos for new commits.")
    p.add_argument("--force", action="store_true", help="Bypass cache")
    p.add_argument("--ttl", type=int, default=3600, help="Cache TTL in seconds (default 3600)")
    args = p.parse_args()

    # Cache hit path
    if not args.force and CACHE_FILE.exists():
        age = time.time() - CACHE_FILE.stat().st_mtime
        if age < args.ttl:
            cached = json.loads(CACHE_FILE.read_text())
            cached["_meta"] = {"cached": True, "age_seconds": int(age)}
            print(json.dumps(cached, indent=2, ensure_ascii=False))
            sys.exit(1 if any_stale(cached) else 0)

    # Live check
    results = check_sources()
    results["_meta"] = {"cached": False, "checked_at": int(time.time())}

    CACHE_FILE.parent.mkdir(parents=True, exist_ok=True)
    CACHE_FILE.write_text(json.dumps(results, indent=2, ensure_ascii=False))

    print(json.dumps(results, indent=2, ensure_ascii=False))
    sys.exit(1 if any_stale(results) else 0)


if __name__ == "__main__":
    main()
