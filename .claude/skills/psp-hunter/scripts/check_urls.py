#!/usr/bin/env python3
"""Reachability checker for URLs stored in psp-hunter config YAML files.

Every key ending in `_url` (string value) is checked once, politely (robots.txt
honoured, one request per URL, per-host delay, identifying User-Agent). Results are
written next to the URL as `<key>_status` / `<key>_http`, plus `last_verified` on the
containing dict. Dicts holding a `register_url` also get `status` (= its status).

`<key>_manual_status` (set by a human after re-checking with WebFetch / Browser pane) is kept
instead of the script's result; the script's own result is stored as `<key>_auto_status`.

Statuses
  reachable          HTTP 2xx/3xx
  blocked_automated  server answered 401/403/429 to a script - retry with a real browser
                     (WebFetch / Browser pane) before deciding; do NOT bypass the block
  unreachable        DNS/TLS/timeout/404/5xx etc.  (never "fixed" by inventing a URL)
  skipped_robots     robots.txt disallows automated fetching

Usage:
  python check_urls.py config/regulators.yaml            # report only
  python check_urls.py config/regulators.yaml --update   # write statuses back
"""
from __future__ import annotations

import argparse
import json
import ssl
import sys
import threading
import time
import urllib.error
import urllib.parse
import urllib.request
import urllib.robotparser
from collections import defaultdict
from concurrent.futures import ThreadPoolExecutor
from datetime import date
from pathlib import Path

import yaml

if hasattr(sys.stdout, "reconfigure"):
    sys.stdout.reconfigure(encoding="utf-8", errors="replace")

UA = "psp-hunter-url-check/1.0 (reachability check of public landing pages)"
TIMEOUT = 20
HOST_DELAY = 1.0
_robots: dict[str, urllib.robotparser.RobotFileParser | None] = {}
_robots_lock = threading.Lock()


def _robots_ok(url: str) -> bool:
    p = urllib.parse.urlparse(url)
    base = f"{p.scheme}://{p.netloc}"
    with _robots_lock:
        if base not in _robots:
            rp = urllib.robotparser.RobotFileParser()
            try:
                req = urllib.request.Request(base + "/robots.txt", headers={"User-Agent": UA})
                with urllib.request.urlopen(req, timeout=TIMEOUT) as r:
                    rp.parse(r.read().decode("utf-8", "replace").splitlines())
                _robots[base] = rp
            except Exception:
                _robots[base] = None  # no/unreadable robots.txt -> no restriction
        rp = _robots[base]
    return True if rp is None else rp.can_fetch(UA, url)


def check(url: str) -> dict:
    if not _robots_ok(url):
        return {"status": "skipped_robots", "http": None, "note": "robots.txt disallows"}
    req = urllib.request.Request(url, headers={"User-Agent": UA, "Accept": "text/html,*/*"})
    try:
        with urllib.request.urlopen(req, timeout=TIMEOUT) as r:
            return {"status": "reachable", "http": r.status, "final_url": r.geturl(), "note": ""}
    except urllib.error.HTTPError as e:
        if e.code in (401, 403, 429):
            return {"status": "blocked_automated", "http": e.code, "note": "server refused automated request"}
        return {"status": "unreachable", "http": e.code, "note": f"HTTP {e.code}"}
    except ssl.SSLError as e:
        return {"status": "unreachable", "http": None, "note": f"TLS error: {e}"}
    except Exception as e:  # DNS, timeout, reset ...
        return {"status": "unreachable", "http": None, "note": f"{type(e).__name__}: {e}"}


def walk(node, path=()):
    """Yield (container_dict, key, url, path) for every *_url string."""
    if isinstance(node, dict):
        for k, v in list(node.items()):
            if isinstance(v, str) and k.endswith("_url") and v.startswith("http"):
                yield node, k, v, path + (k,)
            else:
                yield from walk(v, path + (k,))
    elif isinstance(node, list):
        for i, v in enumerate(node):
            yield from walk(v, path + (i,))


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("config")
    ap.add_argument("--update", action="store_true")
    ap.add_argument("--json-out")
    args = ap.parse_args()

    cfg_path = Path(args.config)
    text = cfg_path.read_text(encoding="utf-8")
    header = "".join(l for l in text.splitlines(True) if l.startswith("#"))
    data = yaml.safe_load(text)

    items = [i for i in walk(data) if not i[1].endswith("_status")]
    by_host = defaultdict(list)
    for it in items:
        by_host[urllib.parse.urlparse(it[2]).netloc].append(it)

    results: dict[str, dict] = {}

    def run_host(host_items):
        for _, _, url, _ in host_items:
            if url not in results:
                results[url] = check(url)
                time.sleep(HOST_DELAY)

    with ThreadPoolExecutor(max_workers=6) as ex:
        list(ex.map(run_host, by_host.values()))

    today = date.today().isoformat()
    report = []
    for container, key, url, path in items:
        r = results[url]
        report.append({"path": "/".join(map(str, path)), "url": url, **r})
        if args.update:
            manual = container.get(f"{key}_manual_status")
            final = manual or r["status"]
            container[f"{key}_status"] = final
            container[f"{key}_http"] = r["http"]
            if manual and manual != r["status"]:
                container[f"{key}_auto_status"] = r["status"]   # what the script itself saw
            container["last_verified"] = today
            if key == "register_url":
                container["status"] = final

    for row in report:
        print(f"{row['status']:<18} {str(row['http']):<5} {row['url']}  [{row['path']}] {row['note']}")
    if args.json_out:
        Path(args.json_out).write_text(json.dumps(report, indent=2), encoding="utf-8")
    if args.update:
        body = yaml.safe_dump(data, sort_keys=False, allow_unicode=True, width=100)
        cfg_path.write_text((header + "\n" if header else "") + body, encoding="utf-8")
        print(f"\nUpdated {cfg_path}")
    bad = [r for r in report if r["status"] != "reachable"]
    print(f"\n{len(report)} URLs checked; {len(bad)} not cleanly reachable")
    return 0


if __name__ == "__main__":
    sys.exit(main())
