"""Two-layer research-learning store for psp-hunter (data layer; the CLI is learnings.py).

Layers (field `scope`):
  global   - a research TECHNIQUE useful for PSP research in any market (query structure, source types, validation habits, why PSPs get missed)
  pattern  - a technique useful for SIMILAR markets, selected by `applies_when` traits (language need, language family, channel type)
  regional - a finding specific to a market and/or payment method (a URL, a PSP that was missed, a local term)

Transferable entries (global / pattern) must be written as techniques. They may not name countries or payment methods; the specific
example that produced them is kept separately in `origin` and shown to agents only as "learned in ...". Region-specific findings are
never injected into other markets. Entries start `proposed`; once the user approves them they apply automatically to every later run.
"""
from __future__ import annotations

import json
import os
import re
import unicodedata
from datetime import date, datetime
from pathlib import Path

import yaml

from psp_common import CONFIG_DIR, load_yaml

FILE = Path(os.environ.get("PSP_HUNTER_LEARNINGS") or Path(__file__).resolve().parent.parent / "learnings" / "learnings.yaml")  # env override: tests only
TYPES = ["missed_psp", "false_positive", "misclassification", "search_strategy", "terminology",
         "source", "market_pattern", "evidence_rule"]
SCOPES = ["global", "pattern", "regional"]
AGENTS = ["local", "cross_border", "both"]
MAX_LEN = 320
CAPS_PER_BRIEF = {"global": 8, "pattern": 6, "regional": 8}
CAPS_APPROVED = {"global": 25, "pattern": 25, "regional": 15}  # regional cap is per market/channel
STALE_DAYS = 548  # ~18 months without confirmation
TRAIT_KEYS = ("language_need", "language", "language_family", "channel_type")
HEADER = ("# Research learnings for psp-hunter. Managed with scripts/learnings.py (see learning_store.py for the layer rules).\n"
          "# scope: global | pattern | regional.  status: proposed (not used) -> approved (used automatically in later runs) -> retired.\n"
          "# Transferable entries are written as techniques; the specific example that produced them is kept in `origin`.\n")


# ------------------------------------------------------------------ IO
def load() -> list[dict]:
    if not FILE.exists():
        return []
    entries = (yaml.safe_load(FILE.read_text(encoding="utf-8")) or {}).get("entries") or []
    for e in entries:
        e.setdefault("scope", "regional")  # entries saved before layers existed
    return entries


def save(entries: list[dict]) -> None:
    FILE.parent.mkdir(parents=True, exist_ok=True)
    FILE.write_text(HEADER + yaml.safe_dump({"entries": entries}, allow_unicode=True, sort_keys=False, width=110), encoding="utf-8")


def by_id(entries, lid):
    for e in entries:
        if e["id"] == lid:
            return e
    raise SystemExit(f"No learning {lid}")


def norm(s: str) -> str:
    return re.sub(r"[\W_]+", "", (s or "").casefold())


def next_id(entries) -> str:
    return "L-%04d" % (max([int(e["id"][2:]) for e in entries] + [0]) + 1)


# ------------------------------------------------------------------ similarity traits
def _channel_kinds(text: str) -> set[str]:
    t = (text or "").lower()
    kinds = set()
    for kind, words in (("card_scheme", ("card scheme", "debit card", "local card", "prepaid card", "card")),
                        ("wallet", ("wallet", "e-wallet", "stored-value", "stored value")),
                        ("qr_bank_transfer", ("qr", "bank transfer", "instant")),
                        ("cash_voucher", ("cash", "voucher", "convenience")),
                        ("carrier_billing", ("carrier", "operator billing")),
                        ("bnpl", ("bnpl", "buy now"))):
        if any(w in t for w in words):
            kinds.add(kind)
    return kinds or {"other"}


def run_traits(markets: list[str], channels: list[str]) -> set[str]:
    lm = load_yaml(CONFIG_DIR / "language_map.yaml")
    cm = load_yaml(CONFIG_DIR / "channel_map.yaml")["channels"]
    traits: set[str] = set()
    for m in markets:
        c = lm["countries"].get(m)
        if c:
            traits.add(f"language_need:{c['need']}")
            for lg in c["languages"]:
                traits.add(f"language:{lg}")
                traits.add(f"language_family:{lg.split('_')[0]}")
    for ch in channels:
        for k in _channel_kinds(cm.get(ch, {}).get("type", "")):
            traits.add(f"channel_type:{k}")
    return traits


def trait_plain(trait: str) -> str:
    key, _, val = trait.partition(":")
    lm = load_yaml(CONFIG_DIR / "language_map.yaml")["languages"]
    if key == "language_need":
        return {"required": "markets where English-only searching is known to miss local PSPs",
                "likely": "markets where a local-language pass is worthwhile",
                "optional": "markets where English usually suffices",
                "both": "markets where local-language research matters"}.get(val, val)
    if key in ("language", "language_family"):
        name = lm.get(val, {}).get("name") or lm.get(val.split("_")[0], {}).get("name") or val
        return f"{name.split(' (')[0]}-language markets"
    if key == "channel_type":
        return {"card_scheme": "card-based payment methods", "wallet": "wallet payment methods", "qr_bank_transfer": "QR / bank-transfer methods",
                "cash_voucher": "cash and voucher methods", "carrier_billing": "carrier billing", "bnpl": "buy-now-pay-later"}.get(val, "similar payment methods")
    return trait


