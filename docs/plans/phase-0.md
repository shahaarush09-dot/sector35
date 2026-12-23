# Phase 0: Prove the Ground, Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Prove that every data source, license, hosting path and price mode works before any product code depends on it.

**Architecture:** Two nightly GitHub Actions jobs. The public repo's job handles public-domain sources and publishes to GitHub Pages. The private repo's job handles licensed prices and trial snapshots, so a raw price never touches a public log, artifact or runner. A small local bench page reads both and shows one real quote in each price mode.

**Tech Stack:** Python 3.14 with `uv`, `httpx`, Pydantic, Polars, `pytest`. TypeScript strict, React, Vite, Vitest, Playwright. Node 24 for the local server. gitleaks. GitHub Actions and Pages.

**Spec:** `docs/PLAN.md`, sections 2.0 to 2.5 and 2.9 Phase 0.

**Status:** Approved by Aarush on 2026-12-23. Progress is in `docs/STATUS.md`.

**Decisions made 2026-12-23:** Name: **Sector 35 Terminal** (repos keep their names). Paper risk: **0.5%** of a $20,000 paper account, $100 per trade. First theses: **A5, A4, B4, E1, C5**. SEC contact: approved, sent only to the SEC. Aarush types it into `.env` and GitHub Secrets himself.

## Global Constraints

- Zero running cost: no paid API, no card on file, no LLM call in the product or the nightly job.
- Never invent data. Missing data shows as missing, with the reason. Fixtures live only in `tests/`.
- Every figure carries `source`, `source_url`, `period`, `known_at`, `fetched_at`.
- Licensed prices, and anything calculated from them, never reach the public repo, site bundle, public data, logs, artifacts or error messages.
- No secrets in code, commits, logs or chat. Secret scanner before the first commit.
- If a site blocks automation, stop using it. Never work around a block.
- No Netlify site, link, preview or deploy. The Netlify CLI is not used at all in Phase 0.
- No hardcoded ticker lists in code. Symbols needed to test a source live in `config/probe_cases.yaml`, each with a reason.
- No `*_SUMMARY.md` or similar files. `docs/STATUS.md` is the only status file.
- Aarush types every key himself. Claude never asks for, reads out or prints a key value.

## Review Focus

Inputs the spec implies but doesn't spell out, most likely first. Each has a test in the task named.

1. A `.env` saved on Windows with CRLF, a BOM, quotes or trailing spaces: the key still loads clean (Task 2).
2. A source answers 200 with an empty body or an HTML error page: counts as failed, last good data stays (Task 2).
3. The job runs on a weekend or market holiday: price step skips with a reason, filings and trials still run (Task 5).
4. IEX has no recent trade for a thin stock, or the market is closed: the quote shows its real time and is never tagged live (Task 7).
5. A run starts late, twice, or overlaps itself: same files, no duplicates (Tasks 4 and 5).

## Already verified on 2026-12-23

| Check | Result |
|---|---|
| Git, Node 24, uv, Python, gh (signed in with `repo` and `workflow` scopes) | Ready |
| gitleaks | Missing, installed in Task 1 |
| `sector35` is public and empty, `sector35-data` is private and empty | Confirmed |
| Nasdaq Trader files, ClinicalTrials.gov, openFDA approvals and rejection letters, Federal Register, CMS catalog, Treasury real yields, New York Fed, FINRA short volume and short interest, CDC, Ken French, Orange Book | Answered without a key |
| SEC | 403 without a contact email. Aarush approved sending one. Still to prove in Task 3, once he sets `SEC_CONTACT_EMAIL` |
| Alpaca from a browser | CORS preflight allows the key headers. Still to prove with a real key |
| GitHub Pages from localhost | `Access-Control-Allow-Origin: *` on an existing Pages site. Still to prove on ours |
| Not yet tested | Everything that needs a key, Purple Book, N-PORT, OTC symbol source, BLS, Congress.gov, Tiingo, agency RSS, TradingView symbols |

## Task order

Task 1 comes first. Tasks 2 and 6 can then run side by side. Task 3 needs 2. Tasks 4 and 5 need 2 and 3. Task 7 needs 5 and 6. Task 8 needs everything, plus one real night.

