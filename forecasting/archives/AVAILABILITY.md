# Historical counting archive availability

Verified November 3, 2026. Scope: 2015 onward, US Senate and governor winner
contests only. This is an availability investigation, not national coverage.
No final outcomes were used to invent intermediate reports.

## Working authentic replay: Hawaii 2022

Official index: https://elections.hawaii.gov/2022-general-election/
Certified-results index: https://elections.hawaii.gov/election-results/

The committed `hawaii/manifest.json` records the exact download URL, actual
completion-of-download timestamp, original byte checksum, and role of every PDF.
It contains 15 authentic archived updates: three statewide and three each for
Hawaii, Maui, Kauai and Honolulu reporting jurisdictions. There are 30 parsed
Senate/governor update observations. Five separately downloaded certified
comparators supply ten final observations, isolated in evaluation artifacts.
These are three retained runs per jurisdiction, not a continuous feed or every
intermediate election-night change. State and county generation times differ.

Exact statewide update URLs:

- https://elections.hawaii.gov/wp-content/uploads/2022-general-report-1-histatewide.pdf
- https://elections.hawaii.gov/wp-content/uploads/2022-general-report-2-histatewide.pdf
- https://elections.hawaii.gov/wp-content/uploads/2022-general-report-4-histatewide.pdf

County update filenames use `coh`, `com`, `cok` for runs 1, 2, 3, and `cch`
for runs 1, 2, 4, at the same uploads base. All exact URLs are in the manifest.
The index's third statewide and Honolulu links actually point to run 4. The
nonexistent Honolulu run-3 URL returned 404 and contributes no observation.

The PDF's `Printed on` is a generation timestamp, localized to
Pacific/Honolulu. The official page supplies minute-level update labels. Neither
proves the exact first public availability or original collector receipt time.
Original receipts and publication times are explicitly null. HTTP Last-Modified
is retained as metadata only; it may reflect migration. Download time is never
backdated to the report date. Strict historical point-in-time forecast backtesting
is therefore **not established** for this archive. The authentic sequence works
as an audit replay and as download-time evidence through existing contracts.

Certified comparators were fetched separately from
https://files.hawaii.gov/elections/files/results/2022/general/histatewide.pdf
and `coh.pdf`, `com.pdf`, `cok.pdf`, `cch.pdf` under that directory. Certification
status comes from the official certified index; some county PDFs still say
Run 5. This independently checks against a separate official release, not an
independent institution. The four jurisdiction sums exactly match every
candidate's certified statewide Senate and governor totals. Do not infer an
exhaustive five-FIPS-county partition from those four reporting jurisdictions;
Kalawao treatment requires a separately reviewed geographic crosswalk.

## Other verified archive leads and limitations

King County official daily CSV archive indexes:

- 2018 Senate: https://kingcounty.gov/en/dept/elections/results/2018/november-general
- 2020 governor: https://kingcounty.gov/en/dept/elections/results/2020/november-general
- 2022 Senate: https://kingcounty.gov/en/dept/elections/results/2022/november-general
- 2024 Senate and governor: https://kingcounty.gov/en/dept/elections/results/2024/november-general

These cover King County, Washington only. Indexes list 13 linked daily reports
in 2018 (November 19 is unlinked), 16 in 2020 (November 12 and 23 explicitly have
no posting), 16 in 2022, and 17 in 2024 including the certified final link.
These are linked report counts, not successfully retained payload counts.
2022/2024 indexes say previous reports become available by 4:30 pm the following
day. A report date does not establish election-night availability of that URL.

Exact first-report URLs verified from index links:

- https://cdn.kingcounty.gov/-/media/king-county/depts/elections/results/2018/201811/webresults-20181106.csv?hash=D77663F0CD6404016417E73E8158F78F&rev=1faedbea2c5540db8c8ef422bfa9e76c
- https://cdn.kingcounty.gov/-/media/king-county/depts/elections/results/2020/11/webresults-20201103.csv?hash=16DFCFAA9735CB3B4E28ED79CB257CC1&rev=c325fbb988fd4704a9e91640a96cd91b
- https://cdn.kingcounty.gov/-/media/king-county/depts/elections/results/2022/11/webresults-20221108.csv?hash=A1B7A3CA692AC3E4DD3E580FE7768CCF&rev=baaecd86a6ea4fb09c9d6bd0db5105d2
- https://cdn.kingcounty.gov/-/media/king-county/depts/elections/results/2024/11/webresults-20241105.csv?hash=1DA52B69B1EA16DE167351F0B11BCC2A&rev=5c2af9b33eb44c4ab613df2d02c36752

Browser research resolved these CSV endpoints; direct Python downloads returned
HTTP errors, including 403 for the exact pinned 2022 URL. Zero King County
updates retained. No King County parser is claimed as verified.

Hawaii 2024 index: https://elections.hawaii.gov/2024-general-election/
Lists three statewide and county reports, and statewide precinct details; Senate
is in scope, governor is not on this ballot. Payloads not retained/parser not
validated. The index mistakenly links the second Kauai summary to the Maui link;
resolve geography from payload before use. No Hawaii 2018/2020 night-run index
was verified at guessed year-specific URLs. Certified files alone are not sequences.

