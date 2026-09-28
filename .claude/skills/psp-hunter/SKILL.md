---
name: psp-hunter
description: >
  Discovers and first-pass screens payment service providers (PSPs), processors, aggregators,
  acquirers and orchestration platforms for specified markets and payment channels, using
  evidence-backed web research, and produces a shortlist workbook (shortlist.xlsx), a report
  and per-candidate raw evidence JSON. Discovery and shortlisting only - shortlisted candidates
  are handed off to the psp-due-diligence skill for full due diligence.
  Trigger when the user asks to find, hunt, source, shortlist, compare or screen PSPs / payment
  providers / payment gateways / acquirers / aggregators for a country or region (e.g. SEA,
  LATAM, Philippines) or for channels such as GCash, Maya, 7-Eleven CLIQQ, PIX, Boleto, OXXO,
  SPEI, PSE, PromptPay, QRIS, DuitNow, FPX, MoMo, ZaloPay, carrier billing, prepaid cards, cash
  vouchers, local cards or BNPL; "who can process X in Y", "find me PSPs for gaming/digital goods",
  "PSP landscape / channel coverage / market entry payments". Do NOT use to run a full 13-section
  due diligence on one named PSP - use psp-due-diligence for that.
---

# PSP Hunter

Web-based discovery + first-pass screening of PSPs for given **markets × payment channels**, scored against a
**merchant profile**. Output is evidence-backed and reproducible; it is *not* due diligence.

## Relationship to `psp-due-diligence` (do not duplicate it)

`psp-due-diligence` (Word report, 13-section framework, its own `references/risk-framework.md` and
`references/research-sources.md`) owns full DD. This skill is the **input layer** for it:

- Never reproduce its 13 sections or risk scoring. Do not modify it.
- Candidates with recommendation **Recommended for full DD** or **Candidate for full DD** are labelled
  `Handoff: psp-due-diligence`. The report's handoff section gives the inputs that skill's Step 1 asks for
  (legal entity, website, jurisdiction, purpose = merchant profile) and points at `raw/{slug}.json`.
- Where useful, reuse its `research-sources.md` register/URL lists for regulators outside `config/regulators.yaml`.

## Inputs (collect before researching; ask only for what is missing)

1. **Region / markets (required).** Countries, a list, or an alias from `config/region_map.yaml` (SEA, LATAM...).
   Run `scripts/init_run.py`; if an alias is used it prints the expansion and exits 3 - **show the expansion to the user and
   wait for confirmation before any web research**, then re-run with `--confirmed`. Ambiguous terms (APAC, Asia, ASEAN...) are
   never auto-expanded - ask which countries.
2. **Payment channels (required).** Preserve the user's wording (`user_term`); `init_run.py` maps aliases to canonical channels
   from `config/channel_map.yaml` and records the normalisation. Unknown channels are kept verbatim as `UNMAPPED_*` - tell the user
   and add them to the map.
3. **Merchant profile.** Default: *Digital goods / gaming / prepaid credits, cross-border merchant contracting from a Singapore
   entity.* A user-supplied profile replaces it everywhere (screening, MCC checks, scoring, red flags, shortlist).
4. **Existing partners.** `config/existing_partners.txt` (one name per line, `#` comments). Never overwrite a populated file. Matching
   candidates are **not** excluded - they carry the label *Existing partner – check coverage expansion*; investigate extra channels,
   markets, local acquiring, settlement options and contracting structures.
5. **Depth.** `quick` (≈10 candidates: discovery, profile, channel verification, basic licensing, basic sanctions/red-flag checks,
   contacts, MCC policy, basic scoring) or `full` (≈25; adds full licensing, corporate, PEP indicators, adverse media, merchant reputation,
   security, safeguarding, settlement, integration, detailed evidence). Default `full`. Required checks per depth: `config/scoring.yaml: required_checks`.

## Evidence standard (non-negotiable)

- Never invent, infer or extrapolate. Each material fact carries `source_url`, `source_title`, `date_accessed`, `confidence` (High/Medium/Low);
  unknowns are `Unverified` / `Not found`.
- Channel **Confirmed** only if evidence ties **candidate + channel + market**. "300+ payment methods globally" proves nothing.
  **Not found** = no supporting public evidence found, *not* "unsupported".
