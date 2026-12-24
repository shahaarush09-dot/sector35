# Method: quarterly figures and when they became public

**Answers:** what did this company earn or spend in one quarter, and when could an investor first know?

**Inputs:** the SEC's company facts, and each filing's acceptance time.

**How a quarter is found**
1. Use the quarter the company reported itself, if it did.
2. Otherwise subtract. Second quarter = six months minus first quarter. Fourth quarter = full year minus
   nine months. The figure is marked as derived.
3. Both sides of a subtraction use the same tag, and the versions that stood at the same time.
4. If a piece is missing, the quarter is missing.

*Example: six months of -50 and a first quarter of -22 gives -28.*

**How a trailing year is found:** last full year + this year so far - the same months last year, all under
one tag. *Example: Teva, 17,258 + 12,520 - 12,547 = $17,231 million.* If the company's own year ends on the
same date, that is used. If last year was restated by more than 2%, or the tags don't line up, the last
full year is shown and labeled.

**When it was public:** the moment the SEC accepted the filing. A derived quarter is public only when its
last piece is. If the acceptance time is unknown, we use 10 p.m. New York time on the filing date, which
can be late but not early.

**Restatements:** every version is kept. Looking at a past date shows the version that stood then.

**What is left out**
- Proxy statements. Their pay tables tag net income too, often in the wrong units or sign.
- A total smaller than its own part in the same filing. J&J tagged $109 million as research spending. The
  income statement says $14,665 million.
- A share count about 1,000 times off the last three, until later counts agree. A real 1-for-1,000
  reverse split is therefore shown one or two reports late.
- A whole filing whose amounts are exactly 1,000 or 1,000,000 times off what the company had already said
  twice, on at least two kinds of figure. Universe Pharmaceuticals' 2025 report turns $17.9 million of
  revenue into $17.9 billion. Its figures show as missing until a report in the right scale arrives.

**Tested against 12 annual reports, 2026-12-24:** 83 figures match the printed ones
(`docs/golden-worksheet.md`). Aarush confirmed the 12 companies on 2026-12-24, without marking single lines.

**Tested on real filings, 2026-12-23:** for 18 companies, 2,470 of 2,534 derived quarters matched the
quarter the company reported. The mismatches opened so far came from spin-offs and accounting changes,
plus one filing with wrong dates.

**How it fails**
- After a spin-off, new totals can leave out the sold business while older ones include it. A
  reported quarter avoids this. Cash flow is never reported by quarter, so it can't.
- A figure filed under the wrong dates is set aside when it exactly equals another period's total, as in
  CVS's August 2019 filing. Across 25 companies this set aside 11 figures: 2 at CVS and 9 at LabCorp,
  whose annual report labeled full-year totals as one quarter (first-quarter 2014 revenue of $6.0 billion;
  really $1.43 billion). Other filing mistakes can get through.
- Earnings press releases usually come out before the 10-Q. These times are for the 10-Q, so they must
  not be used as the earnings announcement.
- When a company tags only one profit figure, it can include minority owners. The tag is stored.
- Cash can include restricted cash, and equity can include minority owners, when nothing narrower is tagged.
- A single quarter can still be wrong when a company changes which tag holds its total mid-year, as Legend
  did in 2025. The trailing year avoids this. Single quarters aren't published yet.
- Company-specific tags aren't in this source.
