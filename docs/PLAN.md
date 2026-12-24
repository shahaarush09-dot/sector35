# SECTOR 35: Build Plan

*Working title. 35 is the GICS code for Health Care. Rename it if you find something better.*

A terminal for every corner of healthcare equities. Research rebuilds nightly and prices can run live. It covers every healthcare stock with a US ticker, sorted into 37 subsectors, and serves swing trading, long-term investing, quant research, macro and regulation. One question runs through all of it: **what is already priced in?**

This file has two parts.

- **Part 1 is for Aarush.** Do it before opening Claude Code.
- **Part 2 is for Claude Code.** It is the full specification.

---

# PART 1: AARUSH, DO THIS FIRST

## 1.1 Accounts (all free)

| Account | Why | Save this |
|---|---|---|
| GitHub | Holds the code and runs the nightly job | Username |
| Netlify | Hosts the finished site. **Not needed until Phase 8** | Nothing yet |
| Alpaca, free plan | Live prices in Live Mode | Key ID and secret |
| Massive (formerly Polygon), Basic plan | Nightly closing prices for the whole market | API key |
| openFDA | Raises the daily limit from 1,000 to 120,000 requests | API key |
| BLS Public Data API | Inflation and healthcare jobs data | Registration key |
| Congress.gov API | Health bills | API key |

Rules:

- Never enter a credit card. If a site demands one, skip it and tell Claude Code to use the fallback.
- Check each signup's age requirement. If you don't meet it, have a parent handle that account.
- Never paste a key into a Claude chat. Keys go in the `.env` file on your computer and in GitHub Secrets. Claude Code will tell you the exact names.
- Do **not** get a FRED key. Its API terms ban storing the data, and a nightly archive is storage. This plan goes to the original government sources.

## 1.2 Install

1. Git
2. Node.js, current LTS version
3. `uv`, which manages Python for you
4. Claude Code, updated to the latest version

## 1.3 Create two GitHub repos

1. `sector35`: **public**. Code, methods, your call ledger, and the nightly public data. Recruiters see this one.
2. `sector35-data`: **private**. The price archive and snapshots. It stays private because of its logs and history. What the site shows is published separately.

Then create a fine-grained GitHub token with read and write access to `sector35-data` only. Put its expiry date in your calendar. The nightly job dies the day it expires.

**Don't connect either repo to Netlify.** Once connected, Netlify can deploy on every push and burn your credits. You'll build and view everything on your own computer, then put it on Netlify once, at the very end.

## 1.4 Make three decisions

Write one line on each. Claude Code will ask.

1. **Name.** Keep Sector 35, or your own.
2. **Your paper risk per trade.** The default is 0.5% of a $20,000 paper account.
3. **Your first five subsectors to write theses on.** All 37 get full data from the start. This only decides where your own writing begins. Suggested: A5 clinical biotech, A4 commercial biotech, B4 molecular diagnostics, E1 managed care, C5 diabetes devices.

## 1.5 Start the build

1. Make a folder called `sector35` and put this file in it.
2. Open Claude Code in that folder, on the strongest model you have.
3. Turn on plan mode (Shift+Tab until the status bar says plan mode).
4. Drag this file in and send this message:

> Read this whole file. Part 2 is your spec and the design is already approved, so don't re-interview me on it. Give me your implementation plan for Phase 0 only, plus anything in the spec you think is wrong. Ask me for the three decisions in section 1.4.

5. Read the plan. If it makes sense, approve it.

## 1.6 How raw and live prices work

You asked for raw, live prices. Here is the setup that gets you there for free. Aarush has every provider's permission to store and show their data (his statement, `docs/decisions/sources.md`).

| Who | What they see |
|---|---|
| **You, logged in** | Everything: raw prices, live updates in market hours, every desk and signal |
| **Anyone who adds their own free Alpaca key** (Live Mode) | Everything below, plus raw live prices that update in their own browser |
| **Everyone else** | Last night's closing prices, charts, percent moves, scores and study results, TradingView's delayed widgets, plus all the filings, FDA, trial, policy and valuation work. No key needed |

Why not live for everyone? A live price has to be fetched with a key, and Aarush's key must never reach a browser. Serving live prices to all visitors therefore needs a server, which costs Netlify credits. Phase 8 lays out the options and their cost.

Until launch, you see all three versions on your own computer.

**In an interview:** log in on your laptop and drive it yourself. Before launch, run it from localhost.

## 1.7 How to run the project

- **See your work on localhost.** Claude Code starts the site on your computer and gives you a link like `http://localhost:5173`. It updates as the code changes, costs nothing and uses zero Netlify credits. Only you can see it.
- **Say no to any deploy before Phase 8.** If Claude Code asks to run a Netlify deploy or connect the repo early, decline.
- **One phase at a time, one fresh session per phase.** Claude gets worse as a session fills up. Start each session with: "Read CLAUDE.md, docs/STATUS.md and the Phase N section of docs/PLAN.md. Plan Phase N."
- **Never approve a gate you haven't checked yourself.** Each phase ends with things you click and numbers you verify by hand.
- **Start logging calls the week Phase 2 ships.** Code can be rebuilt any weekend. A dated track record can't.
- **Be straight about how it was built.** "I designed it, set the methods and built it with Claude Code" is a strong sentence. Pretending you hand-wrote it is a trap.

---

# PART 2: CLAUDE CODE, THIS IS YOUR SPEC

## 2.0 Read this first

You are building a real research product for a student who will be questioned on every number by people who work in finance. Correct beats impressive. Impressive and correct is the goal.

**First actions**

1. Save this file as `docs/PLAN.md`.
2. Write a `CLAUDE.md` under 120 lines: commands, the hard rules in 2.2, the folder map, and a pointer to `docs/PLAN.md`. Do not import this whole plan into it.
3. Create `docs/STATUS.md`: current phase, what works, what is broken, next step. Update it at the end of every session. It is the only status file allowed.
4. Plan Phase 0. Do not write product code before Phase 0's gate passes.

If a brainstorming skill is installed, skip its interview: this design is approved. Go straight to an implementation plan for the current phase.

**If this spec conflicts with reality**, reality wins. API terms, endpoints and tickers change. Check, record the decision in `docs/decisions/`, tell Aarush, and continue.

## 2.1 What makes this different

Plenty of dashboards show healthcare stocks. These six ideas are the product. Protect them when you cut scope.

1. **Priced In.** Every company page answers "what does today's price assume?" using the right model for that business. Clinical biotech gets implied odds of success. Payers get an implied medical loss ratio. REITs get an implied cap rate.
2. **The Explained Move.** Each notable move is split into market, healthcare, subsector and company-specific parts. The company-specific part is then matched to filings, trial changes and regulatory events. Moves with no match go on an **Unexplained** list, which is often the most interesting screen in the product.
3. **The Plate.** All 37 subsectors, and every stock inside them, shown as a laboratory microplate. See 2.8.
4. **Receipts.** Click any number to see its source, date, formula and a link to the original.
5. **The Ledger.** Dated, locked, public calls that get scored, misses included.
6. **The Graveyard.** Strategies that failed testing stay published with the reason. Nobody else shows this, and it signals real quant discipline.

