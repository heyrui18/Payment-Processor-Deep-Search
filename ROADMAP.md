# Roadmap

Proposed improvements, all specific to payment provider research. Nothing on this page is built yet. For what the tool does today, see [DEVELOPMENT_AND_WORKFLOW.md](DEVELOPMENT_AND_WORKFLOW.md).

## Current baseline

| Area | Today |
|---|---|
| Payment methods | 55 methods mapped; official partner/acquirer lists searched for 10 (2 found, 3 located but unverified, 5 not published) and not yet searched for 45 |
| Local-language plans | 22 markets (SEA, GCC, East Asia, LATAM) |
| Regulator registers | 14 countries pre-configured; others found during research |
| Pricing | Records whether pricing is published, partly published or sales-led; no rate comparison |
| Re-checks | Two runs can be compared manually |
| Due diligence | Shortlisted PSPs are labelled for handoff; the due-diligence skill is launched separately |

## Proposed improvements

| # | Improvement | Value for payments teams | Priority |
|---|---|---|---|
| 1 | **Wider country and method coverage** – search official partner lists for the remaining 45 mapped methods, and regulator registers and language plans for MENA, Africa, South Asia and Europe | Faster, more complete discovery in markets beyond today's core; fewer missed domestic PSPs | High |
| 2 | **Better discovery of local and emerging PSPs** – track newly licensed entities in regulator registers and scheme participant lists | Finds new domestic PSPs early, before they appear in English-language sources | High |
| 3 | **Tighter discovery-to-due-diligence link** – pass shortlisted PSPs to `psp-due-diligence` automatically, with the evidence file attached, and carry its findings back into the workbook | Removes re-keying; one record from discovery to approval | High |
| 4 | **Pricing, FX and settlement comparison** – capture published MDRs, fixed fees, FX markups, settlement currencies and timing in a comparable format | Like-for-like commercial comparison before the first sales call | Medium |
| 5 | **Merchant-category suitability** – profiles for common merchant types (gaming, digital goods, marketplaces, subscriptions, travel) with matching acceptable-use checks | More accurate shortlists for each business model; fewer late rejections from PSP underwriting | Medium |
| 6 | **Commercial competitiveness score** – a separate score for pricing, settlement speed, onboarding effort and contracting flexibility | Separates "safe to work with" from "commercially attractive" | Medium |
| 7 | **Scheduled monitoring of providers** – re-run a market on a schedule and report changes in coverage, licensing, red flags and published terms | Early warning on partner or market changes; supports periodic partner reviews | Medium |
| 8 | **Learning from user feedback** – turn corrections made during PSP calls or due diligence ("PSP X doesn't support Y", "missed provider Z") into proposed learnings | Research quality improves from real commercial outcomes, still under approval control | Low |

## Order of work

1. Items 1–3: coverage and handoff, which most directly reduce missed PSPs and manual effort.
2. Items 4–6: commercial depth.
3. Items 7–8: ongoing monitoring and feedback.
