# Payment-Processor-Deep-Search

Claude Code skill **`psp-hunter`**: evidence-backed web discovery and first-pass screening of payment service providers
(PSPs, processors, aggregators, acquirers, orchestration platforms) for given markets and payment channels, scored against a
merchant profile. Discovery and shortlisting only - shortlisted candidates are handed off to the `psp-due-diligence` skill.

- Skill: `.claude/skills/psp-hunter/` (see `SKILL.md` for workflow, inputs, evidence standard and outputs)
- Requirements: Python 3, `pip install -r .claude/skills/psp-hunter/requirements.txt` (openpyxl, PyYAML)
- Outputs per run (written to `outputs/psp-hunter/{region}_{date}/`): `shortlist.xlsx`, `report.md`, `raw/*.json`

Open this folder as the Claude Code project, or copy `.claude/skills/psp-hunter/` into another project.
