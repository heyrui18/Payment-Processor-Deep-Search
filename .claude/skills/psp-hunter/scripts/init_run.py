#!/usr/bin/env python3
"""Start a psp-hunter run: expand region, normalise channels, create the output folder.

Region aliases (e.g. SEA, LATAM) are NEVER expanded silently. Without --confirmed the script
prints the expansion and exits with code 3 so the skill can ask the user to confirm first.

Usage:
  python init_run.py --region Philippines --channels "GCash, Maya, 7-Eleven CLIQQ" --depth quick
  python init_run.py --region SEA --channels "GCash, PromptPay" --confirmed
  python init_run.py --channels "Mada"            # region omitted -> inferred from channel_map.yaml (SA)
Outputs (on success): outputs/psp-hunter/{region}_{YYYY-MM-DD}/raw/_run.json  (skeleton)
"""
from __future__ import annotations

import argparse
import json
import sys
from datetime import date
from pathlib import Path

import fetch_guard
from psp_common import (CONFIG_DIR, EXISTING_PARTNER_LABEL, load_existing_partners, load_yaml, norm,
                        sanitize_region)

DEFAULT_PROFILE = ("Digital goods / gaming / prepaid credits, cross-border merchant contracting "
                   "from a Singapore entity.")


def expand_region(text: str, rmap: dict):
    """Return (codes, label, was_alias, error). Splits on commas; each part is a country or an alias."""
    countries = rmap["countries"]
    name_to_code = {norm(v): k for k, v in countries.items()}
    name_to_code.update({norm(k): k for k in countries})
    region_keys = {norm(k): k for k in rmap["regions"]}
    aliases = {norm(k): v for k, v in rmap.get("aliases", {}).items()}
    ambiguous = {norm(a) for a in rmap.get("ambiguous", [])}
    codes, alias_used, labels = [], [], []
    for part in [p.strip() for p in text.split(",") if p.strip()]:
        n = norm(part)
        if n in ambiguous:
            return None, None, True, (f"'{part}' is ambiguous and is not auto-expanded. Ask the user which countries "
                                      f"they mean (known regions: {', '.join(rmap['regions'])}).")
        if n in region_keys or n in aliases:
            key = region_keys.get(n) or aliases[n]
            codes += rmap["regions"][key]
            alias_used.append(f"{part} -> {key}: {', '.join(rmap['regions'][key])}")
            labels.append(key)
        elif n in name_to_code:
            codes.append(name_to_code[n])
            labels.append(name_to_code[n])
        else:
            return None, None, False, f"Unrecognised region/country '{part}'. Add it to config/region_map.yaml or ask the user."
    codes = list(dict.fromkeys(codes))
    return codes, "-".join(dict.fromkeys(labels)), alias_used, None


def normalise_channels(terms: list[str], cmap: dict, markets: list[str]):
    idx: dict[str, list[str]] = {}
    for key, ch in cmap["channels"].items():
        for a in [key, ch.get("display_name", "")] + ch.get("aliases", []):
            idx.setdefault(norm(a), [])
            if key not in idx[norm(a)]:
                idx[norm(a)].append(key)
    chans, pairs, notes = [], [], []
    for t in terms:
        hits = idx.get(norm(t), [])
        if len(hits) > 1:
            raise SystemExit(f"Channel '{t}' is ambiguous between {hits}. Ask the user.")
        if hits:
            key = hits[0]
            ch = cmap["channels"][key]
            applicable = [m for m in markets if m in ch["countries"]]
            note = "" if norm(t) == norm(key) or norm(t) == norm(ch.get("display_name", "")) else \
                f"'{t}' normalised to canonical '{key}' via alias list"
            if not applicable:
                notes.append(f"{t}: canonical {key} is not available in requested markets {markets} - no pairs created")
            chans.append({"user_term": t, "canonical": key, "normalization_note": note, "markets": applicable,
                          "channel_owner": ch.get("channel_owner"), "partner_list_status": ch.get("partner_list_status")})
            pairs += [{"market": m, "channel": key, "user_term": t} for m in applicable]
        else:
            key = "UNMAPPED_" + sanitize_region(t).upper().replace("-", "_")
            notes.append(f"'{t}' is not in channel_map.yaml - kept verbatim as {key}; add it to the map")
            chans.append({"user_term": t, "canonical": key, "normalization_note": "not in channel_map.yaml",
                          "markets": markets, "channel_owner": None, "partner_list_status": "not_searched"})
            pairs += [{"market": m, "channel": key, "user_term": t} for m in markets]
    return chans, pairs, notes


def infer_region(terms: list[str], cmap: dict):
    """Region omitted: markets = countries of the mapped channels. Returns (codes, note) or (None, error)."""
    idx = {}
    for key, ch in cmap["channels"].items():
        for a in [key, ch.get("display_name", "")] + ch.get("aliases", []):
            idx[norm(a)] = key
    codes = []
    for t in terms:
        key = idx.get(norm(t))
        if not key:
            return None, f"Channel '{t}' is not in channel_map.yaml, so its market cannot be inferred - ask the user for the region."
        codes += cmap["channels"][key]["countries"]
    return list(dict.fromkeys(codes)), "markets inferred from channel_map.yaml: " + ", ".join(dict.fromkeys(codes))


