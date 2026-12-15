# Payment Processor Deep Search

**Find the payment providers that can actually process a given payment method in a given market, with evidence for every claim.**

Ask *"Who can process Mada in Saudi Arabia?"* or *"Find PSPs for GCash and Maya in the Philippines"*. The tool searches the web, builds a list of local, regional and cross-border PSPs, shows which support is proven and which is only claimed, and can screen and shortlist the strongest candidates for full due diligence.

It is a Claude Code skill (`psp-hunter`) built for payments business development, partnerships and payment operations teams.

## What problem it solves

Finding the right PSP for a local payment method usually means hours of manual searching, and the results are uneven: English searches miss domestic providers, marketing pages claim "300+ payment methods" without naming the market, and comparisons end up in spreadsheets with no sources. This tool does the first-pass research in a repeatable way and keeps the evidence attached.

## How it works

| Step | What happens |
|---|---|
| 1. Scope | You name the payment method(s) and markets. Region shortcuts (SEA, LATAM, GCC) are expanded and confirmed with you before any research starts. |
| 2. Two parallel researchers | Two independent Opus agents search at the same time: one for **local and regional PSPs**, one for **cross-border and global PSPs**. |
| 3. Local-language search | Markets where English results are incomplete (e.g. Saudi Arabia, Korea, Japan, Brazil) are searched in the local language automatically. |
| 4. Verification | A PSP counts as supporting a method only when a source names **that PSP, that method and that market** together. |
| 5. Consolidation | Both lists are merged, duplicates removed by legal entity, and disagreements between the agents flagged. |
| 6. Screening *(optional)* | Top candidates are checked for licensing, merchant fit, settlement, security, reputation and red flags, then scored. |
| 7. Handoff | The strongest candidates are passed to the separate `psp-due-diligence` skill. |
| 8. Learning | Useful research techniques are proposed, approved by you, and applied to later searches. |

Details: [DEVELOPMENT_AND_WORKFLOW.md](DEVELOPMENT_AND_WORKFLOW.md)

## What you get

| Output | Use |
|---|---|
| **Research summary** (`PSP_Search_<method>_<market>_<date>.md`) | Key findings, shortlist with official links, risks and next steps |
| **Excel workbook** (`shortlist.xlsx`) | Provider comparison, country × method coverage, scores, contacts, checks, red flags, sources |
| **Provider evidence** (`raw/*.json`, `discovery.csv`) | Source link, date and verification status behind every finding |
| **Research learnings** | New techniques proposed for future searches |
| **Run comparison** (`diff.md`) | What changed since a previous search of the same market |

Details: [OUTPUTS.md](OUTPUTS.md)

## Why the results can be trusted

- **Every fact has a source and a date.** Unknowns are marked "Not found" or "Unverified", never guessed.
- **Confirmed, claimed and not found are kept separate.** "Not found" means no public evidence was located, not that the PSP lacks support.
- **Red flags override scores.** A confirmed licensing gap, sanctions match, active enforcement or a ban on your business type rules a provider out, however well it scores.
- **The build fails on gaps.** If a source is missing, a requested market × method pair was skipped, or a score doesn't add up, no output is produced.
- **Blocked websites are logged, never bypassed.**

## Where it helps

- Entering a new market and finding who can process its local payment methods
- Comparing domestic, regional and international PSPs for the same method
- Checking whether existing partners can cover new methods or markets
- Spotting coverage gaps across several countries
- Preparing a sourced shortlist before commercial or due-diligence discussions

## Quick start

1. Open this repository in Claude Code (Python 3 with `openpyxl` and `PyYAML`: `pip install -r .claude/skills/psp-hunter/requirements.txt`).
2. Ask in plain language, e.g. *"Extract PSPs for payment method Mada"* or *"Screen PSPs in SEA for PromptPay, QRIS and GCash for a gaming merchant contracting from Singapore. Full depth."*
3. The default merchant profile is *digital goods / gaming / prepaid credits, cross-border merchant contracting from Singapore*. Give your own profile and it replaces the default in screening and scoring.

Generated outputs stay local in `outputs/`, which is not committed.

## Limits

Public, open-source information only. It is not KYB, formal sanctions/PEP screening, legal, financial-crime or information-security review. Verify important terms at the source during full due diligence.

## More

- [DEVELOPMENT_AND_WORKFLOW.md](DEVELOPMENT_AND_WORKFLOW.md) – how the research process works
- [OUTPUTS.md](OUTPUTS.md) – what each output contains
- [ROADMAP.md](ROADMAP.md) – proposed improvements
- [`SKILL.md`](.claude/skills/psp-hunter/SKILL.md) – full operating instructions for the skill
