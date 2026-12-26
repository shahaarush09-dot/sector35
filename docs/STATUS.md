# Status

**Phase:** 1, The universe. Done. Aarush approved its gate on 2026-12-26.
**Updated:** 2026-12-26

## Works, with proof
- **1,850 companies listed, 1,459 in one of the 37 subsectors.** All 37 have at least one company. Three
  are thin, with fewer than 5: E1, E3 and G2
- **Placements reviewed by Claude, at Aarush's request.** 1,596 judged, 406 corrected, each with a reason
  and "by Claude". No person has checked them
- **New gate for placements, set by Aarush on 2026-12-24:** each one is checked or says it isn't. None
  is waiting today. New companies join the list on `/review` after `npm run data:pull`. The rules alone got 78 of
  100 right, by Claude's judgment
- **Nothing missing without a reason.** 12 healthcare funds and 2,682 trial sponsors checked. 2,118 names
  aren't on the list, and each has a reason from the records
- **Financials for 1,411 companies.** 83 figures match 12 printed annual reports (`tests/test_golden.py`).
  Checked automatically, not by a person
- **ADR ratios** for all 82 placed companies that trade as an ADR, read from their annual reports
- **Share counts by class** for 88 companies the SEC's data feed has none for, such as Regeneron, AstraZeneca
  and Novo Nordisk, read from the front page of their latest report
- **Market value works for 1,104 of 1,459 companies**, up from about 930. Tested on the close of 2026-12-23
  with the files on the live site. The nightly job stores the first ones tonight. No page shows them yet
- **The full public job runs on GitHub.** Two hand-started runs on 2026-12-24 took 28 minutes, then 3 with
  saved files. The corrections are live
- **Two years of splits and dividends** are in `sector35-data`: 414,156 dividends to 2026-12-23
- **An independent review** found 14 problems. 13 are fixed, each with a test. The last is under weak spots
- **Provider switches:** `config/providers.json` can pull any provider from the public site in minutes
- **Company changes:** 2,752 listings, deals, bankruptcies, name changes and exits, each linked to its filing
- **Pages on localhost:** `/health` (Data Health) and `/review` (every answer, with a Change button)
- **Two unattended nights in a row,** Friday 2026-12-25 and Saturday 2026-12-26. Both jobs started by themselves and
  passed, and all 7 public sources came in fresh. Saturday had no new prices to store, because markets were shut on the 25th
- **Ticker changes:** Massive was asked about 404 tickers whose prices looked cut. 52 companies have a change our own
  prices or an SEC listing prove, such as BeiGene to BeOne. The nightly job asks about new ones, 20 a night at most.
  How: `docs/methods/company-changes.md`
- From Phase 0: live quotes, owner login, 25 rules, real yields, daily closes since 2024-12-23

## Not proven yet
- The nightly job with ticker changes in it. Its first run is Monday 2026-12-28

## Known weak spots
- **Prices are stored by ticker, so a ticker change cuts a company's history in two,** and a reused ticker
  brings in another company's prices. Proven changes can now be joined, and market value uses them so a split under
  an old ticker isn't missed. No page here uses price history yet. About 130 companies still start partway through,
  because Massive doesn't give their older ticker
- About 1 in 5 new companies will be in the wrong subsector until checked, and nothing checks them
  automatically. `docs/methods/placing-companies.md` lists the usual mistakes
- A check made on `/review` reaches the public site only after `config/` is committed and pushed
- No subsector fits staffing, ambulances, organ transport or royalty companies
- About 355 companies have no market value, each with a reason. Most are tiny: no trade that day, no recent
  share count, or a count from before a reverse split. The largest are Genmab and Grifols
- A foreign company's share count can be a year old, so its market value can be too low
- Running the public job by hand twice in a day changes only the fetch times. The scheduled second start
  stops early and changes nothing
- A single quarter can be wrong when a company changes tags mid-year. Only trailing years are published
- Net income can include minority owners when a company tags only one figure
- Only companies listed since December 2026 are here. A backtest needs the ones that died earlier
- Scheduled runs on GitHub can start hours late. The first ones were 7 hours late
- A stranger's wrong guesses can still lock out a browser Aarush has never logged in from. One he has used
  has its own tries. Functions at launch need a shared store for the counts
- Widgets need their own origin at launch. The plan is a static page on GitHub Pages

## Next
- Phase 2, First real product
