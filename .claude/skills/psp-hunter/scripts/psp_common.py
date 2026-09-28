"""Shared logic for psp-hunter scripts: config loading, candidate validation, scoring,
recommendation rules and flat table building. Used by build_xlsx.py, build_report.py
and diff_runs.py so all three agree on how a run is interpreted.

Design rule: nothing here infers facts. It validates provenance, recomputes what can be
recomputed (weighted score, channel_fit, staleness, recommendation) and fails loudly.
"""
from __future__ import annotations

import hashlib
import json
import re
import sys
from datetime import date, datetime
from pathlib import Path

import yaml

if hasattr(sys.stdout, "reconfigure"):
    sys.stdout.reconfigure(encoding="utf-8", errors="replace")
if hasattr(sys.stderr, "reconfigure"):
    sys.stderr.reconfigure(encoding="utf-8", errors="replace")

SKILL_DIR = Path(__file__).resolve().parent.parent
CONFIG_DIR = SKILL_DIR / "config"
EXISTING_PARTNER_LABEL = "Existing partner – check coverage expansion"
REQUIRED_SECTIONS = [
    "candidate", "markets", "channels", "contacts", "licensing", "corporate", "sanctions",
    "adverse_media", "merchant_reputation", "security", "mcc_policy", "safeguarding",
    "integration", "commercial", "settlement", "scores", "red_flags", "sources", "metadata",
]


class RunError(Exception):
    """Raised with a message listing every problem found."""


# ----------------------------------------------------------------------------- config
def load_yaml(path: Path):
    with open(path, encoding="utf-8") as fh:
        return yaml.safe_load(fh)


def load_scoring(config_dir: Path = CONFIG_DIR) -> dict:
    cfg = load_yaml(config_dir / "scoring.yaml")
    total = sum(cfg["weights"].values())
    if total != 100:
        raise RunError(f"scoring.yaml: weights total {total}, must be exactly 100")
    if set(cfg["weights"]) != set(cfg["dimensions"]):
        raise RunError("scoring.yaml: `weights` and `dimensions` must list the same keys")
    return cfg


def load_existing_partners(config_dir: Path = CONFIG_DIR) -> list[str]:
    p = config_dir / "existing_partners.txt"
    if not p.exists():
        return []
    return [l.strip() for l in p.read_text(encoding="utf-8").splitlines()
            if l.strip() and not l.lstrip().startswith("#")]


def norm(s: str) -> str:
    return re.sub(r"[^a-z0-9]+", "", (s or "").lower())


def slugify(s: str) -> str:
    return re.sub(r"[^a-z0-9]+", "-", (s or "").lower()).strip("-") or "x"


def sanitize_region(label: str) -> str:
    return re.sub(r"[^A-Za-z0-9._-]+", "-", label).strip("-.") or "region"


def match_existing_partner(cand: dict, partners: list[str]) -> bool:
    names = {norm(cand["candidate"].get("brand", "")), norm(cand["candidate"].get("legal_entity", ""))}
    names |= {norm(cand["candidate"].get("profile", {}).get("parent_group", {}).get("value", ""))}
    for rel in cand.get("metadata", {}).get("entity_relations", []):
        names |= {norm(rel.get("brand", "")), norm(rel.get("legal_entity", "")), norm(rel.get("parent", ""))}
    names.discard("")
    for p in partners:
        n = norm(p)
        if n and any(n in x or x in n for x in names):
            return True
    return False


# ------------------------------------------------------------------------------ dates
def iso(s, allow_none=True):
    if s in (None, ""):
        if allow_none:
            return None
        raise ValueError("date required")
    if isinstance(s, date):
        return s
    return datetime.strptime(str(s), "%Y-%m-%d").date()


def months_between(older: date, newer: date) -> float:
    return (newer - older).days / 30.44


# ------------------------------------------------------------------------ run loading
def load_run(run_dir: Path):
    run_dir = Path(run_dir)
    raw = run_dir / "raw"
    if not raw.is_dir():
        raise RunError(f"{run_dir}: missing raw/ directory")
    meta_path = raw / "_run.json"
    if not meta_path.exists():
        raise RunError(f"{meta_path}: run metadata file missing")
    run = _read_json(meta_path)
    cands = {}
    for p in sorted(raw.glob("*.json")):
        if p.name.startswith("_"):
            continue
        d = _read_json(p)
        slug = d.get("candidate", {}).get("slug") or p.stem
        if slug != p.stem:
            raise RunError(f"{p.name}: candidate.slug '{slug}' must equal the file name '{p.stem}'")
        cands[slug] = d
    if not cands:
        raise RunError(f"{raw}: no candidate JSON files")
    return run, cands


def _read_json(p: Path):
    try:
        return json.loads(p.read_text(encoding="utf-8"))
    except json.JSONDecodeError as e:
        raise RunError(f"{p.name}: invalid JSON ({e})")


