# Companies that change, and companies that are missing

**Answers:** did a company list, get bought, go bankrupt or leave? And is any healthcare company missing?

**Inputs:** SEC filings only: form types, 8-K item numbers and the merger text.

## Changes
1. **Listed:** Form 8-A12B, which registers shares on an exchange.
2. **Deal announced:** a merger filing, or an 8-K about an agreement that names this company as the one
   being bought. An SC 14D9 always counts, since only the target files one. With no merger filing after 120 days, it lapses.
3. **Left its exchange:** Form 25 for common stock. A Form 25 for one note doesn't count.
4. **Left the market:** Form 15, or a completed deal.
5. **Bankruptcy, name changes and spin-offs** come from their own 8-K items and the SEC's name history.

A company that leaves stays on the list, marked gone, with a date and reason.

## Nothing missing without a reason
Two lists are checked every night: what 12 healthcare funds hold, and who sponsors an active Phase 2 or 3
trial. Each name must be on our list or have a reason from the records, such as "left the market" or "no
US ticker". One blank reason fails the check.

*Result, 2026-12-24: 2,156 names aren't on the list, and all of them have a reason.*

## How it fails
- "No public reports under this name" can hide a public parent whose subsidiary list we couldn't match.
- A deal price is shown only when the filing states one clearly. A choice of cash or shares shows none.
- Only companies listed since December 2026 are here. A backtest needs the ones that died earlier.

## Ticker changes

**Question it answers:** which prices belong to this company?

Prices are stored under the ticker used that day. When Aadi Bioscience (AADI) became Whitehawk Therapeutics
(WHWK) on 2025-03-19, its history split in two. The opposite happens too. RNA was Avidity until Novartis
bought it, and is now Atrium, a much smaller spin-off.

**Who gets checked:** a company whose prices start late, have a gap of over two weeks, or began before it
was listed. Massive is asked about each one once.

**What counts as proof:** Massive's list has mistakes. It says Teva took its ticker in September 2026, but
Teva has traded as TEVA every day we have. So a change is used only when:

- the old ticker stops within 10 days before the change, and the new one starts within 10 days after it, or
- a reused ticker's change falls within 60 days of a listing or spin-off filed with the SEC.

Anything else is ignored, and the company keeps the prices under its own ticker.

**Where it can fail:** a stock that rarely trades can miss both windows. A change Massive doesn't list isn't
found. A company that never looked odd is never checked.
