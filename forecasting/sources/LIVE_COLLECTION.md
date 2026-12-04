# November 3, 2026 initial live collection

This collector uses the existing SourceStore and Minnesota adapter. It changes no
shared contracts, approval settings, trading code, or credentials. Scope is the
six Senate/governor races in MN/OH/TX. OH/TX remain provisional source research;
only Minnesota's accessible official download host is actively collected.

## Verified market watchlist

`live_watchlist.json` records exact tickers, candidate display labels, event,
office/state, market status, retrieval instants, original primary/secondary
settlement rules, early close conditions, original snapshot URLs and SHA-256.
Six public series queries returned 12 active contracts:

- MN Senate: `SENATEMN-26-D` Peggy Flanagan; `SENATEMN-26-R` Michele Tafoya.
- MN governor: `GOVPARTYMN-26-D` Amy Klobuchar; `GOVPARTYMN-26-R` Lisa Demuth.
- OH special Senate: `SENATEOHS-26-D` Sherrod Brown; `SENATEOHS-26-R` Jon Husted.
- OH governor: `GOVPARTYOH-26-D` Amy Acton; `GOVPARTYOH-26-R` Vivek Ramaswamy.
- TX Senate: `SENATETX-26-D` James Talarico; `SENATETX-26-R` Ken Paxton.
- TX governor: `GOVPARTYTX-26-D` Gina Hinojosa; `GOVPARTYTX-26-R` Greg Abbott.

These are individual race winner markets whose **legal proposition is party
swearing-in/inauguration**, not a candidate-person election-winner guarantee.
Candidate labels are not stable person identities or evidence of settlement.
Senate OH is the 2026 Class III special election, not `SENATEOH-28`.
No House, presidency, chamber control, combo, margin or turnout markets enter the
watchlist. Full exchange legal rulebooks were not independently obtained; all
primary/secondary rule text supplied by the market endpoint is retained exactly.

The existing `discover.py` public GET client now returns optional raw snapshots,
actual UTC retrieval instants, headers and hashes; it disables netrc/environment
credentials. No key files, account endpoints, positions or order APIs are used.
A nonempty API cursor is refused, rather than silently declaring partial discovery
complete. Refresh these exact race series into an immutable store with:

```
.venv/bin/python -m forecasting.sources.live_markets --database recordings/market-discovery.sqlite
```

## Official source endpoints and availability

Minnesota official index:
https://electionresults.sos.mn.gov/Select/MediaFiles/Index?ersElectionId=201

Exact machine-readable URLs linked by that index and used by the collector:

- Senate, county coverage: https://electionresultsfiles.sos.mn.gov/20261103/ussenatecty.txt
- Governor, statewide coverage: https://electionresultsfiles.sos.mn.gov/20261103/Governor.txt

The official index says downloadable text files update every 15 minutes or less.
The existing semicolon-file adapter remains the normalization authority. No web
page is treated as an API. Only these two result files are scheduled: no redundant
Senate statewide total, all-races file, or method breakdown is added to them.
The Senate and governor are distinct races, so their differing geography is not
combined. Precinct completeness does not estimate ballots remaining.

Research retrieval at approximately 21:48 UTC saw the Minnesota index change from
the previously retained Test Results page to Unofficial Results. The collector's
robots request then redirected to `/NotFound`, then to an external bot-validation
host. It did not follow the challenge. That context host is persistently blocked
in this database. The distinct official text-file host returned robots 404 (no
robots policy) and both explicitly published result files returned HTTP 200.
File capture continues there for audit only; it does not fetch through the
blocked host or use a cached page to authorize live observations.

Actual prospective result-file receipts were collected at approximately
21:51:45 and 21:53:59 UTC on November 3 (4:51 and 4:53 pm Indianapolis time).
The two cycles captured the same bytes: **four successful result-file retrievals,
two distinct payloads, zero genuine changed editions and zero accepted REAL vote
observations**. Senate has 435 rows, five candidate buckets across 87 source
counties. Governor has four statewide candidate buckets. Both are zero-reporting
placeholders. They remain UNVERIFIED_CONTEXT with payload_state
ZERO_REPORTING_PLACEHOLDERS. Raw counts are not model-input observations.
The existing verified Minnesota source-code/FIPS crosswalk is available, but no
new reviewed full REAL race definition/identity map is installed.

Official candidate labels match the four Minnesota major-party market labels;
the exact source order/name/party triples are in the watchlist and health records.
Governor source lines identify the complete governor/lieutenant-governor ticket.
Minor candidates and write-in aggregates are preserved. A label match alone does
not establish eligibility, rules, person identity or a complete race definition.

Ohio official site: https://liveresults.ohiosos.gov/
The public page describes a NIST 1500-100 XML feed updated every three minutes.
The exact download URL was not verified. Direct index and robots requests returned
403 maintenance/challenge pages; those bytes and actual receipts are retained.
No XML path was guessed and no Ohio collector is enabled.

Texas official site: https://electionresults.sos.state.tx.us/results.html
The existing registry records direct HTTP 403. That restriction was not retried
or bypassed. Browser research displayed a November 3, 2026 roster with empty vote
counts, not an accessible collector API. No exact machine-readable endpoint was
verified and no Texas collector is enabled. Market availability does not imply
source availability; neither OH nor TX is promoted into the verified collection set.