---

### Task 1: Safe repo foundation

**Files:**
- Create: `.gitignore`, `.gitattributes`, `.env.example`, `.gitleaks.toml`, `CLAUDE.md` (under 120 lines), `docs/STATUS.md`, `docs/decisions/0001-phase-0-architecture.md`, `pyproject.toml`, `package.json`, `.github/workflows/ci.yml`
- Move: `SECTOR_35_BUILD_PLAN.md` to `docs/PLAN.md`
- Test: `tests/test_repo_rules.py`

**Interfaces:**
- Produces: env names used everywhere: `ALPACA_KEY_ID`, `ALPACA_SECRET_KEY`, `MASSIVE_API_KEY`, `TIINGO_API_KEY` (optional), `OPENFDA_API_KEY`, `BLS_API_KEY`, `CONGRESS_API_KEY`, `SEC_CONTACT_EMAIL`, `OWNER_PASSWORD_HASH`, `SESSION_SECRET`. Commands `npm run dev`, `npm run data:pull`, `npm test`, `uv run pytest`.

- [ ] **Step 1:** `git init -b main`, then set this repo's commit email to the account's GitHub noreply address. The current global setting is a real address, and commits in a public repo expose it.
- [ ] **Step 2:** Write `.gitignore` first: `.env`, `.env.*` except `.env.example`, `private/`, `data/`, `node_modules/`, `dist/`, `.venv/`.
- [ ] **Step 3:** Install gitleaks and add a pre-commit hook that runs it on staged changes.
- [ ] **Step 4:** Prove the scanner works: stage a file with a made-up key in a scratch clone. Expected: commit refused. Discard the clone.
- [ ] **Step 5:** Write `test_repo_rules.py`: `test_claude_md_under_120_lines`, `test_env_example_has_no_values`, `test_no_banned_summary_files`, `test_private_paths_are_ignored` (runs `git check-ignore` on `.env`, `private/x`, `data/x`). Run it, expect PASS.
- [ ] **Step 6:** Write `ci.yml`: gitleaks, pytest and Vitest as three parallel jobs, `permissions: contents: read`, third-party actions pinned to commit SHAs.
- [ ] **Step 7:** Commit and push. Turn on GitHub secret scanning, push protection and a ruleset on `main` that blocks force pushes and deletion.
- [ ] **Step 8 (Aarush):** Copy `.env.example` to `.env` and fill in the keys. Claude checks only that each name is set.

### Task 2: Fetch layer and provenance

**Files:**
- Create: `pipeline/s35/settings.py`, `pipeline/s35/http.py`, `pipeline/s35/provenance.py`
- Test: `tests/test_settings.py`, `tests/test_http.py`, `tests/test_provenance.py`

**Interfaces:**
- Produces:
  - `load_settings(env_path: Path | None = None) -> Settings`; `Settings.require(name: str) -> SecretStr` raises `MissingKey(name)`
  - `SourceClient(source: str, min_interval_s: float, timeout_s: float = 30, max_attempts: int = 4)` with `.get(url, params=None, headers=None, expect: Literal["json","csv","zip","text"]) -> Fetched`
  - `Fetched(body: bytes, status: int, fetched_at: datetime, source_url: str)`, where `source_url` has every credential parameter removed
  - Errors: `BlockedBySource` (401, 403), `SourceFailed`, `BadPayload`
  - `Provenance(source, source_url, period, known_at, fetched_at)`

- [ ] **Step 1:** Write failing tests:
  - `test_env_with_bom_crlf_quotes_and_spaces_loads_clean`
  - `test_missing_key_error_names_variable_only`
  - `test_403_raises_blocked_and_is_never_retried` (exactly 1 request)
  - `test_429_honors_retry_after`, `test_500_retries_then_fails` (exactly 4 requests)
  - `test_200_with_html_when_json_expected_is_bad_payload`, `test_200_empty_body_is_bad_payload`
  - `test_api_key_never_in_source_url_or_exception_text`
  - `test_min_interval_enforced_per_source` (fake clock)
  - `test_provenance_rejects_naive_datetimes`
