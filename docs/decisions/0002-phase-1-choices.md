# Phase 1 choices

Small decisions made while building, with the reason. Aarush can reverse any of them.

| Date | Choice | Why |
|---|---|---|
| 2026-12-24 | Both nightly jobs get an earlier start, 12:43 and 1:13 a.m. ET, and keep 3:43 and 4:13 | The first scheduled runs were 7 hours late. GitHub doesn't promise start times |
| 2026-12-24 | The second public start stops if tonight's log exists and every source was fresh. If one failed, it tries again | A second start should repair a bad night and leave a good one alone |
| 2026-12-24 | Both jobs read the newest commit, not the one from when the run was queued | If GitHub releases both starts together, the second would otherwise repeat the first |
| 2026-12-24 | The private job's first start raises no issue when it fails | Massive may not have the day's prices by 1:13 a.m. The 4:13 start still raises one |
| 2026-12-24 | FINRA, Massive and Alpaca are recorded as cleared by Aarush. The raw price archive stays private | Publishing it can't be undone, and the site doesn't need it. He can ask for that step on its own |
| 2026-12-24 | A company is exposure only when under 20% of its segment revenue is healthcare. If segments don't add up to 90% to 110% of revenue, or their names say nothing, the share is missing | A guess would move Ecolab or Ametek on no evidence |
| 2026-12-24 | A subsidiary's trials and FDA records count for its parent, unless two filers list the same subsidiary | A joint venture would otherwise be counted twice |
| 2026-12-24 | A Form 15 counts as leaving the market if no Form 25 came in the 60 days before. A deal with no merger filing after 120 days lapses | Aptose left with only a Form 15. Many "agreements" aren't sales of the company |
| 2026-12-24 | The nightly list is held back if the number of companies jumps by more than 2% | A broken source would otherwise empty the list overnight |
| 2026-12-24 | A figure is too old to show after its next report is overdue. Public float gets 680 days | Companies report it once a year, as of six months earlier |
| 2026-12-24 | Size bands use the public float, not market value | The public job never touches a licensed price |
| 2026-12-24 | A subsector with fewer than 5 companies is marked thin | Averages of three or four companies mean little |
| 2026-12-24 | Only annual, quarterly and current reports and prospectuses count. Proxy statements don't | Medtronic's proxy tagged net income as 4,801, not 4,801 million, after its 10-K. Omega, Aveanna and Edgewise did the same |
| 2026-12-24 | A total smaller than its own part in the same filing is set aside | J&J tagged $109 million as total research spending. The real figure is $14,665 million |
| 2026-12-24 | A share count about 1,000 times off the last three is set aside until later counts agree | Armata's May 2026 report says 36,710 shares. It has 36.7 million |
| 2026-12-24 | Net income leaves out minority owners whenever the filing separates it. Cash falls back to a total that includes restricted cash, and equity to one that includes minority owners | About 125 companies had no cash or equity figure. The tag used is always stored |
| 2026-12-24 | A foreign filer has no market value yet | Its ADR can stand for part of a share or several, so the value could be ten times wrong |
| 2026-12-24 | A split counts from the day it took effect. Stored prices are never changed | Massive gives no announcement date, so an earlier date would be a guess |
| 2026-12-24 | After a name change, the ticker on the SEC's list today comes first | FINRA's file can be two weeks old. Treeline still showed as LAB |
| 2026-12-24 | The review list is 100 random companies picked by a fixed lottery, the 300 largest, and every company with no subsector | The same 100 come up each time, so the score can't drift toward easy ones |
| 2026-12-24 | Claude's suggested answers for unplaced companies are in `config/suggestions.json`, shown as suggestions only | They come from general knowledge, not a filing. The pipeline never reads them |
| 2026-12-24 | The golden set is LLY, JNJ, TAK, BIO, MMED, ISRG, HCA, UNH, MOH, VEEV, HSIC and WELL | All seven pillars, plus a foreign filer, two share classes, restated years, 53-week years and a new listing |
| 2026-12-24 | A trailing year is the last full year, plus this year so far, minus the same months last year, all under one tag. If the company's own year ends on the same date, that wins | Adding four quarters mixed tags. Teva came out at $14,019 million, not $17,230 million |
| 2026-12-24 | If last year was restated by more than 2% since, the last full year is shown instead | LifeMD sold a business. The full year still included it and the later months didn't |
| 2026-12-24 | Each company has one currency: the one with the most figures in the last three years | Burning Rock adds a dollar column for its newest year only |
| 2026-12-24 | Gross profit above revenue, a float over $10,000 a share, and zero shares are not shown | They are mistakes in the filings. Novanta's says $3.5 trillion |
| 2026-12-24 | For a company that files quarterly, a balance older than 200 days is late | Baxter's December debt sat beside its September cash |
| 2026-12-24 | Any ADR has no market value yet, whichever form the company files | BeOne files 10-Qs but counts ordinary shares |
| 2026-12-24 | A split is applied by the date of the price, not the time the job runs | The job runs after midnight on the split's own day |
| 2026-12-24 | A company is marked gone only when its ticker is on no list, and only if it had real evidence | A faded clue isn't an exit, and a shell was never a healthcare company |
| 2026-12-24 | An SC 14D9 confirms a deal. The price is shown only when the filing gives one clear price | Only the company being bought files it. When holders choose cash or shares, there is no single price |
| 2026-12-24 | If the trial registry is down, the last snapshot is used and the run is marked failed | One outage shouldn't stop the SEC data |
| 2026-12-24 | Claude judged the placements, because Aarush asked it to. Every answer and correction says `"by": "Claude"`, and the review page says no person has checked them | A score from Claude must never pass as Aarush's own check |
| 2026-12-24 | The rules scored 78 of 100 on the random sample. The plan asks for 95, so that part of the gate is not met | Corrections fix the companies, not the rules. The 78 stays as the rules' score |
| 2026-12-24 | After that score, Claude judged the other placed companies too. 83 it couldn't judge fairly are left unanswered | A 78% score means many wrong subsectors among the ones nobody had looked at |
| 2026-12-24 | The largest line of revenue decides the subsector | Opko sells drugs, but its lab is bigger |
| 2026-12-24 | Royalty companies on approved drugs go in A4. Medical transport goes in D2, organ transport in C7, staffing in F1 | None of the 37 fits exactly. These are the closest |
| 2026-12-24 | Supplement makers, consumer brands, crypto holders and industrial groups with a small medical arm have no subsector | Their stock doesn't move on healthcare |
| 2026-12-24 | Cancer-killing viruses stay in A5. DNA, RNA, cell and gene treatments go in A6 at any stage | The science drives the stock more than the stage does |
| 2026-12-24 | The review differs from the blind test key on GILD (A1), BTSG (E3), EMBC (C5), MMSI (C1), AXSM (A2), ANIP (A2) and PETS (A8). The key was not changed | Changing the key to match later answers would make the blind score meaningless |
| 2026-12-24 | A filing whose amounts are exactly 1,000 or 1,000,000 times off what the company had already said twice, on two kinds of figure, is set aside whole | Universe Pharmaceuticals' 2025 report tags $17.9 million of revenue as $17.9 billion |
| 2026-12-24 | A company taken out by hand stays on the public list with the status "corrected" and the reason | It would otherwise vanish, or read as healthcare with no filing |
| 2026-12-24 | **Aarush changed the gate.** Every placement must be checked or shown as not checked yet. It no longer needs the rules to get 95 of 100 right | The rules got 78, and many of the misses need judgment, not another rule |
| 2026-12-24 | The public list says who checked each subsector: Claude, Aarush or nobody | A model's check must never pass as a person's |
| 2026-12-24 | A "right" answer lapses if the rules later move the company. A correction doesn't | Otherwise a check would vouch for a subsector nobody looked at |
| 2026-12-24 | The review list is made from the published company list each time `npm run data:pull` runs | Made from local files, it never saw companies the nightly job added |
| 2026-12-24 | Claude also judged the last 84 placements, because Aarush asked it to use its best judgment. 55 were corrected | They were left for him before. The evidence is thin for some, and their reasons say what it was |
| 2026-12-24 | A company that has moved to another business has no subsector, even if its last annual report is about medicine | Five had: flights, light computing, quantum hardware, mining and defense. Their newest filings show it |
| 2026-12-24 | The 83 golden figures are labeled "Checked automatically, not by a person". This replaces a row that said Aarush confirmed the 12 companies | He asked for the correction. He hasn't checked them |
| 2026-12-24 | ADR ratios come from the annual report's list of registered shares, then from plain statements further in, and only if those agree. Foreign companies now have a market value | This replaces the two rows above that left it missing |
| 2026-12-24 | A share count over 200 days old gives no market value if a reverse split came after it | It valued some tiny companies at almost nothing. They had sold many shares since |
| 2026-12-24 | A one-for-two reverse split doesn't count as a rescue. Only bigger ones make an old share count useless | AstraZeneca shows up as one because it swapped two ADRs for a share |
| 2026-12-24 | Share classes are added up from the front page when the SEC's feed has no count. An unclear list of classes gives no number | The feed drops anything split by class, so Regeneron and 87 others had no market value |
| 2026-12-24 | A public float is a mistake if it's about 1,000 times under its own past and under 10 cents a share | PTC Therapeutics typed $3.35 billion in thousands, which put it in the smallest size band. Waters and Accuray made the opposite mistake in older reports, so history alone can't decide |
| 2026-12-24 | A browser that has logged in before gets its own five tries, marked by a signed cookie that opens nothing | A stranger's wrong guesses could lock Aarush out |
| 2026-12-24 | A ticker change from Massive counts only if our own prices or an SEC listing agree | Its list says Teva changed ticker in September 2026, which our prices show is wrong |
| 2026-12-24 | Finished work waits on `phase-1` until the two unattended nights are done | The gate is meant to test the job that is already running |
