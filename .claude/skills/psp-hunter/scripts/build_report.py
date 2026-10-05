#!/usr/bin/env python3
"""Render report.md from templates/report_template.md + a validated run folder.

Prose supplied by the researcher lives in JSON (`_run.json: market_observations`, candidate
`summary`, `next_step`, `material_risks`); everything factual/derived (counts, gaps, scores,
recommendations, red flags, handoff) is computed here from the same validated data as the workbook.

Usage: python build_report.py outputs/psp-hunter/PH_2026-09-28
"""
from __future__ import annotations

import argparse
import sys
from pathlib import Path

from psp_common import (CONFIG_DIR, SKILL_DIR, RunError, channel_gaps, evaluate, load_existing_partners, load_run,
                        load_scoring, load_yaml, run_pairs, source_map, validate_run)


def md_table(headers, rows):
    if not rows:
        return "_None._"
    esc = lambda v: str(v).replace("|", "\\|").replace("\n", " ")
    out = ["| " + " | ".join(headers) + " |", "|" + "|".join("---" for _ in headers) + "|"]
    out += ["| " + " | ".join(esc(c) for c in r) + " |" for r in rows]
    return "\n".join(out)


def cite(c, sid, cfg):
    s = source_map(c, cfg).get(sid)
    return f"[{s['source_title']}]({s['source_url']}) (accessed {s['date_accessed']})" if s else ""


