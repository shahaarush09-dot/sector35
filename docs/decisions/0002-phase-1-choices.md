# Phase 1 choices

Small decisions made while building, with the reason. Aarush can reverse any of them.

| Date | Choice | Why |
|---|---|---|
| 2026-12-24 | Both nightly jobs get an earlier start, 12:43 and 1:13 a.m. ET, and keep 3:43 and 4:13 | The first scheduled runs were 7 hours late. GitHub doesn't promise start times |
| 2026-12-24 | The second public start stops if tonight's log exists and every source was fresh. If one failed, it tries again | A second start should repair a bad night and leave a good one alone |
| 2026-12-24 | Both jobs read the newest commit, not the one from when the run was queued | If GitHub releases both starts together, the second would otherwise repeat the first |
| 2026-12-24 | The private job's first start raises no issue when it fails | Massive may not have the day's prices by 1:13 a.m. The 4:13 start still raises one |
