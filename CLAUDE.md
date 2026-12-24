# Sector 35 Terminal

A research terminal for every US-tickered healthcare stock, in 37 subsectors. One question runs
through it: **what is already priced in?** Aarush will be questioned on every number, so correct
beats impressive.

- Full spec: `docs/PLAN.md`. Read only the section for the current phase.
- Where things stand: `docs/STATUS.md`. Update it at the end of every session.
- Current phase plan: `docs/plans/`. Decisions and source terms: `docs/decisions/`.

## Commands

| Do | Run |
|---|---|
| Start everything on localhost | `npm run dev` |
| Pull the latest nightly data | `npm run data:pull` |
| All TypeScript tests | `npm test` |
| Browser tests | `npm run test:e2e` |
| Python tests | `uv run pytest` |
| Lint Python | `uv run ruff check .` |
| Type check | `npm run typecheck` |
| Test every data source live | `uv run python -m s35.probes.run` |
| Set the owner password (Aarush only) | `npm run owner:password` |

After a fresh clone, run `git config core.hooksPath .githooks` once.

## Hard rules

1. Zero running cost. No paid API, no card, no LLM call in the product or the nightly job.
2. Never invent data. Missing shows as missing, with the reason. Fixtures live only in `tests/`.
3. Every figure carries `source`, `source_url`, `period`, `known_at`, `fetched_at`.
4. No lookahead. Historical work keys on `known_at`, never on period end.
5. Every provider's data may be stored and shown publicly, raw prices and anything calculated from them
   included (Aarush's statement, `docs/decisions/sources.md`). Each has a switch in
   `config/providers.json`, and a new public table must name its providers. `sector35-data` stays private.
6. No secrets in code, commits, logs, chat, the browser or public data. Aarush types every key himself.
   Live prices use the visitor's own Alpaca key.
7. Respect every source. Identify, throttle, cache. If a site blocks automation, stop using it.
8. A failed source never blanks the site. Keep the last good data and mark it stale.
9. No trade execution, live or paper.
10. Impersonal research only, with a disclaimer and position disclosure on every call.
11. No `*_SUMMARY.md` or similar. `docs/STATUS.md` is the only status file.
12. Public information only.
13. No Netlify before Phase 8: no site, link, preview or deploy. Never deploy from GitHub Actions.
14. Stocks enter the universe by rule. No ticker lists in code.
15. Every estimate shows a range. Every backtest shows sample size, costs and variants tried.

## Ask Aarush first

Any Netlify deploy, any cost, removing one of the six ideas in PLAN 2.1, changing what a formula
means, publishing under his name, or adding a source with unclear terms.

## Where things live

```
pipeline/s35/   Python: sources, nightly jobs, metrics, publishing
functions/      Owner login and private data, as standard Request/Response handlers
site/           React app
config/         Reviewed rules, overrides and source test cases
docs/           PLAN, STATUS, plans, methods, decisions
tests/          Python tests and all fixtures
private/ data/  Git-ignored. The price archive and private research
```

## How the two repos split

- `sector35` (public): code, methods, public data. Its Actions logs are public.
- `sector35-data` (private): the price archive and trial snapshots. **Any job that uses a price key runs
  there, never here,** because these logs are public.

## Working rules

- Test first. Watch it fail, then make it pass.
- Commit messages: short, plain, one change each.
- `source_url` and error text never contain a key. Logs hold counts, not values.
- No email address in code, commands or commits. The SEC contact comes from `SEC_CONTACT_EMAIL`.
- One phase at a time. Stop at each gate, demo it, list what is weak, and wait.
