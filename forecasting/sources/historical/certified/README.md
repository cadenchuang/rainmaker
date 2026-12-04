# Reviewed certified historical outcomes

This extends acquisition staging with an evaluator-installed `CertifiedArchive`
policy. It does not change shared contracts or bypass certification, identity,
county reconciliation, raw normalization or availability checks.

## Exact eligibility

Two genuine elections are independently redecoded and materialized through the
existing `materialize_historical_outcome` / `verify_outcome` boundary:

- Minnesota regular U.S. Senate, November 6, 2018: **87 counties**, candidate votes
  in reviewed order **940,437; 1,566,174; 66,236; 23,101; 931**. The last column is
  unresolved aggregate write-ins. Signed State Canvassing Board certificate dated
  November 27, 2018 is PDF page 1; regular Senate tables are PDF pages 6–10. The
  certificate incorporates post-election review changes and declares the highest
  vote recipient elected. Every county/candidate total also matches the separately
  retained official county media file and separate statewide media file. This
  agreement corroborates normalization; the signed certificate establishes final
  authority. The special Senate election is excluded.
- California regular U.S. Senate **full term**, November 5, 2024: **58 counties**,
  **Adam B. Schiff 9,036,252; Steve Garvey 6,312,594**. Statement of Vote signed
  certificate is PDF page 17, dated December 13, 2024; full-term Senate tables are
  PDF pages 21–23. A separate official certification announcement identifies the
  final release. The August 29 certified candidate list (PDF pages 1–2) identifies
  both named people as entitled to receive votes. San Diego County's official
  2024 candidate filing guide, PDF page 17 (printed 10), explicitly describes the
  U.S. Senate general-election plurality rule and six-year term beginning January
  3, 2025. The separate partial/unexpired-term election is excluded.

Thus there are **2 certified label-eligible elections, 145 election–county pairs,
145 distinct counties**. Both have genuine `RaceDefinition`, complete certified
`CountingObservation` records, `HistoricalResult` and verified REAL materializations.

**Only California's roster passes the current statewide party-axis and candidate
eligibility prerequisites.** Minnesota is an authentic complete label artifact,
but is NOT currently usable by the ridge fitter or winner scorer: aggregate
write-ins are not an eligible individual and losing-candidate eligibility has not
been independently resolved. No aggregate is dropped, assigned to a named person,
renormalized away, or declared eligible to evade those gates. Minnesota's four
named ballot candidates and aggregate are represented exactly as that report's
main contest accounting; no person-level write-in roster is claimed. A future
review may refine named write-ins using the separate write-in report.

There are **0 fitted real training examples, 0 eligible historical pre-election
replays, 0 scored forecasts**, and no predictive-skill claim. All source receipts
are from November 2026. California provides a label and a roster compatible with
future, sufficiently supported fitting; it does not establish an earlier feature
history, sufficient fit sample, or a valid 2024 forecast. Existing party comparison
and local allocation requirements remain enforced.

## Identity, scope and provenance decisions

`review.json` is trusted evaluator configuration checked into code review. Each
source receipt and original byte stream is pinned by SHA-256. It records official
URLs, actual source ownership, certification/document dates, exact roster mapping,
term, review rationale, and blockers. Original receipts preserve headers, retrieval
times, redirects and source Last-Modified versions. Local envelope receipt ordinals
are frozen in the review, ordered by original receipt UTC time with separate role
subordinals for the same captured bytes; they are not invented provider edition
counters. Certification/document civil
dates are recorded separately from publication instants: **publication remains
unknown**, and no midnight timestamp or historical receipt is invented.

Opaque Rainmaker person IDs are deliberately allocated in the explicit registry
against exact official roster name, party and office. They are local identifiers,
not fabricated government filing IDs or hashes of names, party or ballot order.
They are frozen in the reviewed registry. No cross-election person linkage is
inferred automatically. The write-in bucket has a separate non-person namespace.
California's official certified list supports the two named candidates' eligibility;
Minnesota's certificate supports its declared winner, with other individual
eligibility explicitly unresolved. Full definitions are compared against the
trusted reviewed definitions, not definitions supplied by a model.

County names join the retained official Census 2020 FIPS registry; Minnesota OSS
IDs additionally join its retained county-name registry. Both source byte hashes
and their original receipt files are pinned and required in the materialization
selection. Minnesota and California have 87 and 58 matched counties, respectively.
No FIPS is guessed from order codes; missing rows fail rather than becoming zeros.
Valid contest votes equal the candidate-vector sum. Ballots cast, undervotes,
overwotes and rejected ballots remain unknown, not inferred from turnout.

`COMBINED` is a single **analytical all-method accounting category**, not a claim
that a voting technology or physical ballot method has that official name. All
observations use coverage `ALL`; there is no method-level dataset or disaggregation.
The complete county partition covers the entire valid contest-vote universe.
Class I seat identity is separately checked against the retained U.S. Senate
Class I registry; term-end evidence distinguishes the full term from specials.

