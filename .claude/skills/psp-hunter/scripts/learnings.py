#!/usr/bin/env python3
"""Controlled, two-layer feedback loop for psp-hunter (rules and layers: learning_store.py).

  proposed -> (user approves once) -> approved -> applied automatically to EVERY later run where it is relevant   |   retired
  * global   learnings (techniques) apply to any market;  pattern learnings apply to markets sharing the listed traits;
    regional learnings apply only to their market / payment method.
  * Transferable learnings must be written as techniques (no country or payment-method names); the example that produced them goes in --origin.
  * Agent instruction files are never edited by this script - only data is. Drift is bounded by user approval, a length cap,
    duplicate rejection, per-layer caps per brief and per scope, and expiry of unconfirmed entries (~18 months).

Usage:
  learnings.py add --type search_strategy --scope global --lesson "..." [--origin "learned in ..."] [--agent local|cross_border|both] [--evidence URL] [--run-id ID]
  learnings.py add --type terminology --scope pattern --applies-when language_need:required,language_family:zh --lesson "..."
  learnings.py add --type source --scope regional --market HK --channel OCTOPUS --lesson "..."
  learnings.py import <run_dir>            # capture the agents' suggestions from a run as proposed learnings (auto-classified)
  learnings.py reclassify L-0007 [--scope ...] [--lesson ...] [--applies-when ...] [--origin ...] [--market ... --channel ...]
  learnings.py list [--status proposed|approved|retired] [--scope global|pattern|regional]
  learnings.py approve L-0001 [...]   |   retire L-0003 [--reason "..."]   |   confirm L-0001
  learnings.py brief --markets HK,SA --channels OCTOPUS --agent local|cross_border [--run <run_dir>]   # text injected into an agent prompt
"""
from __future__ import annotations

import argparse
import json
import sys
from datetime import date
from pathlib import Path

import learning_store as ls
from present import human_learning


def _entry(a) -> dict:
    return {"id": None, "status": "proposed", "type": a.type, "scope": a.scope, "applies_when": [t for t in (a.applies_when or "").split(",") if t.strip()] or None,
            "lesson": a.lesson.strip(), "origin": a.origin, "market": a.market, "channel": a.channel, "agent": a.agent,
            "evidence": a.evidence, "run_id": a.run_id, "added": date.today().isoformat(), "approved": None, "last_confirmed": None}


def add_entry(entries: list[dict], e: dict) -> str:
    errs = ls.check_entry(e)
    if errs:
        raise SystemExit("Not added:\n  - " + "\n  - ".join(errs))
    if any(ls.norm(x["lesson"]) == ls.norm(e["lesson"]) and x["status"] != "retired" for x in entries):
        raise SystemExit("Duplicate of an existing learning - not added.")
    e["id"] = ls.next_id(entries)
    entries.append(e)
    return e["id"]


def cmd_add(a) -> int:
    entries = ls.load()
    lid = add_entry(entries, _entry(a))
    ls.save(entries)
    print(f"{lid} added as PROPOSED ({a.scope}); not used by agents until approved.")
    return 0


def cmd_reclassify(a) -> int:
    entries = ls.load()
    e = ls.by_id(entries, a.id)
    if e["status"] == "retired":
        raise SystemExit("Retired learnings cannot be reclassified.")
    for k in ("scope", "lesson", "origin", "market", "channel", "type", "agent"):
        if getattr(a, k) is not None:
            e[k] = getattr(a, k).strip()
    if a.applies_when is not None:
        e["applies_when"] = [t for t in a.applies_when.split(",") if t.strip()] or None
    errs = ls.check_entry(e)
    if errs:
        raise SystemExit("Not changed:\n  - " + "\n  - ".join(errs))
    ls.save(entries)
    print(f"{a.id} updated ({e['scope']}).")
    return 0


