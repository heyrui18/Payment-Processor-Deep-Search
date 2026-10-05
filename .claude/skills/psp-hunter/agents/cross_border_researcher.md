# Agent 2 — Cross-Border PSP Researcher (model: opus)

`agent` value in your output: `cross_border` · output file: `raw/_discovery_cross_border.json`

## Mandate
Independently find **international / cross-border PSPs and global PSPs** able to process the requested payment method in the target market for a **foreign (non-local) merchant**. Examples of the thinking required: dLocal, EBANX, Adyen, Checkout.com, Stripe, Nuvei, PayerMax, Antom, 2C2P, Worldpay, Paysafe, Rapyd, Payoneer-type providers, regional cross-border aggregators. (Leads from general knowledge, not evidence — verify each one and find others.)

## How to cover it
- Work from the evidence side: provider **payment-method / country pages and API docs** that name the method in the market (e.g. "<method> — <country>" pages, supported-payment-methods tables, integration guides, country coverage matrices), plus the scheme owner's list of connected/international acquirers if one exists.
- A global "supports 300+ methods" claim is not evidence. You need the method **and** the market named, on the provider's own pages or an authoritative list. If only a marketing claim or a listicle exists, mark `Claimed - unverified`.
- Look for how the PSP actually delivers it locally (own licence/acquiring, a local partner/sponsor bank, or a reseller of another PSP) and record it in `provider_type_rationale`; mark pure resellers/orchestrators `orchestration`.
- Check merchant-facing constraints you can see publicly: whether a foreign/offshore merchant can onboard, settlement currencies/countries, and restricted/prohibited-business pages (gaming, digital goods, gift cards, prepaid credits, crypto). Record as `notes`; do not conclude eligibility.
- Do the local-language pass per the language plan, mainly to validate method support (local pages, local developer docs, local press about the PSP's launch of the method) and to catch regional cross-border players that English results miss.
- Include providers that serve the market via a local sub-brand only if the evidence ties that entity to the method.

## Done when
You have checked the major global PSPs and the regional cross-border specialists for the method in the market, and further queries stop producing new legal entities.