### The reference project

Aarush looked at an open-source biotech terminal (`terminal-ui-biotech-GG`). **Do not copy its code, layout, names, scoring systems or styling.** Learn from its choices:

| It does this | We do this |
|---|---|
| Biotech only, 40+ stocks | Every US-tickered healthcare stock, 37 subsectors |
| Updates when you press refresh | Research updates itself nightly, prices stream in Live Mode |
| Reports 100% precision and recall on 5 events | Reports sample size, error bars and failures |
| Bloomberg and cyberpunk styling | A visual language taken from the lab |
| More than 100 summary files in the root folder | One status file |
| Many half-connected features | Fewer features, each one finished |

## 2.2 Hard rules

1. **Zero running cost.** No paid API, no card on file, no LLM call in the product or the nightly job. The product must work if every AI company vanished.
2. **Never invent data.** No mock, sample or placeholder values in anything Aarush sees, on localhost or online. Missing data shows as missing, with the reason. Test fixtures live in `tests/` and can never be bundled.
3. **Every figure carries provenance:** source, source URL, period, `known_at` and `fetched_at`.
4. **No lookahead.** Anything historical uses only what was public at that moment, keyed on `known_at`, never on period end.
5. **Every provider has its own switch.** Aarush has permission from each one to store its data and show it publicly, raw prices and anything calculated from them included. Each public table names its providers, and `config/providers.json` can pull any one of them from the public site in minutes. See the three modes in 2.5.
6. **No secrets in code, commits, logs, chat, the browser or public data.** Use environment variables and GitHub Secrets. Add a secret scanner before the first commit.
7. **Respect every source.** Identify yourself, throttle, cache and honor terms. If a site blocks automation, stop using it. Never work around a block.
8. **A failed source never blanks the site.** Keep the last good data and mark it stale.
9. **No trade execution.** No brokerage orders, live or paper.
10. **Impersonal research only.** Nothing tailored to a visitor. Show a plain disclaimer and Aarush's position disclosure on every call.
11. **No clutter.** No `*_SUMMARY.md`, `*_COMPLETE.md` or similar files.
12. **Public information only.** Every input and every published call rests on sources anyone could look up.
13. **Local first. No Netlify before Phase 8.** Don't create a Netlify site, link the repo, or run any deploy, including previews, until Aarush says to launch. Never put a Netlify deploy in GitHub Actions.
14. **No hand-picked universe.** Stocks enter by rule. No hardcoded ticker lists anywhere in the code.
15. **No fake confidence.** Any estimate shows a range. Any backtest shows sample size, costs and how many variants were tried.

## 2.3 Who decides what

**Fixed:** the hard rules, the six ideas in 2.1, the 37-subsector taxonomy, the formulas and tests in 2.7, and the phase gates.

**Yours to decide:** component design, motion, typography, exact palette, chart types, page composition, libraries, file structure, naming, extra interactions, and better ways to show anything here. If you see a stronger idea that serves the same purpose, build it and tell Aarush why. Include at least one feature per phase that this document didn't ask for, small enough to finish properly.

**Ask Aarush first:** any Netlify deploy, anything that costs money, removes one of the six ideas, changes a formula's meaning, publishes something under his name, or adds a data source with unclear terms.

## 2.4 Architecture

### While building: everything runs on localhost

- One command starts the whole thing: site, private functions and data. Put it in `CLAUDE.md`. A second command pulls the latest nightly data.
- The site reads data from a local folder through one setting. Launch changes that setting and not the code.
- Private research stays in a git-ignored local folder. Run the login and private functions locally with Netlify's local dev tool or an equivalent. If the tool wants to link a site, use a plain local server instead.
- Add a switch to view Open, Live and Owner modes locally, plus a production build check on localhost before each gate.
- Every gate before Phase 8 is demoed on localhost.
- The nightly GitHub job still runs from Phase 0. It uses GitHub only and never touches Netlify.

### After launch

This is the finished setup, reached in Phase 8:

```
GitHub Actions (nightly)
  fetch > validate > normalize > compute > publish check
                                               |
             +---------------------------------+----------------+
             v                                 v                v
   PUBLIC data (JSON)                 PRIVATE research     PRIVATE archive
   GitHub Pages                       Netlify Blobs        sector35-data repo
             |                                 |
             |                         Netlify Function
             |                         (owner login)
             v                                 v
        +------------ Site on Netlify ------------+
        |  Open Mode    Live Mode    Owner Mode   |
        +---------------------^-------------------+
                              |
              Alpaca live prices, using the
              viewer's own key, in their browser
```

**The site and the data ship separately. This is the most important hosting decision.** The Netlify site is only the app. It loads data files at runtime from GitHub Pages. New data every night therefore needs zero Netlify deploys.

**Suggested stack.** Replace any part if you have a better reason, and record the decision.

- Pipeline: Python with `uv`, Polars or DuckDB, Pydantic schemas, `httpx`, `pytest`
- Storage: Parquet, partitioned by date, append-only
- Site: TypeScript in strict mode, React, Vite, static output
- Private access: Netlify Functions and Netlify Blobs
- Charts: custom SVG or Canvas for signature views, and a light library for ordinary time series
- Tests: `pytest`, Vitest, Playwright

**Limits to design around**

- **Netlify free plan (credit version):** 300 credits a month as a hard cap. A production deploy costs 15, bandwidth costs 20 per GB, function compute costs 10 per GB-hour and 10,000 web requests cost 2. Deploy previews are free. So: launch with one production deploy, turn automatic deploys off, then batch later changes into one or two releases a month. Test each on localhost first. Keep the app bundle small and never serve data files from Netlify. Confirm these limits at launch, since they can change.
- **GitHub Pages:** 1 GB per site and a soft limit of 100 GB of traffic a month. Confirm in Phase 0 that a page on localhost can read these files (CORS), and again from the real domain at launch. If not, find another free static host.
- **GitHub Actions:** standard runners are free for public repos. Scheduled workflows in a public repo switch off after 60 days without repo activity. The nightly run commits a small public manifest, which counts as activity. Add a check that it is really happening.
- Scheduled jobs can start late. Avoid the top of the hour. Never assume an exact start time.
- The SEC rebuilds its bulk files at about 3:00 a.m. Eastern, so run after that. A starting point is `43 8 * * 1-6` in UTC, which is 3:43 a.m. in winter and 4:43 a.m. in summer.
- **Size.** Expect well over a thousand companies. One small index file loads first, then one file per company on demand. Virtualize long tables.

**Owner login**

- One owner. Store a strong password hash in an environment variable (local `.env` now, Netlify at launch), and check it only inside a function.
- Use a signed, HttpOnly, Secure, SameSite cookie with an expiry. Limit failed attempts.
- Private data is served only by the function after that check. Test that a logged-out request gets nothing, including by direct URL.

**Nightly run order**