- [ ] **Step 2:** Run, expect failures. Implement. Run `uv run pytest`, expect PASS. Commit.

### Task 3: Source report

**Files:**
- Create: `pipeline/s35/probes/` (one module per source), `pipeline/s35/probes/run.py`, `config/probe_cases.yaml`, `docs/decisions/sources.md`, `private/permission-emails.md` (git-ignored)
- Test: `tests/test_probe_runner.py`

**Interfaces:**
- Consumes: `SourceClient`, `Settings`
- Produces: `ProbeResult(source, verdict: Literal["working","limited","rejected"], as_of, rows, latency_ms, limits_seen, terms_url, terms_read_on, note)`; `run_all(probes, deadline_s=60) -> list[ProbeResult]`; CLI `uv run python -m s35.probes.run`

- [ ] **Step 1:** Write failing tests: `test_one_probe_crash_does_not_stop_others`, `test_probe_over_deadline_reported_not_hung`, `test_same_host_never_parallel`, `test_price_probe_result_contains_no_price_values`.
- [ ] **Step 2:** Implement the runner: different hosts in parallel, one host in sequence. Tests pass.
- [ ] **Step 3:** Write a probe for every row in the spec's two source tables, plus N-PORT, Nasdaq Trader and the OTC symbol source.
- [ ] **Step 4:** Answer these by experiment, and record each answer:
  1. Does Massive Basic serve grouped daily bars, and does `include_otc` work there?
  2. How far back does Aarush's Alpaca account serve `feed=sip` daily bars, and do its terms entitle that account type to them?
  3. Does either provider return history for dead tickers? Cases: HOLX (closed April 2026), EHAB (closed May 2026), and SGEN (closed December 2023) for the longer Alpaca history.
  4. Does Alpaca's free feed cover any OTC symbol? If not, Live Mode shows OTC names through TradingView.
  5. How many symbols does one Alpaca snapshot call accept? Work out the refresh time for 1,500 names inside 200 calls a minute.
- [ ] **Step 5:** Read each source's terms. For each, record storage, redistribution, derived data, age and automation rules in `sources.md`, with link and date. Massive's findings are already in the "Terms that change the design" section below.
- [ ] **Step 6:** Draft emails to Massive, Alpaca, Tiingo and TradingView for Aarush to send. Each asks about percent moves, scores, aggregate study results, subsector baskets, fitting statistical models, and prices recorded in a public call log. Claude sends nothing.
- [ ] **Step 7:** Commit `sources.md`.

### Task 4: Public nightly job

**Files:**
- Create: `pipeline/s35/nightly_public.py`, `pipeline/s35/publish/check.py`, `pipeline/s35/publish/schemas.py`, `.github/workflows/nightly-public.yml`
- Test: `tests/test_publish_check.py`, `tests/test_nightly_public.py`

**Interfaces:**
- Consumes: `SourceClient`, `Provenance`
- Produces: `check_public(root: Path) -> list[Violation]`; `run_public(run_date: date, out: Path, last_good: Path) -> Manifest`. Pages paths `/v0/manifest.json` and `/v0/sources/{source}.json`. `Manifest(run_id, run_date, started_at, finished_at, sources: list[SourceStatus])`, with `SourceStatus(source, state: "fresh"|"stale"|"failed", as_of, rows, reason)`

- [ ] **Step 1:** Write failing tests:
  - `test_unknown_field_blocks_publish`, `test_unknown_file_blocks_publish`
  - `test_planted_price_field_blocks`, `test_planted_percent_move_blocks`, `test_planted_secret_blocks`
  - `test_failed_source_keeps_last_good_and_marks_stale`
  - `test_second_run_same_date_is_byte_identical_except_run_metadata`