def valid_trait(t: str) -> bool:
    key, _, val = t.partition(":")
    return key in TRAIT_KEYS and bool(val)


# ------------------------------------------------------------------ generality guard
def _psp_names() -> set[str]:
    """PSP names seen in earlier runs (discovery + screened candidates): a transferable lesson must not name them."""
    out: set[str] = set()
    root = Path(__file__).resolve().parents[4] / "outputs" / "psp-hunter"
    for f in list(root.glob("*/raw/*.json")) if root.exists() else []:
        try:
            d = json.loads(f.read_text(encoding="utf-8"))
        except ValueError:
            continue
        for c in (d.get("psps") or []) + ([d["candidate"]] if isinstance(d.get("candidate"), dict) else []):
            out |= {c.get("name"), c.get("brand")} | set(c.get("aliases") or [])
    return {n for n in out if n and len(n) >= 4 and n.isascii()}


def specifics(text: str) -> list[str]:
    """Things a transferable lesson must not contain: country names/codes, payment-method names, PSP names, local-script text."""
    cm = load_yaml(CONFIG_DIR / "channel_map.yaml")["channels"].values()
    countries = load_yaml(CONFIG_DIR / "region_map.yaml")["countries"]
    terms = set(countries.values()) | {n for ch in cm for n in [ch.get("display_name", "")] + list(ch.get("aliases", []))} | _psp_names()
    hits = []
    for t in terms:
        if len(t) >= 3 and t.isascii() and re.search(r"(?<![A-Za-z0-9])" + re.escape(t) + r"(?![A-Za-z0-9])", text, re.I):
            hits.append(t)
    hits += [c for c in countries if re.search(r"(?<![A-Za-z0-9])" + c + r"(?![A-Za-z0-9])", text)]  # ISO codes are case-sensitive
    if any(unicodedata.category(ch).startswith("L") and ord(ch) > 127 for ch in text):
        hits.append("local-language text")
    return sorted(set(hits))


def check_entry(e: dict) -> list[str]:
    errs = []
    if e["type"] not in TYPES:
        errs.append(f"type must be one of {TYPES}")
    if e["scope"] not in SCOPES:
        errs.append(f"scope must be one of {SCOPES}")
    if len(e["lesson"]) > MAX_LEN:
        errs.append(f"lesson is {len(e['lesson'])} chars (max {MAX_LEN}) - keep it to one concrete sentence")
    if e["scope"] in ("global", "pattern"):
        sp = specifics(e["lesson"])
        if sp:
            errs.append(f"a {e['scope']} lesson must describe a technique, not a market finding; it names {sp}. "
                        "Rewrite it generally and put the example in --origin, or use scope regional")
    if e["scope"] == "pattern":
        if not e.get("applies_when"):
            errs.append("a pattern lesson needs --applies-when traits (e.g. language_need:required, language_family:zh, channel_type:wallet)")
        errs += [f"unknown trait '{t}' (keys: {', '.join(TRAIT_KEYS)})" for t in e.get("applies_when") or [] if not valid_trait(t)]
    if e["scope"] == "regional" and not (e.get("market") or e.get("channel")):
        errs.append("a regional lesson needs --market and/or --channel")
    return errs


# ------------------------------------------------------------------ selection
def _fresh(e) -> bool:
    last = datetime.strptime(e.get("last_confirmed") or e.get("approved") or e["added"], "%Y-%m-%d").date()
    return (date.today() - last).days <= STALE_DAYS


def select(entries, markets: list[str], channels: list[str], agent: str):
    """Approved, fresh learnings relevant to this run, per layer: {'global': [...], 'pattern': [...], 'regional': [...]}, plus stale ids."""
    traits = run_traits(markets, channels)
    out = {s: [] for s in SCOPES}
    stale = []
    for e in entries:
        if e["status"] != "approved" or e.get("agent") not in (None, "both", agent):
            continue
        if e["scope"] == "regional":
            if e.get("market") and e["market"] not in markets:
                continue
            if e.get("channel") and e["channel"] not in channels:
                continue
        elif e["scope"] == "pattern" and not (set(e.get("applies_when") or []) & traits):
            continue
        if not _fresh(e):
            stale.append(e["id"])
            continue
        out[e["scope"]].append(e)
    for s in SCOPES:
        if s == "regional":
            out[s].sort(key=lambda e: (-sum(bool(e.get(k)) for k in ("market", "channel")), e["added"]))
        else:
            out[s].sort(key=lambda e: e["added"])
        out[s] = out[s][:CAPS_PER_BRIEF[s]]
    return out, stale


def scope_label(e: dict) -> str:
    """Reader-facing description of where a learning applies."""
    if e["scope"] == "global":
        return "All future PSP research"
    if e["scope"] == "pattern":
        return "Similar markets: " + "; ".join(dict.fromkeys(trait_plain(t) for t in e.get("applies_when") or []))
    bits = " / ".join(x for x in (e.get("market"), e.get("channel")) if x)
    return f"Specific to {bits}" if bits else "Specific to this market"