1. Check the trading calendar. Skip price steps on holidays, but still fetch filings and regulatory data.
2. Fetch each source on its own, with retries and a time limit.
3. Validate against schemas and sanity checks. Quarantine bad rows and never drop them silently.
4. Snapshot anything that gets overwritten at the source (trial records, estimates of dates, calendars).
5. Compute metrics, then signals, then page data.
6. Run the **publish check**: scan public output for secrets, for any table or field that isn't registered, and for data from a provider that is switched off. Any hit stops publishing.
7. Publish public data to GitHub Pages and private research to the private repo. After launch, also copy private research to Netlify Blobs, which needs no deploy. **Never deploy the site from this job.** Commit the manifest with row counts, timings and source status.
8. If a step fails twice, open a GitHub issue automatically.

Every step must be safe to run twice. Support a manual run for any past date.

**Suggested folders**

```
pipeline/   sources, normalize, metrics, signals, publish
research/   studies, registry, graveyard
site/       app, components, styles
functions/  owner login, private data
config/     classification rules, reviewed overrides, policy calendar
ledger/     public calls and scores
docs/       PLAN, STATUS, methods, decisions
tests/
```

## 2.5 Data sources

Before relying on any source, read its current terms and test it. Record both in `docs/decisions/sources.md`.

### Prices: three modes

Every price-based view must work in the right mode and say which mode it is in.

| | Open Mode | Live Mode | Owner Mode |
|---|---|---|---|
| Who | Any visitor | Visitor with their own free Alpaca key | Aarush, logged in |
| Raw prices | Nightly consolidated closes and charts, plus TradingView widgets, about 15 minutes delayed | Adds live prices from Alpaca | Live, plus nightly consolidated closes |
| Price analytics | Nightly percent moves, scores and study results. Priced In starts from the last close and lets the visitor change it | Updated in their browser from live prices | Full nightly research |
| Everything not built on prices | Yes | Yes | Yes |

**Open Mode must still feel like a complete product.** Publish closing prices, charts, percent moves, scores and study results beside the fundamentals, runway, filings, trial changes, catalysts, policy maps, patent cliffs, the Ledger and methods. A visitor needs no key for any of it. Label every close with its date. In Priced In, the visitor drags the price away from the last close and the implied number responds instantly. If a provider is switched off, its views say so and never leave an empty hole.

**What each feature shows**

| Feature | Open Mode | Live and Owner Mode |
|---|---|---|
| Plate | Moves, momentum and valuation as of the last close, plus events, policy pressure, growth | Live Mode adds today's move |
| Explained Move | The split and the match, as of the last close | Live Mode adds a simpler version for today |
| Night Report | Filings, trials, FDA, policy, what is due, explained and unexplained moves | Same |
| Swing and quant | Hypotheses, methods, verdicts, signals and full results | Same |
| Ledger | Everything, including prices. A call records the price, its source and its time | Same |

**TradingView widgets**

- Its documentation lists US exchange and OTC stocks as **delayed** in widgets. Label them delayed.
- Keep its branding. Style around the widgets so they look deliberate.
- Load them only when visible. Handle symbols it doesn't support.
- Never read, scrape or store numbers from a widget.

**Live Mode**

- Two-minute setup: a plain guide to getting a free key, a paste box, a test button and a "forget my key" button.
- The key stays in the viewer's browser and goes only to Alpaca. Never log it or send it to our servers. Protect it with a strict content security policy and no third-party scripts beyond the widgets. Test whether the widgets can be isolated from the page that holds the key.
- Check that Alpaca allows direct browser requests. If it doesn't, stop and show Aarush the options before routing anyone's key through a function.
- The free plan streams 30 symbols and allows 200 requests a minute. **Stream what is on screen, and poll everything else in batches** using multi-symbol snapshots. The whole universe should refresh about once a minute without hitting the limit.
- Free live prices come from IEX, one exchange with a small share of trading. The last trade can differ from the full market, thin stocks may have no trades, and its **volume is not market volume**. Label prices `LIVE · IEX` and never use IEX volume in a signal.
- Handle pre-market, after hours, halts, holidays, dropped connections and stale prices. Never animate a price that didn't change.
- Compute day, week and month moves, residual moves and the Plate in the browser. Cache history locally so it loads once a day.

**Owner Mode prices**

1. **Massive Basic** for nightly closes. Check whether its grouped daily endpoint, which returns the whole US market in one call, is on the free plan. It has 5 calls a minute and two years of history.
2. **Alpaca** for live prices and longer history back to 2016. Its documentation says a paper-only account is entitled only to IEX data. A full account's free plan can query consolidated history older than 15 minutes. Use only what Aarush's account type is entitled to, even if the API returns more.
3. **Tiingo free** to cross-check a core group. It allows 50 requests an hour and 500 symbols a month.

Do not use Yahoo Finance, `yfinance` or Stooq.

**Permission.** Aarush states he has every provider's permission to store its data and show it publicly. The record, and what Claude hasn't seen, is in `docs/decisions/sources.md`. Each provider has a switch in `config/providers.json`.

**Build for an upgrade.** One adapter interface, so Open Mode could switch to live without a rewrite.

Handle splits, dividends, ticker changes, mergers and delistings explicitly. Test whether the provider returns history for dead tickers. If it doesn't, every backtest must say so next to its result. A study with under five years of data is labeled exploratory and can't produce live swing cards.

### Everything else

| Source | Use | Notes |
|---|---|---|
| SEC `data.sec.gov` submissions and XBRL | Financials, shares, filing feed | No key. 10 requests a second at most. Send a User-Agent with a contact email read from an environment variable |
| SEC filing documents | 8-K items, press release exhibits, offerings (S-3, 424B), Form 4, 13D and 13G, 13F, Form 25 | Use daily index files to fetch only what is new |
| ClinicalTrials.gov API v2 | Trials, status, dates, enrollment, endpoints | No published rate limit, so be gentle and back off. **Snapshot tracked trials from the first night**, because changes are the signal |
| openFDA | Approvals, complete response letters, recalls, device clearances, adverse events | Adverse event counts don't prove a drug caused harm. Say so wherever they appear |
| FDA Orange Book and Purple Book | Patents, exclusivity, biosimilars | Drives the patent cliff view |
| Federal Register API | CMS and FDA rules, advisory meetings | No key |
| `data.cms.gov` | Part B and D drug spending, enrollment, provider data | Dataset IDs change by year, so resolve them through the catalog |
| CMS negotiated drug price files | Which drugs, what price, what date | Prices took effect in 2026 for 10 drugs, take effect in 2027 for 15 more and in 2028 for a third group |
| Congress.gov API | Health bills and their status | Free key |
| FINRA | Short interest twice a month, daily short volume | Free for non-commercial use. Short **volume** is not short **interest**. Never mix them |
| US Treasury | Daily nominal and real yields | Replaces FRED |
| Federal Reserve Board and New York Fed | Policy rate, financial conditions inputs | Original source, not FRED |
| BLS | CPI medical care, healthcare jobs and wages | Free key |
| CDC open data | Respiratory illness trends | Useful for hospitals, payers, vaccines and diagnostics |
| Kenneth French Data Library | Factor returns for research | Cite it and check the terms |
| Agency RSS feeds | FDA, CMS, SEC and NIH news | Headline, date and link only |

**Do not use the FRED API.** Its terms prohibit storing or caching the data and using it for machine learning.

**News** means primary sources first: 8-Ks, agency releases, rules, trial changes. For news publishers, show only headline, source, time and link, and only where the feed's terms allow it. Never store or display article text.

