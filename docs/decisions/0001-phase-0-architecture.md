# 0001: Where each nightly job runs, and other Phase 0 choices

Date: 2026-12-23. Approved by Aarush with the Phase 0 plan.

## Licensed prices run in the private repo's own job
The spec had one nightly job in the public repo that pushed prices to the private one. Logs and
artifacts in a public repo are public, so one stray print would publish a licensed price. Any job
that touches a licensed price now runs in `sector35-data`, with that repo's own secrets and built-in
token. This also removes the personal access token, which would have stopped the job when it expired.

## The publish check is an allowlist
Only registered files and fields may ship. Scanning for "things that look like prices" can't work,
because a price looks like any other number.

## Trial snapshots start in Phase 0
The spec started them in Phase 1. Changes between nights are the signal, and a missed night can't be
recovered.

## The nightly schedule uses New York time
GitHub now accepts a `timezone` on schedules, so the run stays at 3:43 a.m. Eastern all year.

## Private functions use standard web handlers and a small local server
The Netlify CLI is not used before Phase 8. Handlers take a `Request` and return a `Response`, which
Netlify runs unchanged.

## Python 3.14, not 3.13
It is the version already installed on Aarush's computer. A second copy added complexity for no gain.
