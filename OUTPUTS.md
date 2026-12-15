# Outputs

Each research run creates its own folder, `outputs/psp-hunter/<region>_<date>/`. This folder is kept local and is never committed, because results can contain commercially sensitive research.

| # | Output | File(s) | Produced |
|---|---|---|---|
| 1 | Research summary | `PSP_Search_<method>_<market>_<date>.md` (and `report.md` after screening) | Every run |
| 2 | Excel comparison workbook | `shortlist.xlsx` | After screening |
| 3 | Provider evidence | `discovery.md`, `discovery.csv`, `raw/*.json` | Every run |
| 4 | Research learnings | Section in the summary; stored in `learnings/learnings.yaml` | Every run |
| 5 | Run comparison | `diff.md`, `diff.json` | When two runs are compared |

> The layouts below show structure only. Values in `<angle brackets>` are placeholders, not real research results.

---

## 1. Research summary

The main document you read. It is written as a research report, without internal labels or system terms. Findings come first and process detail is collapsed at the end.

| Section | Contents |
|---|---|
| **Key findings** | How many PSPs were found (local/regional vs cross-border), how many are confirmed, which appear on the method owner's official list, which both agents found, which claims need validation, any disputed classifications |
| **What the screening shows** | Strongest candidates, main constraints, coverage gaps *(after screening)* |
| **Shortlisted PSPs** | Each PSP with a direct link to its own page that best evidences the method, plus type, coverage, evidence and validation status |
| **Recommended next steps** | Which PSPs to send to full due diligence, and the questions to confirm with each PSP first |
| **Screening results** | Score out of 100, confidence and recommendation per candidate |
| **Main risks** | Red flags, licensing gaps, merchant-category restrictions |
| **All PSPs identified** | Full list grouped by provider type |
| **Research learnings** | Learnings applied from earlier runs and new ones proposed |
| **Supporting detail** *(collapsed)* | Sources that couldn't be used and what replaced them, registers checked, rejected leads, assumptions, file list |

Shortlist layout:

| PSP and official link | Type | Payment-method coverage | Evidence | Validation |
|---|---|---|---|---|
| `<PSP> – [<Method> integration docs](…)` | Local | `<Method>`: Confirmed | `<one-line summary of the source>` | Confirmed |
| `<PSP> – [Official website](…)` | Cross-border | `<Method>`: Claimed | `<one-line summary>` | Needs validation |

**Why it's useful:** it gives a commercial or partnerships team a decision-ready view in a few minutes: who can process the method, how strong the evidence is, what to ask each PSP, and who is ready for due diligence.

After screening, `report.md` gives the longer, structured version (executive summary, market landscape, shortlist, all candidates, method gaps, red flags, due-diligence handoff, methodology).

---

## 2. Excel comparison workbook

`shortlist.xlsx` holds the screening results as flat tables, ready for filtering in Excel or loading into Power BI, SharePoint or Power Query.

| Tab | One row per | Use |
|---|---|---|
| **Summary** | Candidate | Score, confidence, red-flag status, recommendation, due-diligence handoff, existing-partner label |
| **Channel Matrix** | Candidate × market × method | Who covers what, and how well it is evidenced. Shows coverage gaps across countries. |
| **Contacts** | Business contact | Sales or partnership emails, contact forms, office addresses (no personal details) |
| **DD Checks** | Check | Licensing, sanctions indicators, adverse media, merchant-category policy, settlement, integration, pricing |
| **Red Flags** | Red flag | Type, status and evidence for each risk found |
| **Sources** | Source | Every source with a stable ID, link and access date |
| **Scores** | Candidate × dimension | Score, rationale and supporting sources for each of the seven dimensions |

Format: ISO dates, no merged cells, frozen headers, filters on every tab.

Wording is deliberately neutral. In **DD Checks**, "No issue identified" means nothing was found in open sources. It is **not** a clearance.

**Why it's useful:** it lets you compare domestic, regional and international PSPs side by side, see which markets and methods have no confirmed provider, and trace every score back to a source.

---

## 3. Provider evidence

The audit trail behind every finding.

| File | Contents |
|---|---|
| `discovery.md` | The consolidated PSP list from both agents, grouped by provider type, with conflicts flagged |
| `discovery.csv` | One row per PSP × market × method: status, conflict flag, confidence, evidence summary, source link, date |
| `raw/<psp>.json` | Full evidence for each screened PSP: profile, licences, coverage, settlement, contacts, checks, scores, red flags, with a source and date on every fact |
| `raw/_run.json` | Run settings, language plan, inaccessible sources, assumptions |

Each finding records:
- the source link and title
- the date it was checked
- its verification status (Confirmed / Claimed – needs validation / Not found)
- confidence (High / Medium / Low)
- whether the evidence is current or stale (over 12 months old)
- what kind of fact it is (verified fact, company claim, third-party report, or absence of evidence)

**Why it's useful:** anyone (a manager, Legal, Compliance, or the due-diligence process) can check any claim at its source instead of re-doing the research.

---

## 4. Research learnings

Shown in the summary under two headings:

- **Applied from earlier research** – which approved learnings shaped this run's search
- **New this run** – suggestions waiting for your approval, grouped by where they will apply (all markets, similar markets, this market only)

They appear in plain language under headings such as *New source discovered*, *PSP previously missed*, *Improved search approach*, *Useful local terminology*, *Evidence tip* and *Possible false positive*.

**Why it's useful:** each search makes the next one more complete, especially in markets where domestic PSPs are hard to find, while you keep control over what the tool learns.

---

## 5. Run comparison

Compares two runs of the same research (for example, the same market three months apart) and reports only meaningful changes, not raw data differences.

| Change tracked | Example |
|---|---|
| New or removed providers | A PSP appears or drops out of the results |
| Payment method coverage | A method becomes newly confirmed, or is downgraded or lost |
| Licensing and ownership | Licence added, removed or changed; change of legal entity or owner |
| Adverse media | New adverse reports |
| Red flags | New, removed, or changed in status |
| Scores and recommendations | Score movements; e.g. "Needs manual review" → "Do not proceed" |
| Sources | Material changes to the sources relied on |

Layout:

```
New candidates (1): <provider> (<legal entity>)
Removed candidates (1): <provider> (<legal entity>)

## <provider>
- channel_lost: {"market": "<market>", "channel": "<method>", "from": "Confirmed", "to": "Not found"}
- red_flag_changed: {"field": "status", "from": "Potential - manual review", "to": "Confirmed"}
- recommendation_change: {"from": "Needs manual review", "to": "Do not proceed"}
```

`diff.json` holds the same changes in machine-readable form.

**Why it's useful:** it supports periodic re-checks of a market and helps monitor existing partners for changes in coverage, licensing or risk, without re-reading full reports.
