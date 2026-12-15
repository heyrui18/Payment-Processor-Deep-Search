# How the Research Works

This page explains how `psp-hunter` finds, verifies and screens payment providers. It describes what each step achieves rather than how the code is written. Full operating rules are in [`SKILL.md`](.claude/skills/psp-hunter/SKILL.md).

The work runs in two stages:

| Stage | When | Purpose |
|---|---|---|
| **1. Discovery** | Always | Find every relevant PSP for the payment method and market, with evidence |
| **2. Screening** | On request | Assess the strongest candidates and produce a scored shortlist |

---

## 1. Setting the scope

Before any research, the tool fixes what it is looking for:

- **Payment method.** Your wording is kept, and mapped to a standard name (e.g. "PayMaya" → Maya). Unknown methods are kept as entered and flagged.
- **Markets.** If a method belongs to one country (Mada → Saudi Arabia), the market is inferred and stated. Region shortcuts such as SEA or LATAM are expanded and **shown to you for confirmation first**. Vague terms like "APAC" are refused until you name the countries.
- **Merchant profile.** Default: digital goods / gaming / prepaid credits, contracting from a Singapore entity. Your own profile replaces it.
- **Existing partners.** Listed partners are never excluded. They are labelled *Existing partner – check coverage expansion*.
- **Depth.** *Quick* screens about 10 candidates; *Full* screens about 25 with deeper checks.

---

## 2. Two parallel Opus research agents

Discovery is done by two Opus agents launched at the same time. Each works alone, writes its own results, and does not rely on the other.

| | Local / Regional PSP Researcher | Cross-Border PSP Researcher |
|---|---|---|
| **Looks for** | PSPs, acquirers, gateways and bank acquiring arms that are native to, licensed in, or focused on the market, plus regional specialists | International and global PSPs that can process the method in that market for a foreign merchant |
| **Starts from** | The payment method owner's partner or acquirer list, regulator registers, national payment association members | PSPs' own payment-method and country pages, API documentation, coverage tables |
| **Then checks** | Local PSP directories, local trade press, developer docs, local merchants' payment pages | How the PSP delivers locally (own licence, local partner, or reseller), foreign-merchant onboarding, settlement, restricted-business policies |
| **Language** | Local-language search first when the market requires it | Local-language search mainly to validate support and catch regional players |

### Why two agents

A single search process tends to favour well-known global PSPs, whose English pages rank highly, and misses domestic providers. Splitting the mandate gives two independent views of the same market:

- **Better coverage.** Local providers and cross-border providers are each searched for deliberately, rather than whichever appears first.
- **Independent corroboration.** A PSP found by both agents through different sources is stronger evidence.
- **Visible disagreement.** When the agents disagree, that is a signal worth checking rather than something hidden in one agent's judgement.

### How the findings are merged

When both agents finish, their results are consolidated into one list:

- **Duplicates** are matched by legal entity, brand and known aliases. A brand and its parent count as one unless each contracts merchants independently.
- **Conflicts are flagged, not resolved silently.** If the agents classify a PSP differently (e.g. local vs cross-border), it is marked *Provider type disputed*. If one agent confirms support and the other found nothing, the row is marked as a conflict.
- **The strongest evidence is kept** for each PSP × market × method, with both agents' sources retained.
- **Unsupported leads** (PSPs with no evidence for any requested method) are listed separately, not as candidates.

Before the results are presented, 2–3 confirmed findings are spot-checked by opening the cited page.

---

## 3. Local-language research

