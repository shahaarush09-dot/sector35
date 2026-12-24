# Placing each company in a subsector

**Question:** which of the 37 subsectors is this company's main business, and how sure are we?

Run it with `uv run python -m s35.sources.business` (reads the filings, resumable), then
`uv run python -m s35.universe.sort`. Rules are in `config/placement_rules.json`.

## Steps

1. **Read what the company says it does.** The business section of its latest 10-K or 20-F, the annual
   information form for a Canadian filer, or the prospectus for a new listing. Fee tables, cover pages
   and a shell's report from before its merger are not accepted as a description.
2. **Is it healthcare?** At least 12 healthcare words in every 1,000, or 4 if there is other evidence
   such as an industry code, FDA records or a healthcare fund. Property companies need 8. This also
   finds companies under odd codes, such as Welltower and ICON.
3. **Which group?** Each subsector has a list of phrases. Repeats count for less each time, and the
   opening of the section counts for more. Industry codes and FDA device specialties add to the score.
4. **Drug companies** go through ordered questions: large pharma, generics, discovery platform, gene or
   cell methods, then whether it sells its own products (above $25 million) or is clinical-stage.
5. **Cannabis growers and retailers** go to G4, checked before anything else: at least 10 cannabis words
   in every 1,000 and little drug development. A company without a healthcare code or record also needs 10
   mentions of dispensaries or cultivation. Landlords, lenders, software and equipment suppliers stay out.
6. **Themes** cut across subsectors. Psychedelics is the first: a drugmaker with at least 10 mentions and
   1.5 in every 1,000 words. It changes no placement.
7. **Reasons are saved** with every placement, including the evidence against it.

## Confidence

**High** needs the filing to lead clearly and at least one source outside the filing to agree: FDA
records, trials, or a healthcare fund. The industry code doesn't count, because it describes the same
filing. A fund only shows the field, not the group, so it needs a lead of 2 to 1.

**Review** is everything else. A company nobody can place shows no subsector and says why.

A correction goes in `config/overrides.json` with a reason, a date and who made it, and beats every rule.
Every answer is in `config/review.json`, right or wrong.

## How accurate it is, 2026-12-23

The answer key is 296 well-known companies, written before the rules by Claude from general knowledge.
**Aarush hasn't reviewed it yet.** Half was used to tune the rules. The other half was scored once.

| Test | Exact subsector | Right field (A to G) | When marked high |
|---|---|---|---|
| **Held-out half, first and only blind score** | **122 of 151 (81%)** | 96% | 63 of 72 (88%) |
| Held-out half after later fixes, no longer blind | 127 of 151 (84%) | 96% | 66 of 72 (92%) |
| Half used for tuning | 122 of 132 (92%) | 98% | 60 of 63 |

Random high-confidence placements, read one by one by Claude: 39 of 40 looked right, so the true rate is
likely between 87% and 99%. Most were clinical-stage biotechs, which are the easiest to place.

## The review, 2026-12-24

Aarush asked Claude to judge the placements. **No person has checked them.** Claude used each filing's own
words, the revenue figures and general knowledge.

| Group | Rules right |
|---|---|
| **100 random companies** | **78, so the true rate is likely 69% to 85%** |
| Of those, marked high | 41 of 44 |
| Of those, marked review | 37 of 56 |
| Of those, right field (A to G) | 87 of 100 |
| 300 largest companies | 262 of 300 |

**The target was 95 of 100, so the rules missed it,** and Aarush changed the gate: every placement is
checked, or shown as not checked yet. Claude then judged 1,058 more placed companies and
found 220 wrong. In all, 351 corrections are applied. 83 it couldn't judge fairly stay as the rules left
them, and the site says they aren't checked. A company that joins the list later waits on `/review` and
says "not checked yet" until someone looks. Expect about 1 in 5 of those to be wrong before that.

What the rules get wrong most:
- Partner or license money read as product sales, which puts a trial-stage company in A4.
- A foreign name matched to a small US company's FDA records, such as Otsuka Corp, an IT company.
- Supplement makers and industrial groups let in by one kind of evidence.
- A drug company that became something else, such as a crypto holder, read from its older filing.

## Weak spots

- **Specialty pharma (A2) against commercial biotech (A4)** is the least certain line. Jazz, Harmony and
  Axsome could go either way. Close calls go to review.
- **High confidence is mostly drug companies.** Labs, software, insurers, distributors and property
  companies have no public record that names their group, so nearly all of them wait in review.
- **No subsector fits** staffing, ambulances, organ transport or royalty companies. They sit in the closest.
- **Broad companies** such as Ecolab and Ametek are marked for review. The rule that sends a company under
  20% healthcare to "exposure only" is built and tested, but needs revenue by segment to run.
- **Cannabis (G4)** has 51 companies, none marked high, because no record outside the filing confirms them.
  It was added after the answer key, so its accuracy hasn't been tested. A few are tiny or inactive.
- **The psychedelics theme** has 15 companies and misses any whose filing couldn't be read.
- **251 companies with one weak clue have no subsector.** Most aren't healthcare.
- **Records filed by a subsidiary** aren't linked to the parent. That hides ImmunityBio's approval.
- **Revenue here only picks a side of the $25 million line.** It comes straight from the SEC's data,
  which includes filers' own unit mistakes, so it isn't shown anywhere.
- **Some shells and long-dead companies** still have tickers and get placed from old filings.
