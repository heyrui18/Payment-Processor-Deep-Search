#!/usr/bin/env python3
"""Write the polished, reader-first summary of a psp-hunter run: `PSP_Search_<channel>_<market>_<date>.md`.

Findings first (key findings, next steps, screening results, main risks, the PSP list, research learnings);
process detail last and collapsed. Works for discovery-only runs and for runs that were also screened.

Usage: python summarize_run.py outputs/psp-hunter/<run>
"""
from __future__ import annotations

import json
import re
import sys
from pathlib import Path

import openpyxl

import present
from present import esc, names, short
from psp_common import slugify

SEV_WORD = {"Critical": "Critical", "High": "Significant", "Medium": "Moderate", "Low": "Minor"}


def load(run: Path):
    meta = json.loads((run / "raw" / "_run.json").read_text(encoding="utf-8"))
    dp = run / "raw" / "_discovery.json"
    disc = None
    if dp.exists():
        d = json.loads(dp.read_text(encoding="utf-8"))
        disc = {"agents": d["agents"], "psps": d["psps"], "unsupported_leads": d["unsupported_leads"]}
    cands = {}
    for f in sorted((run / "raw").glob("*.json")):
        if not f.name.startswith("_"):
            c = json.loads(f.read_text(encoding="utf-8"))
            cands[c["candidate"]["brand"]] = c
    summ = {}
    xp = run / "shortlist.xlsx"
    if xp.exists():
        it = openpyxl.load_workbook(xp, read_only=True)["Summary"].iter_rows(values_only=True)
        h = next(it)
        summ = {r[0]: dict(zip(h, r)) for r in it}
    return meta, disc, cands, summ


def open_flags(c):
    return [f for f in c["red_flags"] if f["status"] != "Dismissed"]


def licence_resolved(c) -> bool:
    bad = {"licence_scope_mismatch", "unlicensed_regulated_activity"}
    return any(l["relationship"] == "Licensed contracting entity" for l in c["licensing"]) and not any(
        f["type"] in bad for f in open_flags(c))


def screening_findings(cands, summ, meta) -> list[str]:
    if not cands:
        return []
    n = len(cands)
    out = []
    by_rec: dict[str, list[str]] = {}
    for b in cands:
        by_rec.setdefault(summ.get(b, {}).get("recommendation", "Not scored"), []).append(b)
    rec = "; ".join(f"{names(v)} - {k}" for k, v in by_rec.items())
    top = max(cands, key=lambda b: summ.get(b, {}).get("weighted_score") or 0)
    out.append(f"**Screened {n} PSPs ({meta['depth']} depth):** {rec}. Highest score: {top} ({summ.get(top, {}).get('weighted_score')}/100). "
               "Candidates for full due diligence are handed off to the `psp-due-diligence` skill; none is a final vendor choice.")
    modes: dict[str, list[str]] = {}
    for b, c in cands.items():
        for r in c["channels"]:
            if r.get("requested", True) and r["status"] != "Not found":
                modes.setdefault(r.get("acceptance_mode", "not recorded"), []).append(b)
    label = {"online": "online acceptance", "in_store": "in-store only", "both": "online and in-store", "unspecified": "acceptance mode not specified"}
    if modes and set(modes) != {"not recorded"}:
        out.append("**How the payment method is accepted:** " + "; ".join(f"{label.get(k, k)} - {names(sorted(set(v)))}" for k, v in modes.items()) + ".")
    sg = {}
    for b, c in cands.items():
        sg.setdefault(c["settlement"]["contracting_eligibility"], []).append(b)
    positive = [b for k, v in sg.items() if k not in ("Unverified", "Not eligible") for b in v]
    unver = sg.get("Unverified", []) + sg.get("Not eligible", [])
    txt = "**Contracting for the requested merchant entity:** "
    if positive:
        txt += f"documented or conditionally documented for {names(positive)}; "
    txt += f"not verified for {names(unver)}." if unver else "verified for all screened PSPs."
    out.append(txt)
    unres = [b for b, c in cands.items() if not licence_resolved(c)]
    if unres:
        out.append(f"**Licensing:** for {len(unres)} of {n} PSPs, no licence could be confirmed as covering both the entity that would contract the merchant and the activity ({names(unres)}). "
                   "Registers that could not be read are listed under supporting detail.")
    unclear = [b for b, c in cands.items() if c["candidate"]["mcc_overall"] == "Unclear"]
    restr = [b for b, c in cands.items() if c["candidate"]["mcc_overall"] in ("Restricted", "Explicitly prohibited")]
    if restr:
        out.append(f"**Business-model fit:** restrictions that may apply to the merchant profile were found for {names(restr)} and need review.")
    if unclear:
        out.append(f"**Business-model fit:** no clear published policy on gaming, digital goods or prepaid credits was found for {names(unclear)}.")
    adv = [b for b, c in cands.items() if any(f["type"] == "adverse_media_confirmed" for f in open_flags(c))]
    if adv:
        out.append(f"**Reputation:** a confirmed, material adverse event was found for {names(adv)} (see main risks).")
    return out