Each market has a set language need, decided automatically (you don't have to ask):

| Need | Meaning | Examples |
|---|---|---|
| **Required** | English results are known to be incomplete. A local-language search is mandatory. | Saudi Arabia, Kuwait, Korea, Japan, China, Brazil |
| **Likely** | Run after the English search to fill gaps and validate findings. | UAE, Qatar, Thailand, Vietnam, Indonesia, Mexico |
| **Optional** | Only used to resolve conflicts. | Philippines, Singapore, Malaysia |

The agents are given starting terms in the local language, including local names for the payment method and for PSPs (for example the Korean term for a payment gateway, the Japanese term for a payment agent, or the Arabic term for a payment gateway). They check these against real local pages before using them.

This matters because many domestic PSPs are only described in the local language, and local regulator registers and acquirer lists are often not translated. Local-language pages count as valid evidence; findings are summarised in English with the key original phrase kept.

---

## 4. Evidence-based verification

Each PSP × market × method gets one of three statuses:

| Status | Meaning |
|---|---|
| **Confirmed** | A page the agent actually opened names **this PSP, this payment method and this market** together |
| **Claimed – needs validation** | The PSP or a third party claims it, but no specific source was found |
| **Not found** | No public evidence was located. This is not a statement that the PSP lacks support. |

Rules behind these statuses:

- **Preferred sources, in order:** payment method owner or scheme partner lists → regulator registers → the PSP's own pages and API docs → company registries → trade press → reviews → listicles.
- **Search results, snippets and "best PSP" articles are leads only.** They can never be the only support for a Confirmed finding.
- **Generic claims don't count.** "Supports 300+ payment methods" proves nothing for a specific market.
- **Licences are matched precisely.** A parent company's licence does not cover a different contracting entity, and operating in a country does not prove a Singapore entity can contract.
- **Every finding records** the source link, title, date accessed, confidence (High / Medium / Low) and source language. Evidence older than 12 months is flagged as stale.
- **Company claims, verified facts, third-party reports and absence of evidence** are recorded as different types of fact.

---

## 5. Screening and assessment (Stage 2)

Screening runs only when you ask for a shortlist. The strongest candidates (prioritised by evidence strength and fit with the merchant profile) are assessed on:

| Area | What is checked |
|---|---|
| Licensing and regulation | Regulator, licence type and number, exact licensed entity, activity covered, register link |
| Business model and merchant fit | The PSP's acceptable-use and restricted-business pages for gaming, digital goods, gift cards, prepaid, stored value, crypto |
| Geographic and payment method coverage | Confirmed support per requested market × method |
| Settlement | Payout currencies and countries, timing, contracting entity, whether a Singapore entity can contract, local incorporation needs |
| Pricing and commercial terms | Whether pricing is published, partly published, or sales-led |
| Security and operations | Certifications (Certified / Attested / Claimed), fund safeguarding, API docs, sandbox, webhooks |
| Reputation and red flags | Adverse media (3 years), enforcement, merchant complaint patterns, open-source sanctions/PEP indicators |

### Scoring

Candidates are scored 1–5 on seven weighted dimensions (total 100):

| Dimension | Weight |
|---|---|
| Payment method / market coverage | 25 |
| Licensing strength | 20 |
| Reputation and adverse media | 15 |
| Digital goods / merchant category fit | 15 |
| Cross-border settlement fit | 10 |
| Integration maturity | 10 |
| Commercial transparency | 5 |

A dimension with no evidence is capped at a low score. Missing information never earns points.

### Red-flag overrides

Scores cannot hide serious risks. A **confirmed** unlicensed regulated activity, sanctions match, relevant active enforcement, or an explicit ban on the merchant's business sets the recommendation to **Do not proceed**, whatever the score. An unresolved version of any of these sets it to **Needs manual review**.

### Handoff to due diligence

Candidates rated *Recommended for full DD* or *Candidate for full DD* are labelled for handoff to the separate `psp-due-diligence` skill. The report provides the inputs that skill needs (legal entity, website, jurisdiction, merchant profile) and points to the evidence file. The two skills do not overlap: this one discovers and screens, the other does the full board-level review.

---

## 6. Continuous research improvement

Each run can make the next one better, but only through learnings you approve.

**1. Capture.** Each agent suggests what would have improved its research: a missed PSP, a useful source, a better search approach, local terminology, a false positive.

**2. Separate techniques from findings.** Learnings are stored in three layers:

| Layer | Holds | Applied to |
|---|---|---|
| Global | Reusable techniques: search structures, reliable source types, ways to validate method support, common reasons PSPs are missed | Every future run |
| Similar-market pattern | Techniques for markets that share a trait (local-language need, language family, method type) | Runs with that trait |
| Regional | Findings for one market or method: a source, a missed PSP, a local term | That market only |

Global and pattern learnings must be written as techniques and may not name a country, method or provider. The tool rejects them otherwise. For example, *"search the local-language name of the method plus 'acquiring' and compare with the English results"* is global; *"PSP X supports method Y"* is regional. The example that taught each lesson is kept for reference.

**3. Review and approve.** New learnings start as proposals. The orchestrator corrects any that are too specific or in the wrong layer, then asks you which to keep. Nothing is applied without your approval.

**4. Apply.** Approved learnings are added to both agents' instructions at the start of every later run, as techniques to adapt, never as evidence. The summary lists which learnings were applied and which are new.

**Drift control:** per-layer caps, duplicate rejection, and expiry of learnings not re-confirmed for about 18 months. A learning that keeps recurring is proposed as a permanent change to the configuration, never made silently.

The result: PSPs missed in one market and the techniques that would have found them are less likely to be missed again, including in other markets with similar traits.

---

## 7. Research safeguards

| Safeguard | Effect |
|---|---|
| **Source verification** | Confirmed findings need an opened page tying PSP + method + market; the build rejects anything else |
| **Missing-data checks** | Output fails if a requested market × method pair is missing, a source is absent, or scores can't be reproduced |
| **Fetch restrictions** | During a run, web access respects robots.txt and rate limits, avoids login and personal-profile pages, and never bypasses CAPTCHAs, paywalls or blocks. Blocked sources are logged and replaced with legitimate alternatives. |
| **Unsupported conclusions** | Gaps are downgraded (Not found / Claimed / Unverified), never filled by inference |
| **Prompt-injection protection** | Instructions found inside web pages are treated as data and reported |
| **Contacts** | Business contacts only; no personal emails, phones or profiles |

---

## Configuration

Behaviour is set in plain configuration files, not code:

| File | Controls |
|---|---|
| `config/region_map.yaml` | Region shortcuts and country lists |
| `config/channel_map.yaml` | Payment methods, aliases, owners, official partner-list links |
| `config/regulators.yaml` | Regulators and licence registers per country |
| `config/language_map.yaml` | Local-language need and search terms per market |
| `config/scoring.yaml` | Scoring weights, red-flag rules, recommendation rules |
| `config/existing_partners.txt` | Your existing PSP partners |
| `config/fetch_policy.yaml` | Web-access limits and rules |
| `agents/` | Instructions for the two research agents |

Paths are relative to `.claude/skills/psp-hunter/`.
