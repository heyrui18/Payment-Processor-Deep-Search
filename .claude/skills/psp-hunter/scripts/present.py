"""Presentation layer for psp-hunter: turns discovery/screening data into a readable research report.

Nothing here changes stored data. Internal labels (learning types, agent names, status enums, schema keys) are translated
into plain language; the reader sees findings first, supporting detail last (collapsed).
"""
from __future__ import annotations

import re
from urllib.parse import urlparse

import learning_store as ls
from psp_common import CONFIG_DIR, load_yaml, norm

# internal learning type -> reader-facing heading (the stored type is unchanged)
LEARNING_HEADINGS = {
    "source": "New source discovered",
    "missed_psp": "PSP previously missed",
    "search_strategy": "Improved search approach",
    "terminology": "Useful local terminology",
    "evidence_rule": "Evidence tip",
    "false_positive": "Possible false positive",
    "misclassification": "Provider type to double-check",
    "market_pattern": "Market pattern",
}
LEARNING_ORDER = list(LEARNING_HEADINGS.values())

SUPPORT = {"Confirmed": "Confirmed", "Claimed - unverified": "Claimed - needs validation", "Not found": "No evidence found"}
TYPE_GROUPS = [
    ("Local and regional PSPs", ("local", "regional")),
    ("Cross-border and global PSPs", ("cross_border", "global_with_local_support")),
    ("Orchestration, unclassified or disputed", ("orchestration", "Unverified", "Needs review")),
]
TYPE_PLAIN = {"local": "Local", "regional": "Regional", "cross_border": "Cross-border",
              "global_with_local_support": "Global with local support", "orchestration": "Orchestration layer",
              "Unverified": "Type unverified", "Needs review": "Type disputed"}
TRACK = {"local_regional": "local-market research", "cross_border": "cross-border research"}


def esc(x) -> str:
    return str(x if x is not None else "").replace("|", "/").replace("\n", " ").strip()


def short(text: str, n: int = 170) -> str:
    text = esc(text)
    if len(text) <= n:
        return text
    cut = text[:n]
    m = list(re.finditer(r"[.;]\s", cut))
    return (cut[: m[-1].start() + 1] if m and m[-1].start() > n * 0.5 else cut.rsplit(" ", 1)[0]) + " ..."


def names(items, limit: int = 12) -> str:
    items = list(items)
    if len(items) > limit:
        return ", ".join(items[:limit]) + f" and {len(items) - limit} more"
    return ", ".join(items[:-1]) + (" and " if len(items) > 1 else "") + items[-1] if items else ""


def human_learning(entry: dict, track: str | None = None) -> tuple[str, str]:
    """(heading, sentence) for one learning. Never exposes the internal type tag or agent id."""
    heading = LEARNING_HEADINGS.get(entry.get("type"), "Research note")
    text = esc(entry.get("lesson") or entry.get("text"))
    return heading, text


def _hosts(channel_key: str | None) -> set[str]:
    if not channel_key:
        return set()
    ch = load_yaml(CONFIG_DIR / "channel_map.yaml")["channels"].get(channel_key, {})
    out = set()
    for k in ("owner_site_url", "official_partner_url"):
        if ch.get(k):
            out.add((urlparse(ch[k]).hostname or "").removeprefix("www."))
    return out


def _from_owner(rec: dict, owner_hosts: set[str]) -> bool:
    for c in rec["channels"]:
        for e in c["evidence"]:
            h = (urlparse(e.get("source_url") or "").hostname or "").removeprefix("www.")
            if h and any(h == o or h.endswith("." + o) for o in owner_hosts):
                return True
    return False


