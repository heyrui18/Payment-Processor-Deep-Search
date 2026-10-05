#!/usr/bin/env python3
"""Merge the two independent discovery outputs into one deduplicated PSP list.

Inputs  (written by the two Opus agents, schema in references/discovery_schema.md):
  <run>/raw/_discovery_local.json          Local / Regional PSP Researcher
  <run>/raw/_discovery_cross_border.json   Cross-Border PSP Researcher
Outputs:
  <run>/raw/_discovery.json   merged records with provenance (input to screening)
  <run>/discovery.md          readable list grouped by provider type, plus coverage + unsupported leads
  <run>/discovery.csv         flat: one row per candidate x market x channel (Power BI / Excel friendly)

Rules: dedupe by legal entity / brand / alias (never by parent - related entities are only cross-referenced);
a provider-type or channel-status disagreement between agents is PRESERVED and flagged, never silently resolved;
candidates with no Claimed/Confirmed evidence for any requested channel are listed as unsupported leads, not as PSPs.
Fails loudly (agent, candidate, field) on malformed input.
"""
from __future__ import annotations

import csv
import json
import re
import sys
from pathlib import Path

import fetch_guard
import present
from learnings import import_suggestions
from psp_common import EXISTING_PARTNER_LABEL, load_existing_partners

PROVIDER_TYPES = ["local", "regional", "cross_border", "global_with_local_support", "orchestration", "Unverified"]
STATUSES = ["Confirmed", "Claimed - unverified", "Not found"]
RANK = {s: i for i, s in enumerate(STATUSES)}  # lower = stronger
CONF = ["High", "Medium", "Low"]
AGENTS = {"local_regional": "_discovery_local.json", "cross_border": "_discovery_cross_border.json"}
TYPE_LABEL = {"local": "Local PSPs", "regional": "Regional PSPs", "cross_border": "Cross-border PSPs",
              "global_with_local_support": "Global PSPs with local payment-method support",
              "orchestration": "Orchestration layers", "Unverified": "Type unverified",
              "Needs review": "Provider type disputed between agents - needs review"}


def n(s) -> str:
    """Unicode-aware normaliser (psp_common.norm is ASCII-only and would erase Arabic/CJK names)."""
    return re.sub(r"[\W_]+", "", (s or "").casefold())


def validate(agent: str, d: dict) -> list[str]:
    errs = []
    if d.get("agent") != agent:
        errs.append(f"[{agent}] top-level 'agent' must be '{agent}', got {d.get('agent')!r}")
    for k in ("date", "markets", "channels", "languages_searched", "candidates"):
        if k not in d:
            errs.append(f"[{agent}] missing top-level '{k}'")
    for i, c in enumerate(d.get("candidates", [])):
        who = f"[{agent}] candidate #{i} ({c.get('name')})"
        for k in ("name", "legal_entity", "provider_type", "provider_type_rationale", "channel_evidence"):
            if not c.get(k):
                errs.append(f"{who}: missing '{k}'")
        if c.get("provider_type") not in PROVIDER_TYPES:
            errs.append(f"{who}: provider_type {c.get('provider_type')!r} not in {PROVIDER_TYPES}")
        for j, e in enumerate(c.get("channel_evidence", [])):
            w = f"{who} channel_evidence[{j}]"
            for k in ("market", "channel", "status", "evidence_summary", "date_accessed", "confidence"):
                if not e.get(k):
                    errs.append(f"{w}: missing '{k}'")
            if e.get("status") not in STATUSES:
                errs.append(f"{w}: status {e.get('status')!r} not in {STATUSES}")
            if e.get("confidence") not in CONF:
                errs.append(f"{w}: confidence {e.get('confidence')!r} not in {CONF}")
            url = e.get("source_url") or ""
            if e.get("status") != "Not found" and (not url or not e.get("source_title")):
                errs.append(f"{w}: source_url and source_title required unless status is 'Not found'")
            if e.get("status") == "Confirmed":
                if url.startswith("websearch:"):
                    errs.append(f"{w}: Confirmed cannot rest on a search result/snippet (lead source only)")
                if not (e.get("proves_candidate") and e.get("proves_channel") and e.get("proves_market")):
                    errs.append(f"{w}: Confirmed needs proves_candidate/proves_channel/proves_market all true")
    return errs


def load_inputs(raw: Path):
    data, errs = {}, []
    for agent, fn in AGENTS.items():
        p = raw / fn
        if not p.exists():
            errs.append(f"missing {p} - both agents must have written their output")
            continue
        d = json.loads(p.read_text(encoding="utf-8"))
        errs += validate(agent, d)
        data[agent] = d
    return data, errs


