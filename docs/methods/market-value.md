# Method: market value

**Answers:** what is the whole company worth at last night's close?

**Formula:** closing price × shares outstanding.

**Inputs:** the Massive close and the share count on the front page of the latest 10-K or
10-Q. This runs in the private repo, where the price
key is. No page shows the values yet.

**Splits:** if a split took effect after the share count and by the day of the price, the count is
multiplied by it. *Example: 10 million shares, then a 1-for-10 reverse split, gives 1 million.*

**Missing, with the reason, when:** there was no close that day, no share count, a count too old to
trust, or the ticker is an ADR or a foreign filer. One US-traded ADR can stand for several shares or
part of one, and we don't read that ratio yet.

**How it fails**
- Options, warrants and convertible debt aren't counted, so a small biotech can really be larger.
- A share sale after the last report isn't counted until the next one.
- Companies with two share classes often report each class apart, which shows as missing here.
