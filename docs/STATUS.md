# Status

**Phase:** 1, The universe. Built. Not at its gate yet: two unattended nights and Aarush's checks are left.
**Updated:** 2026-12-24

## Works, with proof
- **1,850 companies listed, 1,520 in one of the 37 subsectors.** All 37 have at least one company. Six are
  thin, with fewer than 5: B3, B5, C3, E1, E4 and G2
- **Nothing missing without a reason.** 12 healthcare funds and 2,682 trial sponsors checked. 2,156 names
  aren't on the list, and each has a reason from the records
- **Financials for 1,439 companies.** 83 figures match 12 printed annual reports (`tests/test_golden.py`)
- **Company changes:** 2,854 listings, deals, bankruptcies, name changes and exits, each linked to its filing
- **Pages on localhost:** `/health` (Data Health) and `/review` (454 placements to check)
- **Nightly jobs** now build all of it. The company list has only been built on this computer so far
- From Phase 0: live quotes, owner login, 25 rules, real yields, daily closes since 2024-12-23

## Not proven yet
- **The full public job has never run on GitHub.** It needs the `SEC_CONTACT_EMAIL` secret
- **95% of placements right.** Blind score: 81% exact, 96% in the right field. Aarush's review decides it
- The 12 golden companies, checked by a person (`docs/golden-worksheet.md`)
- Two unattended nights in a row

## Known weak spots
- 974 placements are marked "review", because nothing outside the filing confirms them
- 76 likely healthcare companies have no subsector, mostly foreign ones that file nothing with the SEC
- Foreign filers have no market value until ADR ratios are read
- Net income can include minority owners when a company tags only one figure
- Only companies listed since December 2026 are here. A backtest needs the ones that died earlier
- Scheduled runs on GitHub can start hours late. The first ones were 7 hours late
- Login lockout is shared by everyone, so a stranger could lock Aarush out. Fix before launch
- Widgets need their own origin at launch. The plan is a static page on GitHub Pages

## Next
- Aarush: add `SEC_CONTACT_EMAIL` to the public repo's secrets, then the review and the golden worksheet
- Two unattended nights, then the Phase 1 gate
- Phase 2 only after he approves it