def key_findings(disc: dict, run: dict) -> list[str]:
    psps = disc["psps"]
    chan = names([c["user_term"] for c in run["requested_channels"]])
    mk = names(run["markets"])
    owner = _hosts(run["requested_channels"][0]["canonical"]) if run["requested_channels"] else set()
    loc = [p for p in psps if p["provider_type"] in ("local", "regional")]
    xb = [p for p in psps if p["provider_type"] in ("cross_border", "global_with_local_support")]
    other = [p for p in psps if p not in loc and p not in xb]
    confirmed = [p for p in psps if p["best_status"] == "Confirmed"]
    out = [f"**{chan} coverage ({mk}):** {len(psps)} PSPs identified - {len(loc)} local or regional, {len(xb)} cross-border or global"
           + (f", {len(other)} unclassified or disputed." if other else ".")]
    if confirmed:
        out.append(f"**Evidence strength:** {len(confirmed)} of {len(psps)} are confirmed by a source that ties the provider, the payment method and the market together.")
    if owner:
        on_list = [p["name"] for p in psps if _from_owner(p, owner)]
        if on_list:
            out.append(f"**Official channel list:** {len(on_list)} appear on the payment method's own official pages ({names(on_list, 6)}).")
        direct = [p["name"] for p in psps if p["best_status"] == "Confirmed" and not _from_owner(p, owner)]
        if direct:
            out.append(f"**Confirmed on the provider's own documentation:** {names(direct)} - not on the official channel list.")
    both = [p["name"] for p in psps if len(p["found_by"]) == 2]
    if both:
        out.append(f"**Corroborated by both research tracks:** {names(both)}.")
    claimed = [p["name"] for p in psps if p["best_status"] == "Claimed - unverified"]
    if claimed:
        out.append(f"**Needs validation:** {names(claimed)} - support is claimed but not yet backed by a specific source.")
    disputed = [p["name"] for p in psps if p["provider_type_conflict"]]
    if disputed:
        out.append(f"**Provider type disputed:** {names(disputed)} - the two research tracks classified it differently.")
    conflicts = [p["name"] for p in psps if any(c["status_conflict"] for c in p["channels"])]
    if conflicts:
        out.append(f"**Conflicting evidence:** {names(conflicts)} - one track found support, the other did not.")
    if disc["unsupported_leads"]:
        out.append(f"**Potential gap:** {names([p['name'] for p in disc['unsupported_leads']])} surfaced as leads but no supporting evidence was found.")
    return out


def research_approach(disc: dict, run: dict) -> list[str]:
    lang = {k: v["name"] for k, v in load_yaml(CONFIG_DIR / "language_map.yaml")["languages"].items()}
    codes = []
    for a in disc["agents"].values():
        for c in a.get("languages_searched") or []:
            key = c.lower().replace("-", "_")
            nm = {"en": "English", "zh_cn": "Simplified Chinese"}.get(key) or lang.get(key) or lang.get(key.split("_")[0], c)
            if nm not in codes:
                codes.append(nm)
    q = sum(len(a.get("queries_log") or []) for a in disc["agents"].values())
    return [f"Two independent research tracks (local/regional and cross-border) searched separately, then merged and de-duplicated by legal entity.",
            f"Languages searched: {names(codes) or 'English'}."
            + (f" {q} searches logged." if q else "")]


def _country(code: str) -> str:
    return load_yaml(CONFIG_DIR / "region_map.yaml")["countries"].get(code, code)


def scope_title(e: dict) -> str:
    """Reader-facing label for the layer a learning belongs to."""
    if e["scope"] == "global":
        return "Applies to all future PSP research"
    if e["scope"] == "pattern":
        tr = list(e.get("applies_when") or [])
        if {"language_need:required", "language_need:likely"} <= set(tr):
            tr = [x for x in tr if not x.startswith("language_need:")] + ["language_need:both"]
        return "Useful for similar markets (" + "; ".join(dict.fromkeys(ls.trait_plain(t) for t in tr)) + ")"
    cm = load_yaml(CONFIG_DIR / "channel_map.yaml")["channels"]
    bits = " - ".join(x for x in (_country(e["market"]) if e.get("market") else None,
                                   cm.get(e.get("channel"), {}).get("display_name", e.get("channel")) if e.get("channel") else None) if x)
    return f"Specific to {bits}" if bits else "Specific to this market"


def _by_layer(entries: list[dict]) -> list[str]:
    out = []
    for sc in ("global", "pattern", "regional"):
        grp = [e for e in entries if e["scope"] == sc]
        for title in dict.fromkeys(scope_title(e) for e in grp):
            out.append(f"**{title}**")
            for e in grp:
                if scope_title(e) == title:
                    h, txt = human_learning(e)
                    origin = f" _(first seen in: {esc(e['origin'])})_" if sc != "regional" and e.get("origin") else ""
                    out.append(f"- **{h}:** {txt}{origin}")
            out.append("")
    return out