def render(run, cands, cfg, partners, cfg_dir):
    ev = {slug: evaluate(c, run, cfg, partners) for slug, c in cands.items()}
    gaps = channel_gaps(run, cands)
    pairs = run_pairs(run)
    shortlisted = [s for s in cands if ev[s]["shortlisted"]]
    shortlisted.sort(key=lambda s: -ev[s]["weighted_score"])
    reg = load_yaml(cfg_dir / "regulators.yaml")["countries"]
    cmap = load_yaml(cfg_dir / "channel_map.yaml")["channels"]

    # 1. executive summary
    chan_txt = "; ".join(f"{c['user_term']}" + (f" (→ {c['canonical']})" if c["normalization_note"] else "")
                         for c in run["requested_channels"])
    flags = []
    for s, c in cands.items():
        for f in c["red_flags"]:
            if f["status"] != "Dismissed" and f["severity"] in ("Critical", "High"):
                flags.append(f"**{c['candidate']['brand']}** — {f['red_flag']} ({f['severity']}, {f['status']})")
    counts = {}
    for s in cands:
        counts[ev[s]["recommendation"]] = counts.get(ev[s]["recommendation"], 0) + 1
    es = [
        f"- **Markets researched:** {', '.join(run['markets'])} (input: {run['region_input']}; {run['region_expansion_note']})",
        f"- **Channels researched:** {chan_txt}",
        f"- **Candidates screened:** {len(cands)} (depth: {run['depth']}) — " +
        ", ".join(f"{n} × {k}" for k, n in counts.items()),
        f"- **Shortlisted for handoff to `psp-due-diligence` ({len(shortlisted)}):** " +
        (", ".join(f"{cands[s]['candidate']['brand']} ({ev[s]['recommendation']}, {ev[s]['weighted_score']})" for s in shortlisted)
         or "none met the shortlist criteria") +
        ("" if any(ev[s]["recommendation"] == "Recommended for full DD" for s in cands) else
         f" — no candidate reached 'Recommended for full DD' (score ≥ {cfg['shortlist']['recommended_min_score']} with Medium+ confidence and no open High/Critical flags)."),
        "- **Held for manual review / not handed off:** " + (", ".join(
            f"{cands[s]['candidate']['brand']} ({ev[s]['recommendation']})" for s in cands if not ev[s]["shortlisted"]) or "none"),
        "- **Confirmed-candidate coverage per requested pair:** " + "; ".join(
            f"{m} × {ch}: {sum(1 for c in cands.values() for r in c['channels'] if (r['market'], r['channel']) == (m, ch) and r['status'] == 'Confirmed')} of {len(cands)}"
            for m, ch in pairs),
        "- **Strongest channel gaps:** " + (", ".join(f"{g['market']} × {g['channel']}" for g in gaps) or
                                            "none — every requested pair has at least one Confirmed candidate"),
        "- **Material red flags:** " + ("; ".join(flags) if flags else "none recorded at Critical/High severity"),
    ]
    for txt in run.get("executive_observations", []):
        es.append(f"- **Market observation:** {txt}")

    # answer at a glance: one row per screened PSP, the first thing the reader sees
    glance = []
    for s in sorted(cands, key=lambda s: (not ev[s]["shortlisted"], -ev[s]["weighted_score"])):
        c, e = cands[s], ev[s]
        req = [r for r in c["channels"] if (r["market"], r["channel"]) in set(pairs)]
        modes = sorted({r.get("acceptance_mode", "not recorded") for r in req if r["status"] != "Not found"}) or ["-"]
        lic = "; ".join(sorted({l["relationship"] for l in c["licensing"]})) or "-"
        glance.append([c["candidate"]["brand"], c["candidate"]["legal_entity"], c["candidate"]["category"],
                       f"{e['confirmed_requested']}/{e['requested_total']} Confirmed", ", ".join(modes),
                       c["settlement"]["contracting_eligibility"], lic, c["candidate"]["mcc_overall"],
                       e["recommendation"], e["handoff_status"]])
    es.insert(0, "**Answer at a glance** (one row per screened PSP; 'Unverified' = not proven, not 'no'):\n\n" + md_table(
        ["PSP", "contracting entity", "type", "requested channel", "acceptance mode", "SG-entity contracting",
         "licence relationship", "MCC / business-model fit", "recommendation", "handoff"], glance) + "\n")

    # 2. market landscape
    ml = []
    for m in run["markets"]:
        ml.append(f"### {m}")
        ml.append(run.get("market_observations", {}).get(m, "_No narrative recorded._"))
        rows = []
        for s, c in cands.items():
            if m in c["markets"]:
                cd = c["candidate"]
                rows.append([cd["brand"], cd["legal_entity"], cd["category"]])
        ml.append(md_table(["brand", "legal entity", "category"], rows))
        ml.append("")

    # 3. shortlist
    sl = []
    for s in shortlisted:
        c, e = cands[s], ev[s]
        cd = c["candidate"]
        sm = source_map(c, cfg)
        sl.append(f"### {cd['brand']} — {e['recommendation']}")
        sl.append(f"**Handoff: psp-due-diligence** · score {e['weighted_score']}/100 · confidence {e['confidence']} · "
                  f"red flags: {e['red_flag_status']}" + (f" · **{e['existing_partner']}**" if e["existing_partner"] else ""))
        sl.append(f"- **Company overview:** {cd['summary']} _(legal entity: {cd['legal_entity']}; category: {cd['category']})_")
        rows = [[r["market"], r["channel"], r["status"], r.get("confidence", ""), r["evidence_summary"]]
                for r in c["channels"] if (r["market"], r["channel"]) in set(pairs)]
        sl.append("- **Relevant channels:**\n\n" + md_table(["market", "channel", "status", "confidence", "evidence"], rows) + "\n")
        extra = [r["channel"] + " (" + r["market"] + ")" for r in c["channels"]
                 if (r["market"], r["channel"]) not in set(pairs) and r["status"] != "Not found"]
        if extra:
            sl.append(f"- **Additional channels noted (not requested):** {', '.join(extra)}")
        sl.append("- **Licensing:** " + " ".join(
            f"{l['regulator']} {l.get('licence_type','')} {l.get('licence_number','')} — {l['relationship']}: {l['finding']}"
            for l in c["licensing"]))
        sl.append("- **Merchant-model fit:** overall *" + cd["mcc_overall"] + "* — " +
                  "; ".join(f"{r['topic']}: {r['status']}" + ("" if r.get("relevant_to_profile", True) else " (not relevant to this profile)")
                            for r in c["mcc_policy"]))
        st = c["settlement"]
        sl.append(f"- **Cross-border settlement:** contracting eligibility *{st['contracting_eligibility']}* — {st.get('finding','')}")
        integ = c["integration"]
        sl.append("- **Integration maturity:** " + ", ".join(
            f"{k}={integ[k]['present']}" for k in cfg["integration_items"]))
        sl.append(f"- **Commercial transparency:** {c['commercial']['pricing_status']} — {c['commercial'].get('finding','')}")
        risks = c.get("material_risks") or [f["red_flag"] for f in c["red_flags"] if f["status"] != "Dismissed"]
        sl.append("- **Material risks:** " + ("; ".join(risks) if risks else "none recorded"))
        sl.append(f"- **Evidence confidence:** {c['scores']['confidence']} — {c['scores']['confidence_rationale']}")
        sl.append(f"- **Recommended next step:** {cd.get('next_step','Run psp-due-diligence.')}")
        sl.append("")
    if not shortlisted:
        sl.append("_No candidate met the shortlist criteria in `config/scoring.yaml`._")

    # 4. all candidates
    rows = []
    for s, c in cands.items():
        e = ev[s]
        rows.append([c["candidate"]["brand"], c["candidate"]["legal_entity"], c["candidate"]["category"],
                     f"{e['confirmed_requested']}/{e['requested_total']}", e["weighted_score"], e["confidence"],
                     e["red_flag_status"], e["recommendation"] + (f" — {e['existing_partner']}" if e["existing_partner"] else ""),
                     e["handoff_status"]])
    allc = md_table(["candidate", "legal entity", "category", "requested pairs Confirmed", "score", "confidence",
                     "red flags", "recommendation", "handoff"], rows)
    if run.get("candidates_considered_not_scored"):
        allc += "\n\n**Considered but not scored:**\n\n" + md_table(
            ["name", "reason"], [[x["name"], x["reason"]] for x in run["candidates_considered_not_scored"]])

    # 5. gaps
    gp = md_table(["market", "channel", "candidates with only a claim (unverified)"],
                  [[g["market"], g["channel"], ", ".join(g["claimed_by"]) or "—"] for g in gaps])

    # 6. red flags
    rf = []
    for s, c in cands.items():
        for f in c["red_flags"]:
            t = cfg["red_flag_types"][f["type"]]
            rf.append([c["candidate"]["brand"], f["red_flag"], f["severity"], f["status"],
                       "Yes" if t["override"] else "", f["evidence"]])
    rfm = md_table(["candidate", "red flag", "severity", "status", "override-eligible type", "evidence"], rf)

    # 7. handoff
    ho = []
    hand = cfg["handoff"]
    for s in shortlisted:
        c = cands[s]
        cd = c["candidate"]
        prof = cd["profile"]
        url = next((x["contact_value"] for x in c["contacts"] if x["contact_type"] == "sales_page"), "")
        ho.append(f"**{hand['label']}** — {cd['brand']} ({cd['legal_entity']}). Inputs for `psp-due-diligence` Step 1: "
                  f"company = {cd['legal_entity']}; website = {cd.get('website','see raw JSON')}; "
                  f"jurisdiction of interest = {', '.join(c['markets'])}; purpose = {run['merchant_profile']} "
                  f"Carry over: licence findings, open flags, unverified items (see `raw/{s}.json`).")
    ho = ho or ["_No candidates handed off._"]
    ho.append("\nThe hunter does **not** reproduce the 13-section report; it supplies the shortlist and evidence base that "
              "`psp-due-diligence` starts from.")

    # 8. inaccessible, registers, partner lists
    ina = md_table(["url", "purpose", "reason", "date accessed", "alternative"],
                   [[i["url"], i["purpose"], i["reason"], i["date_accessed"], i.get("alternative", "")]
                    for i in run["inaccessible_sources"]])
    rrows = []
    for m in run["markets"]:
        r = reg.get(m)
        if r:
            rrows.append([f"regulator register ({m})", r["register_url"], r["status"], r.get("last_verified", "")])
            for a in r.get("additional_registers", []):
                rrows.append([f"additional register ({m})", a["register_url"], a.get("register_url_status", ""), r.get("last_verified", "")])
    for chn in run["requested_channels"]:
        ch = cmap.get(chn["canonical"])
        if ch:
            rrows.append([f"channel owner site ({chn['canonical']})", ch.get("owner_site_url") or "—",
                          ch.get("owner_site_url_status", "n/a"), ch.get("last_verified", "")])
            rrows.append([f"channel partner list ({chn['canonical']})", ch.get("official_partner_url") or "none located",
                          ch.get("partner_list_status", ""), ch.get("last_verified", "")])
    rp = md_table(["item", "url", "status", "last verified"], rrows)
    asm = "\n".join("- " + a for a in run.get("assumptions", [])) or "_None._"
    if run.get("normalization_notes"):
        asm += "\n" + "\n".join("- " + n for n in run["normalization_notes"])
    return {
        "run_title": run["run_id"], "run_id": run["run_id"], "date_run": run["date_run"], "depth": run["depth"],
        "merchant_profile": run["merchant_profile"], "executive_summary": "\n".join(es),
        "market_landscape": "\n".join(ml), "candidate_shortlist": "\n".join(sl), "all_candidates": allc,
        "channel_gaps": gp, "red_flags": rfm, "handoff": "\n\n".join(ho), "inaccessible_sources": ina,
        "registers_and_partner_lists": rp, "assumptions": asm, "staleness_months": cfg["staleness_months"],
    }


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("run_dir")
    ap.add_argument("--config-dir", default=str(CONFIG_DIR))
    args = ap.parse_args()
    cfg_dir = Path(args.config_dir)
    try:
        cfg = load_scoring(cfg_dir)
        run, cands = load_run(Path(args.run_dir))
        errs = validate_run(run, cands, cfg)
    except RunError as e:
        print(f"REPORT FAILED: {e}", file=sys.stderr)
        return 1
    if errs:
        print("REPORT FAILED - validation errors:", file=sys.stderr)
        for m in errs:
            print("  - " + m, file=sys.stderr)
        return 1
    tpl = (SKILL_DIR / "templates" / "report_template.md").read_text(encoding="utf-8")
    vals = render(run, cands, cfg, load_existing_partners(cfg_dir), cfg_dir)
    for k, v in vals.items():
        tpl = tpl.replace("{{" + k + "}}", str(v))
    left = [t for t in __import__("re").findall(r"\{\{\w+\}\}", tpl)]
    if left:
        print(f"REPORT FAILED: unfilled template tokens {left}", file=sys.stderr)
        return 1
    out = Path(args.run_dir) / "report.md"
    out.write_text(tpl, encoding="utf-8")
    print(f"Wrote {out}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