**FDA decision dates.** There is no free official calendar. Extract candidate dates from company filings with patterns, put them in a **review queue** with the exact sentence and link, and let Aarush confirm each one. Unconfirmed dates are labeled unconfirmed. Never scrape another company's catalyst calendar.

## 2.6 The universe: every healthcare stock

**Scope: every operating company in any of the 37 subsectors that has a US ticker.** That means NYSE, Nasdaq, NYSE American and other US exchanges, foreign companies listed here, and over-the-counter stocks including foreign ADRs. Any size. Nobody is left out for being small, unprofitable or obscure.

There is **no starting ticker list**. Aarush doesn't want one, and a typed list would be wrong within weeks. The pipeline discovers the universe and rebuilds it every night.

### Step 1: Gather every candidate

1. **Nasdaq Trader symbol directory** (`nasdaqlisted.txt` and `otherlisted.txt`): every US exchange-listed security.
2. **SEC `company_tickers_exchange.json`:** tickers matched to SEC company numbers, including thousands of over-the-counter names.
3. **An over-the-counter symbol source** such as FINRA's. This step matters, because many large foreign drug and device companies trade here only as ADRs and **don't file with the SEC**, so the first two sources miss them.

Remove ETFs, funds, warrants, rights, units, preferreds, notes and test symbols. Merge share classes under one company but keep every ticker searchable. Leave out blank-check companies until a healthcare merger closes.

### Step 2: Find the healthcare ones

Cast wide, then narrow. A company becomes a candidate if **any** of these hit:

- **SEC industry code, healthcare by definition:** 2833, 2834, 2835, 2836, 3841, 3842, 3843, 3844, 3845, 3851, 5047, 5122, 5912, 6324, 8000, 8011, 8050, 8051, 8060, 8062, 8071, 8082, 8090, 8093
- **SEC industry code, needs a business check:** 3821, 3826, 3829, 6321, 6798, 7372, 7373, 7374, 7389, 8731, 8734, 8742
- **Business text:** the 10-K, 20-F or 40-F business section scores high on healthcare terms, whatever the code says. This catches companies filed under odd codes.
- **Fund holdings:** it appears in a healthcare or biotech fund's N-PORT filing at the SEC
- **Regulatory footprint:** it sponsors trials, holds an FDA approval or device clearance, or is a Medicare plan or provider owner

Confirm these codes against the SEC's current list first. Industry codes are often stale or wrong, so **a code alone never proves a company belongs, and a missing code never excludes it.**

### Step 3: Place each one

Assign the primary subsector with transparent rules on segment revenue, business text, product type, approvals and trial stage. Store the reasons and a confidence level with every placement.

- **High confidence:** two or more independent signals agree. Goes live automatically.
- **Low confidence:** goes live marked "placement under review" and joins a review queue sorted by company size.
- **Overrides:** when Aarush corrects one, save it with a reason and date. Overrides beat rules, and each one becomes a test case.
- **Broad companies:** include a company from outside healthcare only when at least 20% of revenue comes from these 37 subsectors. Below that, list it as "exposure only" so it never distorts peer groups.

### Step 4: Prove nothing is missing

- Compare against the N-PORT holdings of at least six healthcare funds covering large caps, biotech, devices, providers and small caps. Every operating company held must be in the universe or have a written reason.
- Compare against every sponsor of an active Phase 2 or 3 industry trial that matches a public company.
- Publish the count by subsector, exchange and size on the Data Health page, with nightly additions and removals.
- If the count moves more than 2% in one night, hold the update and open an issue.

### Step 5: Keep it current

Catch IPOs, spin-offs, ticker changes, mergers, bankruptcies and delistings from the symbol files and from 8-K, S-1, Form 10, Form 25 and Form 15 filings. Companies that leave become **tombstones** with an exit date, reason and final terms. Never delete them, because honest backtests need the dead ones.

*Tests for the detector: Hologic (taken private, April 2026), Enhabit (taken private, 2026), and the MiniMed separation from Medtronic (completed October 2026) must all be handled correctly from filings alone.*

A **deal pending** flag changes how a stock behaves. It trades on deal spread, so exclude it from momentum, swing and Priced In screens.

### Every stock gets a page

Coverage depends on what data exists, never on importance.

| Level | When | What shows |
|---|---|---|
| Full | SEC financials and regular trading | Everything |
| Standard | Partial financials, foreign filer or thin trading | Everything available, with gaps explained |
| Basic | No SEC filings, such as many ADRs | Profile, quote, subsector, trials and FDA records, link to company reports |

All levels are searchable, screenable and on the Plate. Liquidity filters apply only to trading signals and basket math, and the user can see and change them. Mark shell companies, going-concern warnings and very thin trading clearly.

### Addresses

Every subsector has a plate address: a letter for the pillar and a number for the position. The address is used everywhere, in URLs, commands and labels.

#### A. Biopharma and therapeutics

| Address | Subsector | What belongs here | What moves it | Metrics that matter |
|---|---|---|---|---|
| A1 | Large pharma | Diversified drugmakers with several major products across disease areas | Patent cliffs, launches, price negotiation, M&A | Revenue at risk by expiry year, P/E, dividend cover |
| A2 | Specialty and branded | Focused branded drugs, including reformulated, skin and CNS | Generic entry, script trends, label expansion | Product concentration, EV/EBITDA, exclusivity years left |
| A3 | Generics and biosimilars | Mostly off-patent drugs or biologic copies | Price erosion, launches, debt | Gross margin, net debt/EBITDA, free cash flow yield |
| A4 | Commercial biotech | Own approved product is the main revenue source | Launch curves, competition, pipeline | EV/sales, R&D share of sales, revenue concentration |
| A5 | Clinical-stage biotech | No meaningful product revenue, value rests on the pipeline | Trial data, FDA decisions, financing | Runway, implied odds, EV against cash |
| A6 | Cell, gene and RNA | Lead programs use these methods, at any stage | Safety events, durability, manufacturing | Runway, implied odds, EV/sales if commercial |
| A7 | TechBio and AI discovery | The discovery platform is the core pitch in the 10-K | Partnership cash, first clinical proof | Runway, partner revenue share |
| A8 | Animal health | Products for livestock or pets | Vet visits, launches, livestock cycle | Organic growth, EBITDA margin, P/E |

#### B. Tools, diagnostics and outsourced R&D

| Address | Subsector | What belongs here | What moves it | Metrics that matter |
|---|---|---|---|---|
| B1 | Instruments and reagents | Sells equipment and supplies to labs | Biotech funding, NIH budgets, China, bioprocessing orders | Organic growth, recurring share, EV/EBITDA |
| B2 | CROs | Runs research or trials for others | Bookings, cancellations, biotech funding | Book-to-bill, backlog conversion, EV/EBITDA |
| B3 | CDMOs | Makes drugs or ingredients for others | Capacity use, reshoring, policy on foreign suppliers | Utilization, capex/sales |
| B4 | Molecular diagnostics | Genomic and other advanced tests | Medicare coverage, test volume, price per test | Volume growth, average price, gross margin, burn |
| B5 | Reference labs | High-volume routine testing | Volumes, lab fee schedule, hospital deals | Revenue per requisition, margin, P/E |

