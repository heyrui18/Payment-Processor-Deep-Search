#!/usr/bin/env python3
"""Build shortlist.xlsx from a psp-hunter run folder (raw/*.json).

Validates every candidate first (provenance, enums, licence->entity match, channel proof flags,
scoring reproducibility, red-flag consistency) and FAILS LOUDLY naming candidate + field. Nothing
is silently dropped or repaired.

Workbook: flat tables, one record per row, no merged cells, ISO dates, stable column names,
frozen header row, autofilter - suitable for Power Query / Power BI / SharePoint.

Usage:  python build_xlsx.py outputs/psp-hunter/PH_2026-09-28
"""
from __future__ import annotations

import argparse
import sys
from datetime import date
from pathlib import Path

from openpyxl import Workbook
from openpyxl.styles import Font
from openpyxl.utils import get_column_letter

from psp_common import (CONFIG_DIR, RunError, build_tables, iso, load_existing_partners, load_run, load_scoring,
                        validate_run)

SHEETS = [
    ("Summary", "summary", ["candidate", "brand", "legal_entity", "category", "markets", "confirmed_channel_count",
                            "claimed_channel_count", "weighted_score", "confidence", "red_flag_status", "recommendation",
                            "handoff_status", "existing_partner", "requested_pairs_confirmed", "requested_pairs_total",
                            "decision_rule", "next_step", "run_date"]),
    ("Channel Matrix", "channels", ["candidate", "legal_entity", "market", "channel", "status", "evidence_summary",
                                    "source_url", "source_title", "source_date", "date_accessed", "confidence",
                                    "requested", "user_term", "staleness_status", "source_id"]),
    ("Contacts", "contacts", ["candidate", "legal_entity", "contact_type", "contact_value", "person_name",
                              "person_title", "source_url", "date_accessed", "source_title", "source_id"]),
    ("DD Checks", "dd", ["candidate", "legal_entity", "check_category", "check_name", "status", "finding", "confidence",
                         "source_url", "source_title", "date_accessed", "market", "detail_status", "staleness_status",
                         "source_id"]),
    ("Red Flags", "red_flags", ["candidate", "legal_entity", "red_flag", "severity", "status", "evidence", "source_url",
                                "date_accessed", "type", "mandatory_override_type", "source_id"]),
    ("Sources", "sources", ["source_id", "candidate", "source_type", "source_title", "source_url", "publisher",
                            "publication_date", "date_accessed", "reliability", "notes"]),
    ("Scores", "scores", ["candidate", "legal_entity", "dimension", "score", "weight", "weighted_points", "rationale",
                          "evidence_source_ids"]),
]
DATE_COLS = {"source_date", "date_accessed", "publication_date", "run_date"}


def write_workbook(tables: dict, path: Path):
    wb = Workbook()
    wb.remove(wb.active)
    for title, key, cols in SHEETS:
        ws = wb.create_sheet(title)
        ws.append(cols)
        for c in range(1, len(cols) + 1):
            ws.cell(row=1, column=c).font = Font(bold=True)
        for row in tables[key]:
            out = []
            for col in cols:
                v = row.get(col, "")
                if col in DATE_COLS and v:
                    v = iso(v)
                out.append("" if v is None else v)
            ws.append(out)
        for r in ws.iter_rows(min_row=2):
            for cell in r:
                if isinstance(cell.value, date):
                    cell.number_format = "yyyy-mm-dd"
        ws.freeze_panes = "A2"
        ws.auto_filter.ref = f"A1:{get_column_letter(len(cols))}{max(ws.max_row, 1)}"
        for i, col in enumerate(cols, 1):
            longest = max([len(str(col))] + [len(str(r.get(col, ""))) for r in tables[key]] or [10])
            ws.column_dimensions[get_column_letter(i)].width = min(max(12, longest + 2), 60)
    path.parent.mkdir(parents=True, exist_ok=True)
    wb.save(path)


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("run_dir")
    ap.add_argument("--config-dir", default=str(CONFIG_DIR))
    ap.add_argument("--out", default=None, help="default: <run_dir>/shortlist.xlsx")
    args = ap.parse_args()
    cfg_dir = Path(args.config_dir)
    try:
        cfg = load_scoring(cfg_dir)
        run, cands = load_run(Path(args.run_dir))
        errs = validate_run(run, cands, cfg)
    except RunError as e:
        print(f"BUILD FAILED: {e}", file=sys.stderr)
        return 1
    if errs:
        print(f"BUILD FAILED - {len(errs)} validation error(s); nothing was written:", file=sys.stderr)
        for m in errs:
            print("  - " + m, file=sys.stderr)
        return 1
    built = build_tables(run, cands, cfg, load_existing_partners(cfg_dir))
    out = Path(args.out) if args.out else Path(args.run_dir) / "shortlist.xlsx"
    write_workbook(built["tables"], out)
    for w in built["warnings"]:
        print("WARNING:", w)
    t = built["tables"]
    print(f"Wrote {out}")
    print("  " + ", ".join(f"{title}: {len(t[key])} rows" for title, key, _ in SHEETS))
    return 0


if __name__ == "__main__":
    sys.exit(main())