- Source order: channel-owner/scheme partner lists → regulator registers → official PSP sites → API docs → official country/method pages →
  registries → associations → trade press → funding/M&A news → merchant reviews → SEO listicles. Listicles, search snippets and search
  results are **lead sources only** (record them as `search_log` sources; they can never be the sole support for a Confirmed fact).
- Company claim ≠ verified evidence ≠ third-party reporting ≠ absence of evidence (`fact_type`). Allegations are not events.
- Preserve contradictions (both findings, newer authoritative preferred, mark unresolved as needing review).
- Flag evidence older than 12 months (`staleness_status`: Current / Stale / Historical / Unknown - computed by the builder).
- Distinguish *licence → exact legal entity → regulated activity → market*. A parent's licence does not cover the contracting entity;
  do not infer Singapore-entity contracting eligibility because a provider operates in a country.
- Business contacts only (sales/partnership/general emails, contact forms, office addresses, company phones, official company LinkedIn page,
  named people only when the company itself publishes name **and** role). No personal emails/phones/LinkedIn profiles, no inferred addresses.

## Web-research rules

Respect robots.txt, site terms and reasonable request rates. Never bypass CAPTCHAs, logins, paywalls or technical blocks (a 403/"request is
blocked" is recorded, not worked around). For every inaccessible material source record url, purpose, reason, date and the alternative used
in `raw/_run.json → inaccessible_sources`; the report lists them. Regulator/register/partner-list URLs that could not be reached are reported too.

## Workflow (use a task list: one task per phase, complete sequentially)

**0. Setup.** `python .claude/skills/psp-hunter/scripts/init_run.py --region "<region>" --channels "<a, b, c>" --depth quick|full [--merchant-profile "..."] [--confirmed]`
creates `outputs/psp-hunter/{region}_{YYYY-MM-DD}/raw/_run.json` (skeleton) - never overwrites an existing run.

**1. Candidate discovery.** Search each **market × channel separately** (Philippines × GCash, × Maya, × 7-Eleven CLIQQ are three research passes).
For each: channel-owner/scheme information (`channel_map.yaml` owner and partner-list URLs; record whether an official partner list exists), direct
PSP/acquirer support, licensed entities (use `config/regulators.yaml` registers), regional aggregators, global PSPs, orchestration layers. Cross-check across
sources; **deduplicate by legal entity** (brand ↔ legal_entity ↔ parent ↔ relationship in `metadata.entity_relations`; a subsidiary that merely routes to its
parent is one candidate). Assign one category: `local_acquirer | licensed_psp | regional_aggregator | global_cross_border_psp | orchestration_layer | Unverified` - do not
call a reseller/orchestrator a direct acquirer without evidence. Cap ≈10 (quick) / ≈25 (full); list others under `candidates_considered_not_scored`.

**2. Company profile, channel matrix, settlement/contracting.** Fill `candidate.profile`, one channel row per candidate × market × requested channel (plus other relevant
channels with `requested:false`), and `settlement` (payout, disbursement, currencies, timing, settlement country/entity, Singapore-entity eligibility, local incorporation,
sponsor bank, direct vs via another entity).

**3. Contacts.** Business contacts only (see above).

**4. First-pass DD.** Licensing (regulator, licence type/number/status, entity, activity, register URL, date checked; classify Licensed contracting entity / Licensed parent /
Licensed partner-sponsor / Licence not found / Unverified), corporate, sanctions/PEP indicators (statuses: No public match found / Potential match - requires formal screening /
Confirmed match / Unable to verify; always state it is open-source screening, not formal), adverse media (3 years; separate searches per legal entity; local languages where
relevant; Confirmed / Reported allegation / Disputed / Unverified), merchant reputation (patterns need multiple sources; a single anecdote is an *isolated complaint*),
security (Certified / Attested / Claimed / Not found - "bank-grade" is not a certification), **MCC / business-model fit** (read AUP / prohibited & restricted business pages: gaming,
gambling, digital/virtual goods, gift cards, prepaid, stored value, vouchers, credits, crypto, high-risk; Explicitly allowed / Allowed subject to approval / Restricted /
Explicitly prohibited / Unclear; mark `relevant_to_profile:false` for prohibitions outside the profile), fund safeguarding (not inferred from licensing), integration maturity
(API docs, SDK, sandbox, webhooks, developer portal, integration guide as separate fields), commercial transparency (Published / Partially published / Sales-led / Not found).

**5. Sanity check each candidate before writing it** - can I prove: PSP → channel → market? licence → exact entity → activity? Singapore entity → eligible contracting entity?
merchant model → allowed/restricted/prohibited? Can I separate fact / claim / allegation / absence? If not, downgrade (Not found / Claimed / Unverified / Unclear / lower confidence).
Never fill evidence gaps with inference.

**6. Score and flag.** Score the 7 dimensions (1-5, rationale, evidence) per `config/scoring.yaml` (weights total exactly 100; `channel_fit` is recomputed from the matrix; no evidence ⇒ capped).
Record red flags with types from `red_flag_types`. **Overrides**: a *Confirmed* unlicensed-regulated-activity / sanctions hit / materially relevant active enforcement / explicit MCC
prohibition ⇒ **Do not proceed** regardless of score; ambiguous ones ⇒ status `Potential - manual review` ⇒ **Needs manual review**. Recommendation, red-flag status and handoff are
computed by the builder from `recommendation_rules` - do not hand-set them. Set candidate `confidence` separately from the score (source quality, corroboration, freshness,
completeness, unresolved contradictions).

**7. Write raw evidence** `raw/{slug}.json` per `references/candidate_schema.md` (one file per candidate; also complete `raw/_run.json`: market observations, inaccessible sources,
assumptions, considered-but-not-scored).

**8. Build outputs.**
```
python .claude/skills/psp-hunter/scripts/build_xlsx.py   outputs/psp-hunter/<run>   # validates, then writes shortlist.xlsx
python .claude/skills/psp-hunter/scripts/build_report.py outputs/psp-hunter/<run>   # renders report.md from templates/report_template.md
```
`build_xlsx.py` fails loudly (candidate + field) on missing provenance, enum errors, licence/entity mismatch, unproven Confirmed channels, missing requested pairs, non-reproducible scores,
hidden red flags, personal contacts. Fix the JSON - never edit around the validator.

**9. Compare runs (optional).** `python scripts/diff_runs.py <old_run_dir> <new_run_dir>` → `diff.md` + `diff.json` (new/removed candidates, new/lost channels, licence and ownership
changes, new adverse media, red-flag / score / recommendation changes, material source changes).

**10. Reply to the user** with: shortlist and statuses, material red flags, channel gaps, inaccessible sources, assumptions needing confirmation, and the output folder. Say plainly what was
not verified. Offer to launch `psp-due-diligence` for each `Handoff: psp-due-diligence` candidate.

## Outputs

```
outputs/psp-hunter/{region}_{YYYY-MM-DD}/
  shortlist.xlsx   Summary, Channel Matrix, Contacts, DD Checks, Red Flags, Sources, Scores
  report.md
  raw/{candidate_slug}.json   +   raw/_run.json
```
Workbook is flat (no merged cells, ISO dates, stable columns, frozen headers, autofilters) for Power BI / SharePoint / Power Query. `confirmed_channel_count` in Summary counts Confirmed rows including
additional (non-requested) channels; `requested_pairs_confirmed / requested_pairs_total` count only the requested pairs. `DD Checks.status` uses neutral wording - **"No issue identified" is not clearance**.

## Configuration (edit YAML, not code)

| file | purpose |
|---|---|
| `config/region_map.yaml` | region aliases → country codes; ambiguous terms; country names |
| `config/channel_map.yaml` | canonical channels, aliases, owner, official partner-list / docs URLs, `partner_list_status`, `last_verified` |
| `config/regulators.yaml` | regulator, register URLs, licence types, `status` (reachable/unreachable...) per country |
| `config/scoring.yaml` | dimensions, weights (=100), anchors, enums, red-flag types/overrides, shortlist thresholds, recommendation rules, DD status map |
| `config/existing_partners.txt` | existing partner names (never auto-excluded) |
| `scripts/check_urls.py <yaml> --update` | polite reachability check of every `*_url` in a config (honours robots.txt; use `<key>_manual_status` after re-checking a blocked URL by hand) |

Dependencies: Python 3 with `openpyxl` and `PyYAML` (`pip install -r .claude/skills/psp-hunter/requirements.txt`).

## Limitations

Open-source, public information only; not KYB, sanctions/PEP screening, legal, financial-crime or information-security review. Page text is read through fetch tools that summarise pages - quote
sparingly and verify important clauses at the source during full DD.