#### C. Medtech and devices

| Address | Subsector | What belongs here | What moves it | Metrics that matter |
|---|---|---|---|---|
| C1 | Cardiovascular and structural heart | Heart and vascular devices | Procedure volume, trial data, share shifts | Organic growth, operating margin, P/E |
| C2 | Orthopedics and spine | Joints, trauma, spine | Elective surgery, pricing, robots | Organic growth, margin |
| C3 | Surgical robotics | Robotic and minimally invasive platforms | Installs, procedures per system | Procedure growth, recurring share |
| C4 | Imaging and capital equipment | Scanners and radiation systems | Hospital budgets, orders, tariffs | Book-to-bill, backlog, margin |
| C5 | Diabetes and monitoring | Glucose, insulin and connected monitoring | Coverage, new patients, recalls, GLP-1 fears | Patient growth, gross margin |
| C6 | Eye and dental | Vision and dental devices and supplies | Consumer spending, procedures | Organic growth, margin |
| C7 | Consumables and other devices | Hospital supplies, plus devices with no better home | Hospital volume, input costs, stocking | Organic growth, free cash flow conversion |

#### D. Providers and care delivery

| Address | Subsector | What belongs here | What moves it | Metrics that matter |
|---|---|---|---|---|
| D1 | Hospitals | Inpatient general hospitals | Admissions, payer mix, labor, Medicaid and exchange policy | Same-facility growth, EBITDA margin, leverage |
| D2 | Outpatient and surgery centers | Same-day surgery, imaging, urgent care, therapy | Site-of-care shift, outpatient payment rule | Same-facility growth, leverage |
| D3 | Post-acute, home health, hospice | Nursing, rehab, home care, hospice, senior living operators | Medicare annual payment updates, labor | Occupancy, admissions, margin |
| D4 | Specialty clinics | Dialysis, oncology, behavioral, fertility and similar | Commercial mix, labor, litigation | Revenue per treatment or visit |
| D5 | Value-based care | Takes risk on patient cost, or enables doctors who do | Medicare Advantage rates, risk adjustment, cost trend | Medical margin per member, cash |
| D6 | Telehealth and DTC | Care or prescriptions sold online | Subscribers, ad costs, compounding rules | Acquisition cost, retention, margin |

#### E. Payers and benefits

| Address | Subsector | What belongs here | What moves it | Metrics that matter |
|---|---|---|---|---|
| E1 | Diversified managed care | Insurers across commercial, Medicare and Medicaid | Medical costs, Medicare Advantage rates, star ratings | Medical loss ratio, days claims payable, P/E |
| E2 | Government and tech payers | Mainly Medicaid, exchange or Medicare Advantage plans | Medicaid rates, exchange subsidies, risk adjustment | Medical loss ratio, membership |
| E3 | PBM and specialty pharmacy | Manages drug benefits or dispenses specialty drugs | PBM reform, rebates, contract wins | Margin per script |
| E4 | Benefits and navigation | Health benefits and tools sold to employers | Employer hiring, renewals | Member growth, utilization, retention |

#### F. Healthcare IT

| Address | Subsector | What belongs here | What moves it | Metrics that matter |
|---|---|---|---|---|
| F1 | EHR and clinical workflow | Software and networks for clinicians | Hospital and pharma budgets, AI features | Net revenue retention, margin |
| F2 | Revenue cycle and payer tech | Billing, claims and payment software | Claims volume, denials, AI pricing pressure | Net retention, EBITDA margin |
| F3 | Life sciences cloud | Software and data for drugmakers | Pharma budgets, platform migration | Subscription growth, margin |

#### G. Supply chain and real estate

| Address | Subsector | What belongs here | What moves it | Metrics that matter |
|---|---|---|---|---|
| G1 | Distributors | Wholesales drugs and supplies | Specialty drug mix, contracts, price resets | Operating profit growth, buybacks, P/E |
| G2 | Retail pharmacy | Drug stores | Reimbursement, closures, front-of-store sales | Same-store scripts, margin |
| G3 | Healthcare REITs | Owns medical, senior housing or lab property | Real yields, occupancy, tenant health | Implied cap rate, P/FFO, lease expiry |
| G4 | Cannabis | Grows or sells cannabis | Federal and state law, retail prices, new state markets | Same-store sales, gross margin, cash taxes, debt due |

G4 was added on 2026-12-23. Companies that test cannabinoids or psychedelics as medicines stay with the drugmakers, because trials and the FDA drive them. Psychedelics companies also carry a theme label, so they can be viewed as a group.

### Exposure vectors, not just tags

- **Primary subsector:** one, chosen by majority revenue. Drives peer comparisons.
- **Exposure vector:** share of revenue by subsector, summing to 1, taken from segment disclosures with a filing link. CVS is an insurer, a PBM and a pharmacy at once, and the terminal should say so.
- **Themes:** many. For example obesity, clinical AI, radiopharma, biosimilars, China exposure, government-pay heavy, reshoring.

Where segment data is missing, show the primary only. Do not guess splits.

**Thin subsectors.** Some, such as CDMOs, reference labs and retail pharmacy, may have few pure US-traded names. Say that on the page. Do not compute percentiles on fewer than 8 peers. Show the raw comparison.

## 2.7 The engine

Write a **method card** for every metric in `docs/methods/`: what it answers, formula, inputs, assumptions, how it fails, and a worked example. Method cards also appear in the site.

### Fundamentals traps

Handle these and test each one:

- **Cash flow in 10-Qs is year to date.** Second-quarter cash flow equals the six-month figure minus the first quarter. *Test: six months of -50 and a first quarter of -22 gives -28.*
- Fourth-quarter figures come from the 10-K minus the first nine months.
- Restatements: keep every version with its `known_at`.
- Companies use different XBRL tags for the same thing. Keep a ranked fallback list per metric and record which tag was used.
- Fiscal years differ. Align by period end, never by label.
- Foreign filers use other forms and currencies.
- Multiple share classes and ADR ratios break market cap. Check them.

**Golden set.** Aarush hand-checks 12 companies against their actual filings, spread across all seven pillars. Automated tests compare against those values forever.

### The Explained Move

For each stock, using a rolling 126-day window that ends the day **before** the move:

```
r_stock = a + b1*r_market + b2*r_health + b3*r_subsector + e
```

- `r_health` is healthcare return with the market part removed. `r_subsector` is the subsector basket with market and healthcare removed, and **excluding the stock itself**.
- Shrink the betas toward the subsector average, because small biotechs are noisy.
- Company-specific surprise: `z = e_today / recent residual volatility`.
- If `|z| > 2.5`, search for causes from the prior close through the next morning: 8-K, offering, trial change, FDA action, rule, short interest report, earnings.
- Label matches **"likely related"**, never "caused by". Rank by event type and timing. No match means Unexplained.

### Priced In

Choose the model by business type. Every version shows low, base and high, lists its assumptions, lets the user drag them, and names the assumption that matters most.

**Clinical biotech: implied odds of success.** Only when one program is most of the value.

```
p = (V_now - V_fail) / (V_success - V_fail)
```