def open_questions(cands, summ) -> list[str]:
    per = {}
    for b, c in cands.items():
        q = []
        if c["settlement"]["contracting_eligibility"] != "Eligible - documented":
            q.append("whether the requested merchant entity can contract")
        if c["candidate"]["mcc_overall"] in ("Unclear", "Restricted", "Allowed subject to approval"):
            q.append("policy on gaming, digital goods and prepaid credits")
        if not licence_resolved(c):
            q.append("which entity holds the relevant licence and for what activity")
        if c["candidate"]["legal_entity"] in ("Unverified", "") or any(
                "ambiguous" in (f["red_flag"] or "").lower() and "entity" in (f["red_flag"] or "").lower() for f in open_flags(c)):
            q.append("the exact contracting entity")
        per[b] = q
    common = [q for q in next(iter(per.values()), []) if all(q in v for v in per.values())] if len(per) > 1 else []
    out = []
    if common:
        out += ["Ask every PSP:", "", *[f"- {q[0].upper() + q[1:]}" for q in common], ""]
    rows = [(b, [q for q in v if q not in common]) for b, v in sorted(per.items(), key=lambda kv: -(summ.get(kv[0], {}).get("weighted_score") or 0))]
    rows = [(b, v) for b, v in rows if v] if common else rows
    if rows:
        out += ["| PSP | " + ("Also confirm" if common else "What to confirm next") + " |", "|---|---|"]
        out += [f"| **{b}** | {'; '.join(v)} |" for b, v in rows]
    return out


def main_risks(cands, summ) -> list[str]:
    out = []
    for b, c in sorted(cands.items(), key=lambda kv: -(summ.get(kv[0], {}).get("weighted_score") or 0)):
        fl = [f for f in open_flags(c) if f["severity"] in ("Critical", "High")]
        if fl:
            out.append(f"**{b}**")
            out += [f"- {SEV_WORD[f['severity']]}: {short(f['red_flag'], 190)}" + ("" if f["status"] == "Confirmed" else " _(to be validated)_") for f in fl]
            out.append("")
    return out or ["_No significant risks recorded._"]


def results_table(cands, summ) -> list[str]:
    out = ["| PSP | Contracting entity | Channel acceptance | Requested entity can contract | Business-model fit | Score | Recommendation |",
           "|---|---|---|---|---|---|---|"]
    for b, c in sorted(cands.items(), key=lambda kv: -(summ.get(kv[0], {}).get("weighted_score") or 0)):
        s = summ.get(b, {})
        req = [r for r in c["channels"] if r.get("requested", True)]
        mode = ", ".join(sorted({r.get("acceptance_mode", "not recorded") for r in req if r["status"] != "Not found"})) or "-"
        out.append(f"| **{b}** | {esc(c['candidate']['legal_entity'])} | {mode} | {c['settlement']['contracting_eligibility']} | "
                   f"{c['candidate']['mcc_overall']} | {s.get('weighted_score', '')} ({s.get('confidence', '')} confidence) | {s.get('recommendation', '')} |")
    return out


def shortlist_table(cands, summ, meta, disc) -> list[str]:
    """Shortlisted PSPs: name with direct official link, classification, coverage, concise evidence, validation status."""
    plain_cat = {"licensed_psp": "Local", "local_acquirer": "Local", "regional_aggregator": "Regional", "global_cross_border_psp": "Cross-border",
                 "orchestration_layer": "Orchestration layer", "Unverified": "Type unverified"}
    mode_txt = {"online": "online", "in_store": "in-store only", "both": "online and in-store"}
    pairs = {(p["market"], p["channel"]) for p in meta["requested_pairs"]}
    names_ = {x["canonical"]: x["user_term"] for x in meta["requested_channels"]}
    rows = ["| PSP and official link | Type | Payment-method coverage | Evidence | Validation |", "|---|---|---|---|---|"]
    picked = [b for b in cands if summ.get(b, {}).get("handoff_status", "").startswith("Handoff")]
    for b in sorted(picked, key=lambda b: -(summ.get(b, {}).get("weighted_score") or 0)):
        c = cands[b]
        rec = next((r for r in (disc["psps"] if disc else []) if present.match_screened(r, {b: c}) == b), None)
        typ = present.type_cell(rec) if rec else plain_cat.get(c["candidate"]["category"], c["candidate"]["category"])
        req = [r for r in c["channels"] if (r["market"], r["channel"]) in pairs]
        cov = "; ".join(f"{names_.get(r['channel'], r['channel'])} ({r['market']})" + (f", {mode_txt[r['acceptance_mode']]}" if r.get("acceptance_mode") in mode_txt else "")
                        for r in req if r["status"] != "Not found") or "-"
        ev = short(next((r["evidence_summary"] for r in req if r["status"] != "Not found"), ""), 170)
        status = "; ".join(sorted({present.SUPPORT[r["status"]] for r in req})) or "No evidence found"
        rows.append(f"| {present.named(b, present.link_for_candidate(c, meta))} | {typ} | {cov} | {ev} | {status}; {c['scores']['confidence']} confidence |")
    return rows if len(rows) > 2 else ["_No PSP met the shortlist criteria._"]