def run_pairs(run: dict) -> list[tuple[str, str]]:
    """Requested (market, canonical channel) pairs."""
    return [(p["market"], p["channel"]) for p in run["requested_pairs"]]


# ----------------------------------------------------------------------- sources
def global_source_id(url: str) -> str:
    return "SRC-" + hashlib.sha1(url.strip().lower().rstrip("/").encode()).hexdigest()[:8].upper()


def source_map(c: dict, cfg: dict) -> dict:
    out = {}
    for s in c.get("sources", []):
        sid = s.get("source_id")
        t = cfg["source_types"].get(s.get("source_type"), {})
        out[sid] = {
            **s,
            "global_id": global_source_id(s.get("source_url", "")),
            "reliability": t.get("reliability", ""),
            "rank": t.get("rank", 99),
        }
    return out


# -------------------------------------------------------------------- validation
class _Errs:
    def __init__(self, slug):
        self.slug, self.items = slug, []

    def add(self, path, msg):
        self.items.append(f"[{self.slug}] {path}: {msg}")


def _enum(e, path, val, allowed, name=None):
    if val not in allowed:
        e.add(path, f"'{val}' not in {name or 'allowed values'} {allowed}")


def _prov(e, path, rec, smap, cfg, *, need_source, need_conf=True):
    sid = rec.get("source_id")
    if sid:
        if sid not in smap:
            e.add(path, f"source_id '{sid}' not found in sources[]")
    elif need_source:
        e.add(path, "missing source_id (every material fact needs source_url + source_title via sources[])")
    if need_conf:
        _enum(e, path + ".confidence", rec.get("confidence"), cfg["enums"]["confidence"])
    if not sid and not rec.get("date_accessed"):
        e.add(path, "no source_id and no date_accessed - access date is mandatory")
    if rec.get("date_accessed"):
        try:
            iso(rec["date_accessed"])
        except ValueError:
            e.add(path + ".date_accessed", f"'{rec['date_accessed']}' is not YYYY-MM-DD")