- [ ] **Step 2:** Implement the check as an **allowlist**: only files and fields with a registered public schema may ship. A scan for "things that look like prices" can't work, because a price looks like any other number.
- [ ] **Step 3:** The first version publishes source status, Treasury real yields, and the newest CMS and FDA rules from the Federal Register, all real and public.
- [ ] **Step 4:** Write the workflow: cron `43 3 * * 1-6` with `timezone: America/New_York`, `workflow_dispatch` with a `run_date` input, `concurrency: nightly-public`, a 20-minute timeout. It publishes with `actions/deploy-pages`, commits the small manifest to `main`, and opens an issue after two failed attempts.
- [ ] **Step 5:** Turn on Pages with the Actions source, run it by hand once, and fetch the manifest from `http://localhost:5173`. Expected: 200, readable by the page. Commit.

### Task 5: Private nightly job

**Files:**
- Create in `sector35`: `pipeline/s35/nightly_private.py`, `pipeline/s35/archive.py`, `pipeline/s35/calendar.py`, `pipeline/s35/trials.py`
- Create in `sector35-data`: `.github/workflows/nightly-private.yml`, `README.md`
- Test: `tests/test_archive.py`, `tests/test_calendar.py`, `tests/test_trials.py`

**Interfaces:**
- Consumes: `SourceClient`, `Settings`, `Provenance`
- Produces: `write_partition(root, dataset, day, frame) -> Literal["written","unchanged"]`, which raises `PartitionConflict` if different content exists; `is_trading_day(day) -> bool`; `snapshot_trials(day) -> frame`, one row per trial with `nct_id`, `content_hash`, status, dates, enrollment, primary endpoints. Layout `prices/daily/date=YYYY-MM-DD/part.parquet` and `trials/date=YYYY-MM-DD/part.parquet`

- [ ] **Step 1:** Write failing tests:
  - `test_same_day_twice_is_unchanged`, `test_different_content_raises_conflict`, `test_interrupted_write_leaves_no_partial_file`
  - `test_holiday_skips_prices_but_runs_trials`, `test_saturday_run_targets_friday`
  - `test_trials_store_only_new_or_changed_hashes`, `test_changed_primary_endpoint_changes_hash`
  - `test_logs_contain_counts_never_values`
- [ ] **Step 2:** Implement, tests pass, commit.
- [ ] **Step 3:** Write the workflow in `sector35-data`. It checks out the public code, runs with that repo's own secrets, and commits with the built-in `GITHUB_TOKEN`. No personal token exists, so none can expire.
- [ ] **Step 4 (Aarush):** Add the Massive key as a secret in `sector35-data` only.
- [ ] **Step 5:** Run by hand once. Record the run time and the repo growth per night. Confirm the account's included private Actions minutes first (believed to be 2,000 a month, not yet verified), and set the Actions spending limit to zero.

*Extra feature for this phase: trial snapshots start here instead of Phase 1. Changes are the signal, and a missed night can't be recovered.*

### Task 6: Owner login on localhost

**Files:**
- Create: `functions/auth.ts`, `functions/login.ts`, `functions/private.ts`, `functions/attempts.ts`, `functions/dev-server.ts`, `scripts/set-owner-password.ts`
- Test: `functions/*.test.ts`

**Interfaces:**
- Produces: `hashPassword(pw): Promise<string>`, `verifyPassword(pw, hash): Promise<boolean>` (scrypt, constant-time compare); `issueSession(now, secret): string`, `readSession(cookie, now, secret): Session | null` (HMAC-SHA256, 12-hour expiry); `handleLogin(req: Request, deps): Promise<Response>`, `handlePrivate(req: Request, deps): Promise<Response>`; `AttemptStore { fail(key), isLocked(key, now), clear(key) }`. Handlers use only web-standard `Request` and `Response`, so they move to Netlify unchanged in Phase 8.

- [ ] **Step 1:** Write failing tests:
  - `no cookie gets 401 with an empty body`, `tampered cookie gets 401`, `expired cookie gets 401`
  - `direct URL to a private file without a session gets 401`
  - `path traversal ../ and encoded %2e%2e get 404 and read nothing`
  - `sixth failed attempt in 15 minutes gets 429, even with the right password`
  - `cookie has HttpOnly, Secure, SameSite=Strict and Max-Age`
  - `private responses send Cache-Control: no-store`
