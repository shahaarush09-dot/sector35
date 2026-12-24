# Finding every healthcare company

**Question:** which stocks with a US ticker belong in Sector 35?

No ticker is typed in by hand. Companies enter by rule, and each one carries the evidence that put it
there, with a link.

## Steps

1. **Every US-tickered company.** The SEC's ticker list, plus FINRA's short interest file, which also
   lists over-the-counter shares and foreign companies' ADRs.
2. **One row per company.** Share classes, ADRs and foreign ordinary shares are grouped. Funds,
   warrants, rights, units, preferred shares and notes are removed.
3. **Companies the SEC's ticker list leaves out.** Looked up in the SEC's index of filer names,
   including past names. A name counts only if exactly one filer has it and that filer has filed the
   forms a public company files.
4. **Evidence.** SEC industry code, trials sponsored, FDA drug approvals, FDA device clearances,
   holdings of twelve healthcare funds, and words in the name.
5. **A verdict.**

| Verdict | Rule |
|---|---|
| Confirmed | A healthcare industry code plus a public record, or a fund holding plus another record |
| Likely | A healthcare code alone, a fund holding alone, or a mixed code plus a record |
| Review | Only a healthcare word in the name, or records at a company whose code says it does something else |
| Blank check | A shell still looking for a merger |

Many foreign companies have no useful industry code. They are likely with two signs (a record and a
healthcare word in the name, or two records) or ten active trials, confirmed with two records and the
name, and otherwise go to review.

**Shortened and past names.** FDA files write "HIKMA" for Hikma Pharmaceuticals. A short or past name
counts only if the company's code or own name also points to healthcare. Without that rule, "IMPAX"
matched Impax Group, a fund manager, and "ARRAY" matched a solar company.

A company that disappears is kept and marked gone, so past results never lose the failures.

## Checked on real data, 2026-12-23

14,674 companies with a US ticker gave 859 confirmed, 589 likely and 449 for review.

Coverage was tested against what healthcare funds report holding to the SEC. Every stock in XLV, IHF and
XHS was found. The misses in the other US funds were opened one by one:

- **Bought or delisted since the fund reported:** Integer, BioLife, Crinetics, Hologic, Pacira, Apogee,
  AtaiBeckley, Third Harmonic and Simulations Plus. Each has a delisting or deregistration filing.
- **Not stocks:** payout rights left from past mergers, a money market fund, and two unnamed new issues.
- **Not healthcare:** Strive, TPG and Hyperliquid, which go to review.

This test isn't independent for "likely" companies, because a fund holding is itself evidence. KURE, a
China fund, is 20 of 40, since many of its stocks trade only in China.

## Weak spots

- **FDA records reach far outside healthcare.** Apple, Kodak and Procter & Gamble hold clearances or
  approvals. At a company with an unrelated code they only lead to review.
- **Some real companies wait in review,** such as foreign ones known only by a short name.
- **FINRA cuts names at 30 letters.** The rules handle cut words, but some foreign names stay unmatched.
- **"Likely" can be wrong.** Industry codes are assigned once and go stale. Placement then reads each
  company's own business description (`placing-companies.md`), which removed 138 and added 62.
- **Trials run by a subsidiary** aren't linked to the parent yet. That needs the subsidiary lists in
  annual reports.
- **Only current companies.** Companies that delisted before December 2026 aren't here yet. A backtest
  needs them, or it would leave out the failures.
