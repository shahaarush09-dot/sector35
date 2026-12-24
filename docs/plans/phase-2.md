# Phase 2 plan: First real product

**Draft, written 2026-12-24. Not approved.** Nothing here is built until Aarush approves the Phase 1 gate
and this plan.

**Goal:** a stranger opens the site, finds any healthcare stock, and can explain its page in two minutes.

**Spec:** `docs/PLAN.md` 2.5 (price modes), 2.7 (rotation heatmap, Ledger), 2.8 (design) and Phase 2 in 2.9.

## What I measured first

All on the close of 2026-12-23.

| Question | Result | What it changes |
|---|---|---|
| How many of the 37 subsectors have 8 stocks trading, the least a percentile needs? | 27. The other ten are B5, C3, D5, E1, E2, E3, E4, F2, F3 and G2 | Those ten show raw numbers and "too few to rank" |
| Which is worst? | G2, retail pharmacy: 1 of its 4 stocks traded | One stock isn't a group. Its row says so |
| How long is our price history? | Two years, from 2024-12-23 | "Against its own history" means two years until there is more |
| Do prices follow a company through a ticker change? | Not on their own. 153 listed companies start partway through. Some are new listings and others changed ticker | Join tickers first, or momentum is wrong |
| How large is the financials file? | 6.1 MB, 0.27 MB compressed | One small index, then one file per company |
| Can we value every company? | 1,104 of 1,459 | The rest show the reason, never a blank |
| Do we have EBITDA or funds from operations? | No. Depreciation isn't read yet | Read it, or REITs and hospitals get the wrong measure |

## Problems in the spec to settle first

1. **Closing prices can't reach the public site yet.** Prices are fetched in `sector35-data`, and only the
   public repo can publish. The private job needs permission to write to the public repo.
2. **Many measures in 2.6 aren't in any free feed.** Book-to-bill, same-store sales and revenue per
   treatment are written in press releases. Phase 2 uses what filings tag, and says what is missing.
3. **Today's members aren't yesterday's.** The rotation trail uses companies listed now. Ones that failed
   earlier are absent, which makes the past look better. The page must say so.
4. **Four Package Insert sections depend on later phases.** Priced In is Phase 5, reasons for moves Phase 3,
   policy Phase 4. Each shows what exists today and says plainly what isn't there yet.
5. **A subsector's move can be one company.** In small groups a weighted average is one stock's return.

## Decisions for Aarush

| Question | My recommendation | Why |
|---|---|---|
| How do closes get from the private repo to the public one? | A deploy key that can write only to `sector35`, stored as a secret in `sector35-data`. You create it, in about five minutes | The other way round would let the public repo read the private one |
| What is a subsector's 1-month move? | The median of its stocks | One giant can't hide the other fifty. A weighted version can sit beside it |
| Which valuation for which group? | The table below | One measure for all 37 would be meaningless for most |
| Should valuation history go back past two years? | Later. Alpaca serves prices from 2016, once you confirm your account type may use them | Two years is enough to build and test the page |
| Which Plate? | You pick from three, on real data, before anything else is designed | Spec 2.9 |
| Which rotation heatmap? | You pick from two | Spec 2.8 |

### Valuation for each group

| Groups | Measure | Why |
|---|---|---|
| A5, A6, A7 | Market value ÷ cash and investments | Little or no revenue. Under 1 means the market values the pipeline at less than nothing |
| A2, A4, B4, C1 to C7, D5, D6, E4, F1, F2, F3, G4 | Enterprise value ÷ trailing sales | Many lose money, so P/E is missing for most |
| A1, A3, A8, B1, B2, B3, B5, D1 to D4, E1, E2, E3, G1, G2 | Trailing earnings yield, the inverse of P/E | Losses rank correctly as negative. A negative P/E doesn't |
| G3 | Funds from operations ÷ market value | Property depreciation makes REIT earnings meaningless |

Enterprise value is market value plus debt, minus cash and short-term investments. Every input keeps its
own date, and a company missing one is left out and counted.

## Rules every task follows

- Every number on screen opens its Receipt: source, date, formula, inputs and link.
- Every price shows `CLOSE`, `DELAYED 15 MIN` or `LIVE · IEX`, with its time.
- Loading, empty, stale, error and "not enough data" are designed for each view, not left over.
- Checked at 390, 768, 1280 and 1720 pixels, in both themes, with real data and the longest names.
- Initial JavaScript under 250 KB compressed. First load under 2 seconds.
- Color never works alone. Violet and pink always come with a sign or a shape.
- A new public table names its providers, so the switch in `config/providers.json` works.

## Tasks

Task 1 comes first. Tasks 2 and 3 can run side by side. **Stop for a choice after Task 3.** Then 4 to 7 in
order. Task 8 needs 1. Tasks 9 and 10 need 4.

### Task 1: Closes reach the public site
- Private job writes `prices/latest.json` (every placed stock: close, day, week, month, 3-month and 12-month
  move) and one chart file per company. It pushes only those, to a branch the publish check reads.
- Prices are joined across ticker changes and adjusted for splits before any move is calculated.
- Tests: `test_a_move_uses_the_old_tickers_prices`, `test_a_reused_ticker_starts_at_its_listing`,
  `test_a_reverse_split_is_not_a_gain`, `test_a_stock_that_did_not_trade_has_no_move`,
  `test_switching_massive_off_removes_every_price`.