def _heuristic_scope(sug: dict, meta: dict) -> dict:
    """Fallback classification for an agent suggestion that carries no scope."""
    base = {"type": sug.get("type", "search_strategy"), "lesson": (sug.get("lesson") or "").strip(), "origin": sug.get("origin"),
            "applies_when": sug.get("applies_when"), "scope": sug.get("scope")}
    if base["scope"] == "regional":
        return {**base, "applies_when": None}
    if base["scope"] in ("global", "pattern") and not ls.check_entry({**base, "agent": None}):
        return base  # agent classified it as transferable and it passes the generality guard
    if base["scope"] is None and base["type"] in ("search_strategy", "evidence_rule") and not ls.specifics(base["lesson"]):
        return {**base, "scope": "global", "applies_when": None}
    return {**base, "scope": "regional", "applies_when": None}  # unclassified or too specific to transfer: keep it local


def import_suggestions(run: Path) -> list[str]:
    """Add the agents' suggested learnings from a run as PROPOSED entries (never active until approved)."""
    dp = run / "raw" / "_discovery.json"
    if not dp.exists():
        return []
    disc = json.loads(dp.read_text(encoding="utf-8"))
    meta = json.loads((run / "raw" / "_run.json").read_text(encoding="utf-8"))
    mk = meta["markets"][0] if len(meta["markets"]) == 1 else None
    ch = meta["requested_channels"][0]["canonical"] if len(meta["requested_channels"]) == 1 else None
    entries, added = ls.load(), []
    for agent_name, a in disc["agents"].items():
        for sug in a.get("suggested_learnings") or []:
            origin_key = ls.norm(sug.get("lesson") or "")
            if any(x.get("imported_from") == origin_key for x in entries):
                continue  # already captured from an earlier consolidation (even if since reclassified or rewritten)
            c = _heuristic_scope(sug, meta)
            e = {"id": None, "status": "proposed", "type": c["type"], "scope": c["scope"], "applies_when": c["applies_when"], "lesson": c["lesson"],
                 "origin": c["origin"] or f"{', '.join(meta['markets'])} / {', '.join(x['user_term'] for x in meta['requested_channels'])} run {meta['date_run']}",
                 "market": mk if c["scope"] == "regional" else None, "channel": ch if c["scope"] == "regional" else None,
                 "agent": "local" if agent_name == "local_regional" else "cross_border", "evidence": None,
                 "run_id": meta["run_id"], "added": date.today().isoformat(), "approved": None, "last_confirmed": None,
                 "imported_from": origin_key}
            if ls.check_entry(e) or any(ls.norm(x["lesson"]) == ls.norm(e["lesson"]) and x["status"] != "retired" for x in entries):
                continue
            added.append(add_entry(entries, e))
    ls.save(entries)
    return added


def cmd_import(a) -> int:
    added = import_suggestions(Path(a.run_dir))
    print(f"{len(added)} suggestion(s) captured as PROPOSED: {', '.join(added) or '-'}")
    return 0


def cmd_list(a) -> int:
    for e in ls.load():
        if (a.status and e["status"] != a.status) or (a.scope and e["scope"] != a.scope):
            continue
        heading, text = human_learning(e)
        print(f"{e['id']} ({e['status']}) - {heading} - {ls.scope_label(e)}\n    {text}")
    return 0


def cmd_set(a, status: str) -> int:
    entries = ls.load()
    for lid in a.ids:
        e = ls.by_id(entries, lid)
        if status == "approved":
            key = (lambda x: (x["scope"], x.get("market"), x.get("channel")) if x["scope"] == "regional" else (x["scope"],))
            n = sum(1 for x in entries if x["status"] == "approved" and key(x) == key(e) and x is not e)
            if n >= ls.CAPS_APPROVED[e["scope"]]:
                raise SystemExit(f"{e['scope']} layer already has {n} approved learnings here (max {ls.CAPS_APPROVED[e['scope']]}). Retire or merge one first.")
            e["approved"] = e["last_confirmed"] = date.today().isoformat()
        if status == "retired":
            e["retired_reason"] = getattr(a, "reason", None)
        e["status"] = status
        print(f"{lid} -> {status}")
    ls.save(entries)
    return 0


