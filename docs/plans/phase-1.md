# Phase 1 plan: The data spine

**Approved by Aarush on 2026-12-24,** together with the Phase 0 gate. Small choices are made without
stopping and noted in `docs/decisions/0002-phase-1-choices.md`.

**Goal:** every US-tickered healthcare company found by rule, placed in one of 37 subsectors, with
prices and financials that record when each number became public.

**Spec:** `docs/PLAN.md` 2.4 to 2.7 and Phase 1 in 2.9.

## What I measured first

| Question | Result, 2026-12-23 | What it changes |
|---|---|---|
| Are the spec's 36 SEC industry codes current? | All 36 are on the SEC's list | Use them as written |
| Do we need Nasdaq's symbol files? | They add 21 ordinary stocks to the SEC list. One sounds like healthcare | Drop them. Their terms bar storage |
| Does the SEC list cover foreign drugmakers sold over the counter? | No. Roche, Bayer, Astellas, Daiichi Sankyo and Chugai are all missing | A second source is essential |
| How many does FINRA's file add? | 7,840 over-the-counter symbols, about 294 with healthcare-sounding names | Many are shells or dead, so they need their own checks |
| How big are the SEC's bulk files? | 1.6 GB for filings, 1.4 GB for financials | Load in bulk once a week, then fetch only new filers each night |
| Does Massive keep delisted stocks? | Yes for both tested, Hologic and Enhabit | Backtests can include companies that left |

Healthcare-sounding was a word match on names, so those two counts are rough.

## Problems in the spec to settle first

1. **Price history is slipping away.** On 2026-12-23 the oldest day Massive served was 2024-12-23, so
   each day of waiting loses one. Backfill first. About 500 sessions at 5 calls a minute is under two hours.
2. **Filed data contains mistakes.** CVS once filed a full year of revenue labeled as six months. The
   financials core sets such figures aside. See `docs/methods/quarterly-figures.md`.
3. **Segment revenue isn't in the SEC's main financials feed.** That feed only holds whole-company
   figures. Exposure vectors, and the 20% rule for broad companies, need the SEC's separate Financial
   Statement and Notes files, which include segment detail.
4. **Insurers' key numbers often use company-specific tags,** which that feed also leaves out. Medical
   loss ratio must be computed from medical costs and premiums, and shown as missing where it can't be.
5. **A quarterly report isn't when the market learned the numbers.** Earnings usually arrive earlier in
   an 8-K press release. Store both times, or later event studies will react to old news.
6. **Fund holdings are old news.** N-PORT filings become public about 60 days after the quarter ends, so the check
   can't catch a recent IPO. New listings need their own check.
7. **Company size comes from prices.** The public site can use the public float each company reports in
   its 10-K instead. Owner Mode can use real market value.
8. **The 95% test is less certain than it looks.** 95 right out of 100 random placements means the true rate is
   likely between about 89% and 98%. The page should show that range.

## Decisions, approved by Aarush on 2026-12-23

| Question | Decision |
|---|---|
| Nasdaq's symbol files | Replaced by the SEC list |
| Foreign stocks found only through FINRA | Public. Aarush has FINRA's permission |
| Line between A4 and A5 biotech | Commercial (A4) when product sales are the largest revenue line and above $25 million over 12 months. Otherwise clinical-stage (A5) |
| Company that fits A6 or A7 as well as A5 | A6 or A7 wins, because the method drives the risk |
| Cannabis growers and retailers | Their own subsector, G4, because cannabis law and retail sales drive them |
| Psychedelics developers | Stay with the drugmakers, with a theme label that groups them |

Closed on 2026-12-24: Claude checked the placements at Aarush's request, with its name on each. A company
that joins later waits on `/review`, with the reason and filing link, until someone checks it.

## Rules every task follows

- No ticker lists in code. Tickers appear only in tests and in reviewed overrides.
- Each figure carries `source`, `source_url`, `period`, `known_at`, `fetched_at`.
- `known_at` for a filing is the SEC acceptance time. The filing date alone is wrong for anything filed
  after 5:30 p.m. Eastern.
- Prices, and anything calculated from them, are built only in `sector35-data`.
- Bad rows go to quarantine with a reason and a count. They are never dropped silently.
- At most 8 requests a second to the SEC, across all jobs.

## Tasks

Task 1 stands alone and comes first. Tasks 2 and 6 can run side by side. Then 3, 4, 5 in order. Task 7
needs 2. Task 8 needs everything.

### Task 1: Save the price history before it expires
- `backfill_prices(first: date, last: date, root: Path)`, run once, resumable, one file per session.
- Splits and dividends stored as their own events. Prices stay unadjusted, and adjusting happens on read.
- Record the registry's own processing date with each trial run, which its terms require us to show.
- Tests: `test_backfill_resumes_after_interruption`, `test_split_adjusts_on_read_and_never_in_storage`,
  `test_a_split_is_not_used_before_it_was_announced`.