## Startup, status, stop and restart

From the worktree root, create a local environment if needed:

```
cd ~/Desktop/rainmaker-replay
python3 -m venv .venv
.venv/bin/pip install -r requirements.txt
mkdir -p recordings
.venv/bin/python -m forecasting.sources.live run --database recordings/live-20261103.sqlite --interval 900 --cycles 32 --timeout 15 --retries 2
```

This foreground command makes at most 32 cycles, 15 minutes apart after each
completed cycle, for a scheduled polling window of at most eight hours plus bounded
network/retry work. Keep the terminal/session running. An unattended process is
not guaranteed to survive the Codex session or machine sleep. To launch from a
terminal with its log detached:

```
nohup .venv/bin/python -m forecasting.sources.live run --database recordings/live-20261103.sqlite --interval 900 --cycles 32 --timeout 15 --retries 2 > recordings/live-20261103.jsonl 2>&1 &
.venv/bin/python -m forecasting.sources.live status --database recordings/live-20261103.sqlite
.venv/bin/python -m forecasting.sources.live stop --database recordings/live-20261103.sqlite
```

A real bounded background startup was verified (PID 38677), the independent status
command observed running=true, then the stop command produced a durable STOPPED
requested=true event at 21:54:03 UTC. Final status confirmed running=false. **No
collector was left running.** The original database remains under ignored
`recordings/`; append to the same database for restart. Exact original receipts,
HTTP failures, events and final status are exported under `live_evidence/` for
review without relying on this machine's ignored database.

SIGINT/SIGTERM also stop cleanly. The stop-file command interrupts the polling wait
within one second; an in-flight request finishes/fails within its network bounds.
An exclusive flock prevents two collectors on the same database. Restart removes
a stale stop request only after obtaining that lock. A new download always gets
a new receipt; its raw blob is content-deduplicated. Identical accepted editions
never become incremental votes. A crash after raw retention but before acceptance
can be recovered by a subsequent retrieval; unprocessed raw bytes do not suppress
acceptance. Rejected/blocked history is never deleted on restart. Persistent access
blocks are not automatically reset; do not change databases to evade restrictions.

The CLI validates interval (180..3600 seconds), cycle count (1..96), scheduled
window (<=24h), timeout (1..30 seconds) and retry count (0..3). Each request has
bounded read size/deadline, identity HTTP encoding, no redirects for result files,
and per-attempt logs. Transient errors retry with exponential waits, respecting
numeric Retry-After; long or unparsed Retry-After stops that attempt. Non-transient
errors are retained without immediate retry. 401/403/CAPTCHA challenges block the
host persistently; robots denies also block. Same-origin robots redirects follow
normal policy lookup only; external redirects are refused. Crawl-delay and request
rate spacing are enforced conservatively; requests slower than the collector's
supported policy bound are declined. Retry bounds apply per request per cycle.

## Acceptance and replay

The default command is a quarantined audit collector. `--identity-map reviewed.json`
may be repeated for Senate and governor once reviewed REAL official evidence is
available. Format: `race` is the existing canonical serialized RaceDefinition;
`office_id` is `0102` or `0331`; `candidate_lines` is a list of
`[[source_order_code, exact_source_name, exact_source_party], stable_candidate_id]`;
`counties` is a list of `[source_county_code, reviewed_unit_id]`. It is passed to
the existing Minnesota IdentityMap validator; no candidate IDs are inferred from
party, market ticker, ballot position or display name. No example REAL map is
fabricated or installed here.

Acceptance requires fresh preceding live official context, reviewed race identity,
valid non-test rows, verified source edition chronology, and successful atomic
SourceStore.accept_bundle replay. Original publication/source-as-of remain unknown;
HTTP Date and Last-Modified stay HTTP metadata (Last-Modified orders editions).
UTC receipt is sampled immediately after response reading; ingest time is separate.
Malformed/unavailable/test/placeholder data retain raw bytes and diagnostics and
never become accepted REAL vote observations. Missing candidates remain None;
missing counties remain absent. Large decreases/quantity conflicts quarantine the
entire edition instead of being treated as noise.

There is no automatic correction inference or CLI correction override. The
existing `minnesota.ingest_receipt(..., corrections={unit_id: immediate_base_id})`
requires separately reviewed retained official correction authority and a new
receipt; same-receipt imports are idempotent. Its existing correction/reopen tests
remain applicable. The collector automatically quarantines unexplained decreases.
The existing counting-state constructor still requires an explicit non-overlapping
active partition and evidence selection; this collector does not sum sources,
construct a prior, publish a forecast or claim a forecast-ready state.

Export prospective receipts (error bodies included) without altering their times:

```
.venv/bin/python -m forecasting.sources.live_export --database recordings/live-20261103.sqlite --directory recordings/export
```

Raw-byte files and manifests are content addressed. Exporting the unchanged database
is deterministic; repeated export does not overwrite earlier versions.

Tests use invented responses and test-only definitions, cover test/zero/partial
and missing values, errors/retries/403, robots, duplicate editions, restart,
interrupted ingestion, unauthorized decreases, immutable exports, lock/status/stop,
and credential-free market discovery. They do not establish real vote acceptance
or long-running service availability.
