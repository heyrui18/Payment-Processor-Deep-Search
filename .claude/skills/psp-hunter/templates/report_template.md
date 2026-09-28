# PSP Hunter Report — {{run_title}}

_Run ID: {{run_id}} · Run date: {{date_run}} · Depth: {{depth}}_
_Merchant profile screened against: {{merchant_profile}}_

> Discovery and first-pass screening only. Shortlisted candidates are handed off to the existing
> `psp-due-diligence` skill, which owns the full 13-section board-level due diligence.

## 1. Executive Summary

{{executive_summary}}

## 2. Market Landscape

{{market_landscape}}

## 3. Candidate Shortlist

{{candidate_shortlist}}

## 4. All Candidates Screened

{{all_candidates}}

## 5. Channel Gaps

Requested market × channel pairs where **no candidate has Confirmed support**. "Not found" means no
supporting public evidence was found in this run — it does **not** mean the provider does not support the channel.

{{channel_gaps}}

## 6. Red Flags

{{red_flags}}

## 7. Handoff to `psp-due-diligence`

{{handoff}}

## 8. Methodology / Limitations

This report is based on publicly available open-source information and is intended for discovery and preliminary screening only. It is not a substitute for formal KYB, sanctions/PEP screening, legal review, financial-crime-risk review, information-security review, or the organization's full PSP due-diligence process.

**How to read the statuses**

- Channel status is per candidate × market × channel: *Confirmed* (evidence ties the candidate, the channel and the market together), *Claimed – unverified*, or *Not found* (no supporting public evidence found; not a statement that it is unsupported).
- Weighted score is reproducible from `config/scoring.yaml` (weights sum to 100) and the per-dimension scores in `raw/*.json`. Numerical scores never override red-flag rules: a confirmed override red flag forces *Do not proceed*; an unresolved one forces *Needs manual review*.
- Confidence (High/Medium/Low) reflects source quality, corroboration, freshness and completeness — it is separate from the score.
- Sanctions/PEP: open-source web screening only. No public match found ≠ cleared.
- Evidence older than {{staleness_months}} months is flagged Stale in the workbook.

**Inaccessible or unreachable material sources**

{{inaccessible_sources}}

**Regulator registers and channel partner lists**

{{registers_and_partner_lists}}

**Assumptions and notes**

{{assumptions}}

**Files:** `shortlist.xlsx` (Summary, Channel Matrix, Contacts, DD Checks, Red Flags, Sources, Scores), `raw/*.json` (full provenance per candidate).