- Done when: a price planted in the wrong table stops the publish.

### Task 2: One small index, one file per company
- `index.json`: ticker, name, address, size, move, flags. Target under 150 KB compressed.
- `companies/<key>.json`: figures, events, listings, checks, and a Receipt for each number.
- Tests: `test_every_number_has_a_receipt`, `test_a_missing_figure_keeps_its_reason`,
  `test_the_index_lists_every_placed_company`, `test_same_data_twice_gives_the_same_bytes`.

### Task 3: Design system, then three Plates
- Type, the hematoxylin and eosin colors in both themes, spacing, wells, tags and the five states.
- Three clearly different Plates on real data: 37 wells, control row, and a well opened to A5's 493 stocks,
  because that is the hardest case.
- Contrast checked by a test for every pair of colors used: `every text color passes AA in both themes`.
- **Stop. Aarush picks one.**

### Task 4: The Plate and subsector pages
- The chosen Plate at `/`. Measures: day, week, month, valuation, momentum. Policy pressure waits for Phase 4.
- `/s/A5`: every stock as a small well, sized by market value, searchable, with a table view.
- Full keyboard use: arrows move between wells, Enter opens, Escape goes back.
- Tests: `the plate has 37 wells and the right empty places`, `a thin subsector says so`,
  `a stock with no market value is still on the plate`, `the table shows the same numbers as the wells`.

### Task 5: The Package Insert
- `/c/HIMS`, all nine sections in label order, for Full, Standard and Basic companies.
- Highlights are built from facts with rules, under 80 words. No model writes them.
- Boxed warning only for a pending deal, bankruptcy, or under 12 months of cash at the last year's burn.
  The rule and its inputs are in the Receipt.
- Tests: `a profitable company never gets a runway warning`, `a foreign filer shows its own currency`,
  `a company with no filings still has a page`, `highlights stay under 80 words for every company`.

### Task 6: Command bar and Receipts
- `/` opens it anywhere. Phase 2 commands: a ticker, a name, an address, `PLATE`, `ALL`, `LEDGER`, `LIVE`,
  `HEALTH`, `ROTATE`. Commands from later phases say which phase brings them.
- Tests: `an old ticker finds the renamed company`, `a former name finds it too`,
  `a typing slip still finds HIMS`, `everything works without a mouse`.

### Task 7: The Ledger
- A form on localhost checks every field and writes one file. A GitHub workflow stamps the time and locks it.
- Refused: a missing field, a resolution date in the past, no "wrong if", more than three reasons.
- Any change to a locked call fails CI. A correction is a new entry that links to the old one.
- Tests: `65% and it happens scores 0.1225`, `test_editing_a_locked_call_fails`,
  `test_a_call_after_the_event_is_refused`, `under 30 resolved calls says too few to judge`.
- **The first call is Aarush's own.** It is public under his name, so he writes it and locks it.

### Task 8: Rotation measures
- `rotation.json`: for each subsector, median 1-month and 3-month move, valuation and its percentile against
  its own two years, short interest, revenue growth, events this week, and how many companies stand behind each.
- Reads depreciation, so REITs get funds from operations. Short interest is FINRA's, twice a month, dated.
- Past valuations use only figures public on that day.
- Tests: `test_under_eight_stocks_gets_no_percentile`, `test_past_valuation_uses_only_what_was_known`,
  `test_a_company_missing_an_input_is_counted_out_loud`, `test_short_volume_is_never_used_as_short_interest`.

### Task 9: Rotation heatmap page
- Two designs on real data. **Stop. Aarush picks one.**
- Sort any column, pin rows, open a subsector. Second view: momentum against its change, with a trail.
- One sentence at the top, made from the data. A method card, a table view and a phone layout.

### Task 10: Live Mode for everything
- Stream what is on screen, up to 30 symbols. Poll the rest in batches, about once a minute.
- The key stays in the visitor's browser and goes only to Alpaca.
- Tests: `a price older than its limit is never called live`, `a dropped connection says so`,
  `polling stays under 200 requests a minute`, `the key is never in a request to our own site`.

### Task 11: The gate
- One fresh independent review, one round of fixes, and Live Mode through one full trading day.

## Gate

| Item | Proof Aarush checks himself |
|---|---|
| A stranger can explain a company's page in two minutes | He tries it on someone who hasn't seen the site |
| The publish check catches a secret, a misplaced price and a switched-off provider | Three planted mistakes, each one stopped |
| Switching a provider off removes it in minutes | He flips one switch and watches |
| Live Mode lasts a full trading day | The day's log: requests per minute, and no stale price shown as live |
| The first real call is locked | His own call, with GitHub's time on it |
| Five rotation rows match by hand | He picks five and checks them in a spreadsheet |
| Thin groups and short histories get no score | The ten groups listed above |

## Most likely to go wrong

1. The Plate looks good with 37 wells and falls apart with 493.
2. One odd company sets a small group's number, and the page presents it as a trend.
3. A split or ticker change shows up as a 900% gain on the home page.
4. A page mixes a live price with last night's market value.
5. The key to the public repo is given more access than it needs.