Original PDF signatures, headings and relevant table pages were rendered and
visually inspected during source review. The scanned California certificate has
no extractable text; its reviewed original PDF hash binds the signed image, and
separate official certification text corroborates it. The parser cannot confer
certification on an arbitrary PDF containing a matching number.

`source_sequence=0` denotes the sole pinned final release in this archive, not a
source-provided time series. Changed bytes/receipts require a separately reviewed
adapter/registry revision; the current version fails closed. No later revision is
silently substituted into old artifacts. There is no latest-URL authenticity test.
The archive has no live feed and does not promote the quarantined 2026 test release.

Supporting source pages use OTHER/UNVERIFIED in the existing envelope schema
because VERIFIED_OFFICIAL is reserved there for OFFICIAL_* kinds. They remain
mandatory pinned supporting evidence checked by this adapter, not claims of a
schema-supported official count. Required rules, roster and result envelopes use
VERIFIED_OFFICIAL with their exact corresponding source kinds. This does not grant
an evaluated-model status or relax any dependency-quality requirement.

## Reproduce and verify

From the repository root:

```sh
.venv/bin/pip install -r requirements.txt
# Offline: original bytes only; no clock sampling or network calls.
.venv/bin/python -m forecasting.sources.historical.certified --output /tmp/rainmaker-certified
.venv/bin/python -m pytest -q tests/test_certified_history.py tests/test_historical_sources.py
# New acquisitions are kept separately; they are NOT automatically trusted.
.venv/bin/python -m forecasting.sources.historical.certified.download --output /tmp/new-canvass-receipts
```

The output contains `eligibility.json` and a hash-addressed artifact store with
all consumed original bytes, canonical definitions, historical payloads and
verified outcome materialization documents. Each election report identifies its
history and materialization hash and exact ordered source selection. Re-running
produces the same bytes. The committed `normalized/` retains normalized JSON only;
raw payloads stay in their original evidence archives without duplicate PDF copies.
Reproduction hydrates the complete runtime CAS and re-verifies against original
sources using a fresh adapter instance. A model/report cannot supply its own
trusted adapter or choose a substitute source URL.

The minimal evaluation-integrity extension lets a trusted official adapter require
its full supporting selection and raw bytes during historical materialization.
Availability now includes **all selected supporting receipts**, conservatively
preventing a later certification/rule/seat dependency from being hidden behind an
earlier count receipt. Existing chronology/forward-cycle holdout is unchanged.
All normalized outcomes, observations and features must remain on or after
2015-01-01; current-vintage BLS is not consumed. Pre-2015 mentions in raw archive
context are not observations used for fitting.

## Remaining blockers and human help

- **Minnesota 2022 governor:** actual signed canvass/attachment for official
  document **224677**, https://officialdocuments.sos.mn.gov/Document/Details/140194 .
  Metadata identifies November 29 certification but exposes no report download.
- **Minnesota 2024 Senate:** actual signed canvass and applicable amended final
  report for document **20244152**,
  https://officialdocuments.sos.mn.gov/Document/Details/152508 . A news announcement
  or metadata listing alone does not bind those candidate totals to certification.
- Both document pages direct users to request a copy from
  **official.documents@state.mn.us**, quoting the document number. No email was sent.
  A human can provide the official attachments with the original delivery evidence.
- **Minnesota 2020 Senate:** post-review report acquired, but the original URL
  redirects and the certification landing page returned CAPTCHA. A signed
  certificate/attachment binding, review of all write-in accounting and precise
  candidate/rule mapping are still needed. Not promoted. A human-provided official
  final packet is useful if normal public access remains blocked.
- **Minnesota 2018 governor:** signed canvass already acquired. Office-specific
  parsing, ticket-to-person mapping and eligibility review remain implementation
  work, not an unavailable-source claim. No governor ticket is represented as an
  invented single person.
- **Wisconsin:** official results landing page returned 403. Human help can supply
  official final canvasses and receipt evidence, or identify a restored public URL.
- **California statutory text:** official Legislature section and chapter endpoints
  returned 403. The contemporaneous county guide supplies the exact applicable
  Senate rule, so this is not a blocker for the promoted California contest.
- **National expansion/polls/features:** Harvard/MIT access, authenticated polling
  archives, and original economic release vintages remain unavailable. Historical
  receipts/publication instants cannot be reconstructed from current downloads.

Raw files remain public-access records without an inferred redistribution license.
Publisher terms/access limitations and all unsuccessful acquisitions are retained.
No CAPTCHA, login or other access control is bypassed.

## Validation

The complete repository suite passed 381 tests. After the final change requiring
county-registry receipts in the materialization selection, the affected integration,
source, contract and evaluation suite passed 162 tests, and the certified-archive
suite passed 9 tests. The latter rebuilds the committed report and all six normalized
artifacts from original raw bytes. Checks cover candidate order/person mappings,
source URL and byte substitution, incomplete official evidence, missing support
payloads, county/state sums, duplicate/missing counties, explicit zero counts,
synthetic/test releases, date floors and forward-cutoff exclusions. Both working
and staged `git diff --check` passed. No model was fitted or forecast scored.
