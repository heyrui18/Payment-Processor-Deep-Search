# Payment-Processor-Deep-Search

Claude Code skill **`psp-hunter`**: evidence-backed web discovery and first-pass screening of payment service providers
(PSPs, processors, aggregators, acquirers, orchestration platforms) for given **markets × payment channels**, scored against a
**merchant profile**. It is a discovery layer only: shortlisted candidates are handed off to the `psp-due-diligence` skill, which owns
the full 13-section due diligence.

- Skill: `.claude/skills/psp-hunter/` (`SKILL.md` has the full workflow, inputs, evidence standard and output rules)
- Requirements: Python 3 and `pip install -r .claude/skills/psp-hunter/requirements.txt` (openpyxl, PyYAML)
- Output per run, in `outputs/psp-hunter/{region}_{YYYY-MM-DD}/`: `shortlist.xlsx`, `report.md`, `raw/*.json`
- Use: open this folder as a Claude Code project, or copy `.claude/skills/psp-hunter/` into another project

## What it does differently

- **Evidence-backed.** Every material fact carries `source_url`, `source_title`, `date_accessed` and a confidence rating. Unknowns stay `Unverified` or `Not found`; nothing is inferred.
- **Channel support is only "Confirmed" when a source ties the PSP, the channel and the market together.** "300+ payment methods globally" proves nothing. "Not found" means no supporting public evidence was found, not that the channel is unsupported.
- **Red flags override scores.** A confirmed unlicensed-activity, sanctions, enforcement or MCC-prohibition flag forces *Do not proceed*; an ambiguous one forces *Needs manual review*, whatever the numeric score.
- **Fails loudly.** The workbook builder rejects missing provenance, unproven Confirmed channels, dropped requested pairs, licence/entity mismatches, hidden red flags, personal contacts and scores that can't be reproduced.

## Examples

### 1. Ask in plain language

> Find PSPs for the Philippines that support GCash, Maya and 7-Eleven CLIQQ. Quick depth.

> Screen PSPs across SEA for PromptPay, QRIS and GCash for a gaming merchant contracting from Singapore.

> Who can process PIX and Boleto in Brazil for prepaid credits? Full depth.

The skill asks for anything missing (markets, channels, merchant profile, depth). The default profile is *digital goods / gaming / prepaid credits,
cross-border merchant contracting from a Singapore entity*; supply your own and it replaces the default in screening, scoring and red flags.

### 2. Region aliases are confirmed, never silently expanded

```bash
python .claude/skills/psp-hunter/scripts/init_run.py --region SEA --channels "GCash, PromptPay" --depth quick
```
```
REGION ALIAS EXPANSION - user confirmation required before any web research:
  SEA -> SEA: SG, MY, ID, TH, PH, VN
Re-run with --confirmed after the user agrees.
```
Ambiguous terms such as `APAC` or `ASEAN` are refused and you are asked which countries you mean. For explicit countries:

```bash
python .claude/skills/psp-hunter/scripts/init_run.py --region Philippines --channels "GCash, Maya, 7-Eleven CLIQQ" --depth quick
```
Channel wording is preserved and normalised through `config/channel_map.yaml` (for example, "PayMaya" maps to the canonical `MAYA`).

### 3. Build the outputs after the research is written to `raw/*.json`

```bash
python .claude/skills/psp-hunter/scripts/build_xlsx.py   outputs/psp-hunter/PH_2026-09-28
python .claude/skills/psp-hunter/scripts/build_report.py outputs/psp-hunter/PH_2026-09-28
```
If validation fails, nothing is written and each problem names the candidate and field, for example:
```
BUILD FAILED - 2 validation error(s); nothing was written:
  - [xendit] channels[0]: status Confirmed requires proves_market: true (PSP -> channel -> market must all be evidenced)
  - [dlocal] channels: requested pair PH x SEVEN_ELEVEN_CLIQQ has 0 rows (expected exactly 1) - do not drop pairs
```

### 4. Worked example: Philippines quick run (2026-09-28)

Requested: GCash, Maya, 7-Eleven CLIQQ · merchant profile: digital goods / gaming / prepaid credits, Singapore contracting entity · 9 candidates screened.

| Candidate | Requested pairs Confirmed | Score | Confidence | Result |
|---|---|---|---|---|
| Xendit (incl. Dragonpay) | 3/3 | 61 | Medium | Candidate for full DD → `Handoff: psp-due-diligence` |
| 2C2P | 2/3 | 56 | Medium | Candidate for full DD → `Handoff: psp-due-diligence` |
| HitPay | 1/3 | 53 | Medium | Candidate for full DD → `Handoff: psp-due-diligence` |
| Antom | 2/3 | 53 | Medium | Candidate for full DD → `Handoff: psp-due-diligence` |
| dLocal | 2/3 | 51 | Medium | Candidate for full DD → `Handoff: psp-due-diligence` |
| PayMongo | 2/3 | 61 | Medium | Needs manual review (policy lists "cross-border acquiring" as prohibited) |
| EBANX | 2/3 | 50 | Low | Needs manual review (no BSP-registered entity found) |
| Nuvei | 1/3 | 37 | Medium | Needs manual review (no BSP entity found; FTC settlement announced 2026-09-04) |
| AltPayNet | 0/3 | 42 | Low | Needs manual review (GCash only claimed, 2021 company post) |

