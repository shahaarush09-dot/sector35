# Sources: what works, and what each one allows

The first table is written by `uv run python -m s35.probes.run --write`. The rest is written by hand.

**Verdicts.** *Working*: answered with real data. *Limited*: usable with a stated gap. *Rejected*:
refused or failed. *Untested*: needs a key we haven't set.

## Live test

<!-- probe results: written by s35.probes.run, do not edit by hand -->
Last tested 2026-12-23.

| Source | Verdict | Newest data | Count | What the test showed | Terms |
|---|---|---|---|---|---|
| Massive whole-market day | working | 2026-12-22 | 12,632 | 0 of them over the counter | [terms](https://massive.com/legal/market-data-terms-of-service) |
| Massive whole-market day with OTC | working | 2026-12-22 | 16,983 | 4351 of them over the counter | [terms](https://massive.com/legal/market-data-terms-of-service) |
| Massive dead ticker HOLX | working | 2026-03 | 20 | history kept after delisting | [terms](https://massive.com/legal/market-data-terms-of-service) |
| Massive dead ticker EHAB | working | 2026-04 | 19 | history kept after delisting | [terms](https://massive.com/legal/market-data-terms-of-service) |
| Alpaca live IEX quote | working | 2026-12-23T20:59:59.999979446Z | 1 | paper account key | [terms](https://alpaca.markets/disclosures) |
| Alpaca symbols per call | working | not known | 998 | 1,500 names need 2 calls a refresh, limit is 200 | [terms](https://alpaca.markets/disclosures) |
| Alpaca full-market history | working | 2016-01-04 | 2,759 | first full-market day served. Check the terms cover this account type | [terms](https://alpaca.markets/disclosures) |
| Alpaca OTC coverage | limited | not known | 0 | no OTC, so Live Mode uses TradingView for those | [terms](https://alpaca.markets/disclosures) |
| Alpaca dead tickers | working | not known | 58 | HOLX: 20 days, EHAB: 19 days, SGEN: 19 days | [terms](https://alpaca.markets/disclosures) |
| Tiingo daily cross-check | untested | not known | not known | needs TIINGO_API_KEY | [terms](https://www.tiingo.com/about/terms) |
| SEC press releases | working | 2026-12-21 | 25 |  | [terms](https://www.sec.gov/about/webmaster-frequently-asked-questions) |
| SEC ticker list | working | not known | 10,314 | 2569 listed as OTC | [terms](https://www.sec.gov/about/webmaster-frequently-asked-questions) |
| SEC filing history | working | 2026-04-30T14:28:25.000Z | 1,001 | Hologic exit forms found: 15-12G, 25-NSE | [terms](https://www.sec.gov/about/webmaster-frequently-asked-questions) |
| SEC XBRL financials | working | not known | 518 | XBRL tags for one device company | [terms](https://www.sec.gov/about/webmaster-frequently-asked-questions) |
| SEC daily index and N-PORT | working | 2026-12-22 | 4,377 | 171 N-PORT fund filings that day | [terms](https://www.sec.gov/about/webmaster-frequently-asked-questions) |
| Nasdaq-listed symbols | working | 2026-12-23 | 5,587 |  | [terms](https://www.nasdaqtrader.com/Trader.aspx?id=SymbolDirDefs) |
| Other-listed symbols | working | 2026-12-23 | 7,726 |  | [terms](https://www.nasdaqtrader.com/Trader.aspx?id=SymbolDirDefs) |
| FINRA short interest, listed and OTC | working | not known | 5 | includes foreign OTC names, so it doubles as an OTC symbol source | [terms](https://www.finra.org/terms-of-use) |
| FINRA daily short volume | working | 2026-12-22 | 12,322 | volume, not short interest | [terms](https://www.finra.org/terms-of-use) |
| ClinicalTrials.gov | working | not known | 11,606 | active industry Phase 2 and 3 trials | [terms](https://clinicaltrials.gov/about-site/terms-conditions) |
| openFDA approvals | working | 2026-12-22 | 29,537 |  | [terms](https://open.fda.gov/terms/) |
| openFDA rejection letters | working | 2026-12-18 | 471 |  | [terms](https://open.fda.gov/terms/) |
| openFDA recalls | working | 2026-12-16 | 18,237 |  | [terms](https://open.fda.gov/terms/) |
| openFDA device clearances | working | 2026-12-14 | 177,032 |  | [terms](https://open.fda.gov/terms/) |
| openFDA adverse events | working | 2026-10-28 | 21,054,159 | report counts don't prove a drug caused harm | [terms](https://open.fda.gov/terms/) |
| FDA Orange Book | working | 2026-12-11 | 22,833 | patent rows | [terms](https://www.fda.gov/about-fda/about-website/website-policies) |
| Federal Register | working | 2026-12-23 | 6,187 | CMS documents | [terms](https://www.federalregister.gov/reader-aids/developer-resources) |
| CMS data catalog | working | not known | 3,588 | dataset IDs are looked up here, since they change by year | [terms](https://data.cms.gov/about) |
| CMS negotiated prices | working | 2026-12-21 | 1 |  | [terms](https://www.cms.gov/about-cms/web-policies-important-links) |
| Congress.gov | working | 2024-02-07 | 432,332 |  | [terms](https://github.com/LibraryOfCongress/api.congress.gov) |
| BLS medical care prices | working | 2026-M11 | 35 |  | [terms](https://www.bls.gov/developers/termsOfService.htm) |
| Treasury real yields | working | 2026-12-23 | 245 |  | [terms](https://home.treasury.gov/subfooter/site-policies-and-notices) |
| New York Fed policy rate | working | 2026-12-22 | 1 |  | [terms](https://www.newyorkfed.org/privacy/termsofuse) |
| Federal Reserve H.15 | working | not known | 80 |  | [terms](https://www.federalreserve.gov/disclaimer.htm) |
| CDC respiratory hospital data | working | 2026-12-12 | 1 |  | [terms](https://www.cdc.gov/other/agencymaterials.html) |
| Ken French factors | working | 2026-12-08 | 1 |  | [terms](https://mba.tuck.dartmouth.edu/pages/faculty/ken.french/data_library.html) |
| FDA press releases | working | 2026-12-18 | 20 |  | [terms](https://www.fda.gov/about-fda/about-website/website-policies) |
| CMS newsroom | working | 2026-12-17 | 10 |  | [terms](https://www.cms.gov/about-cms/web-policies-important-links) |
| NIH news | rejected | not known | not known | www.nih.gov refused with 403: https://www.nih.gov/news-releases/feed.xml | [terms](https://www.nih.gov/web-policies-notices) |
| FDA Purple Book | limited | not known | 164 | no API. Monthly files come from a download page | [terms](https://www.fda.gov/about-fda/about-website/website-policies) |
<!-- end probe results -->

## Terms

Read 2026-12-23. "Public" means the data may appear on the open site. The table gives each
provider's published terms. The section below it records permission beyond them.

| Source | Store it | Show it publicly | What the terms say |
|---|---|---|---|
| Massive | Yes, delete within 30 days of the license ending | Yes, per Aarush. Published terms: **No** | Personal, non-business, non-commercial use. Account holder must be 18 or older. No index or benchmark without a separate license. No machine-learning training unless expressly permitted. [Data terms](https://massive.com/legal/market-data-terms-of-service), [individual terms](https://massive.com/legal/individuals-terms-of-service) |
| Alpaca | Not settled | Yes, per Aarush. Published terms: **No** | "You cannot redistribute Alpaca API data." [Support page](https://alpaca.markets/support/redistribute-alpaca-api). The full customer agreement still has to be read by Aarush, including its age rule |
| Tiingo | Not settled | Yes, per Aarush. Published terms: not read | The terms link we had is dead. Read them at signup before using the source |
| TradingView widgets | **Never** | Yes, as widgets, with their branding. More, per Aarush | Stock data in widgets is delayed. No non-display use, which includes "price referencing". So no number may be read from a widget, by code or by hand, into the Ledger. [Policies](https://www.tradingview.com/policies/), [data FAQ](https://www.tradingview.com/widget-docs/faq/data/) |
| FINRA short interest and volume | Yes | Yes, per Aarush. Published terms: **No** | Website terms allow personal, non-commercial use and bar derivative works. [Terms](https://www.finra.org/terms-of-use) |
| Ken French library | Yes | Yes, per Aarush. Published terms: statistics and charts we make from it, not the data | "We do not allow redistribution of the data in any form." [Library](https://mba.tuck.dartmouth.edu/pages/faculty/ken.french/data_library.html) |
| openFDA | Yes | Yes | Public domain (CC0) unless a record is marked otherwise. [Terms](https://open.fda.gov/terms/) |
| New York Fed | Yes | Yes, with their attribution line | Copying, storing and derivative works allowed with credit and no implied endorsement. [Terms](https://www.newyorkfed.org/privacy/termsofuse) |
| SEC | Yes | Yes, naming the SEC as source | Public information, free to copy and share. At most 10 requests a second in total, with a contact email. No SEC seal, and no "SEC" or "EDGAR" in a site name. [Access rules](https://www.sec.gov/os/accessing-edgar-data) |
| ClinicalTrials.gov | Yes | Yes, with conditions | Name it as the source, keep the data current, show the date the registry processed it, and describe any change we make. Never use its email addresses for promotion. [Terms](https://clinicaltrials.gov/about-site/terms-conditions) |
| CDC | Yes | Yes, with credit | Public domain. Needs credit, a non-endorsement line and a note that it's free at CDC. No logos. [Terms](https://www.cdc.gov/other/agencymaterials.html) |
| Federal Reserve Board | Yes | Yes, naming the Board | Public domain. [Terms](https://www.federalreserve.gov/disclaimer.htm) |
| FDA website, Orange and Purple Books | Yes | Yes | Free to reuse unless marked otherwise. Show the copy date and link back. The policy doesn't name the two books. [Terms](https://www.fda.gov/about-fda/about-website/website-policies) |
| Treasury | Yes | Yes, with credit | US government data. Its policy page lists no reuse terms |
| Federal Register, CMS | Yes | Yes, with credit | US government data, read through their public APIs. Their policy pages couldn't be read by a program, so Aarush reads them himself |
| BLS | Yes | Yes, with credit | US government data. The terms page refuses automated reading, so Aarush reads it himself |
| Congress.gov | Yes | Yes | Described as open for re-use. Credit suggested. 5,000 requests an hour. [README](https://github.com/LibraryOfCongress/api.congress.gov) |
| Nasdaq Trader symbol files | **No** | **No** | The site's copyright page bars storing content for later use without written consent. It doesn't name these files, so this is the cautious reading. The SEC's list can replace them, see the Phase 1 plan. [Terms](https://www.nasdaqtrader.com/Trader.aspx?id=CopyDisclaimMain) |

## Permission

Aarush's statement, 2026-12-24, in his words:

> I have permission from every data provider this project uses, including Massive, Alpaca and FINRA, to
> store their data and show it publicly, including raw prices and anything calculated from them.

- **How he got it:** the same way for every company, he says. In person, "top level representatives from
  each of the companies gave the go ahead" to do whatever he pleases for this project. His advisor
  brought them in. The advisor stays anonymous. He gave no names or dates.
- **What he said earlier about FINRA, 2026-12-24:** a FINRA representative told him in person that he may
  use FINRA's data for everything this project needs, including on the public site. The written
  agreement is held by his school, which can't share a copy because of its privacy rules. He and his
  advisor verified it.
- **Claude hasn't seen any of these documents and hasn't verified them.** Several providers' published
  terms, in the table above, say no. For those, everything public rests on this statement.

**What it changes**

- Open Mode may show closing prices, charts, percent moves, scores and study results. Each arrives in
  the phase it already belongs to. Visitors need no key for them.
- FINRA-sourced stocks (Roche, Bayer, Astellas and the rest) appear like every other stock.
- The raw daily prices from 2024-12-23 to 2026-12-23 stay up as the release `prices-2026-12-23`. Later
  nights are stored in `sector35-data`, which stays private because of its logs and history.
- Live prices still need the visitor's own Alpaca key. Showing them to everyone without exposing
  Aarush's key needs a server, so the options and their cost come in Phase 8.
- Keys, passwords, login details and drafts are never public.

**Model training:** Massive's terms treat this apart from storing and showing. Aarush's statement covers
any use for this project, so Phase 5 may train the raise-risk model on its prices.

## Pulling a provider from the public site

Each provider has a switch in `config/providers.json`. Set `"public": false` and push to `main`. The
`providers` workflow then republishes the site's data in a few minutes, without waiting for the night.

- Tables that need the provider go blank and say it is switched off. In mixed tables, only its rows,
  tickers and quoted reasons go. Its widgets or Live Mode panel disappear too.
- Switching off `massive` also turns the price release into a draft that only Aarush can see. Nothing
  is deleted, and switching it back on brings the release back.
- The publish check blocks anything from a provider that is off, old copies included.
- Data switched back on returns with the next nightly run.
- **It can't recall copies people already downloaded.** A subsector placement that FDA or trial records
  helped decide also stays, without the reason that quotes them.

## Rejected

- **OTC Markets website:** refuses automated access. FINRA's short interest file covers OTC names,
  foreign ADRs included, and replaces it.
- **NIH news feed:** refuses automated access. Leave NIH news out.
- **FRED:** terms bar storing the data. Original government sources are used instead.
- **Yahoo Finance, yfinance, Stooq:** ruled out by the spec.

## What this changes

1. Subsector baskets, the Explained Move and factor results can be public, under Aarush's statement.
2. The raise-risk model may be trained on Massive prices, under the same statement.
3. Prices reach the site with the features that show them, starting in Phase 2.