def merge(data: dict) -> tuple[list[dict], list[dict]]:
    items = [(ag, c) for ag, d in data.items() for c in d["candidates"]]
    parent = list(range(len(items)))

    def find(i):
        while parent[i] != i:
            parent[i] = parent[parent[i]]
            i = parent[i]
        return i

    seen: dict[str, int] = {}
    for i, (_, c) in enumerate(items):
        le = n(c["legal_entity"])
        keys = {le if le != "unverified" else "", n(c["name"]), n(c.get("brand"))}
        keys |= {n(a) for a in c.get("aliases", [])}
        for k in (k for k in keys if len(k) > 2):
            if k in seen:
                parent[find(i)] = find(seen[k])
            else:
                seen[k] = i
    groups: dict[int, list] = {}
    for i, it in enumerate(items):
        groups.setdefault(find(i), []).append(it)

    partners = [n(p) for p in load_existing_partners()]
    merged = []
    for g in groups.values():
        first = g[0][1]
        views = {ag: {"provider_type": c["provider_type"], "rationale": c["provider_type_rationale"]} for ag, c in g}
        types = {v["provider_type"] for v in views.values()}
        ptype = types.pop() if len(types) == 1 else "Needs review"
        own = {n(first["name"]), n(first["legal_entity"])} - {""}
        rec = {
            "name": first["name"], "brand": first.get("brand"), "legal_entity": first["legal_entity"],
            "parent": next((c.get("parent") for _, c in g if c.get("parent")), None),
            "aliases": sorted(({a for _, c in g for a in c.get("aliases", [])} | {c["name"] for _, c in g}) - {first["name"]}),
            "website": next((c.get("website") for _, c in g if c.get("website")), None),
            "found_by": sorted({ag for ag, _ in g}),
            "provider_type": ptype, "provider_type_views": views, "provider_type_conflict": ptype == "Needs review",
            "existing_partner": any(p and any(p in o or o in p for o in own) for p in partners),
            "notes": [c["notes"] for _, c in g if c.get("notes")],
        }
        by_pair: dict[tuple, list] = {}
        for ag, c in g:
            for e in c["channel_evidence"]:
                by_pair.setdefault((e["market"], e["channel"]), []).append({**e, "agent": ag})
        rows = []
        for (m, ch), evs in sorted(by_pair.items()):
            evs.sort(key=lambda e: (RANK[e["status"]], CONF.index(e["confidence"])))
            statuses = {e["status"] for e in evs}
            rows.append({"market": m, "channel": ch, "status": evs[0]["status"],
                         "status_conflict": "Confirmed" in statuses and "Not found" in statuses, "evidence": evs})
        rec["channels"] = rows
        rec["best_status"] = min((r["status"] for r in rows), key=RANK.get)
        merged.append(rec)
    supported = [r for r in merged if r["best_status"] != "Not found"]
    unsupported = [r for r in merged if r["best_status"] == "Not found"]
    order = list(TYPE_LABEL)
    supported.sort(key=lambda r: (order.index(r["provider_type"]), RANK[r["best_status"]], r["name"].casefold()))
    return supported, unsupported


def _chan_line(c: dict) -> str:
    e = c["evidence"][0]
    flag = " ⚠ conflict" if c["status_conflict"] else ""
    head = f"{c['market']} · {c['channel']} · **{c['status']}**{flag}"
    return f"{head} ([{e.get('source_title') or 'source'}]({e['source_url']}))" if e.get("source_url") else head


def write_outputs(run: Path, data: dict, supported: list, unsupported: list) -> None:
    keys = ("date", "markets", "channels", "languages_searched", "queries_log", "official_lists_checked",
            "rejected", "suggested_learnings")
    out = {"agents": {a: {k: d.get(k) for k in keys} for a, d in data.items()},
           "psps": supported, "unsupported_leads": unsupported}
    (run / "raw" / "_discovery.json").write_text(json.dumps(out, indent=2, ensure_ascii=False), encoding="utf-8")
    disc_view = {"agents": out["agents"], "psps": supported, "unsupported_leads": unsupported}
    captured = import_suggestions(run)  # agents' suggestions become PROPOSED learnings (never active until the user approves)
    if captured:
        print(f"{len(captured)} research suggestion(s) saved as proposed learnings: {', '.join(captured)}")

    with open(run / "discovery.csv", "w", newline="", encoding="utf-8-sig") as fh:
        w = csv.writer(fh)
        w.writerow(["candidate", "legal_entity", "provider_type", "found_by", "market", "channel", "status",
                    "status_conflict", "confidence", "evidence_summary", "source_url", "source_title",
                    "source_language", "date_accessed", "existing_partner"])
        for r in supported:
            for ch in r["channels"]:
                e = ch["evidence"][0]
                w.writerow([r["name"], r["legal_entity"], r["provider_type"], "+".join(r["found_by"]), ch["market"],
                            ch["channel"], ch["status"], ch["status_conflict"], e["confidence"], e["evidence_summary"],
                            e.get("source_url", ""), e.get("source_title", ""), e.get("source_language", ""),
                            e["date_accessed"], r["existing_partner"]])

    runmeta = json.loads((run / "raw" / "_run.json").read_text(encoding="utf-8"))
    chan = ", ".join(c["user_term"] for c in runmeta["requested_channels"])
    L = [f"# PSP discovery: {chan} ({', '.join(runmeta['markets'])})", "",
         f"_{runmeta['date_run']} - open-source discovery for first-pass screening, not due diligence. 'Confirmed' means a cited source ties "
         "the provider, the payment method and the market together; 'No evidence found' means nothing was located, not that support is absent._", "",
         "## Key findings", "", *[f"- {x}" for x in present.key_findings(disc_view, runmeta)], "",
         "## PSPs identified", "", *present.psp_tables(disc_view, runmeta), "",
         "## Research approach", "", *[f"- {x}" for x in present.research_approach(disc_view, runmeta)], "",
         "## Research learnings", "", *present.learnings_section(runmeta), "",
         "## Supporting detail", "", *present.supporting_detail(disc_view, runmeta,
             ["<details><summary><b>Web access</b></summary>", "", *fetch_guard.report_lines(run), "", "</details>", ""])]
    (run / "discovery.md").write_text("\n".join(L), encoding="utf-8")


def main() -> int:
    if len(sys.argv) != 2:
        print(__doc__)
        return 2
    run = Path(sys.argv[1])
    data, errs = load_inputs(run / "raw")
    if errs:
        print("DISCOVERY VALIDATION FAILED:\n  " + "\n  ".join(errs))
        return 1
    supported, unsupported = merge(data)
    write_outputs(run, data, supported, unsupported)
    print(f"{len(supported)} PSPs, {len(unsupported)} unsupported leads -> discovery.md, discovery.csv, raw/_discovery.json")
    return 0


if __name__ == "__main__":
    sys.exit(main())