What the run found, all from the sources cited in the workbook:
- No candidate reached "Recommended for full DD" (score ≥ 70, Medium+ confidence, no open High/Critical flags).
- 7-Eleven CLIQQ is the thinnest channel: Confirmed only for Xendit; GCash is Confirmed for 8 of 9 candidates and Maya for 6 of 9.
- No official GCash, Maya or CLIQQ list of authorised PSPs was located, so channel support rests on each PSP's own documentation.
- Only 4 of 314 rows on the BSP operator-of-payment-system register carry the merchant-acquisition marker, none of them a candidate, so merchant-acquiring authority is unproven for every candidate.
- Singapore-entity contracting eligibility was unverified for every candidate.

Example channel-matrix rows (one row per candidate × market × channel; `Not found` still carries the sources checked):

| candidate | market | channel | status | confidence | evidence_summary (shortened) |
|---|---|---|---|---|---|
| Xendit | PH | SEVEN_ELEVEN_CLIQQ | Confirmed | High | Dedicated CliQQ docs page (PHP 50-50,000, no refunds) and listed in the PH channel table |
| HitPay | PH | MAYA | Claimed - unverified | Low | Only search snippets of blog posts claim it; HitPay's own PH page omits Maya |
| PayMongo | PH | SEVEN_ELEVEN_CLIQQ | Not found | Medium | Product page lists no 7-Eleven/OTC method; docs page returned "Page not found" |

Example red flag (status `Potential - manual review`, so the recommendation becomes *Needs manual review* regardless of PayMongo's 61 score):

> **PayMongo**: "Cross-border acquiring" listed as a prohibited business, which may exclude a Singapore contracting entity. Scope is undefined, so it is not treated as a confirmed prohibition.

### 5. Workbook tabs (flat tables for Power BI / SharePoint / Power Query)

| Tab | One row per |
|---|---|
| Summary | candidate (scores, confidence, red-flag status, recommendation, handoff status) |
| Channel Matrix | candidate × market × channel |
| Contacts | business contact (company emails, forms, addresses; no personal details) |
| DD Checks | check (licensing, sanctions, adverse media, MCC policy, settlement, integration, pricing) |
| Red Flags | red flag |
| Sources | source, with a stable `SRC-xxxxxxxx` id |
| Scores | candidate × scoring dimension, with rationale and evidence |

Dates are ISO (`YYYY-MM-DD`), there are no merged cells, headers are frozen with autofilters, and `DD Checks.status` uses neutral wording: "No issue identified" is **not** clearance.

### 6. Compare two runs

```bash
python .claude/skills/psp-hunter/scripts/diff_runs.py outputs/psp-hunter/PH_2026-09-28 outputs/psp-hunter/PH_2026-12-28
```
The diff is semantic (not a JSON blob comparison) and writes `diff.md` and `diff.json`. Illustrative output from a test against a deliberately modified copy of the run:
```
New candidates (1): Paynamics (Paynamics Technologies, Inc.)
Removed candidates (1): AltPayNet (ALTPAYNET CORP.)

## 2c2p
- channel_lost: {"market": "PH", "channel": "MAYA", "from": "Confirmed", "to": "Not found"}
## nuvei
- red_flag_changed: {"field": "status", "from": "Potential - manual review", "to": "Confirmed"}
- recommendation_change: {"from": "Needs manual review", "to": "Do not proceed"}
```

### 7. Keep the config honest

```bash
python .claude/skills/psp-hunter/scripts/check_urls.py .claude/skills/psp-hunter/config/regulators.yaml --update
```
Checks every `*_url` politely (honours robots.txt) and records `reachable`, `blocked_automated` or `unreachable`. URLs that block automation are recorded, never bypassed;
after re-checking by hand, set `<key>_manual_status` so the script keeps your result.

## Configuration

| File | Purpose |
|---|---|
| `config/region_map.yaml` | Region aliases (SEA, LATAM) to country codes; ambiguous terms |
| `config/channel_map.yaml` | 53 canonical SEA/LATAM channels: aliases, owner, official partner-list and docs URLs, `partner_list_status` (44 are still `not_searched`) |
| `config/regulators.yaml` | Regulator and licence-register URLs for 12 countries with reachability status |
| `config/scoring.yaml` | Dimensions, weights (must total 100), enums, red-flag overrides, shortlist thresholds, recommendation rules |
| `config/existing_partners.txt` | Existing partners: labelled *Existing partner – check coverage expansion*, never excluded |

## Limits

Open-source public information only: not KYB, sanctions/PEP screening, legal, financial-crime or information-security review. Sanctions checks are web searches,
not queries of the official lists. Page text is read through tools that summarise pages, so verify important clauses at the source during full DD.
