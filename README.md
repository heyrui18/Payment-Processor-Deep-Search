# Payment-Processor-Deep-Search

**Find the right payment providers for a country and payment method, backed by real sources.**

Say you want to accept GCash in the Philippines, or PIX in Brazil. Which payment companies can actually handle that for you?
This tool is a Claude Code skill that researches the web, builds a shortlist, and shows the evidence behind every claim, so you can
see what is proven and what is only a company's marketing.

It is a first screening step, not a final decision. The best candidates are passed on to the `psp-due-diligence` skill for a full
background check.

**What you get from each search**
- An Excel shortlist comparing the providers (scores, risks, contacts and sources)
- A short written report with the main findings and recommended next steps
- The detailed evidence for every provider, so you can check it yourself

**How to use it:** open this folder in Claude Code and describe what you need, for example
"Find providers for GCash and Maya in the Philippines", or simply "Extract PSPs for payment method Mada".
(Needs Python 3 with `openpyxl` and `PyYAML`; see `SKILL.md` for setup details.)

## How it works

1. **Discovery.** Two independent Opus research agents work in parallel: a **local / regional PSP researcher** (providers native to or established in the market) and a **cross-border PSP researcher** (international and global providers that can process the method there). Their findings are merged and de-duplicated by legal entity, and disagreements between them are kept visible instead of silently resolved.
2. **Local-language research, automatically.** Each market is marked as needing local-language search (required, likely or optional) and the agents get the local terms to start from. You never have to ask for it.
3. **Screening (optional, on request).** The top candidates are screened in depth (licensing, business-model fit, settlement, security, reputation, scoring) and shortlisted; the best ones are handed to `psp-due-diligence`.
4. **Learning.** Useful discoveries become reusable research learnings that improve later runs (see below).
5. **A readable summary.** Key findings first, a shortlist with direct links to each PSP's official page, risks and next steps, with process detail collapsed at the end.

## Why you can trust the results

- **Everything has a source.** Each fact links to where it came from and the date it was checked. If something couldn't be verified, it says so instead of guessing.
- **"Supported" only when it is proven.** A provider is marked as supporting a payment method in a country only when a source names that provider, that method and that country. Vague claims such as "supports 300+ payment methods" don't count. "Not found" means no evidence turned up, not that the method is unsupported.
- **Serious risks can't be hidden by a good score.** If a provider is unlicensed, sanctioned, under enforcement action, or bans your type of business, it is ruled out or sent for manual review, whatever its score.
- **Mistakes are caught.** The tool refuses to produce results if sources are missing, a requested payment method was skipped, or the numbers don't add up.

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
python .claude/skills/psp-hunter/scripts/build_xlsx.py   outputs/psp-hunter/<run>
python .claude/skills/psp-hunter/scripts/build_report.py outputs/psp-hunter/<run>
```
If validation fails, nothing is written and each problem names the candidate and field, for example:
```
BUILD FAILED - 2 validation error(s); nothing was written:
  - [xendit] channels[0]: status Confirmed requires proves_market: true (PSP -> channel -> market must all be evidenced)
  - [dlocal] channels: requested pair PH x SEVEN_ELEVEN_CLIQQ has 0 rows (expected exactly 1) - do not drop pairs