`V_success` is today's equity value if the program works, discounted but not probability-weighted. `V_fail` is the equity value if it fails, mostly remaining cash.

If the company must raise money before the event:

```
new_shares = R / (P * (1 - d))
V_now      = P * (N + new_shares) - R
```

`R` is the raise, `d` the discount, `P` the price and `N` diluted shares.

- *Test 1: market value 1,000, success 2,200, failure 300. p = 36.8%.*
- *Test 2: P = 20, N = 50, R = 200, d = 10%, same outcomes. p = 38.0%.*

If the result is below 0 or above 1, show "the assumptions can't explain this price". That is a finding, so don't clip it. State that implied odds include a risk premium and are not a pure forecast. Compare them to historical base rates by phase and disease area, with the source cited.

**Profitable companies: reverse DCF.** Solve for the 10-year growth rate that justifies today's price, then compare it with the company's history. *Test: price a company at a known growth rate, and the solver must recover it within 0.01 points.*

**Payers: implied medical loss ratio.**

```
margin = market_cap / (revenue * (1 - tax) * normal_PE)
MLR    = 1 - admin_ratio + investment_income_ratio - margin
```

*Test: market cap 40,000, revenue 100,000, tax 24%, P/E 13 gives a margin of 4.05%. With admin at 11% and investment income at 1% of revenue, implied MLR is 85.95%.*

For companies with large non-insurance businesses, value those segments separately first.

**REITs: implied cap rate.** Property income divided by the enterprise value of the property. *Test: 600 / 10,000 = 6.0%.*

**Everything else:** current multiple against its own history and peers, plus what growth or margin the gap implies.

**Tornado chart (Phase 5, inside Priced In).** Move one assumption at a time between its low and its high, and rank the assumptions by their effect on the result. It works for every Priced In model, not only biotech.

- Show the actual low and high on each bar. Every assumption needs a source or the label "Aarush's assumption". Never invent peak sales.
- Say on the chart that one-at-a-time tests miss interactions.
- Dragging a bar's end updates the result and re-ranks the bars. Clicking two bars opens a 2D heatmap of that pair, with today's price drawn as a contour line. No 3D.

### Cash and dilution

- Runway in months = cash and securities / average quarterly operating burn over the last two quarters x 3. *Test: 120 of cash and 24 of quarterly burn gives 15 months.*
- Show the company's own stated runway next to ours.
- **Raise risk.** Estimate the chance of a stock offering within 180 days. Start with a transparent logistic model: runway, recent run-up, active shelf registration, time since the last raise, distance to the next catalyst. Train on past offerings, test on later years, and compare against a simple "runway under 12 months" rule. If it doesn't beat the simple rule, ship the simple rule.

**Dilution stress test (Phase 5, beside cash runway).**

- Inputs: raise size, discount, warrant coverage and warrant strike. Start from the company's own past offerings when available, and label them as such.
- Outputs: new shares, ownership after the raise, ownership if all warrants are exercised, value per share, and months of runway added. No EPS.
- *Test: price 10, 50M shares, raise 100M at a 20% discount with 50% warrant coverage. That gives 12.5M new shares and 6.25M warrants. An old holder's 100% becomes 80.0%, or 72.7% with the warrants exercised. If equity was worth 500M before, value per share after the raise is 9.60, before counting warrants.*
- Visual: one ownership bar that splits live as the sliders move, above a cash timeline showing the old and new run-out dates with upcoming catalysts marked.

### Swing desk

Time frame: 2 days to 8 weeks. Each setup starts as a **hypothesis with a written reason it should work**:

1. **Residual momentum pullback.** Strong company-specific trend, short dip, subsector healthy.
2. **Post-earnings drift.** Large company-specific earnings reaction that keeps going.
3. **Catalyst run-up.** Drift into a known date, always exiting **before** the event.
4. **Unexplained overreaction.** A sharp move, no matching news, later reversal.
5. **Offering digestion.** Behavior after a priced stock sale.
6. **Squeeze fuel.** High short interest plus a positive surprise.

Each live card shows the setup, reason, entry zone, stop, exit rule, days to the next catalyst, liquidity, position size and the setup's **tested record with sample size**.

Position size = account x risk % / (entry - stop). *Test: 20,000 x 0.5% / (50 - 46) = 25 shares.*

Rules: never hold a small biotech through a binary event as a swing trade. Hide any name too illiquid for the assumed size. Setups that failed testing show no live cards.

### Long-term desk

Time frame: 1 to 5 years. Score quality, growth, balance sheet, valuation and capital allocation **against the same subsector**, using that subsector's own metrics from 2.6. Show the parts and never just a total. Add:

- **Patent cliff map:** revenue at risk by year
- **Thesis page:** why it wins, what is priced in, what would prove it wrong, next evidence date
- **Peer table** with the right metrics for the subsector

### Quant lab

Every study is pre-registered: hypothesis, universe, dates, rules, costs and pass mark are written and committed **before** the first run.

- Walk-forward testing, with a gap between training and test periods so overlapping trades can't leak
- The most recent 12 months stay locked until the final test, opened once per strategy
- Costs scaled to liquidity, with a stress test at double cost
- Block-bootstrap confidence intervals
- Count every variant tried, and adjust for it (deflated Sharpe ratio and a false discovery control)
- Break results down by subsector, year and market regime
- Compare against holding XLV, XBI and a random-entry version with the same holding period

**Pass:** positive after costs, interval excludes zero, survives double cost, not driven by one year or one stock. **Fail:** it goes to the Graveyard with a short explanation. Expect most ideas to fail. A result that looks too good is a bug until proven otherwise.

Also build factor views (momentum, value, quality, size, volatility, short interest) within healthcare, plus subsector correlation and rotation.

### Macro desk

Answer one question: **which subsectors care about this?** Estimate each subsector's sensitivity to real yields, credit conditions, the dollar, small-cap risk appetite and medical inflation, with intervals. Hide weak relationships. Use ETF ratios for credit and risk appetite where index data is licensed. Correlation is not cause, so say so.

### Subsector rotation heatmap (Phase 2)

- All 37 subsectors as rows, grouped by pillar. Columns: 1-month and 3-month momentum, valuation against its own history, short interest, revenue growth, and events this week.
- Use each subsector's own valuation metric, from the tables in 2.6. Show each value and its percentile. Mark thin groups and short histories instead of faking a score.
- Sort by any column, pin rows to compare, and click through to the subsector. Rows glide to their new rank when sorted.
- Rotation view: momentum against change in momentum, with a short trail showing where each subsector has been.

### 13F fund tracker (Phase 3)

- Specialist healthcare funds, found by a written rule, such as the share of reported holdings in healthcare. Baker Bros, RA Capital, Perceptive, OrbiMed, RTW and Casdin are test cases, not a list in code. Verify each filer ID.
- Handle amendments, splits, and the 2023 change from thousands to dollars in reported value. Keep puts and calls separate from shares. Match securities to tickers. **Check the terms on CUSIP data first.**
- Show new, added, trimmed and exited positions, percent of the fund's reported holdings, and how many specialists own each stock.
- `known_at` is the filing date. Always show "Holdings as of [date], filed [date]". Say that 13Fs leave out shorts, cash and most foreign holdings.
- Show ownership as a percentile. No made-up crowding cutoff, and never "smart money", unless a study supports it.
- Signature visual: a fund-by-stock matrix. Mark size is position weight, and color is the quarterly change. Hover a fund to trace its book, hover a stock to see every holder, and scrub through quarters.