def cmd_confirm(a) -> int:
    entries = ls.load()
    for lid in a.ids:
        ls.by_id(entries, lid)["last_confirmed"] = date.today().isoformat()
        print(f"{lid} confirmed")
    ls.save(entries)
    return 0


def cmd_brief(a) -> int:
    markets = [m.strip() for m in a.markets.split(",") if m.strip()]
    channels = [c.strip().upper() for c in a.channels.split(",") if c.strip()]
    sel, stale = ls.select(ls.load(), markets, channels, a.agent)
    if not any(sel.values()):
        print("(no approved learnings apply to this run)")
    else:
        print("APPROVED RESEARCH LEARNINGS from earlier runs. They are heuristics, not evidence. Apply the technique to this market; never assume a "
              "finding from another market holds here.")
        if sel["global"]:
            print("\nGeneral lessons (apply to any market):")
            print("\n".join(f"- {e['lesson']}" + (f" (learned in: {e['origin']})" if e.get("origin") else "") for e in sel["global"]))
        if sel["pattern"]:
            print("\nLessons from similar markets (adapt the technique to this market):")
            print("\n".join(f"- {e['lesson']}" + (f" (learned in: {e['origin']})" if e.get("origin") else "") for e in sel["pattern"]))
        if sel["regional"]:
            print("\nSpecific to this market / payment method:")
            print("\n".join(f"- {e['lesson']}" for e in sel["regional"]))
    if stale:
        print(f"(left out as stale - run `learnings.py confirm`: {', '.join(stale)})", file=sys.stderr)
    if a.run:
        mp = Path(a.run) / "raw" / "_run.json"
        meta = json.loads(mp.read_text(encoding="utf-8"))
        ids = {e["id"] for v in sel.values() for e in v}
        meta["applied_learnings"] = sorted(set(meta.get("applied_learnings", [])) | ids)
        mp.write_text(json.dumps(meta, indent=2, ensure_ascii=False), encoding="utf-8")
    return 0


def main() -> int:
    ap = argparse.ArgumentParser(description="psp-hunter learnings")
    sub = ap.add_subparsers(dest="cmd", required=True)
    p = sub.add_parser("add")
    p.add_argument("--type", required=True, choices=ls.TYPES)
    p.add_argument("--lesson", required=True)
    p.add_argument("--scope", default="regional", choices=ls.SCOPES)
    p.add_argument("--applies-when", default=None, help="comma-separated traits for pattern lessons")
    p.add_argument("--origin")
    p.add_argument("--market")
    p.add_argument("--channel")
    p.add_argument("--agent", default="both", choices=ls.AGENTS)
    p.add_argument("--evidence")
    p.add_argument("--run-id")
    p = sub.add_parser("reclassify")
    p.add_argument("id")
    for k in ("scope", "lesson", "origin", "market", "channel", "type", "agent", "applies_when"):
        p.add_argument("--" + k.replace("_", "-"), dest=k, default=None)
    p = sub.add_parser("import")
    p.add_argument("run_dir")
    p = sub.add_parser("list")
    p.add_argument("--status", choices=["proposed", "approved", "retired"])
    p.add_argument("--scope", choices=ls.SCOPES)
    for name in ("approve", "retire", "confirm"):
        p = sub.add_parser(name)
        p.add_argument("ids", nargs="+")
        if name == "retire":
            p.add_argument("--reason")
    p = sub.add_parser("brief")
    p.add_argument("--markets", required=True)
    p.add_argument("--channels", required=True)
    p.add_argument("--agent", required=True, choices=["local", "cross_border"])
    p.add_argument("--run", help="run folder: record which learnings were applied")
    a = ap.parse_args()
    return {"add": cmd_add, "reclassify": cmd_reclassify, "import": cmd_import, "list": cmd_list, "brief": cmd_brief, "confirm": cmd_confirm,
            "approve": lambda x: cmd_set(x, "approved"), "retire": lambda x: cmd_set(x, "retired")}[a.cmd](a)


if __name__ == "__main__":
    sys.exit(main())
