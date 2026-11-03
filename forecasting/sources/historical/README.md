# Historical source pipeline v1

The counts below describe the original staging snapshot. The follow-up
[certified archive](certified/README.md) now publishes two independently verified
certified label artifacts, with separate model and historical-replay eligibility.

This is an acquisition and normalization **staging archive**, not an evaluated
forecast dataset. Existing contracts, source storage and model interfaces are
preserved. `promote` produces the existing `CountingObservation` objects only with
a separately reviewed `RaceDefinition`, exact ballot-line-to-person mapping,
verified official evidence and election context. Store those through the existing
`SourceStore.accept_bundle`. No shared contract change is proposed.

## Genuine coverage and exclusions

`coverage.json` is generated from retained bytes, not download counts. There are
**5 checked regular elections, 435 election–county pairs, 87 unique counties**:
Minnesota Senate 2018, 2020, 2024 and governor 2018, 2022. All candidate totals,
including aggregate write-ins, reconcile exactly across counties and the separate
statewide file. Source lines retain order codes, exact names and parties; canonical
vectors sort the full ballot-line key, independent of input row order. Governor
records describe governor/lieutenant-governor tickets. They require reviewed person
mapping before shared-schema promotion; no name-derived person IDs are invented.

The 2018 Senate file also contains the special election (office 0103). It is
explicitly excluded when selecting regular office 0102. No special election is
counted in coverage. No presidential outcome supplies a Senate/governor label.
All-race governor source bytes include other offices, which are excluded from
normalization and fitting. Minnesota had no regular Senate election in 2016;
initial guessed 2016 URL failures remain in the acquisition audit, not missing
observations for a fabricated contest.

The independent University of Minnesota Historical Election Archive confirms
Amy Klobuchar's 2024 general-election total of 1,792,441. This check is automated
against retained HTML, with source receipt in `independent_checks`. It checks the
winning candidate's total only. It is not independent verification of all counties,
the complete roster or election-law eligibility. Separate official summary HTML
is also retained. The official media index returned a CAPTCHA during collection;
it cannot establish rules, roster or certification authority.

There are **0 certified, 0 contract-ready, 0 historical-fit-eligible elections**.
Complete reporting precincts prove only precinct reporting, never certification.
The promotion adapter therefore emits PARTIAL, uncertified observations even for
arithmetically complete returns. `HistoricalResult` will refuse them as complete
training outcomes. Certification requires a new adapter backed by retained final
canvass authority. Candidate-person mapping, rules and ballot methods also require
review before promotion. Ties/write-in aggregates cannot establish individual
winners. These files do not support a predictive-skill claim.

The report enumerates missing states by year for 2015–2024. Missing coverage means
unacquired, not zero votes or no election. Forty-nine states, Minnesota specials,
and odd-year elections are unacquired. 2026 stays excluded: the existing live
adapter's retained Minnesota release is explicitly test-labeled. A separate reviewed
adapter/source context is needed when actual eligible 2026 results become available.

## Features and historical availability

BLS public API series LNS14000000 supplied **120 monthly unemployment observations,
January 2015–December 2024**, normalized into `fundamentals`. This is a national,
seasonally adjusted unemployment rate, percent, not a state-specific covariate.
It is a **current vintage**, with unknown original publication instants and unknown
historical revision vintages. There are **0 historically eligible fundamentals**.
Do not backdate the 2026 receipt to an observation month. Obtain original BLS
release vintages (or an authenticated vintage archive) before historical fitting.

Both FiveThirtyEight historical Senate/governor CSV URLs redirected to ABC news
HTML despite HTTP 200. Raw responses and redirects are retained and rejected;
**0 polling observations** were obtained. A publisher GitHub raw-polls path
also returned HTTP 404; its failure receipt is retained. `validate_poll_archive` rejects HTML,
empty files and incompatible headers; passing it is only a format check, not
candidate mapping or eligibility. The publisher's documented archive URLs are in
https://github.com/fivethirtyeight/data/blob/master/polls/README.md . Original
pollster releases or an authenticated archive with dated publication/availability
records remain required. Do not infer availability from field end or CSV download
time, or silently set undecided/other shares to zero.

MIT Election Lab / Harvard Dataverse Senate DOI 10.7910/DVN/PEJ5QU was investigated;
the Dataverse API returned HTTP 403, retained as a failure receipt. No MIT bytes
or national coverage are claimed. No validated national governor archive was
acquired. These are outstanding acquisition tasks, not completed deliverables.

`available_feature` rejects unknown, naive, pre-2015 and future availability,
requiring observation <= publication <= receipt <= cutoff. Modern downloads
cannot pass a historical cutoff. `HistoricalResult` now rejects pre-2015 election
and source dates. Old synthetic prior tests were moved to fictional 2015–2024
events to exercise the same floor. No pre-2015 observations enter normalized
features or fitting; raw context pages may mention older events but are not
training data.

## Reproduction and provenance

From repository root:

```sh
python3 -m venv .venv
.venv/bin/pip install -r requirements.txt
# Offline replay of the committed original bytes:
.venv/bin/python -m forecasting.sources.historical.pipeline build
# New retrievals, separate directory; network access required:
.venv/bin/python -m forecasting.sources.historical.pipeline download --root /tmp/rainmaker-history
.venv/bin/python -m forecasting.sources.historical.pipeline build --root /tmp/rainmaker-history --output /tmp/coverage.json
.venv/bin/python -m pytest -q tests/test_historical_sources.py tests/test_official_sources.py tests/test_forecast_prior.py tests/test_forecast_contracts.py
git diff --check
```

Every download retains original bytes by SHA-256, requested/final URLs, actual UTC
receipt instant, response headers, HTTP status, source Last-Modified version when
supplied, unknown publication as null, and access/license limitations. Failed HTTP
requests retain failure receipts; no raw payload is claimed for those requests.
The versioned manifest hashes adapter code, report, every raw blob and every
receipt. Git attributes preserve original byte line endings. Rebuilding offline
never samples a clock. Downloading again adds a receipt even if bytes match; build
selects the latest receipt per logical source object. A missing/incompatible latest
edition fails rather than falling back to older data. Older receipts remain in
the immutable audit. Publication is never inferred from HTTP Date/Last-Modified.

Original official files are publicly accessible; public access is not an inferred
license grant. No explicit reuse license was established. Respect publisher terms
and access controls; the pipeline does not bypass CAPTCHA or authentication.
The independent archive is supporting verification, not an original official
canvass. Raw context/supporting records are not silently assigned VERIFIED_OFFICIAL
contract provenance. Shared evidence verification and person/rule review remain
mandatory before any REAL research artifact can be built.


## Validation at delivery

The complete repository suite passed (370 tests) with localhost permission for
existing socket integration tests. The final historical-specific suite passed
11 tests, including the two additional manifest/revision regressions added during
the full run. `git diff --check` and `git diff --cached --check` passed. Tests use
retained authentic data for sums and independent checks; deliberately corrupted
inputs and fictional fixtures are test-only and never predictive-skill evidence.
