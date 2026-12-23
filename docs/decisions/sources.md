# Sources: what works, and what each one allows

The first table is written by `uv run python -m s35.probes.run --write`. The rest is written by hand.

**Verdicts.** *Working*: answered with real data. *Limited*: usable with a stated gap. *Rejected*:
refused or failed. *Untested*: needs a key we haven't set.

## Live test

<!-- probe results: written by s35.probes.run, do not edit by hand -->
Last tested 2026-12-23.

| Source | Verdict | Newest data | Count | What the test showed | Terms |
|---|---|---|---|---|---|
| Massive whole-market day | untested | not known | not known | needs MASSIVE_API_KEY | [terms](https://massive.com/legal/market-data-terms-of-service) |
| Massive whole-market day with OTC | untested | not known | not known | needs MASSIVE_API_KEY | [terms](https://massive.com/legal/market-data-terms-of-service) |
| Massive dead ticker HOLX | untested | not known | not known | needs MASSIVE_API_KEY | [terms](https://massive.com/legal/market-data-terms-of-service) |
| Massive dead ticker EHAB | untested | not known | not known | needs MASSIVE_API_KEY | [terms](https://massive.com/legal/market-data-terms-of-service) |
| Alpaca live IEX quote | untested | not known | not known | needs ALPACA_KEY_ID, ALPACA_SECRET_KEY | [terms](https://alpaca.markets/disclosures) |
| Alpaca symbols per call | untested | not known | not known | needs ALPACA_KEY_ID, ALPACA_SECRET_KEY | [terms](https://alpaca.markets/disclosures) |
| Alpaca full-market history | untested | not known | not known | needs ALPACA_KEY_ID, ALPACA_SECRET_KEY | [terms](https://alpaca.markets/disclosures) |
| Alpaca OTC coverage | untested | not known | not known | needs ALPACA_KEY_ID, ALPACA_SECRET_KEY | [terms](https://alpaca.markets/disclosures) |
| Alpaca dead tickers | untested | not known | not known | needs ALPACA_KEY_ID, ALPACA_SECRET_KEY | [terms](https://alpaca.markets/disclosures) |
| Tiingo daily cross-check | untested | not known | not known | needs TIINGO_API_KEY | [terms](https://www.tiingo.com/about/terms) |
| SEC press releases | untested | not known | not known | needs SEC_CONTACT_EMAIL | [terms](https://www.sec.gov/about/webmaster-frequently-asked-questions) |
| SEC ticker list | untested | not known | not known | needs SEC_CONTACT_EMAIL | [terms](https://www.sec.gov/about/webmaster-frequently-asked-questions) |
| SEC filing history | untested | not known | not known | needs SEC_CONTACT_EMAIL | [terms](https://www.sec.gov/about/webmaster-frequently-asked-questions) |
| SEC XBRL financials | untested | not known | not known | needs SEC_CONTACT_EMAIL | [terms](https://www.sec.gov/about/webmaster-frequently-asked-questions) |
| SEC daily index and N-PORT | untested | not known | not known | needs SEC_CONTACT_EMAIL | [terms](https://www.sec.gov/about/webmaster-frequently-asked-questions) |
| Nasdaq-listed symbols | working | 2026-12-23 | 5,587 |  | [terms](https://www.nasdaqtrader.com/Trader.aspx?id=SymbolDirDefs) |
| Other-listed symbols | working | 2026-12-23 | 7,726 |  | [terms](https://www.nasdaqtrader.com/Trader.aspx?id=SymbolDirDefs) |
| FINRA short interest, listed and OTC | working | not known | 5 | includes foreign OTC names, so it doubles as an OTC symbol source | [terms](https://www.finra.org/terms-of-use) |
| FINRA daily short volume | working | 2026-12-22 | 12,322 | volume, not short interest | [terms](https://www.finra.org/terms-of-use) |
| ClinicalTrials.gov | working | not known | 11,606 | active industry Phase 2 and 3 trials | [terms](https://clinicaltrials.gov/about-site/terms-conditions) |
| openFDA approvals | untested | not known | not known | needs OPENFDA_API_KEY | [terms](https://open.fda.gov/terms/) |
| openFDA rejection letters | untested | not known | not known | needs OPENFDA_API_KEY | [terms](https://open.fda.gov/terms/) |
| openFDA recalls | untested | not known | not known | needs OPENFDA_API_KEY | [terms](https://open.fda.gov/terms/) |
| openFDA device clearances | untested | not known | not known | needs OPENFDA_API_KEY | [terms](https://open.fda.gov/terms/) |
| openFDA adverse events | untested | not known | not known | needs OPENFDA_API_KEY | [terms](https://open.fda.gov/terms/) |
| FDA Orange Book | working | 2026-12-11 | 22,833 | patent rows | [terms](https://www.fda.gov/about-fda/about-website/website-policies) |
| Federal Register | working | 2026-12-23 | 6,187 | CMS documents | [terms](https://www.federalregister.gov/reader-aids/developer-resources) |
| CMS data catalog | working | not known | 3,588 | dataset IDs are looked up here, since they change by year | [terms](https://data.cms.gov/about) |
| CMS negotiated prices | working | 2026-12-21 | 1 |  | [terms](https://www.cms.gov/about-cms/web-policies-important-links) |
| Congress.gov | untested | not known | not known | needs CONGRESS_API_KEY | [terms](https://github.com/LibraryOfCongress/api.congress.gov) |
| BLS medical care prices | untested | not known | not known | needs BLS_API_KEY | [terms](https://www.bls.gov/developers/termsOfService.htm) |
| Treasury real yields | working | 2026-12-22 | 244 |  | [terms](https://home.treasury.gov/subfooter/site-policies-and-notices) |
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

Read 2026-12-23. "Public" means the data may appear on the open site.

| Source | Store it | Show it publicly | What the terms say |
|---|---|---|---|
| Massive | Yes, delete within 30 days of the license ending | **No** | Personal, non-business, non-commercial use. Account holder must be 18 or older. No index or benchmark without a separate license. No machine-learning training unless expressly permitted. [Data terms](https://massive.com/legal/market-data-terms-of-service), [individual terms](https://massive.com/legal/individuals-terms-of-service) |
| Alpaca | Not settled, asked by email | **No** | "You cannot redistribute Alpaca API data." [Support page](https://alpaca.markets/support/redistribute-alpaca-api). The full customer agreement still has to be read by Aarush, including its age rule |
| Tiingo | Not settled | **No** | The terms link we had is dead. Read them at signup before using the source |
| TradingView widgets | **Never** | Yes, as widgets, with their branding | Stock data in widgets is delayed. No non-display use, which includes "price referencing". So no number may be read from a widget, by code or by hand, into the Ledger. [Policies](https://www.tradingview.com/policies/), [data FAQ](https://www.tradingview.com/widget-docs/faq/data/) |
| FINRA short interest and volume | Private only | **Not yet** | Website terms allow personal, non-commercial use and bar derivative works. The API's own terms page wasn't found. Owner Mode only until this is settled. [Terms](https://www.finra.org/terms-of-use) |
| Ken French library | Private only | Statistics and charts we make from it, not the data | "We do not allow redistribution of the data in any form." [Library](https://mba.tuck.dartmouth.edu/pages/faculty/ken.french/data_library.html) |
| openFDA | Yes | Yes | Public domain (CC0) unless a record is marked otherwise. [Terms](https://open.fda.gov/terms/) |
| New York Fed | Yes | Yes, with their attribution line | Copying, storing and derivative works allowed with credit and no implied endorsement. [Terms](https://www.newyorkfed.org/privacy/termsofuse) |
| SEC | Yes | Yes | Government data. Needs a contact email and at most 10 requests a second |
| ClinicalTrials.gov, Federal Register, CMS, Treasury, CDC, Federal Reserve, FDA Orange and Purple Books | Yes | Yes, with credit | US government data. Full terms pages still to be read one by one before Phase 1 uses them |
| BLS, Congress.gov | Yes | Yes, with credit | US government data. The BLS terms page refuses automated reading, so Aarush reads it himself |
| Nasdaq Trader symbol files | Yes | Symbols and names only | The definitions page states no reuse terms. Treat as unclear |

## Rejected

- **OTC Markets website:** refuses automated access. FINRA's short interest file covers OTC names,
  foreign ADRs included, and replaces it.
- **NIH news feed:** refuses automated access. Leave NIH news out.
- **FRED:** terms bar storing the data. Original government sources are used instead.
- **Yahoo Finance, yfinance, Stooq:** ruled out by the spec.

## What this changes

1. Subsector baskets and the Explained Move wait for Massive's answer on indexes.
2. The raise-risk model can't be trained on Massive prices without permission.
3. Factor data and short interest live in Owner Mode only.
4. Public Ledger entries carry no price until a provider agrees in writing.