MEDSL 2018 unofficial archive:
https://github.com/MEDSL/2018-elections-unoffical/tree/master/raw-returns
Contains state-specific unofficial raw returns. GitHub API inspection found only
one Minnesota file commit, a13a7aaf4dbe9465f8667ed37cda450bf16d2515,
committer timestamp 2018-11-07T17:03:30Z. Downloadable at
https://raw.githubusercontent.com/MEDSL/2018-elections-unoffical/a13a7aaf4dbe9465f8667ed37cda450bf16d2515/raw-returns/Minnesota.txt
It contains Senate and governor precinct rows, but no verified multi-edition
Minnesota sequence or original receipt timestamps. Git committer time does not
prove public push time. Not imported into a historical forecast.

MEDSL 2020 research repository:
https://github.com/MEDSL/election_night2020
Contains NYT time-series research data and analyses. Inspected tree includes
`results/nyt15minute_county_data.rds` and `results/complete_nyt_by_time3.csv`.
Its research appears presidential-focused; Senate/governor coverage and raw
receipt provenance were not verified. No in-scope replay is claimed.

MEDSL 2022 election-night research:
https://electionlab.mit.edu/sites/default/files/2023-01/enr-project-write-up.pdf
Describes timestamped collection and Georgia/North Carolina reporting comparisons.
A public downloadable raw archive with license and receipt semantics was not
verified. Paper existence is not data access. Official final precinct repositories
https://github.com/MEDSL/2022-elections-official and
https://github.com/MEDSL/2024-elections-official are comparator leads, not night feeds.

No complete national 2018/2020/2022/2024 archive was found or claimed. Further
work needs retained provider receipts, documented historical release availability,
and reviewed rules/roster/geographic evidence before true historical forecasting.
No 2015-2017 or odd-year archive was verified in this pass.

## Reproduction and interface

```
python3 -m venv /tmp/rainmaker-archive-env
/tmp/rainmaker-archive-env/bin/pip install -r forecasting/archives/requirements.txt
/tmp/rainmaker-archive-env/bin/python -m forecasting.archive_replay
/tmp/rainmaker-archive-env/bin/python -m forecasting.archives.evaluate_hawaii
/tmp/rainmaker-archive-env/bin/python -m unittest discover -s tests -p test_archive_replay.py
```

The replay command verifies every raw checksum before parsing and prints the
canonical record digest. Expected replay hash:
`e3bde57bb192522ca88985367ca7a426aa68e894cd77e7ca2e2cd01bcb275786`.
Committed `replay-summary.json` is an audit artifact containing finals; never pass
it wholesale to a forecast. Existing `SourceStore` supplies append-only SQLite
raw blobs, receipts and update/delete prevention. `retain_archive` checks the
manifest hash and records actual download receipt plus a separate ingest time.
`observations` requires a reviewed RaceDefinition and exact candidate-label map,
returns existing CountingObservations, and leaves absent candidates unknown.
Unknown labels fail closed. Missing rows are absent coverage, not zero votes.
`replay_at` filters receipts before invoking the existing deterministic reducer.
Use the existing `sources.totals.counting_state` for forecast handoff; it requires
an explicit non-overlapping partition and evidence selection. No shared contracts
were changed. Tests use synthetic race evidence and never label those forecasts REAL.

The shared reducer supports increments and explicit corrections with immediate
base lineage. Hawaii reports are cumulative; decreases cannot silently become
corrections. No real correction events have been independently identified here.
State totals and county totals, or ALL and constituent vote methods, must never
be added together. Race definitions and priors must also be available at cutoff.

The existing Minnesota `sources.minnesota.fetch` already supports receipt-timed
2026 public capture without accepting unreviewed reports. No new 2026 live
updates were captured in this pass. Do not call a later historical download live.

## Discrepancy methodology

`reporting_discrepancy.compare` separates net additions, absolute/relative vector
change, candidate decreases (a lower bound on revisions), and vote-margin change.
A positive report-to-final difference is outstanding-or-revision, not an error
estimate. Even positive update-to-update changes can combine new ballots and
corrections. Only independently documented correction authority permits a
confirmed reporting-error label. Compare identical candidate, geography, and
vote-method coverage; otherwise quarantine the comparison.

`evaluation.json` compares all 30 updates with their separately released final
comparator, and successive reports within each jurisdiction. It records reporting
stage as an EX POST fraction of final, and timestamp; neither enters forecast
inputs. Source consistency is checked by summing final jurisdiction candidate
totals against the separately released statewide file. This does not establish
that asynchronous intermediate files should sum to the latest statewide edition.

Default evaluation alert: a candidate decrease AND absolute revision or margin
effect of at least one statewide basis point, with a three-observed-SD floor when
valid historical reporting-error uncertainty exists. One basis point is a
provisional review threshold, not a validated statistical tolerance. Statewide
scale is explicitly supplied; evaluation uses final valid votes, while live
thresholds must use only a prior/cutoff-available scale. Large anomalies create
quality events; contract acceptance still rejects unauthorized decreases. An
alert never authorizes acceptance or quietly inflates noise to absorb a conflict.

`pooled_uncertainty` offers experimental stage-specific shrinkage across counties
and periods for already available, confirmed correction labels. Sparse counties
retain pooled uncertainty and a nonzero variance floor. No eligible data returns
INSUFFICIENT_DATA. This archive supplies no adjudicated error sample, so no
fitted reporting-error estimate, empirical coverage, or county reliability claim
is made. Conditional-on-correction estimates do not identify unconditional error
frequency; that needs adjudicated event and non-event exposure, clustering by
source/edition, held-out periods, and rolling cutoffs before operational use.
