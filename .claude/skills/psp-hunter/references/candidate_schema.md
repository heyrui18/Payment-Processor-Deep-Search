# psp-hunter raw evidence schema (`raw/{slug}.json`)

`scripts/build_xlsx.py` enforces everything below and fails naming `[slug] path: problem`.
Enumerations live in `config/scoring.yaml` (`enums`) — edit them there, not in code.

Run-level file `raw/_run.json` (created by `scripts/init_run.py`, then completed by the researcher):
`run_id, date_run, region_input, markets, region_expansion_confirmed, region_expansion_note, depth,
merchant_profile, requested_channels[{user_term, canonical, normalization_note, markets}],
requested_pairs[{market, channel, user_term}], normalization_notes, existing_partners_loaded,
channel_owner_checks[], inaccessible_sources[{url, purpose, reason, date_accessed, alternative}],
market_observations{market: text}, executive_observations[], candidates_considered_not_scored[],
assumptions[]`.

## Provenance model

Every fact points to `sources[]` through `source_id` (a local key such as `BSP_OPS`). Each source needs
`source_id, source_type, source_title, source_url, publisher, publication_date (YYYY-MM-DD or null), date_accessed, notes`.
`source_type` ∈ `config/scoring.yaml: source_types`; `search_log` sources use `source_url: "websearch:<query>"` and are
**lead-only** (never sole support for Confirmed / non-Unclear MCC / scores above the cap).
The builder derives a stable global id `SRC-<sha1(url)[:8]>` used in the workbook.
A fact without `source_id` must carry its own `date_accessed` and may only assert *absence / Unverified / Not found*.

## Sections (all required, may be empty lists unless noted)

| key | record fields |
|---|---|
| `candidate` | `slug, name, brand, legal_entity, website, category, category_rationale, summary (2-3 sentences), mcc_overall, next_step, profile{...}` |
| `candidate.profile` | one entry per `profile_fields` (legal_entity, trading_name, hq_country, hq_city, founding_year, ownership, parent_group, registration_jurisdiction, registration_number, business_model, notable_merchants, notable_gaming_merchants): `{value, fact_type, source_id, confidence, date_accessed}` or `{"value":"Unverified","fact_type":"absence of evidence"}` |
| `markets` | list of country codes covered |
| `channels` | one row per requested (market, channel) pair — **exactly one**, none dropped — plus optional extra channels with `requested:false`. Fields: `market, channel (canonical), user_term, requested, status, evidence_summary, source_id, confidence, date_accessed, proves_candidate, proves_channel, proves_market, corroborating_source_ids[]`. `Confirmed` needs all three `proves_*` = true and a non-lead source; `Claimed - unverified` needs the source of the claim; `Not found` means *no supporting public evidence found* |
| `contacts` | `contact_type, contact_value, person_name, person_title, source_id, date_accessed`. Business contacts only; `named_person` needs the company-published name and title; personal LinkedIn/emails/phones are rejected |
| `licensing` | `regulator, licence_type, licence_number, licence_status, licensed_entity, regulated_activity, market, relationship, contracting_entity_basis (documented/presumed), finding, source_id, confidence, date_checked`. `Licensed contracting entity` requires number, entity (must equal `candidate.legal_entity`), activity; `presumed` cannot be High confidence. `Licence not found`/`Unverified` require a red flag of type `unlicensed_regulated_activity` or `licence_scope_mismatch` |
| `corporate` | `fact, value, fact_type, source_id, confidence` (ownership, parent, funding, M&A) |
| `sanctions` | `list_or_method, subject, status, finding, source_id, confidence` (open-source only) |
| `adverse_media` | `event, class, date, subject_entity, material, finding, source_id, confidence` — a `Confirmed` + `material` item requires a red flag |
| `merchant_reputation` | `topic, pattern, finding, source_id` (full depth) |
| `security` | `standard, status (Certified/Attested/Claimed/Not found), finding, source_id` — logos and "bank-grade" wording are `Claimed` at most |
| `mcc_policy` | `topic, status, finding, relevant_to_profile (default true), source_id, confidence`. An `Explicitly prohibited` topic that is relevant to the merchant profile requires a red flag of type `mcc_explicitly_prohibited` |
| `safeguarding` | `status, finding, source_id` (full depth) |
| `integration` | for each of `api_docs, sdk, sandbox, webhooks, developer_portal, integration_guide`: `{present: true/false/"Unverified", source_id, confidence, note, date_accessed}` |
| `commercial` | `pricing_status, finding, source_id, confidence, date_accessed` |
| `settlement` | `contracting_eligibility, finding, payout_capability, settlement_currencies, settlement_timing, settlement_country, settlement_entity, sg_entity_can_contract, local_incorporation_required, sponsor_bank, contracts_directly, source_id, date_accessed`. `Unverified` requires a `contracting_eligibility_unverified` red flag |
| `scores` | `dimensions{dim:{score 1-5 integer, rationale, evidence[source_ids]}}` for every dimension in `weights`, `confidence`, `confidence_rationale`, optional `weighted_score` (must equal recompute). `channel_fit` is recomputed from the Channel Matrix and must match. No evidence ⇒ score ≤ `no_evidence_cap` |
| `red_flags` | `type (scoring.yaml red_flag_types), red_flag, severity, status, evidence, source_id, date_accessed` |
| `sources` | see above |
| `metadata` | `run_id, depth, date_run, existing_partner_checked:true, entity_relations[{brand, legal_entity, parent, relationship}], search_log notes` |
| top-level extras | `material_risks[]` (report), any additional keys are preserved but ignored |

## Deduplication

One record per **legal entity that would contract the merchant**. Subsidiaries/brands that only route to the parent
(e.g. Dragonpay → Xendit) go in `metadata.entity_relations` and `corporate`, not as separate candidates.

## Optional channel-row field: `acceptance_mode`
`online | in_store | both | unspecified` - what the cited evidence shows about how the channel is accepted through this PSP (e.g. Octopus partner lists do not separate online from in-store). Used by the report's "Answer at a glance" table; defaults to "not recorded".