### Regulatory desk

This is where healthcare knowledge shows.

- **Policy map.** Each rule or bill links to the plate addresses it touches, with direction, mechanism in one sentence, effective date and source. Aarush approves each mapping.
- **The healthcare policy year.** Seed this calendar, then verify every date against the agency each year:

| Usual timing | Event | Hits |
|---|---|---|
| By about Feb 1 | Next Medicare negotiation drug list | A1 A2 A4 |
| Late winter | Medicare Advantage advance notice | E1 E2 D5 |
| Early April | Medicare Advantage final rates | E1 E2 D5 |
| April, final around August | Inpatient hospital, nursing, rehab and hospice payment rules | D1 D3 G3 |
| July, final around November | Physician, outpatient, dialysis and home health rules | D2 D3 D4 B5 |
| October | Medicare Advantage star ratings | E1 E2 |
| Oct 15 to Dec 7 | Medicare open enrollment | E1 E2 D5 |
| From Nov 1 | Exchange open enrollment | E2 D1 |
| Sept 30, 2027 | FDA drug user fee program expires unless renewed | A1 to A7 |

- **FDA desk:** decisions, rejection letters sorted by reason (manufacturing, efficacy, safety, labeling), advisory meetings, recalls
- **Trial changes:** moved dates, cut enrollment, changed primary endpoints, terminations. A quietly changed primary endpoint is a major flag.

### Text classification without an LLM

Use transparent rules on filing item codes and phrases. Label 300 real events by hand as a test set, and publish precision and recall per category. Below 85% precision, a category shows as "unclassified". Aarush may use Claude Code on his own computer to help draft labels, but he approves them, and nothing in the product calls a model.

### The Ledger

```
id, ticker, subsector, date, type (probability | direction), 
my_number, market_implied, horizon, resolution_rule,
reasons (max 3), wrong_if, position_disclosure, status, outcome, score
```

- A call is locked by a GitHub workflow, so the server records the time. Edits after locking are impossible. Corrections are new entries that link to the old one.
- The resolution rule is written before locking. No vague outcomes.
- The tool refuses calls made after the event and calls with a missing field.
- Probability calls use the Brier score. *Test: 65% and it happens scores 0.1225.* Direction calls use return against the subsector basket.
- Always show the score next to a naive base rate and the sample size. Under 30 resolved calls, display "too few to judge".
- Misses are as prominent as hits.

## 2.8 Design

**The brief: a scientific instrument that happens to read markets.** Someone should recognize a screenshot of this with the logo cropped out.

### Banned

- Black background with amber or neon green type
- Cyberpunk, glass panels, glow, gradient text, floating blobs
- Default component-library look, rounded card grids, icon-title-text triplets
- Emoji, decorative 3D molecules, stock DNA helixes
- Fake live tickers. Prices move on screen only when a real new price arrives

### The visual language

Everything comes from how labs and medicine already display information.

**The Plate (home).** Laboratories run tests in a microplate with lettered rows and numbered columns. The taxonomy fits one exactly: seven pillars are rows A to G, and the largest has eight subsectors, so columns run 1 to 8. Unused positions stay visibly empty. Row H holds **control wells**, as in a real assay: SPY, XLV, XBI, IBB, IHI, IHF, small caps and long bonds.

```
        1    2    3    4    5    6    7    8
   A   (#)  (o)  (.)  (#)  (@)  (@)  (o)  (.)    Biopharma
   B   (o)  (o)  (.)  (@)  (.)                   Tools & Dx
   C   (#)  (.)  (#)  (.)  (o)  (.)  (.)         Medtech
   D   (@)  (.)  (o)  (.)  (#)  (@)              Providers
   E   (@)  (@)  (.)  (.)                        Payers
   F   (.)  (o)  (#)                             Health IT
   G   (#)  (.)  (o)                             Supply & RE
   H   SPY  XLV  XBI  IBB  IHI  IHF  IWM  TLT    Controls
```

Each well encodes data: color for company-specific move against the sector, fill level for breadth, and a ring for events this week. A legend is always one glance away. The user can switch what the plate measures (day, week, month, valuation, momentum, policy pressure) and wells animate between states. Clicking a well opens the subsector, where **every stock in it** appears as its own small well, sized by market value and searchable. It must stay readable with several hundred names, since clinical biotech will be huge.

The Plate must look finished in all three price modes.

**Stain colors.** Pathology slides are stained with hematoxylin (violet-blue) and eosin (pink). Use that pair for up and down in place of green and red. It is distinctive and easier for color-blind users. Always add a sign or shape so color never works alone.

Starting values, yours to refine. Verify contrast in both themes:

```
Light, "Brightfield"      Dark, "Fluorescence"
paper   #F5F6F9           field   #0C0E16
ink     #1A1D38           ink     #E6E8F2
up      #4A3F9F           up      #7FA6FF
down    #CF2F66           down    #FF6E92
flat    #C9CCD8           flat    #3A3F52
flag    #B87900           flag    #F2B84B
```

**The Package Insert (company page).** Every drug ships with a strictly ordered label. Give each company one:

1. **Highlights:** the whole story in under 80 words of structured facts
2. **Boxed warning:** only when earned, such as short runway, going-concern language, clinical hold or pending deal
3. **Priced in:** the implied number, the range and the sliders
4. **Mechanism of action:** how it makes money, with the exposure vector
5. **Clinical studies:** pipeline and trials, or the operating metrics for non-drug companies
6. **Adverse reactions:** largest company-specific drops and their likely reasons
7. **Interactions:** policies, peers and macro forces that affect it
8. **How supplied:** share count, dilution, insiders, short interest
9. **References:** filings

**Typography.** Pick a pair with real character and proper tabular figures. Dense where people scan, generous where they read. Numbers align on the decimal.

**Density.** Desktop is an instrument with a lot visible and nothing crowded. Mobile is a morning reading experience with its own layout.

**Motion.** Only to explain change, such as wells refilling or a rank moving. Respect reduced-motion settings.

### Rules for the four feature views

These cover the rotation heatmap, 13F fund tracker, dilution stress test and tornado chart in 2.7.

- They must look like they belong to the Plate: the same stain colors, type and motion rules. No default chart library look, glow or decoration.
- Each needs one memorable interaction, a one-sentence takeaway made from the data, a method card, keyboard access, a table view, and proper mobile, empty and stale states.
- Before building each one, show Aarush two different designs using real data and let him pick.
- All four show their price-based figures in Open Mode, as of the last close. Where a price is an input, it starts at that close and the visitor can change it.

### Command bar

`/` opens it anywhere. Fully usable without a mouse.

