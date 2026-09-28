#!/usr/bin/env python3
"""Semantic diff between two psp-hunter runs (old -> new). Reads raw/*.json, not workbooks.

Reports: new/removed candidates, new/lost channels, channel status changes, licensing changes,
ownership/corporate changes, new adverse-media findings, red-flag changes, score changes,
recommendation changes and material source changes. Candidates are matched by slug (falling back
to normalised legal entity), never by comparing whole JSON blobs.

Usage:
  python diff_runs.py OLD_RUN_DIR NEW_RUN_DIR [--out-dir DIR]
Writes diff.md and diff.json into --out-dir (default: NEW_RUN_DIR) and prints the human-readable diff.
Exit code 0 always when both runs load (a diff is information, not a failure).
"""
from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

from psp_common import (CONFIG_DIR, RunError, evaluate, load_existing_partners, load_run, load_scoring, norm,
                        source_map)

STATUS_RANK = {"Not found": 0, "Claimed - unverified": 1, "Confirmed": 2}


def key_for(slug, c, other_keys):
    return slug


def match_candidates(old, new):
    pairs, used = {}, set()
    for s, c in new.items():
        if s in old:
            pairs[s] = (s, s)
            used.add(s)
    old_le = {norm(c["candidate"]["legal_entity"]): s for s, c in old.items() if s not in used}
    for s, c in new.items():
        if s in pairs:
            continue
        o = old_le.get(norm(c["candidate"]["legal_entity"]))
        if o:
            pairs[s] = (o, s)
            used.add(o)
    added = [s for s in new if s not in pairs]
    removed = [s for s in old if s not in used and s not in {p[0] for p in pairs.values()}]
    return pairs, added, removed


def chan_map(c):
    return {(r["market"], r["channel"]): r for r in c["channels"]}


def lic_key(l):
    return (l.get("regulator"), l.get("market"), l.get("licence_number") or l.get("licence_type") or "")


def diff(old_run, old, new_run, new, cfg, partners):
    out = {"old_run": old_run["run_id"], "new_run": new_run["run_id"], "candidates_added": [], "candidates_removed": [],
           "changes": []}
    pairs, added, removed = match_candidates(old, new)
    out["candidates_added"] = [{"slug": s, "brand": new[s]["candidate"]["brand"],
                                "legal_entity": new[s]["candidate"]["legal_entity"]} for s in added]
    out["candidates_removed"] = [{"slug": s, "brand": old[s]["candidate"]["brand"],
                                  "legal_entity": old[s]["candidate"]["legal_entity"]} for s in removed]
    old_pairs = {(p["market"], p["channel"]) for p in old_run["requested_pairs"]}
    new_pairs = {(p["market"], p["channel"]) for p in new_run["requested_pairs"]}
    out["requested_scope_changes"] = {
        "pairs_added": sorted(map(list, new_pairs - old_pairs)), "pairs_removed": sorted(map(list, old_pairs - new_pairs))}

    def add(slug, kind, detail):
        out["changes"].append({"candidate": slug, "type": kind, "detail": detail})

    for ns, (os_, _) in pairs.items():
        o, n = old[os_], new[ns]
        # channels
        oc, nc = chan_map(o), chan_map(n)
        for k in sorted(set(oc) | set(nc)):
            so = oc.get(k, {}).get("status", "absent")
            sn = nc.get(k, {}).get("status", "absent")
            if so == sn:
                continue
            ro, rn = STATUS_RANK.get(so, -1), STATUS_RANK.get(sn, -1)
            kind = "channel_new" if rn > ro and rn >= 1 and ro < 1 else \
                   "channel_lost" if ro >= 1 and rn < ro and rn < 1 else "channel_status_change"
            if ro >= 1 and rn >= 1 and ro != rn:
                kind = "channel_upgraded" if rn > ro else "channel_downgraded"
            add(ns, kind, {"market": k[0], "channel": k[1], "from": so, "to": sn})
        # licensing
        ol, nl = {lic_key(x): x for x in o["licensing"]}, {lic_key(x): x for x in n["licensing"]}
        for k in sorted(set(ol) | set(nl), key=str):
            if k not in ol:
                add(ns, "licence_added", {"key": list(k), "relationship": nl[k]["relationship"], "status": nl[k].get("licence_status")})
            elif k not in nl:
                add(ns, "licence_removed", {"key": list(k), "relationship": ol[k]["relationship"]})
            else:
                for f in ("relationship", "licence_status", "licensed_entity", "regulated_activity"):
                    if ol[k].get(f) != nl[k].get(f):
                        add(ns, "licence_changed", {"key": list(k), "field": f, "from": ol[k].get(f), "to": nl[k].get(f)})
        # corporate / ownership
        oco = {x["fact"]: x["value"] for x in o["corporate"]}
        nco = {x["fact"]: x["value"] for x in n["corporate"]}
        for f in sorted(set(oco) | set(nco)):
            if oco.get(f) != nco.get(f):
                add(ns, "corporate_change", {"fact": f, "from": oco.get(f), "to": nco.get(f)})
        for f in ("legal_entity", "parent_group", "ownership"):
            a = (o["candidate"].get("profile", {}).get(f) or {}).get("value") if f != "legal_entity" else o["candidate"]["legal_entity"]
            b = (n["candidate"].get("profile", {}).get(f) or {}).get("value") if f != "legal_entity" else n["candidate"]["legal_entity"]
            if a != b:
                add(ns, "ownership_or_entity_change", {"field": f, "from": a, "to": b})
        # adverse media (new findings)
        oam = {(x.get("event"), x.get("source_id") and source_map(o, cfg)[x["source_id"]]["source_url"]) for x in o["adverse_media"]}
        for x in n["adverse_media"]:
            u = x.get("source_id") and source_map(n, cfg).get(x["source_id"], {}).get("source_url")
            if (x.get("event"), u) not in oam and x.get("class") != "No findings located":
                add(ns, "adverse_media_new", {"event": x.get("event"), "class": x["class"], "url": u})
        # red flags
        orf = {(x["type"], x["red_flag"]): x for x in o["red_flags"]}
        nrf = {(x["type"], x["red_flag"]): x for x in n["red_flags"]}
        for k in sorted(set(orf) | set(nrf)):
            if k not in orf:
                add(ns, "red_flag_new", {"red_flag": k[1], "severity": nrf[k]["severity"], "status": nrf[k]["status"]})
            elif k not in nrf:
                add(ns, "red_flag_removed", {"red_flag": k[1], "was": orf[k]["status"]})
            else:
                for f in ("severity", "status"):
                    if orf[k][f] != nrf[k][f]:
                        add(ns, "red_flag_changed", {"red_flag": k[1], "field": f, "from": orf[k][f], "to": nrf[k][f]})
        # scores + recommendation (recomputed from evidence with each run's own pair list)
        eo, en = evaluate(o, old_run, cfg, partners), evaluate(n, new_run, cfg, partners)
        for d in cfg["weights"]:
            a, b = o["scores"]["dimensions"][d]["score"], n["scores"]["dimensions"][d]["score"]
            if a != b:
                add(ns, "score_change", {"dimension": d, "from": a, "to": b})
        if eo["weighted_score"] != en["weighted_score"]:
            add(ns, "weighted_score_change", {"from": eo["weighted_score"], "to": en["weighted_score"]})
        if eo["recommendation"] != en["recommendation"]:
            add(ns, "recommendation_change", {"from": eo["recommendation"], "to": en["recommendation"]})
        if o["scores"]["confidence"] != n["scores"]["confidence"]:
            add(ns, "confidence_change", {"from": o["scores"]["confidence"], "to": n["scores"]["confidence"]})
        # material source changes: sources cited by Confirmed channels / licences
        def material_urls(c):
            sm = source_map(c, cfg)
            ids = {r["source_id"] for r in c["channels"] if r["status"] == "Confirmed" and r.get("source_id")}
            ids |= {r["source_id"] for r in c["licensing"] if r.get("source_id")}
            return {sm[i]["source_url"] for i in ids if i in sm}
        mo, mn = material_urls(o), material_urls(n)
        for u in sorted(mn - mo):
            add(ns, "material_source_added", {"url": u})
        for u in sorted(mo - mn):
            add(ns, "material_source_dropped", {"url": u})
    return out


