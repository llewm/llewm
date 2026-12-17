# Offline mixed briefing comparison

Freeze before scoring. Each family has its own checkpoint, open action,
guidance and six optional current notes. Requests specify question, visible
routing class, required one-based note IDs and expected escalation. Keep the
last two fields out of retrieval and selection. Unseen means held out from
policy tuning, with author-visible labels. Atlas is excluded.

Compare Porter full-text matches, then expanding the pool with exhaustive
CPU cross-encoder search (reciprocal rank fusion, k=60), then reranking that
same pool by cross-encoder score. Keep four candidates, rank down to three,
pack whole records in 340 optional bytes and score the first packed note
as a hypothetical single only for ordinary requests without review flags.
All others defer. Preserve the full guidance and action outside ranking.
Report required-note hits at each stage including deferred cases, wrong
singles and missed escalations separately. Count one simulated packet
delivery per request and repeated identical sources within family. Measure
process CPU, wall time and Linux peak RSS. Never promote a single to an
automatic answer. No generation, live capture or task savings estimates.