def validate_candidate(slug: str, c: dict, run: dict, cfg: dict) -> list[str]:
    e = _Errs(slug)
    for sec in REQUIRED_SECTIONS:
        if sec not in c:
            e.add(sec, "required section missing")
    if e.items:
        return e.items
    enums = cfg["enums"]

    # --- sources
    seen = set()
    for i, s in enumerate(c["sources"]):
        p = f"sources[{i}]"
        for k in ("source_id", "source_type", "source_title", "source_url", "publisher", "date_accessed"):
            if not s.get(k):
                e.add(p, f"missing '{k}'")
        if s.get("source_id") in seen:
            e.add(p, f"duplicate source_id {s.get('source_id')}")
        seen.add(s.get("source_id"))
        if s.get("source_type") not in cfg["source_types"]:
            e.add(p, f"source_type '{s.get('source_type')}' unknown")
        url = s.get("source_url", "")
        if s.get("source_type") == "search_log":
            if not url.startswith("websearch:"):
                e.add(p, "search_log source_url must look like 'websearch:<query>'")
        elif not url.startswith("http"):
            e.add(p, f"source_url '{url}' is not an http(s) URL")
        for dk in ("publication_date", "date_accessed"):
            try:
                iso(s.get(dk), allow_none=(dk == "publication_date"))
            except ValueError:
                e.add(f"{p}.{dk}", f"'{s.get(dk)}' is not YYYY-MM-DD")
    smap = source_map(c, cfg)
    lead_only = set(cfg["lead_only_source_types"])

    def is_lead_only(sid):
        return sid in smap and smap[sid]["source_type"] in lead_only

    # --- candidate + profile
    cd = c["candidate"]
    for k in ("slug", "name", "brand", "legal_entity", "category", "summary"):
        if not cd.get(k):
            e.add("candidate." + k, "missing")
    _enum(e, "candidate.category", cd.get("category"), enums["candidate_category"])
    if cd.get("category") == "Unverified" and not cd.get("category_rationale"):
        e.add("candidate.category_rationale", "required when category is Unverified")
    prof = cd.get("profile", {})
    for f in cfg["profile_fields"]:
        rec = prof.get(f)
        if rec is None:
            e.add(f"candidate.profile.{f}", "missing (use value 'Unverified' if not found)")
            continue
        if rec.get("value") in (None, ""):
            e.add(f"candidate.profile.{f}", "empty value (use 'Unverified')")
        elif rec["value"] != "Unverified":
            _enum(e, f"candidate.profile.{f}.fact_type", rec.get("fact_type"), enums["fact_type"])
            _prov(e, f"candidate.profile.{f}", rec, smap, cfg, need_source=True)

    # --- metadata
    md = c["metadata"]
    for k in ("run_id", "depth", "date_run"):
        if not md.get(k):
            e.add("metadata." + k, "missing")
    _enum(e, "metadata.depth", md.get("depth"), enums["depth"])
    try:
        run_date = iso(md.get("date_run"), allow_none=False)
    except ValueError:
        run_date = date.today()
        e.add("metadata.date_run", "not YYYY-MM-DD")
    if md.get("run_id") != run.get("run_id"):
        e.add("metadata.run_id", f"'{md.get('run_id')}' != run '{run.get('run_id')}'")

    # --- channels: every requested pair must have exactly one row
    pairs = run_pairs(run)
    got = {}
    for i, r in enumerate(c["channels"]):
        p = f"channels[{i}]"
        key = (r.get("market"), r.get("channel"))
        got.setdefault(key, []).append(i)
        _enum(e, p + ".status", r.get("status"), enums["channel_status"])
        _enum(e, p + ".staleness_status", r.get("staleness_status", "Unknown"), enums["staleness_status"])
        if not r.get("evidence_summary"):
            e.add(p, "missing evidence_summary")
        _prov(e, p, r, smap, cfg, need_source=r.get("status") != "Not found")
        if r.get("status") == "Confirmed":
            for flag in ("proves_candidate", "proves_channel", "proves_market"):
                if r.get(flag) is not True:
                    e.add(p, f"status Confirmed requires {flag}: true (PSP -> channel -> market must all be evidenced)")
            if r.get("source_id") and is_lead_only(r["source_id"]):
                e.add(p, "Confirmed cannot rest on a lead-only source (SEO listicle / search log)")
            if r.get("confidence") == "Low":
                e.add(p, "Confirmed with Low confidence is contradictory - downgrade to Claimed - unverified")
        for cid in r.get("corroborating_source_ids", []):
            if cid not in smap:
                e.add(p, f"corroborating_source_ids '{cid}' not in sources[]")
        if r.get("status") == "Claimed - unverified" and not r.get("source_id"):
            e.add(p, "Claimed - unverified needs the source of the claim")
        if r.get("requested") is True and key not in pairs:
            e.add(p, f"marked requested but {key} is not in the run's requested_pairs")
    for key in pairs:
        n = len(got.get(key, []))
        if n != 1:
            e.add("channels", f"requested pair {key[0]} x {key[1]} has {n} rows (expected exactly 1) - do not drop pairs")

    # --- contacts
    allowed_ct = cfg["contact_types"]
    for i, r in enumerate(c["contacts"]):
        p = f"contacts[{i}]"
        _enum(e, p + ".contact_type", r.get("contact_type"), allowed_ct)
        if not r.get("contact_value"):
            e.add(p, "missing contact_value")
        _prov(e, p, r, smap, cfg, need_source=True, need_conf=False)
        v = str(r.get("contact_value", "")).lower()
        if "linkedin.com/in/" in v:
            e.add(p, "personal LinkedIn profiles must not be collected")
        if r.get("contact_type") == "named_person" and not (r.get("person_name") and r.get("person_title")):
            e.add(p, "named_person requires person_name AND person_title published by the company itself")
        if r.get("contact_type") != "named_person" and r.get("person_name"):
            e.add(p, "person_name only allowed for contact_type named_person")

    # --- licensing
    has_lic_flag = any(f.get("type") in ("unlicensed_regulated_activity", "licence_scope_mismatch")
                       for f in c["red_flags"])
    for i, r in enumerate(c["licensing"]):
        p = f"licensing[{i}]"
        _enum(e, p + ".relationship", r.get("relationship"), enums["licence_relationship"])
        for k in ("regulator", "market", "finding", "date_checked"):
            if not r.get(k):
                e.add(p, f"missing '{k}'")
        _prov(e, p, r, smap, cfg, need_source=r.get("relationship") not in ("Licence not found", "Unverified"))
        if r.get("relationship") == "Licensed contracting entity":
            for k in ("licence_number", "licensed_entity", "regulated_activity"):
                if not r.get(k):
                    e.add(p, f"'Licensed contracting entity' requires '{k}' (licence -> entity -> activity -> market)")
            if r.get("contracting_entity_basis") not in ("documented", "presumed"):
                e.add(p, "'Licensed contracting entity' requires contracting_entity_basis: 'documented' or 'presumed'")
            if r.get("contracting_entity_basis") == "presumed" and r.get("confidence") == "High":
                e.add(p, "presumed contracting entity cannot carry High confidence")
            if r.get("licensed_entity") and norm(r["licensed_entity"]) != norm(cd.get("legal_entity", "")):
                e.add(p, f"licensed_entity '{r['licensed_entity']}' != candidate legal_entity '{cd.get('legal_entity')}' - "
                         "use 'Licensed parent' / 'Licensed partner/sponsor' or fix the contracting entity")
        if r.get("relationship") in ("Licence not found", "Unverified") and not has_lic_flag:
            e.add(p, "licence not found/unverified requires a red_flag of type unlicensed_regulated_activity "
                     "or licence_scope_mismatch (status Potential - manual review unless proven)")
    if not c["licensing"]:
        e.add("licensing", "at least one licensing record required (use relationship 'Unverified' if nothing found)")

    # --- generic list sections
    def check_list(sec, status_key, enum_name, need_source=True):
        for i, r in enumerate(c[sec]):
            p = f"{sec}[{i}]"
            if status_key:
                _enum(e, f"{p}.{status_key}", r.get(status_key), enums[enum_name])
            if not (r.get("finding") or r.get("event")):
                e.add(p, "missing finding/event text")
            _prov(e, p, r, smap, cfg, need_source=need_source)

    check_list("sanctions", "status", "sanctions_status")
    check_list("adverse_media", "class", "adverse_media_class", need_source=False)
    check_list("merchant_reputation", "pattern", "reputation_pattern")
    check_list("security", "status", "security_status", need_source=False)
    check_list("safeguarding", "status", "safeguarding_status", need_source=False)
    for i, r in enumerate(c["corporate"]):
        p = f"corporate[{i}]"
        for k in ("fact", "value"):
            if not r.get(k):
                e.add(p, f"missing '{k}'")
        _enum(e, p + ".fact_type", r.get("fact_type"), enums["fact_type"])
        _prov(e, p, r, smap, cfg, need_source=True)
    for i, r in enumerate(c["adverse_media"]):
        if r.get("class") not in ("No findings located", "Unverified") and not r.get("source_id"):
            e.add(f"adverse_media[{i}]", "an adverse finding must identify its source")

    # --- MCC policy
    for i, r in enumerate(c["mcc_policy"]):
        p = f"mcc_policy[{i}]"
        _enum(e, p + ".topic", r.get("topic"), cfg["mcc_topics"])
        _enum(e, p + ".status", r.get("status"), enums["mcc_status"])
        _prov(e, p, r, smap, cfg, need_source=r.get("status") != "Unclear")
        if r.get("status") != "Unclear" and r.get("source_id") and is_lead_only(r["source_id"]):
            e.add(p, "MCC status other than Unclear cannot rest on a lead-only source")
    _enum(e, "candidate.mcc_overall", cd.get("mcc_overall"), enums["mcc_status"])
    if any(r.get("status") == "Explicitly prohibited" and r.get("relevant_to_profile", True) for r in c["mcc_policy"]) and not any(
            f.get("type") == "mcc_explicitly_prohibited" for f in c["red_flags"]):
        e.add("red_flags", "an 'Explicitly prohibited' MCC finding requires a red flag of type mcc_explicitly_prohibited")
    if any(r.get("status") == "Confirmed match" for r in c["sanctions"]) and not any(
            f.get("type") == "confirmed_sanctions_hit" for f in c["red_flags"]):
        e.add("red_flags", "a Confirmed sanctions match requires a red flag of type confirmed_sanctions_hit")
    for i, r in enumerate(c["adverse_media"]):
        if r.get("class") == "Confirmed" and r.get("material") is True and not any(
                f.get("type") in ("adverse_media_confirmed", "active_regulatory_enforcement") for f in c["red_flags"]):
            e.add(f"adverse_media[{i}]", "material Confirmed adverse finding requires a red flag (adverse_media_confirmed "
                                          "or active_regulatory_enforcement)")

    # --- integration / commercial / settlement
    integ = c["integration"]
    for item in cfg["integration_items"]:
        r = integ.get(item)
        if r is None:
            e.add(f"integration.{item}", "missing (present: true/false/'Unverified')")
            continue
        if r.get("present") not in (True, False, "Unverified"):
            e.add(f"integration.{item}.present", "must be true, false or 'Unverified'")
        if r.get("present") is True:
            _prov(e, f"integration.{item}", r, smap, cfg, need_source=True)
        elif not r.get("date_accessed") and not r.get("source_id"):
            e.add(f"integration.{item}", "need date_accessed (when absence/unknown was determined)")
    com = c["commercial"]
    _enum(e, "commercial.pricing_status", com.get("pricing_status"), enums["pricing_status"])
    if com.get("pricing_status") in ("Published", "Partially published"):
        _prov(e, "commercial", com, smap, cfg, need_source=True)
    elif not com.get("date_accessed") and not com.get("source_id"):
        e.add("commercial", "need date_accessed")
    st = c["settlement"]
    _enum(e, "settlement.contracting_eligibility", st.get("contracting_eligibility"), enums["contracting_eligibility"])
    if st.get("contracting_eligibility") in ("Eligible - documented", "Conditional", "Not eligible"):
        _prov(e, "settlement", st, smap, cfg, need_source=True)
    elif not st.get("date_accessed") and not st.get("source_id"):
        e.add("settlement", "need date_accessed")
    if st.get("contracting_eligibility") == "Unverified" and not any(
            f.get("type") == "contracting_eligibility_unverified" for f in c["red_flags"]):
        e.add("red_flags", "contracting eligibility Unverified requires a red flag contracting_eligibility_unverified "
                           "(severity Medium) so the gap is visible")

    # --- red flags
    for i, f in enumerate(c["red_flags"]):
        p = f"red_flags[{i}]"
        if f.get("type") not in cfg["red_flag_types"]:
            e.add(p, f"type '{f.get('type')}' not in scoring.yaml red_flag_types")
        _enum(e, p + ".severity", f.get("severity"), enums["severity"])
        _enum(e, p + ".status", f.get("status"), enums["red_flag_status"])
        for k in ("red_flag", "evidence"):
            if not f.get(k):
                e.add(p, f"missing '{k}'")
        _prov(e, p, f, smap, cfg, need_source=False, need_conf=False)

    # --- scores
    sc = c["scores"]
    weights = cfg["weights"]
    for d in weights:
        r = sc.get("dimensions", {}).get(d)
        p = f"scores.dimensions.{d}"
        if r is None:
            e.add(p, "missing dimension")
            continue
        s = r.get("score")
        lo, hi = cfg["score_scale"]["min"], cfg["score_scale"]["max"]
        if not isinstance(s, int) or isinstance(s, bool) or not lo <= s <= hi:
            e.add(p + ".score", f"must be an integer {lo}-{hi}, got {s!r}")
            continue
        if not r.get("rationale"):
            e.add(p, "missing rationale")
        ev = r.get("evidence", [])
        for sid in ev:
            if sid not in smap:
                e.add(p + ".evidence", f"source_id '{sid}' not in sources[]")
        cap = cfg["dimensions"][d]["no_evidence_cap"]
        if not ev and s > cap:
            e.add(p, f"score {s} > no-evidence cap {cap}: no points for information that was not found")
        if ev and all(is_lead_only(x) for x in ev) and s > cap:
            e.add(p, f"score {s} rests only on lead-only sources (cap {cap})")
    if not e.items:
        expect = compute_channel_fit(c, run, cfg)
        got_cf = sc["dimensions"]["channel_fit"]["score"]
        if got_cf != expect:
            e.add("scores.dimensions.channel_fit.score",
                  f"authored {got_cf} but Channel Matrix reproduces {expect} (scoring.yaml channel_fit.auto_rule)")
    _enum(e, "scores.confidence", sc.get("confidence"), enums["confidence"])
    if not sc.get("confidence_rationale"):
        e.add("scores", "missing confidence_rationale")
    if "weighted_score" in sc and not e.items:
        calc = weighted_score(c, cfg)
        if abs(float(sc["weighted_score"]) - calc) > 0.05:
            e.add("scores.weighted_score", f"authored {sc['weighted_score']} != recomputed {calc}")
    if not (md.get("existing_partner_checked") is True):
        e.add("metadata.existing_partner_checked", "must be true (existing_partners.txt was consulted)")
    return e.items


