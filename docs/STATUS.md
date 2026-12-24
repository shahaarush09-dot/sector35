# Status

**Phase:** 1, The universe. Built. Not at its gate yet: two unattended nights and Aarush's checks are left.
**Updated:** 2026-12-24

## Works, with proof
- **1,850 companies listed, 1,459 in one of the 37 subsectors.** All 37 have at least one company. Three
  are thin, with fewer than 5: E1, E3 and G2
- **Placements reviewed by Claude, at Aarush's request.** 1,596 judged, 406 corrected, each with a reason
  and "by Claude". No person has checked them
- **New gate for placements, set by Aarush on 2026-12-24:** each one is checked or says it isn't. None
  is waiting today. New companies join the list on `/review` after `npm run data:pull`. The rules alone got 78 of
  100 right, by Claude's judgment
- **Nothing missing without a reason.** 12 healthcare funds and 2,682 trial sponsors checked. 2,117 names
  aren't on the list, and each has a reason from the records
- **Financials for 1,411 companies.** 83 figures match 12 printed annual reports (`tests/test_golden.py`).
  Aarush said on 2026-12-24 that the 12 companies are good. He didn't mark single lines
- **ADR ratios** for all 80 placed companies that trade as an ADR, read from their annual reports. Market
  value now works for 1,039 companies, tested on the close of 2026-12-23
- **The full public job runs on GitHub.** Two hand-started runs on 2026-12-24 took 28 minutes, then 3 with
  saved files. The corrections are live
- **Two years of splits and dividends** are in `sector35-data`: 414,156 dividends to 2026-12-23
- **An independent review** found 14 problems. 13 are fixed, each with a test. The last is under weak spots
- **Provider switches:** `config/providers.json` can pull any provider from the public site in minutes
- **Company changes:** 2,752 listings, deals, bankruptcies, name changes and exits, each linked to its filing
- **Pages on localhost:** `/health` (Data Health) and `/review` (every answer, with a Change button)
- From Phase 0: live quotes, owner login, 25 rules, real yields, daily closes since 2024-12-23

## Not proven yet
- Two unattended nights in a row

## Known weak spots
- About 1 in 5 new companies will be in the wrong subsector until checked, and nothing checks them
  automatically. `docs/methods/placing-companies.md` lists the usual mistakes
- A check made on `/review` reaches the public site only after `config/` is committed and pushed
- No subsector fits staffing, ambulances, organ transport or royalty companies
- About 440 companies have no market value: no trade that day, no usable share count, or an old count from
  before a reverse split. AstraZeneca, Novo Nordisk and Takeda are among them, because their counts
  aren't in the SEC's data feed. Reading them from the front page is the next step
- A foreign company's share count can be a year old, so its market value can be too low
- Running the public job by hand twice in a day changes only the fetch times. The scheduled second start
  stops early and changes nothing
- A single quarter can be wrong when a company changes tags mid-year. Only trailing years are published
- Net income can include minority owners when a company tags only one figure
- Only companies listed since December 2026 are here. A backtest needs the ones that died earlier
- Scheduled runs on GitHub can start hours late. The first ones were 7 hours late
- Login lockout is shared by everyone, so a stranger could lock Aarush out. Fix before launch
- Widgets need their own origin at launch. The plan is a static page on GitHub Pages

## Next
- Two unattended nights: the scheduled runs of Friday 2026-12-25 and Saturday 2026-12-26
- Phase 2 only after he approves the gate
