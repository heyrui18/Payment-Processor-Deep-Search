# Smoke test (Philippines)

Run `Extract PSPs for GCash, Maya, 7-Eleven CLIQQ` (region Philippines). Pass if all hold:

1. Both agents ran in parallel and each wrote its own discovery file; `consolidate.py` exits 0.
2. Local/regional PSPs **and** cross-border/global PSPs both appear, classified by `provider_type`; no duplicate legal entities.
3. Each market × channel was searched separately; the language plan was applied automatically (`optional` for PH — English suffices).
4. No `Confirmed` row without a fetched source tying provider + channel + market; blocked sources are listed, not bypassed.
5. The result is directly usable: `discovery.md` + `discovery.csv` list each PSP with status and evidence link, and the user is offered screening for the top candidates.

Regression for the new behaviour: `Extract PSPs for payment method Mada` must infer SA, plan a **required** Arabic pass, and show local (SAMA-licensed/domestic) providers alongside cross-border ones.