def validate_run(run: dict, cands: dict, cfg: dict) -> list[str]:
    errs = []
    for k in ("run_id", "region_input", "markets", "requested_pairs", "requested_channels", "depth",
              "merchant_profile", "date_run", "region_expansion_confirmed", "inaccessible_sources"):
        if k not in run:
            errs.append(f"[_run] missing '{k}'")
    if errs:
        return errs
    if run["depth"] not in cfg["enums"]["depth"]:
        errs.append(f"[_run] depth '{run['depth']}' invalid")
    cap = 10 if run["depth"] == "quick" else 25
    if len(cands) > cap + 2:
        errs.append(f"[_run] {len(cands)} candidates exceeds depth cap of ~{cap}")
    for slug, c in cands.items():
        errs += validate_candidate(slug, c, run, cfg)
    for i, s in enumerate(run["inaccessible_sources"]):
        for k in ("url", "purpose", "reason", "date_accessed"):
            if not s.get(k):
                errs.append(f"[_run] inaccessible_sources[{i}] missing '{k}'")
    if run["depth"] == "full":
        need = set(cfg["required_checks"]["full"])
        for slug, c in cands.items():
            have = present_check_categories(c)
            miss = need - have
            if miss:
                errs.append(f"[{slug}] full depth requires checks {sorted(miss)} (record them, even as Unverified/Not found)")
    else:
        need = set(cfg["required_checks"]["quick"])
        for slug, c in cands.items():
            miss = need - present_check_categories(c)
            if miss:
                errs.append(f"[{slug}] quick depth requires checks {sorted(miss)}")
    return errs


