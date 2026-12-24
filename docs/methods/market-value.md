# Method: market value

**Answers:** what is the whole company worth at last night's close?

**Formula:** closing price × shares outstanding.

**Foreign companies:** shares outstanding ÷ the ordinary shares behind one US-traded ADR. *Example: GSK
has 4,315 million shares and each ADR stands for 2, so there are 2,158 million ADRs.* A foreign company
whose ordinary shares trade here has a ratio of 1.

**Inputs:** the Massive close, the share count on the front page of the latest report, and for a foreign
company the ADR ratio in its annual report. This runs in the private repo, where the price
key is. No page shows the values yet.

**Splits:** if a split took effect after the share count and by the day of the price, the count is
multiplied by it. *Example: 10 million shares, then a 1-for-10 reverse split, gives 1 million.*

**ADR ratio changes:** Massive lists one as a split. Any since the annual report was filed is applied.
The report already includes the earlier ones.

**More than one share class:** the SEC's data feed leaves these counts out, so they come from the tags on
the front page. The classes that are real shares are added up. Warrants, treasury shares, ADR lines and
preferred shares are left out. Every class gets the price of the one that trades.

**A yearly report** counts shares on one day and is filed months later. Splits from before the filing are
already in it, so only later ones are applied. *Example: AstraZeneca swapped every two ADRs for one share
in February 2026. Applying that to its December count would halve its value.*

**Missing, with the reason, when:** there was no close that day, no share count, a count too old to
trust, or no clear ADR ratio. It is also missing when a company did a reverse split after a share count
more than 200 days old. Most of these companies have sold many shares since, so the old count is no use.

**How it fails**
- Most foreign companies count their shares once a year, so new shares can be missing for months.
- Options, warrants and convertible debt aren't counted, so a small biotech can really be larger.
- A share sale after the last report isn't counted until the next one.
- If one share class turns into several ordinary shares, as at some Canadian cannabis companies, or preferred
  shares are over a quarter of the total, the value is missing.
- Two companies, Genmab one of them, keep these tags in a second file we don't read.