```

### 4. What a test run does

A test run takes a payment method as the research target (for example a card scheme, wallet or cash-voucher method) and shows the whole chain working end to end. It can:

- **Accept a payment method as the research target**, infer the market from it when it maps to one country, and ask you to confirm any region alias before researching.
- **Identify relevant local and regional PSPs**, starting from the payment method owner's official partner or acquirer lists and regulator registers.
- **Independently identify cross-border PSPs** that can process the method for foreign merchants, using their own payment-method pages and API documentation.
- **Conduct local-language research when appropriate**, with translated search terms and native-language sources, chosen automatically per market.
- **Validate coverage using authoritative sources**: a provider counts as supporting a method only when a source ties that provider, that method and that market together; marketing claims stay "claimed - needs validation".
- **Consolidate and de-duplicate** the two agents' findings, flagging conflicting classifications or evidence.
- **Shortlist relevant PSPs and give useful official links**: each shortlisted PSP appears as `Name - [Official page](link)`, using the PSP's own page that best evidences the method, with its classification (local / regional / cross-border), coverage, concise evidence and validation status.
- **Capture research learnings** and apply the transferable ones to future regions, keeping region-specific findings scoped to their market (see "Learning across regions").
- **Produce a concise, readable research summary** (`PSP_Search_<method>_<market>_<date>.md`) plus the Excel workbook and per-provider evidence files, without internal labels or debugging terms.

Generated outputs (reports, workbooks, evidence files, the learnings gathered during runs) stay local under `outputs/`, which is git-ignored.
The quickest check that everything works is `.claude/skills/psp-hunter/references/smoke_test.md`.

### Learning across regions

Research learnings are stored as short, structured entries (`learnings/learnings.yaml`, managed by `scripts/learnings.py`) in three layers:

| Layer | Holds | Applied to |
|---|---|---|
| Global | Reusable research techniques: effective search strategies and query structures, local-language techniques, reliable source types, ways to validate method support, why PSPs get missed | Every run |
| Similar-market pattern | Techniques for markets that share a trait (local-language need, language family, kind of payment method) | Runs sharing that trait |
| Regional | Findings specific to one market or payment method (a source, a missed provider, a local term) | That market only |

Transferable learnings must be written as techniques: the tool rejects entries that name a country, payment method, provider or local-script text, and keeps the example that taught the lesson separately. This generalises the *technique*, not the *finding*, so a lesson from one language market can improve research in another without importing facts that don't apply.
New learnings start as proposals; once you approve them they are briefed to both agents automatically before every later run, and the summary shows what was applied and what is new. Caps, expiry of unconfirmed entries and the approval step prevent uncontrolled drift.

### Fetch firewall

While a run is active, hooks route every web fetch through a compliance gate (`scripts/fetch_guard.py`, policy in `config/fetch_policy.yaml`): robots.txt, per-domain rate limits, no login or personal-profile pages, no private hosts, blocked pages are logged and never retried or worked around, and a domain is skipped after repeated blocks.
It is opt-in: copy the hook entries from `.claude/skills/psp-hunter/fetch_guard_hook_settings.json` into your project's `.claude/settings.json`. It never circumvents blocks, CAPTCHAs, logins or paywalls.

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
python .claude/skills/psp-hunter/scripts/diff_runs.py outputs/psp-hunter/<old_run> outputs/psp-hunter/<new_run>
```
The diff is semantic (not a JSON blob comparison) and writes `diff.md` and `diff.json`. It reports new and removed candidates, new and lost channels, licence and ownership changes, new adverse media, red-flag, score and recommendation changes, and material source changes.
Illustrative output:
```
New candidates (1): <provider> (<legal entity>)
Removed candidates (1): <provider> (<legal entity>)

## <candidate>
- channel_lost: {"market": "<market>", "channel": "<channel>", "from": "Confirmed", "to": "Not found"}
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
| `config/region_map.yaml` | Region aliases (SEA, LATAM, GCC) to country codes; ambiguous terms |
| `config/channel_map.yaml` | Canonical channels (SEA, LATAM and others): aliases, owner, official partner-list and docs URLs, `partner_list_status` (most are still `not_searched`) |
| `config/regulators.yaml` | Regulator and licence-register URLs per country with reachability status (new entries start unchecked) |
| `config/language_map.yaml` | Per-market local-language need, seed search terms and local payment-method names |
| `config/fetch_policy.yaml` | Fetch-firewall policy: rate limits, deny rules, block circuit breaker, screening markers |
| `config/scoring.yaml` | Dimensions, weights (must total 100), enums, red-flag overrides, shortlist thresholds, recommendation rules |
| `config/existing_partners.txt` | Existing partners: labelled *Existing partner – check coverage expansion*, never excluded |
| `agents/` | Briefs for the two research agents and the rules they share |
| `learnings/learnings.yaml` | Approved and proposed research learnings (ships empty) |

## Limits

Open-source public information only: not KYB, sanctions/PEP screening, legal, financial-crime or information-security review. Sanctions checks are web searches,
not queries of the official lists. Page text is read through tools that summarise pages, so verify important clauses at the source during full DD.