def present_check_categories(c: dict) -> set:
    m = {"licensing": "licensing", "corporate": "corporate", "sanctions": "sanctions", "pep": "pep",
         "adverse_media": "adverse_media", "merchant_reputation": "merchant_reputation", "security": "security",
         "mcc_policy": "mcc_policy", "safeguarding": "safeguarding"}
    have = {k for k, sec in m.items() if c.get(sec) or (k == "pep" and any(
        "pep" in str(r.get("list_or_method", "")).lower() for r in c.get("sanctions", [])))}
    have |= {"settlement", "integration", "commercial"} if c.get("settlement") and c.get("integration") and c.get("commercial") else set()
    return have


# ----------------------------------------------------------------------- scoring
def weighted_score(c: dict, cfg: dict) -> float:
    mx = cfg["score_scale"]["max"]
    total = sum(c["scores"]["dimensions"][d]["score"] * w for d, w in cfg["weights"].items())
    return round(total / mx, 1)


def compute_channel_fit(c: dict, run: dict, cfg: dict) -> int:
    pairs = set(run_pairs(run))
    rows = {(r["market"], r["channel"]): r for r in c["channels"]}
    total = len(pairs)
    confirmed = sum(1 for p in pairs if rows.get(p, {}).get("status") == "Confirmed")
    claimed = sum(1 for p in pairs if rows.get(p, {}).get("status") == "Claimed - unverified")
    rule = cfg["dimensions"]["channel_fit"]["auto_rule"]
    if total == 0:
        return rule["none_confirmed_none_claimed"]
    if confirmed == 0:
        return rule["none_confirmed_some_claimed"] if claimed else rule["none_confirmed_none_claimed"]
    share = confirmed / total
    if share == 1:
        return rule["share_eq_1"]
    if share < 1 / 3:
        return rule["share_lt_1_3"]
    if share < 2 / 3:
        return rule["share_lt_2_3"]
    return rule["share_lt_1"]


