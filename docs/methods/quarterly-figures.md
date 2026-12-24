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

**When it was public:** the moment the SEC accepted the filing. A derived quarter is public only when its
last piece is. If the acceptance time is unknown, we use 10 p.m. New York time on the filing date, which
can be late but not early.

**Restatements:** every version is kept. Looking at a past date shows the version that stood then.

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
- Company-specific tags aren't in this source.