def language_plan(codes: list[str], channels: list[dict], lmap: dict) -> list[dict]:
    """Decide automatically which local-language research is needed (config/language_map.yaml)."""
    plan = []
    for m in codes:
        c = lmap["countries"].get(m)
        if not c:
            plan.append({"market": m, "need": "unknown", "languages": [],
                         "note": "market not in language_map.yaml - agent must decide and propose an entry via learnings"})
            continue
        entry = {"market": m, "need": c["need"], "languages": c["languages"], "seed_terms": {}, "channel_local_names": {}}
        for lg in c["languages"]:
            entry["seed_terms"][lg] = lmap["languages"].get(lg, {}).get("terms", {})
            for ch in channels:
                names = lmap.get("channel_local_names", {}).get(ch["canonical"], {}).get(lg)
                if names:
                    entry["channel_local_names"].setdefault(ch["canonical"], {})[lg] = names
        plan.append(entry)
    return plan


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--region", default=None,
                    help="countries or alias; if omitted, inferred from the channel's countries in channel_map.yaml")
    ap.add_argument("--channels", required=True, help="comma-separated, user's own wording")
    ap.add_argument("--depth", default="full", choices=["quick", "full"])
    ap.add_argument("--merchant-profile", default=DEFAULT_PROFILE)
    ap.add_argument("--confirmed", action="store_true", help="user has confirmed the region expansion")
    ap.add_argument("--date", default=date.today().isoformat())
    ap.add_argument("--out-root", default=None, help="default: <repo>/outputs/psp-hunter")
    args = ap.parse_args()

    rmap = load_yaml(CONFIG_DIR / "region_map.yaml")
    cmap = load_yaml(CONFIG_DIR / "channel_map.yaml")
    terms = [t.strip() for t in args.channels.split(",") if t.strip()]
    inferred = None
    if args.region:
        codes, label, alias_used, err = expand_region(args.region, rmap)
    else:
        codes, inferred = infer_region(terms, cmap)
        err = None if codes else inferred
        label = "-".join(codes) if codes else None
        alias_used = [inferred] if codes and len(codes) > 1 else []
        args.region = "(inferred from channel)"
    if err:
        print(err)
        return 2
    if alias_used and not args.confirmed:
        print("REGION ALIAS EXPANSION - user confirmation required before any web research:")
        for a in alias_used:
            print("  " + a)
        print("Re-run with --confirmed after the user agrees.")
        return 3

    chans, pairs, notes = normalise_channels(terms, cmap, codes)
    partners = load_existing_partners()

    repo = Path(__file__).resolve().parents[4]
    root = Path(args.out_root) if args.out_root else repo / "outputs" / "psp-hunter"
    run_id = f"{sanitize_region(label)}_{args.date}"
    run_dir = root / run_id
    (run_dir / "raw").mkdir(parents=True, exist_ok=True)
    meta_path = run_dir / "raw" / "_run.json"
    if meta_path.exists():
        print(f"{meta_path} already exists - not overwriting.")
        return 4
    meta = {
        "run_id": run_id, "date_run": args.date, "region_input": args.region, "markets": codes,
        "region_expansion_confirmed": bool(alias_used) and args.confirmed or not alias_used,
        "region_expansion_note": "; ".join(alias_used) if alias_used else "explicit countries - no alias expansion",
        "depth": args.depth, "merchant_profile": args.merchant_profile,
        "requested_channels": chans, "requested_pairs": pairs, "normalization_notes": notes,
        "region_inference_note": inferred,
        "language_plan": language_plan(codes, chans, load_yaml(CONFIG_DIR / "language_map.yaml")),
        "existing_partners_loaded": partners, "existing_partner_label": EXISTING_PARTNER_LABEL,
        "channel_owner_checks": [], "inaccessible_sources": [], "market_observations": {},
        "candidates_considered_not_scored": [], "assumptions": [],
    }
    meta_path.write_text(json.dumps(meta, indent=2, ensure_ascii=False), encoding="utf-8")
    fetch_guard.activate(run_dir)  # turns the fetch firewall hook on for this run
    print(f"Run folder: {run_dir}  (fetch firewall active)")
    print(f"Markets: {codes}  Depth: {args.depth}")
    for c in chans:
        print(f"  channel '{c['user_term']}' -> {c['canonical']} {c['markets']} {c['normalization_note']}")
    for n in notes:
        print("  NOTE:", n)
    for lp in meta["language_plan"]:
        print(f"  language plan {lp['market']}: {lp['need']} {lp['languages']}")
    print(f"Existing partners loaded: {len(partners)}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