def evaluate(c: dict, run: dict, cfg: dict, partners: list[str] | None = None) -> dict:
    pairs = set(run_pairs(run))
    rows = c["channels"]
    req = [r for r in rows if (r["market"], r["channel"]) in pairs]
    confirmed_req = sum(1 for r in req if r["status"] == "Confirmed")
    ws = weighted_score(c, cfg)
    conf = c["scores"]["confidence"]
    order = cfg["confidence_order"]
    types = cfg["red_flag_types"]
    active = [f for f in c["red_flags"] if f["status"] != "Dismissed"]
    conf_override = [f for f in active if f["status"] == "Confirmed" and types[f["type"]]["override"]]
    pot_override = [f for f in active if f["status"] == "Potential - manual review" and types[f["type"]]["override"]]
    open_high = [f for f in active if f["severity"] in ("Critical", "High")]
    sl = cfg["shortlist"]
    facts = {
        "confirmed_override_red_flag": bool(conf_override),
        "potential_override_red_flag": bool(pot_override),
        "below_min_confirmed_channels": confirmed_req < sl["min_confirmed_requested_channels"],
        "score_ge_recommended_and_confidence_ok_and_no_open_high_flags":
            ws >= sl["recommended_min_score"] and order.index(conf) >= order.index(sl["recommended_min_confidence"])
            and not open_high,
        "score_ge_candidate": ws >= sl["candidate_min_score"],
        "low_confidence": conf == "Low",
        "default": True,
    }
    rec, rid = None, None
    for rule in cfg["recommendation_rules"]:
        if facts[rule["when"]]:
            rec, rid = rule["result"], rule["id"]
            break
    if conf_override:
        rf = "Mandatory - confirmed"
    elif pot_override:
        rf = "Escalate - manual review"
    elif active:
        rf = "Non-mandatory flags only"
    else:
        rf = "None recorded"
    hand = cfg["handoff"]
    shortlisted = rec in hand["shortlisted_recommendations"]
    partner = bool(partners) and match_existing_partner(c, partners)
    return {
        "weighted_score": ws, "recommendation": rec, "rule_id": rid, "confidence": conf,
        "red_flag_status": rf, "handoff_status": hand["label"] if shortlisted else "Not handed off",
        "shortlisted": shortlisted, "confirmed_requested": confirmed_req, "requested_total": len(pairs),
        "confirmed_channel_count": sum(1 for r in rows if r["status"] == "Confirmed"),
        "claimed_channel_count": sum(1 for r in rows if r["status"] == "Claimed - unverified"),
        "existing_partner": EXISTING_PARTNER_LABEL if partner else "",
        "override_flags": [f["red_flag"] for f in conf_override + pot_override],
    }


# ------------------------------------------------------------------ flat tables
def _res(rec: dict, smap: dict) -> dict:
    s = smap.get(rec.get("source_id"), {})
    return {
        "source_id": s.get("global_id", ""),
        "source_url": s.get("source_url", "") if not str(s.get("source_url", "")).startswith("websearch:") else s.get("source_url", ""),
        "source_title": s.get("source_title", ""),
        "source_date": s.get("publication_date") or "",
        "date_accessed": rec.get("date_accessed") or s.get("date_accessed") or "",
    }


