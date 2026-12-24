# Status

**Phase:** 0, Prove the ground. Built, reviewed and on `main`. Waiting for Aarush to approve the gate.
**Updated:** 2026-12-24

## Works, with proof
- Secret scanning before every commit and in CI
- 36 of 40 source checks pass live (`docs/decisions/sources.md`). NIH blocks automation, two are limited,
  Tiingo has no key yet
- Public nightly job: run by hand on GitHub, published to Pages, and read from localhost
- Private nightly job: run by hand on GitHub. Stored 9,137 trials and five sessions of about 17,000
  symbols each, in 80 seconds
- **First unattended night, 2026-12-24.** Both jobs were started by their schedule and succeeded: 25 rules,
  150 days of real yields, 16,925 closes for Dec 23, and 9,137 trials checked. Localhost showed the new date
- `npm run data:pull` brings both to this computer
- Owner Mode shows the real 2026-12-22 close for five test stocks, OTC included, and gives a reason for a
  made-up one. Logged out, the same file answers 401 and sends nothing. Tested with a throwaway password
- Independent review: nothing leaks. Four important bugs and the smaller data-loss risks are fixed
- Open Mode shows real delayed quotes for Nasdaq, NYSE, NYSE American and OTC

## Started on the `phase-1` branch, not on `main`
- Price backfill, dated financials, and the step that finds healthcare companies
  (`docs/methods/`). Run it with `uv run python -m s35.universe.build`
- Placement in 37 subsectors, cannabis now its own: 1,514 companies placed, 537 with high confidence. Blind accuracy 81%, or
  88% where confidence is high. The 95% target isn't met (`docs/methods/placing-companies.md`)
- Two years of daily closes: 502 sessions, 2024-12-23 to 2026-12-23, no trading day missing. All in
  `sector35-data`
- Left: subsidiary lists, revenue by segment, and Aarush's review of the placements

## Not proven yet
- The LIVE tag during market hours, in Aarush's own browser. The key itself returned a live quote on 2026-12-24

## Known weak spots
- **The first scheduled runs were 7 hours 11 minutes late:** 10:54 and 11:24 a.m. ET, not 3:43 and 4:13. The
  cause isn't known. GitHub warns that schedules can be delayed. An extra start after midnight would help
- The trial snapshot doesn't record how old the registry's own data is. On 2026-12-24 it was from Dec 22
- Widgets need their own origin at launch. The plan is a static page on GitHub Pages.
- Login lockout is shared by everyone, so a stranger could lock Aarush out. Fix before launch.
- Alpaca has no OTC stocks, so Live Mode needs the TradingView widget for those.

## Next
- Aarush: GitHub spending limit check
- Aarush approves the Phase 0 gate, then `phase-1` merges into `main`
- Aarush reviews the answer key and placements
