# Status

**Phase:** 0, Prove the ground. Built, reviewed and on `main`. Gate not passed.
**Updated:** 2026-12-23

## Works, with proof
- Secret scanning before every commit and in CI
- 36 of 40 source checks pass live (`docs/decisions/sources.md`). NIH blocks automation, two are limited,
  Tiingo has no key yet
- Public nightly job: run by hand on GitHub, published to Pages, and read from localhost
- Private nightly job: run by hand on GitHub. Stored 9,137 trials and five sessions of about 17,000
  symbols each, in 80 seconds
- `npm run data:pull` brings both to this computer
- Owner Mode shows the real 2026-12-22 close for five test stocks, OTC included, and gives a reason for a
  made-up one. Logged out, the same file answers 401 and sends nothing. Tested with a throwaway password
- Independent review: nothing leaks. Four important bugs and the smaller data-loss risks are fixed
- Open Mode shows real delayed quotes for Nasdaq, NYSE, NYSE American and OTC

## Not proven yet
- Live Mode with a real key in the page
- Aarush's own owner login
- Either nightly job started by its schedule

## Known weak spots
- One browser test ("Forget my key") failed once in a cold run and never again in more than 35 repeats.
  Cause unknown. A trace is saved if it returns.
- Widgets need their own origin at launch. The plan is a static page on GitHub Pages.
- Login lockout is shared by everyone, so a stranger could lock Aarush out. Fix before launch.
- Live Mode doesn't reconnect after a drop. Prices still refresh once a minute.
- Alpaca has no OTC stocks, so Live Mode needs the TradingView widget for those.

## Next
- Aarush: owner password, Live Mode check, spending limit check
- One unattended night, then the gate demo and the Defend It quiz