def learnings_section(meta: dict) -> list[str]:
    """New learnings from this run (grouped by where they apply) and learnings applied from earlier runs."""
    entries = ls.load()
    new = [e for e in entries if e.get("run_id") == meta["run_id"] and e["status"] in ("proposed", "approved")]
    applied = [e for e in entries if e["id"] in meta.get("applied_learnings", []) and e not in new]
    out = ["### Applied from earlier research", ""]
    if applied:
        out += [f"{len(applied)} lesson(s) from earlier runs were used to plan this research.", "", *_by_layer(applied)]
    else:
        out += ["_No earlier learnings applied to this run yet._", ""]
    out += ["### New this run", ""]
    if new:
        if any(e["status"] == "proposed" for e in new):
            out += ["These are saved as suggestions. Once you confirm them they apply automatically to future research: technique-level lessons "
                    "carry over to other markets, market findings stay with this market.", ""]
        out += _by_layer(new)
    else:
        out += ["_No new learnings from this run._", ""]
    return out


def type_cell(p: dict) -> str:
    if not p["provider_type_conflict"]:
        return TYPE_PLAIN[p["provider_type"]]
    views = "; ".join(f"{TYPE_PLAIN[v['provider_type']].lower()} per {TRACK.get(a, a)}" for a, v in p["provider_type_views"].items())
    return f"Disputed ({views})"


def reg_domain(host: str) -> str:
    parts = (host or "").removeprefix("www.").split(".")
    if len(parts) >= 3 and parts[-2] in ("com", "co", "net", "org", "gov") and len(parts[-1]) == 2:
        return ".".join(parts[-3:])
    return ".".join(parts[-2:])


PSP_SOURCE_RANK = {"psp_country_page": 0, "api_documentation": 1, "psp_website": 2}


def link_label(source: dict, chan: str) -> str:
    """Honest label for the kind of PSP page being linked."""
    u = source["source_url"].lower()
    if source["source_type"] == "api_documentation":
        return f"{chan} integration docs"
    if "pricing" in u:
        return f"Pricing page (lists {chan})"
    if any(w in u for w in ("press", "news", "blog")):
        return f"{chan} announcement"
    return f"{chan} payment support"


def link_for_candidate(c: dict, run: dict) -> tuple[str, str]:
    """Best official PSP link for a screened PSP: its own page that evidences the requested method, else its website.
    Preference: web pages over PDFs, pages that name the method in the URL/title, the page the matrix cites first, then page type."""
    srcs = {s["source_id"]: s for s in c["sources"]}
    pairs = {(p["market"], p["channel"]) for p in run["requested_pairs"]}
    chan_names = {x["canonical"]: x["user_term"] for x in run["requested_channels"]}
    default_chan = next(iter(chan_names.values()), "payment method")
    rows = [r for r in c["channels"] if (r["market"], r["channel"]) in pairs and r["status"] != "Not found"]
    cands = []
    for r in rows:
        chan = chan_names.get(r["channel"], default_chan)
        kw = norm(chan)
        ids = [r.get("source_id")] + list(r.get("corroborating_source_ids") or [])
        for i, sid in enumerate(ids):
            s = srcs.get(sid)
            if s and s["source_type"] in PSP_SOURCE_RANK and s.get("source_url", "").startswith("http"):
                names_method = kw in norm(s["source_url"] + " " + s.get("source_title", ""))
                cands.append((s["source_url"].lower().endswith(".pdf"), not names_method, i, PSP_SOURCE_RANK[s["source_type"]], s, chan))
    if cands:
        cands.sort(key=lambda x: x[:4])
        s, chan = cands[0][4], cands[0][5]
        return link_label(s, chan), s["source_url"]
    site = c["candidate"].get("website")
    return ("Official website", site) if site else ("", "")