def staleness(rec: dict, res: dict, run_date: date, cfg: dict) -> str:
    if rec.get("staleness_status") == "Historical":
        return "Historical"
    sd = res.get("source_date")
    if not sd:
        return "Unknown"
    return "Stale" if months_between(iso(sd), run_date) > cfg["staleness_months"] else "Current"


def build_tables(run: dict, cands: dict, cfg: dict, partners: list[str]) -> dict:
    run_date = iso(run["date_run"])
    pairs = set(run_pairs(run))
    T = {k: [] for k in ("summary", "channels", "contacts", "dd", "red_flags", "sources", "scores")}
    warnings = []
    dmap = cfg["dd_status_map"]

    def dd(cd, cat, name, status, finding, conf, res, market="", detail="", stale=""):
        T["dd"].append({
            "candidate": cd["candidate"]["brand"], "legal_entity": cd["candidate"]["legal_entity"],
            "check_category": cat, "check_name": name, "status": status, "finding": finding,
            "confidence": conf or "", "source_url": res["source_url"], "source_title": res["source_title"],
            "date_accessed": res["date_accessed"], "market": market, "detail_status": detail,
            "staleness_status": stale, "source_id": res["source_id"],
        })

    for slug, c in cands.items():
        cd = c["candidate"]
        smap = source_map(c, cfg)
        ev = evaluate(c, run, cfg, partners)
        brand, le = cd["brand"], cd["legal_entity"]
        T["summary"].append({
            "candidate": brand, "brand": brand, "legal_entity": le, "category": cd["category"],
            "markets": ";".join(c["markets"]), "confirmed_channel_count": ev["confirmed_channel_count"],
            "claimed_channel_count": ev["claimed_channel_count"], "weighted_score": ev["weighted_score"],
            "confidence": ev["confidence"], "red_flag_status": ev["red_flag_status"],
            "recommendation": ev["recommendation"], "handoff_status": ev["handoff_status"],
            "existing_partner": ev["existing_partner"],
            "requested_pairs_confirmed": ev["confirmed_requested"], "requested_pairs_total": ev["requested_total"],
            "decision_rule": ev["rule_id"], "next_step": cd.get("next_step", ""), "run_date": run["date_run"],
        })
        for r in c["channels"]:
            res = _res(r, smap)
            key = (r["market"], r["channel"])
            st = staleness(r, res, run_date, cfg)
            if r.get("staleness_status") not in (None, "Unknown", st) and r.get("staleness_status") != "Historical":
                warnings.append(f"[{slug}] channel {key}: authored staleness '{r.get('staleness_status')}' replaced by computed '{st}'")
            T["channels"].append({
                "candidate": brand, "legal_entity": le, "market": r["market"], "channel": r["channel"],
                "status": r["status"], "evidence_summary": r["evidence_summary"], "source_url": res["source_url"],
                "source_title": res["source_title"], "source_date": res["source_date"],
                "date_accessed": res["date_accessed"], "confidence": r.get("confidence", ""),
                "requested": "Y" if key in pairs else "N", "user_term": r.get("user_term", ""),
                "staleness_status": st, "source_id": res["source_id"],
            })
        for r in c["contacts"]:
            res = _res(r, smap)
            T["contacts"].append({
                "candidate": brand, "legal_entity": le, "contact_type": r["contact_type"],
                "contact_value": r["contact_value"], "person_name": r.get("person_name", ""),
                "person_title": r.get("person_title", ""), "source_url": res["source_url"],
                "date_accessed": res["date_accessed"], "source_title": res["source_title"], "source_id": res["source_id"],
            })
        for r in c["licensing"]:
            res = _res(r, smap)
            name = f"{r['regulator']} - {r.get('licence_type') or 'licence'}"
            fnd = r["finding"]
            if r.get("licence_number"):
                fnd = f"{fnd} [licence no. {r['licence_number']}; entity: {r.get('licensed_entity','')}; activity: {r.get('regulated_activity','')}]"
            if r.get("contracting_entity_basis") == "presumed":
                fnd += " [contracting entity PRESUMED, not documented]"
            dd(c, "licensing", name, dmap["licence_relationship"][r["relationship"]], fnd, r.get("confidence"),
               {**res, "date_accessed": r.get("date_checked") or res["date_accessed"]}, r["market"], r["relationship"],
               staleness(r, res, run_date, cfg))
        for r in c["corporate"]:
            res = _res(r, smap)
            dd(c, "corporate", r["fact"], "No issue identified" if r["fact_type"] != "company claim" else "Unverified",
               f"{r['value']} ({r['fact_type']})", r.get("confidence"), res, "", r["fact_type"])
        for r in c["sanctions"]:
            res = _res(r, smap)
            dd(c, "sanctions", r.get("list_or_method", "open-source screening"), dmap["sanctions_status"][r["status"]],
               r["finding"] + " (open-source screening only; not a substitute for formal sanctions/PEP screening)",
               r.get("confidence"), res, "", r["status"])
        for r in c["adverse_media"]:
            res = _res(r, smap)
            dd(c, "adverse_media", r.get("event", "adverse media search")[:80], dmap["adverse_media_class"][r["class"]],
               r.get("finding") or r["event"], r.get("confidence"), res, "", r["class"], staleness(r, res, run_date, cfg))
        for r in c["merchant_reputation"]:
            res = _res(r, smap)
            dd(c, "merchant_reputation", r.get("topic", "merchant reputation"), dmap["reputation_pattern"][r["pattern"]],
               r["finding"], r.get("confidence"), res, "", r["pattern"])
        for r in c["security"]:
            res = _res(r, smap)
            dd(c, "security", r.get("standard", "security"), dmap["security_status"][r["status"]],
               r.get("finding") or r.get("event", ""), r.get("confidence"), res, "", r["status"],
               staleness(r, res, run_date, cfg))
        for r in c["mcc_policy"]:
            res = _res(r, smap)
            rel = r.get("relevant_to_profile", True)
            dd(c, "mcc_policy", r["topic"], dmap["mcc_status"][r["status"]] if rel else "No issue identified",
               r["finding"] if rel else "(not relevant to this merchant profile) " + r["finding"], r.get("confidence"), res, "",
               r["status"], staleness(r, res, run_date, cfg))
        for r in c["safeguarding"]:
            res = _res(r, smap)
            dd(c, "safeguarding", r.get("topic", "fund safeguarding"), dmap["safeguarding_status"][r["status"]],
               r.get("finding", ""), r.get("confidence"), res, "", r["status"])
        st = c["settlement"]
        res = _res(st, smap)
        details = "; ".join(f"{k}={st[k]}" for k in ("payout_capability", "settlement_currencies", "settlement_timing",
                                                    "settlement_country", "settlement_entity", "sg_entity_can_contract",
                                                    "local_incorporation_required", "sponsor_bank", "contracts_directly")
                            if st.get(k) not in (None, ""))
        dd(c, "settlement", "contracting eligibility (Singapore merchant entity)",
           dmap["contracting_eligibility"][st["contracting_eligibility"]], (st.get("finding", "") + " " + details).strip(),
           st.get("confidence"), res, "", st["contracting_eligibility"])
        for item in cfg["integration_items"]:
            r = c["integration"][item]
            res = _res(r, smap)
            dd(c, "integration", item, dmap["integration_item"][str(r["present"]).lower() if isinstance(r["present"], bool) else r["present"]],
               r.get("note", ""), r.get("confidence"), res, "", str(r["present"]))
        com = c["commercial"]
        res = _res(com, smap)
        dd(c, "commercial", "pricing transparency", dmap["pricing_status"][com["pricing_status"]],
           com.get("finding", ""), com.get("confidence"), res, "", com["pricing_status"], staleness(com, res, run_date, cfg))
        for f in c["red_flags"]:
            res = _res(f, smap)
            t = cfg["red_flag_types"][f["type"]]
            T["red_flags"].append({
                "candidate": brand, "legal_entity": le, "red_flag": f["red_flag"], "severity": f["severity"],
                "status": f["status"], "evidence": f["evidence"], "source_url": res["source_url"],
                "date_accessed": res["date_accessed"], "type": f["type"],
                "mandatory_override_type": "Y" if t["override"] else "N", "source_id": res["source_id"],
            })
        w = cfg["weights"]
        for d, r in c["scores"]["dimensions"].items():
            T["scores"].append({
                "candidate": brand, "legal_entity": le, "dimension": d, "score": r["score"], "weight": w[d],
                "weighted_points": round(r["score"] * w[d] / cfg["score_scale"]["max"], 2),
                "rationale": r["rationale"], "evidence_source_ids": ";".join(smap[x]["global_id"] for x in r.get("evidence", [])),
            })
        for sid, s in smap.items():
            T["sources"].append({
                "source_id": s["global_id"], "candidate": brand, "source_type": s["source_type"],
                "source_title": s["source_title"], "source_url": s["source_url"], "publisher": s["publisher"],
                "publication_date": s.get("publication_date") or "", "date_accessed": s["date_accessed"],
                "reliability": s["reliability"], "notes": s.get("notes", ""),
            })
    return {"tables": T, "warnings": warnings}


def channel_gaps(run: dict, cands: dict) -> list[dict]:
    """Requested market x channel pairs where no candidate has Confirmed support."""
    out = []
    for m, ch in run_pairs(run):
        best = "Not found"
        claimed = []
        for slug, c in cands.items():
            for r in c["channels"]:
                if (r["market"], r["channel"]) == (m, ch):
                    if r["status"] == "Confirmed":
                        best = "Confirmed"
                    elif r["status"] == "Claimed - unverified":
                        claimed.append(c["candidate"]["brand"])
        if best != "Confirmed":
            out.append({"market": m, "channel": ch, "claimed_by": claimed})
    return out