- [ ] **Step 2:** Implement, tests pass, commit.
- [ ] **Step 3 (Aarush):** Run the password script. It reads the password without showing it, and writes only the hash and a random session secret to `.env`.

### Task 7: Bench page with three price modes

**Files:**
- Create: `site/index.html`, `site/src/main.tsx`, `site/src/prices/types.ts`, `site/src/prices/alpaca.ts`, `site/src/prices/owner.ts`, `site/src/prices/TradingViewFrame.tsx`, `site/src/data/client.ts`
- Test: `site/src/prices/*.test.ts`, `tests/e2e/modes.spec.ts`

**Interfaces:**
- Consumes: `/v0/manifest.json`, `handlePrivate`, partitions from `npm run data:pull`
- Produces: `type Quote = { symbol; price; at: string; tag: "LIVE · IEX" | "DELAYED 15 MIN" | "CLOSE" }`; `type NoQuote = { symbol; reason: string }`; `interface PriceSource { quote(symbols: string[]): Promise<(Quote | NoQuote)[]> }`; `testKey(creds): Promise<"ok" | "rejected" | "unreachable">`

This page is plain on purpose. Design starts in Phase 2.

- [ ] **Step 1:** Write failing tests:
  - `last trade over 60 seconds old is not tagged LIVE`
  - `symbol with no IEX trade returns NoQuote with a reason`
  - `market closed shows the last trade time and no LIVE tag`
  - `rejected key and network failure give different messages`
  - `forget my key clears storage and closes the stream`
- [ ] **Step 2:** Implement. The key lives in `sessionStorage` and goes only to Alpaca's hosts, enforced by a CSP with `connect-src` limited to our own origin, the Pages host and Alpaca, and `script-src 'self'`.
- [ ] **Step 3:** Test widget isolation. The normal TradingView embed runs its script inside our page, where it could read the key. Load the widget as a plain cross-origin iframe instead. If that breaks it, Live Mode shows no widgets.
- [ ] **Step 4:** Check widgets for one Nasdaq, one NYSE, one NYSE American and one OTC ADR symbol, plus one unsupported symbol, all from `probe_cases.yaml`. Record which work.
- [ ] **Step 5:** Playwright: `logged-out visitor sees no private data in any network response`, `the key appears in no request except to Alpaca`, `the bench page shows the manifest's run date`.
- [ ] **Step 6 (Aarush):** Paste the Alpaca key into the page himself, during market hours. Commit.

### Task 8: One unattended night, then the gate

- [ ] **Step 1:** Let both scheduled jobs run overnight, untouched.
- [ ] **Step 2:** Next morning, confirm that localhost shows the new date without a code change, and that both runs were started by `schedule`, not by hand.
- [ ] **Step 3:** Run every test suite, then gitleaks over the full history.
- [ ] **Step 4:** Update `docs/STATUS.md` and demo the gate:

| Gate item | Proof Aarush checks himself |
|---|---|
| Source report | Every source marked working, limited or rejected, with its terms link |
| Raw quote in three modes | Open, Live and Owner quotes on the bench page, compared with his broker or TradingView |
| Private data unreachable | He opens the private URL in an incognito window and gets nothing |
| Unattended publish | The Actions tab shows a scheduled run, and the date on localhost changed |
| Netlify credits used: zero | His Netlify account shows no site |

- [ ] **Step 5:** Defend It: five interview questions, one at a time.

---

## Terms that change the design

Read on 2026-12-23. The emails in Task 3 ask about each one.

| Massive's terms say | What it touches |
|---|---|
| You must be at least 18 | Who holds the account |
| Personal, non-business and non-commercial use only | A public portfolio project should be described honestly in the email |
| No creating or calculating an index or benchmark without a separate license | Subsector baskets, so the Explained Move and direction scoring |
| No training a machine-learning model unless expressly permitted | The raise-risk logistic model, if it uses price run-up |
| Delete stored data within 30 days when the license ends | The private archive needs a delete-by-provider command |

Results that contain no Massive data, and can't be used to recreate it, may be kept for personal use. That doesn't settle publishing them.