def main() -> int:
    if len(sys.argv) != 2:
        print(__doc__)
        return 2
    run = Path(sys.argv[1])
    meta, disc, cands, summ = load(run)
    chan = ", ".join(c["user_term"] for c in meta["requested_channels"])
    mk = ", ".join(meta["markets"])
    L = [f"# {chan} PSP search ({mk})", "",
         f"_{meta['date_run']} - open-source research for first-pass screening. It is not due diligence, KYB, sanctions/PEP screening or legal review. "
         "Confirmed = a cited source ties the provider, the payment method and the market together; Unverified or 'No evidence found' = nothing located, not a 'no'._", "",
         f"**Merchant profile screened against:** {meta['merchant_profile']}", "",
         "## Key findings", ""]
    sf = screening_findings(cands, summ, meta)
    if disc:
        L += ["### What was found", "", *[f"- {x}" for x in present.key_findings(disc, meta)], ""]
    if sf:
        L += ["### What the screening shows", "", *[f"- {x}" for x in sf], ""]
    if cands:
        handoff = [b for b in cands if summ.get(b, {}).get("handoff_status", "").startswith("Handoff")]
        L += ["## Shortlisted PSPs", "", *shortlist_table(cands, summ, meta, disc), "",
              "_Each link goes to the PSP's own page that best evidences the payment method; where none was found it goes to the official website._", "",
              "## Recommended next steps", "",
              (f"1. Run full due diligence (`psp-due-diligence`) on: {names(handoff)}." if handoff else "1. No candidate met the shortlist criteria."),
              "2. Before spending due-diligence effort, confirm with the PSPs:", "", *open_questions(cands, summ), "",
              "## Screening results", "", *results_table(cands, summ), "",
              "Score is out of 100 (weights in the skill's scoring configuration); confidence reflects evidence quality and is separate from the score.", "",
              "## Main risks", "", *main_risks(cands, summ)]
    if disc:
        L += ["## All PSPs identified", "", *present.psp_tables(disc, meta, cands), ""]
        if cands:
            L += ["⭐ = screened in depth in this run.", ""]
    L += ["## Research learnings", "", *present.learnings_section(meta), ""]
    extra = []
    if meta.get("inaccessible_sources"):
        extra += ["<details><summary><b>Sources that could not be used</b></summary>", "", "| Source | Why it was needed | What happened | What was used instead |", "|---|---|---|---|"]
        extra += [f"| {esc(s['url'])} | {short(s['purpose'], 90)} | {short(s['reason'], 120)} | {short(s['alternative'], 150)} |" for s in meta["inaccessible_sources"]]
        extra += ["", "No blocked source was bypassed.", "", "</details>", ""]
    if meta.get("assumptions"):
        extra += ["<details><summary><b>Assumptions</b></summary>", "", *[f"- {a}" for a in meta["assumptions"]], "", "</details>", ""]
    extra += ["<details><summary><b>Files in this folder</b></summary>", "",
              "- `report.md` - full screening report; `shortlist.xlsx` - flat tables for Excel / Power BI (summary, channel matrix, contacts, checks, red flags, sources, scores)",
              "- `discovery.md`, `discovery.csv` - the consolidated PSP list; `raw/` - evidence files with sources for every fact", "", "</details>", ""]
    if disc:
        L += ["## Supporting detail", "", *present.supporting_detail(disc, meta, extra)]
    else:
        L += ["## Supporting detail", "", *extra]
    out = run / f"PSP_Search_{slugify(chan)}_{'-'.join(meta['markets'])}_{meta['date_run']}.md"
    out.write_text("\n".join(L), encoding="utf-8")
    print(out)
    return 0


if __name__ == "__main__":
    sys.exit(main())
