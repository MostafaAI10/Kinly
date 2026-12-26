# Generation notes
- Fixed random seed: 20261218.
- All IDs are synthetic and stable within this release.
- Matching: 1,000 requests × 10 candidate caregivers; relevance grades 0–3 are generated from a noisy latent suitability function. Hard-filter eligibility is provided separately and should be applied before ranking.
- The distance feature is explicitly a synthetic proxy, not GIS distance.
- Handoff: 250 care files, 2,500 notes, 750 generic medication records, 250 synthetic evaluation rows. Notes are templated bilingual observations; evaluation targets are not human-reviewed.
- Fee: 5,000 requests with synthetic EGP targets, 100 synthetic area/quarter baseline snapshots and 1,000 synthetic historical offers.
- No direct identifiers, exact addresses, phone numbers, emails, or real health records are present.