def to_text(d):
    L = [f"# psp-hunter run diff: {d['old_run']} -> {d['new_run']}", ""]
    L.append(f"New candidates ({len(d['candidates_added'])}): " +
             (", ".join(f"{c['brand']} ({c['legal_entity']})" for c in d["candidates_added"]) or "none"))
    L.append(f"Removed candidates ({len(d['candidates_removed'])}): " +
             (", ".join(f"{c['brand']} ({c['legal_entity']})" for c in d["candidates_removed"]) or "none"))
    sc = d["requested_scope_changes"]
    if sc["pairs_added"] or sc["pairs_removed"]:
        L.append(f"Requested scope changed: added {sc['pairs_added']}, removed {sc['pairs_removed']}")
    L.append("")
    by = {}
    for ch in d["changes"]:
        by.setdefault(ch["candidate"], []).append(ch)
    if not by:
        L.append("No semantic changes for candidates present in both runs.")
    for cand, chs in by.items():
        L.append(f"## {cand}")
        for ch in chs:
            L.append(f"- **{ch['type']}**: " + json.dumps(ch["detail"], ensure_ascii=False))
        L.append("")
    return "\n".join(L)


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("old_run")
    ap.add_argument("new_run")
    ap.add_argument("--out-dir")
    ap.add_argument("--config-dir", default=str(CONFIG_DIR))
    args = ap.parse_args()
    try:
        cfg = load_scoring(Path(args.config_dir))
        old_run, old = load_run(Path(args.old_run))
        new_run, new = load_run(Path(args.new_run))
    except RunError as e:
        print(f"DIFF FAILED: {e}", file=sys.stderr)
        return 1
    d = diff(old_run, old, new_run, new, cfg, load_existing_partners(Path(args.config_dir)))
    txt = to_text(d)
    print(txt)
    out = Path(args.out_dir) if args.out_dir else Path(args.new_run)
    (out / "diff.md").write_text(txt, encoding="utf-8")
    (out / "diff.json").write_text(json.dumps(d, indent=2, ensure_ascii=False), encoding="utf-8")
    print(f"\nWrote {out/'diff.md'} and {out/'diff.json'}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
