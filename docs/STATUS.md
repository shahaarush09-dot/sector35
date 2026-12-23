# Status

**Phase:** 0, Prove the ground. Built, under review, gate not passed.
**Updated:** 2026-12-23

## Works, with tests
- Secret scanning before every commit and in CI
- Fetch layer, provenance, and a live test for every source (`docs/decisions/sources.md`)
- Public nightly job, with an allowlist publish check. Run locally on real data
- Private nightly job. Trials run locally on real data: 9,137 stored in 24 seconds
- Owner login and private data handler
- Bench page on localhost. Open Mode shows real delayed quotes for Nasdaq, NYSE, NYSE American and OTC

## Not proven yet
- Every source that needs a key, including SEC, Massive and Alpaca
- Live Mode with a real key, and Owner Mode with a real close
- Either nightly job on GitHub, by hand or on schedule

## Known weak spots
- One browser test ("Forget my key") failed once in a cold run and never again in more than 35 repeats.
  Cause unknown. A trace is saved if it returns.
- Widgets need their own origin at launch. The plan is a static page on GitHub Pages.
- Login lockout is shared by everyone, so a stranger could lock Aarush out. Fix before launch.

## Next
- Review fixes, merge, keys, one unattended night, then the gate