| Type | Get |
|---|---|
| `HIMS` | Package insert |
| `HIMS PI` | Priced In |
| `C5` | Diabetes and monitoring |
| `PLATE` | Home |
| `NIGHT` | What changed overnight |
| `WHY MRNA` | Explained Move |
| `CAT 30` | Catalysts in the next 30 days |
| `SWING` `LONG` `QUANT` `MACRO` `REG` | Desks |
| `CMP DXCM PODD` | Compare |
| `SCREEN` | Screener with shareable URLs |
| `LEDGER` `GRAVE` | Track record, failed ideas |
| `ALL` | Every stock in the universe, sortable |
| `LIVE` | Set up or switch off Live Mode |
| `?` | All commands |

### Night Report

The page to read at 7 a.m. It takes five minutes, is ordered by importance, and is built by rules:

1. The plate in one sentence, generated from numbers with fixed templates
2. Biggest explained moves
3. Unexplained moves
4. New filings that matter
5. Trial and FDA changes
6. Policy
7. What is due in the next 10 days

Quiet nights should look quiet. Never pad it.

### States and quality bar

- Design loading, empty, stale, error and "not enough data" states for every view.
- Every page shows "Research through [date]". Every price carries a tag: `LIVE · IEX`, `DELAYED 15 MIN` or `CLOSE`, with its time.
- WCAG AA contrast, full keyboard use, screen reader labels on charts, table alternative for the Plate.
- First load under 2 seconds on a normal laptop, with initial JavaScript under 250 KB compressed, not counting TradingView widgets, which load later.
- Check at 390, 768, 1280 and 1720 pixels wide with real data, including the longest names and missing values. Look at real screenshots and fix what looks wrong before showing Aarush.

## 2.9 Phases and gates

At each gate, stop, demo it, list what is weak, and wait for approval.

### Phase 0: Prove the ground

Test every source with small scripts. Read the price terms and draft the permission emails. Test Alpaca from a browser, TradingView widgets across exchange and OTC tickers, and history for dead tickers. Set up both repos, secrets, secret scanning, tests, GitHub Pages data hosting, and the owner login running on localhost. **No Netlify.**

**Gate:** a source report with working, limited or rejected for each. A working raw quote in each of the three modes. A logged-out visitor can't reach private data. A scheduled job published new data on its own, and the site on localhost showed it. Netlify credits used: zero.

### Phase 1: The data spine

Full universe discovery and placement, corporate changes, prices, fundamentals, `known_at` storage, provenance, validation, nightly job. **Start trial snapshots now.**

**Gate:** all 37 addresses populated or marked thin. Every completeness check in 2.6 passes with zero unexplained gaps. Every placement has been checked, with the checker's name on it, or is shown as not checked yet, and every company that joins the list waits for a check (Aarush changed this on 2026-12-24. It was 95% of 100 random placements right, and the rules got 78). Golden set matches. Two unattended nights in a row. Running a day twice changes nothing.

### Phase 2: First real product

Design system, Plate, subsector pages, Package Insert for every stock, command bar, Receipts, Data Health page, **the Ledger**, and all three price modes. All on localhost. Locked calls are public through the GitHub repo, so the track record starts now, before the site is online.

Before building, show Aarush three clearly different takes on the Plate using real data and let him pick.

Also the **subsector rotation heatmap** and its rotation view (2.7).

**Gate:** a stranger can find a company and explain its page in two minutes. The publish check catches a planted secret, a price planted in the wrong table, and a price from a provider that is switched off. Switching a provider off removes it from the public site within minutes. Live Mode runs through a full trading day without hitting a limit or showing a stale price as live. The first real call is locked. For the rotation heatmap, five subsector rows picked at random match values worked out by hand, thin groups and short histories are marked with no score, and Open Mode shows the same scores with no key.

### Phase 3: The night shift

Filings feed, event classification, Explained Move, Unexplained list, Night Report, and the **13F fund tracker**, both data and page (2.7).

**Gate:** precision and recall published. Aarush reviews 20 recent moves and agrees with at least 16 explanations. For the 13F tracker, the written rule finds all six test-case funds with verified filer IDs, or explains any it leaves out. Three funds' full position lists match their filings, including one amended filing and one from each side of the 2023 change in units. No view of a past date uses a filing made after it.

### Phase 4: Catalysts and regulation

Trial change detection, FDA desk, review queue, policy map, policy calendar.

**Gate:** 15 random catalysts traced to a source with none wrong. Policy calendar verified for the coming year.

### Phase 5: Priced In

All valuation versions, ranges, sliders, base rates, runway, raise risk, the **dilution stress test** beside runway, and the **tornado chart** inside Priced In (2.7).

**Gate:** every worked test in 2.7 passes. Aarush builds three by hand in a spreadsheet and matches. Raise risk is compared with the simple rule. The dilution stress test reproduces its worked test in 2.7 exactly, and its starting values link to the company's real offerings. The tornado chart works in every Priced In model, each bar's two ends match the model rerun by hand with that one change, and no assumption lacks a source or the label "Aarush's assumption".

### Phase 6: Quant lab and swing desk

Study registry, testing engine, six setups, Graveyard, live cards for survivors only.

**Gate:** a planted random signal fails. A planted lookahead bug gets caught. All six results are published, whatever they say.

### Phase 7: Long-term and macro

Scorecards, patent cliff map, thesis pages, macro sensitivities, screener, compare.

**Gate:** five deep subsectors have full theses that Aarush wrote himself.

### Phase 8: Interview ready and launch

Performance, accessibility, mobile, a methods page, a README with screenshots, a 90-second guided tour, and a one-page printable company report.

**Live prices for everyone, Aarush decides:** before launch, show him the ways to serve live prices to all visitors without exposing his key, such as a cached Netlify Function or staying with the visitor's own key. Give each one's delay and its cost in Netlify credits at 100, 1,000 and 10,000 visits a month, measured against the free plan's hard cap. Build only the one he picks. Until then, the visitor's own key stays.

**Launch on Netlify, last step, only when Aarush says go:**

1. Pass every test on a local production build, in all three modes.
2. Check the account's plan, remaining credits and what else is hosted there. If they're low, wait for the monthly reset.
3. Create the site **without** connecting the repo, so no push can trigger a deploy. Add environment variables and upload private research.
4. Upload one draft deploy, which the current pricing lists as free. Test login, data loading, live prices and widgets there.
5. Fix problems on localhost and repeat the draft.
6. Do **one** production deploy. Expected cost: 15 credits.
7. Record credits before and after, and write a one-page release guide.

**Gate:** the live site works, the launch used one production deploy, the next nightly update appears without another, and Aarush passes a full mock interview on any page Claude picks.

### If time runs short

Finish Phases 0 to 3 and 5, then do the Phase 8 launch steps. That is already a complete, unusual product. Never start a phase to avoid finishing one.

## 2.10 Definition of done

- Works with real data in a local production build. After launch, also on the live site
- Tests cover the math, the traps and the failure cases
- Method card written
- Missing and stale states handled
- Provenance visible
- Checked at four screen widths in both themes
- No unexplained numbers on screen
- `docs/STATUS.md` updated
- Aarush can explain it

## 2.11 When unsure

1. Would a skeptical portfolio manager believe this number? If not, fix it or remove it.
2. Would this still look right with half the data missing?
3. Does it help answer "what is priced in"? If not, does it deserve the space?
4. Is there a simpler version that is just as true? Ship that one.