- Done when: every session Massive serves is stored or listed as missing, and the repo stays under 1 GB.

### Task 2: Gather every candidate
- `Security(symbol, name, cik, exchange, kind, sources, first_seen, last_seen)` and
  `gather(run_date) -> list[Security]` from the SEC list, FINRA and filings.
- Removes funds, warrants, rights, units, preferreds and notes. Groups share classes under one company.
- Tests: `test_two_share_classes_are_one_company`, `test_warrants_and_units_are_removed`,
  `test_adr_without_sec_filings_is_kept`, `test_blank_check_company_waits_for_its_merger`,
  `test_same_symbol_reused_by_a_new_company_is_not_merged`.

### Task 3: Find the healthcare ones
- `evidence(security) -> list[Signal]` from industry code, business text, fund holdings, trial sponsors,
  FDA approvals and device clearances. Each signal keeps its link.
- Sponsor names are matched through subsidiaries listed in Exhibit 21, since trials are often run by one.
- Tests: `test_healthcare_company_under_an_odd_code_is_found`,
  `test_healthcare_code_with_unrelated_business_is_excluded`, `test_subsidiary_sponsor_maps_to_parent`.
- The subsidiary part isn't built yet.

### Task 4: Place each one
- `place(company, signals) -> Placement(address, confidence, reasons)`. Rules live in
  `config/placement_rules.json`, and corrections in `config/overrides.json` with a reason and date.
- High confidence needs two independent signals. An industry code and text from the same filing count
  as one.
- Tests: one worked example for each of the 37 addresses, `test_override_beats_rule`,
  `test_broad_company_under_20_percent_is_exposure_only`, `test_missing_segments_show_primary_only`.

**Built 2026-12-23**, results in `docs/methods/placing-companies.md`. Still to do: revenue by segment, so
broad companies can be moved to "exposure only".

### Task 5: Prove nothing is missing
- Compare against at least six healthcare funds' holdings and every active Phase 2 and 3 sponsor.
- `Gap(name, found_in, reason)`. An empty reason fails the check.
- Holds the update and opens an issue when the count moves more than 2% in a night.
- Tests: `test_unexplained_gap_fails`, `test_three_percent_jump_holds_the_update`,
  `test_held_update_keeps_last_good_universe`.

### Task 6: Financials with their dates
- `Fact(cik, metric, value, unit, start, end, form, accession, tag, known_at, …)`.
- First set: revenue, gross profit, R&D, operating income, net income, operating cash flow, capital
  spending, cash, short and long-term investments, debt, shares, equity, medical costs, premiums and
  claims payable.
- Tests from the spec: six months of -50 and a first quarter of -22 gives -28. Fourth quarter equals the
  year minus nine months.
- More tests: `test_restatement_keeps_both_versions`, `test_as_of_date_returns_only_what_was_public`,
  `test_52_and_53_week_years_align_by_period_end`, `test_foreign_filer_keeps_its_currency`,
  `test_tag_change_mid_history_keeps_one_series`, `test_fallback_tag_is_recorded`.

### Task 7: Companies that change
- `CorporateEvent(cik, kind, announced_at, effective_on, terms, source_url)` for listings, spin-offs,
  ticker and name changes, mergers, bankruptcies and delistings.
- Companies that leave become tombstones with a date, reason and terms. A `deal_pending` flag starts
  at the merger filing.
- Tests, from filings alone: Hologic and Enhabit taken private, MiniMed separated from Medtronic.
  Also `test_form_25_for_one_note_does_not_delist_the_company`.

### Task 8: Join the nightly jobs, then the gate
- Public job: universe, placements, financials and Data Health, each with an allowlisted schema.
- Private job: prices and market value.
- Review page on localhost for the 400 placements, saving corrections as overrides.
- One fresh independent review, one round of fixes, then two unattended nights.

## Gate

| Item | Proof Aarush checks himself |
|---|---|
| All 37 addresses filled or marked thin | Count per address on the Data Health page |
| Nothing missing without a reason | The gap list, with zero blank reasons |
| Every placement checked, or shown as not checked yet. New companies wait for a check. **Changed by Aarush on 2026-12-24**, from "95% of 100 random placements right". The rules got 78 | Who checked what, on the Data Health page, and the waiting list on `/review` |
| 12 golden companies match | His hand-checked numbers against ours, covering all seven pillars |
| Two unattended nights in a row | Two scheduled runs in each Actions tab |
| Running a day twice changes nothing | Same files, byte for byte |

The 12 golden companies should also include a 53-week year, a restatement, a foreign filer, two share
classes, an ADR ratio and a recent IPO, because those are where the numbers break.

## Most likely to go wrong

1. A company changes its name and ticker in the same week, and history splits in two.
2. A late filing (NT 10-K) makes old figures look current.
3. An ADR ratio changes and market value jumps tenfold.
4. A shell keeps an old drug company's name and industry code.
5. The SEC slows us down mid-run, and half the universe updates.

Each one gets a test in the task that owns it before this plan is final.
