# Discovery output schema (`raw/_discovery_local.json`, `raw/_discovery_cross_border.json`)

`scripts/consolidate.py` validates this and fails naming `[agent] candidate (name) field`.

```json
{
  "agent": "local_regional | cross_border",
  "date": "YYYY-MM-DD",
  "markets": ["SA"],
  "channels": ["MADA"],
  "languages_searched": ["en", "ar"],
  "queries_log": [{"query": "...", "language": "ar", "purpose": "local PSP list"}],
  "official_lists_checked": [{"url": "...", "status": "found | not published | blocked | unreachable", "note": "..."}],
  "candidates": [{
    "name": "brand/trading name",
    "brand": "optional",
    "legal_entity": "contracting entity name, or \"Unverified\"",
    "parent": "optional",
    "aliases": ["other names, incl. local-language names"],
    "website": "official URL",
    "provider_type": "local | regional | cross_border | global_with_local_support | orchestration | Unverified",
    "provider_type_rationale": "one sentence, evidence-based",
    "channel_evidence": [{
      "market": "SA", "channel": "MADA",
      "status": "Confirmed | Claimed - unverified | Not found",
      "evidence_summary": "what the source shows",
      "source_url": "required unless Not found; never a search-result URL for Confirmed",
      "source_title": "...", "source_date": "YYYY-MM-DD or null", "source_language": "ar",
      "date_accessed": "YYYY-MM-DD", "confidence": "High | Medium | Low",
      "proves_candidate": true, "proves_channel": true, "proves_market": true
    }],
    "notes": "contracting / restricted-business observations (not conclusions)"
  }],
  "rejected": [{"name": "...", "reason": "why it was ruled out or unsupported", "source_url": "optional"}],
  "suggested_learnings": [{"type": "missed_psp | false_positive | misclassification | search_strategy | terminology | source | market_pattern | evidence_rule",
                          "scope": "global | pattern | regional", "applies_when": ["language_need:required"], "lesson": "one sentence (technique, no country/method names, for global/pattern)", "origin": "the example that taught it"}]
}
```

One `channel_evidence` row per requested market × channel for every candidate. Use `Not found` rows (with a short `evidence_summary`
of where you looked) rather than omitting a pair.

Merged output `raw/_discovery.json`: `{agents, psps[], unsupported_leads[]}`; each PSP has `found_by`, `provider_type`,
`provider_type_views` (per agent), `provider_type_conflict`, `existing_partner`, and per market×channel `status`, `status_conflict`
and all `evidence` rows (with their agent). The screening stage takes each PSP in `psps[]` as a candidate seed.

`suggested_learnings.scope` / `applies_when` / `origin` are optional for backwards compatibility: unclassified suggestions are captured as regional (or global if they are generic search/evidence techniques). `scripts/consolidate.py` saves them as *proposed* learnings.