def link_for_discovery(rec: dict, owner_hosts: set[str]) -> tuple[str, str]:
    """Discovery-stage link: the PSP's own evidence page when it sits on the PSP's own domain, else its official website."""
    site = rec.get("website") or ""
    dom = reg_domain(urlparse(site).hostname or "")
    for ch in rec["channels"]:
        for e in ch["evidence"]:
            u = e.get("source_url") or ""
            h = urlparse(u).hostname or ""
            if u.startswith("http") and dom and reg_domain(h) == dom and not any(reg_domain(h) == reg_domain(o) for o in owner_hosts):
                return (f"{ch['channel'].title()} payment support" if ch["status"] == "Confirmed" else "Official page"), u
    return ("Official website", site) if site else ("", "")


def match_screened(rec: dict, cands: dict) -> str | None:
    """Which screened candidate (by brand) does this discovery record correspond to?"""
    ours = {norm(rec["name"]), norm(rec.get("brand") or ""), norm(rec["legal_entity"])} | {norm(a) for a in rec.get("aliases", [])}
    ours.discard("")
    rdom = reg_domain(urlparse(rec.get("website") or "").hostname or "")
    for brand, c in cands.items():
        cd = c["candidate"]
        theirs = {norm(brand), norm(cd.get("name", "")), norm(cd.get("legal_entity", ""))} - {""}
        cdom = reg_domain(urlparse(cd.get("website") or "").hostname or "")
        if any(len(x) > 3 and len(n) > 3 and (x in n or n in x) for x in theirs for n in ours) or (rdom and rdom == cdom):
            return brand
    return None


def named(name: str, link: tuple[str, str]) -> str:
    label, url = link
    return f"**{esc(name)}**" + (f" - [{esc(label)}]({url})" if url else "")


def psp_tables(disc: dict, run: dict, cands: dict | None = None) -> list[str]:
    owner = _hosts(run["requested_channels"][0]["canonical"]) if run["requested_channels"] else set()
    out = []
    for title, types in TYPE_GROUPS:
        rows = [p for p in disc["psps"] if p["provider_type"] in types]
        if not rows:
            continue
        out += [f"### {title} ({len(rows)})", "", "| PSP and official link | Type | Support | Why it matters | Evidence |", "|---|---|---|---|---|"]
        for p in rows:
            c = p["channels"][0]
            e = c["evidence"][0]
            brand = match_screened(p, cands) if cands else None
            link = link_for_candidate(cands[brand], run) if brand else link_for_discovery(p, owner)
            host = (urlparse(e.get("source_url") or "").hostname or "").removeprefix("www.")
            ev = f"[{host}]({e['source_url']})" if host else ""
            support = SUPPORT[c["status"]] + (" - sources disagree" if c["status_conflict"] else "")
            star = " ⭐" if brand else ""
            partner = " _Existing partner - check coverage expansion_" if p["existing_partner"] else ""
            out.append(f"| {named(p['name'], link)}{star}{partner} | {type_cell(p)} | {support} | {short(e['evidence_summary'], 150)} | {ev} |")
        out.append("")
    return out


def supporting_detail(disc: dict, run: dict, extra: list[str] | None = None) -> list[str]:
    out = ["<details><summary><b>Leads considered but not supported</b></summary>", ""]
    rej = [x for a in disc["agents"].values() for x in (a.get("rejected") or [])]
    seen = set()
    for x in rej:
        if x["name"] not in seen:
            seen.add(x["name"])
            out.append(f"- **{esc(x['name'])}** - {short(x.get('reason'), 200)}")
    out += ["", "_'No evidence found' means no public evidence was located - not that the provider lacks support._", "", "</details>", ""]
    lists = [x for a in disc["agents"].values() for x in (a.get("official_lists_checked") or [])]
    if lists:
        pretty = {"found": "checked", "not published": "not published", "unreachable": "could not be read", "blocked": "blocked"}
        out += ["<details><summary><b>Official lists and registers checked</b></summary>", ""]
        seen = set()
        for x in lists:
            if x["url"] not in seen:
                seen.add(x["url"])
                out.append(f"- {x['url']} - {pretty.get(x.get('status'), x.get('status'))}. {short(x.get('note'), 220)}")
        out += ["", "</details>", ""]
    if extra:
        out += extra
    return out
