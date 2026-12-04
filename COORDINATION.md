# Rainmaker research coordination

Phase-two integration update: the completed worker commits are now pinned and
integrated in `INTEGRATION_MANIFEST.json`. See `INTEGRATION_READINESS.md` for
verified coverage, interface repairs, reproduction and the independent-review gate.
The original coordination snapshot below is historical; authentic training,
calibration and strict counting backtesting remain unavailable as documented.

Status: coordination only, 2026-11-03. Integration branch:
`feature/research-integration`; baseline `4d344c3`. Do not merge into main.
At inspection A/B/C/D all point to baseline, with no phase-specific commits.
Uncommitted worker work is not a reviewed deliverable or evidence of readiness.

## Existing boundaries

Preserve `forecasting/contracts.py` schema v2 and canonical bytes. Reuse
`RaceDefinition`, `RaceRef`, `EvidenceEnvelope`, `EvidenceSelection`,
`CountingObservation`, `CountingState`, `ElectionPrior`, `ModelArtifact`,
`RunManifest`, and `ForecastRecord`. Canonical contract JSON uses
`canonical_json`/`from_json`; CAS content is SHA256-addressed. SourceStore retains
raw receipts; ArtifactStore retains model/run inputs. Hashes establish integrity,
not authenticity. No worker owns a preemptive shared-contract rewrite.

`history.HistoricalResult` requires complete independent cumulative results and
an exhaustive partition. Partial election-night reports are not training labels.
`evaluation_integrity.OfficialOutcomeAdapter` is evaluator-controlled source
authentication/normalization, not a model-supplied trust flag. New estimators need
reviewed fitting-lineage readers in `fitted_membership`; unknown inputs fail closed.
`evaluation.historical_replay` is an audit reducer, not counting-model backtesting.
`integration.evaluate_record` supports frozen counting forecasts; C must provide
the chronological counting study around it.

`approval.ApprovalService` accepts exact FixtureFeed/SimulationAdapter types only,
binds human approval to exact proposal terms, and has no real dispatch adapter.
Its RiskLimits are not the campaign gross-spending ledger requested below.
Research must not wire into dispatch or change approval code/credentials.

## Minimal handoff artifacts

The names below are the target integration interchange, not assertions that worker
implementations already exist. Existing worker equivalents may be adapted after
review. Put bundles under a user-selected output directory, never overwrite prior
runs. Every bundle contains `manifest.json` and `artifacts/<sha256>` retained bytes.
New sidecars are UTF-8 JSON, `schema` exactly as specified below, explicit nullable
fields, UTC offset timestamps, finite numbers, unique identities and hash refs
`{uri, sha256}`. Consumers reject unknown schema versions, missing required fields,
hash mismatch and incompatible axes. Money/prices are decimal strings in USD;
quantities are integer whole contracts. Sidecars do not masquerade as v2 Contracts.

All manifests require `schema`, `bundle_id`, `producer_commit`, `code_ref`,
`environment_ref`, `configuration_ref`, `origin` (REAL/SYNTHETIC), `artifacts`
(relative path, SHA256, media type), `dependencies` (exact manifest hashes), and
`exclusions` (input identity, reason). Required source availability is never inferred
from an artifact creation timestamp. Missing inputs produce explicit BLOCKED status.

### A -> C: `election-data/manifest.json`, schema `election-data-v1`

Owner A: authentic 2015+ historical evidence, normalization and independent official
adapter. Required manifest fields: `races`, `histories`, `polls`, `evidence_catalog`,
`adapter_ref`, `availability`, `coverage`, `status`. Each race references canonical
RaceDefinition; each history references a `history.historical_payload` JSON object
(`race`, `observations`) readable as HistoricalResult. Polls reference canonical
PollObservation or are an explicitly empty list. Evidence catalog references full
canonical envelopes plus raw payloads and retained receipts. Availability rows bind
`evidence_id`, `retrieved_at`, `historical_available_at` (nullable),
`availability_basis_ref` (nullable); coverage states county/method completeness,
candidate/party continuity and final-release status. C independently materializes
outcomes via the reviewed adapter and records resulting outcome hashes.

Acceptance: rules/roster and final vectors reconstruct from retained real bytes;
exact race/candidate/coverage axes; test releases quarantined; no partial labels;
unsupported continuity rejected. Statewide final data may support statewide fitting
but cannot certify county/method calibration. Empty polls are missing polling
coverage, not an implemented combined polling model.

### B -> C: `counting-replay/manifest.json`, schema `counting-replay-v1`

Owner B: archived historical reporting sequence and reporting-error analysis.
Required fields: `races`, `observation_refs`, `evidence_catalog`, `cutoffs`,
`availability`, `diagnostics_ref`, `status`. Observation refs are ordered canonical
CountingObservation objects with all numerical bases/revision ancestors retained.
Each cutoff has `race_ref`, `cutoff`, `ordered_observation_hashes`,
`selected_evidence_ids`, `supported_regime`, `exclusion_reason` (nullable).
`diagnostics.json` schema `counting-diagnostics-v1` rows require `race_ref`,
`observation_ref`, `comparison_ref` (nullable), `classification`, `reason`,
`supporting_evidence_refs`, `analysis_available_at`. Classification is
OUTSTANDING/PUBLISHER_CORRECTION/SOURCE_ERROR/UNRESOLVED. Final comparisons belong
to retrospective diagnostics, never earlier model inputs.

Acceptance: authentic timestamp evidence for each eligible historical vintage;
deterministic prefix/revision replay; duplicate/out-of-order receipts and downward
corrections tested; no cumulative double counting. A partial unofficial county
report differing from final is not automatically erroneous. Outstanding ballots,
publisher corrections and demonstrated source errors remain distinct; unsupported
causes stay UNRESOLVED. Conflicting current sources require existing independent
reconciliation rules, not a convenient exclusion label. Unofficial reports may be
retained with truthful quality but cannot pass the current official-only replay
gate without a separately reviewed verifier/adapter. C builds valid CountingStates
using fitted priors; B need not manufacture priors to deliver replay evidence.

### C -> D: `forecast-research/manifest.json`, schema `forecast-research-v1`

Owner C: chronological fitting, calibration, pre-election and counting evaluation.
Required fields: `forecast_refs`, `payout_estimates_ref`, `evaluation_refs`,
`folds_ref`, `training_membership_ref`, `replay_results_ref`, `status`.
Forecast refs are canonical ForecastRecords, with every model/run/input byte.
`payout-estimates.json` schema `payout-estimates-v1` rows require `forecast_ref`,
`race_ref`, `candidate_id`, `contract_rules_ref`, `payout_mapping_version`,
`information_cutoff`, `generated_at`, `research_available_at`, `p_nominal`,
`p_lower`, `p_upper`, `uncertainty_method`, `confidence_level`,
`calibration_ref`, `validation_ref`, `stress_ref`, `supported_counting_regime`,
`quality_flags`, `status`. Unsupported bounds/support refs are null and BLOCKED
for policies requiring them. D owns market mapping and independently verifies it;
unmapped forecasts remain usable for forecast scoring only.

Acceptance: whole-election-cycle forward splits, earlier-fold-only tuning and
untouched final holdout; verified exact training membership includes labels,
lagged features, local profiles and calibrators. Pre-election 30/7/1-day results
and mandatory counting-stage results are separate, with cutoff/stage coverage,
exclusions, baselines, Brier/log loss, margin error, interval coverage/width and
independent race/cycle counts. Count snapshots are not independent elections.
Retain model status unless supported evaluation justifies promotion. Probability
bounds require their stated interpretation/support; vote-margin quantiles and
Monte Carlo error are not probability uncertainty. Conservative NO uses
`1 - p_upper(YES)`, never `1 - p_lower(YES)`.

### Market history -> D: `market-history/manifest.json`, schema `market-history-v1`

Owner D: market-history adapter and research evaluator; coordinator reviews source
and payout mapping. Required fields: `markets_ref`, `events_ref`, `fees_ref`,
`settlements_ref`, `coverage`, `status`. `markets.json` rows require `market_id`,
`ticker`, `race_ref`, `candidate_id`, `rules_ref`, `payout_mapping_version`,
`open_at`, `close_at`. `events.jsonl` rows require `event_id`, `market_id`,
`source_at` (nullable), `received_at`, `sequence`, `kind`, `bids`, `asks`,
`market_status`, `raw_ref`, `gap_status`; depth levels are price/quantity pairs
with explicitly identified YES/NO axis. Fee records bind `policy_id`, effective
interval, raw schedule ref, adapter code ref, rounding and maker/taker treatment.
Settlement rows bind market, payout, effective/available times and source ref.

Acceptance: synchronized reconstructed depth, gaps/staleness fail closed, exact
payout rules and historical fee versions, no invented liquidity. Trades alone or
closing prices do not prove executable entry/exit. Existing JournalStore/Recorder
is a recording mechanism, not evidence that historical coverage exists.

Owner D publishes `trading-research/manifest.json` (`trading-research-v1`) with
`policy_ref`, `decisions_ref`, `fills_ref`, `ledger_ref`, `report_ref`,
`input_manifest_refs`, `status`. Every decision binds forecast/book/rules/fees,
decision time, action, reason, quantity, limit, costs and budget state. Report
entry and exit costs, gross/net P&L, drawdown, exposure and exclusions separately
from forecast scores. Compare forecast invalidation, value-based sale, risk
reduction and hold-to-settlement. Missing exit history blocks early-sale claims.
Bounds, edge thresholds and sizing are named research candidates tuned only on
earlier folds; never label defaults as known optima.

## Time, provenance and safety gates

- Elections and historical source observations must be dated 2015-01-01 onward.
  No pre-2015 lagged observations may silently enter features. A source with unknown
  observation date is ineligible; retrieval today does not establish a vintage.
- Preserve actual current retrieval/receipt times. Historical archive availability
  may be separately evidenced; do not backdate EvidenceEnvelope.received_at. The
  current contracts gate by received_at. Any archive replay projection needs an
  explicit reviewed adapter retaining both actual receipt and archive proof; absent
  that, historical cutoff evaluation remains BLOCKED. HTTP Last-Modified alone is
  not proof of original publication. Missing source_as_of remains missing.
- Inputs must be available at their forecast cutoff; outcomes may arrive later but
  only score predictions. Fit/calibration labels must predate the target cutoff and
  belong to earlier election cycles. Retrospective compute time is not historical
  availability; D must declare simulated computation latency and sensitivity.
- Immutable raw bytes, receipts, source revisions, normalized artifacts, code,
  environment, configuration, seeds, folds and reports are retained by hash.
  Corrections append artifacts; no rewriting lineage or silently migrating bytes.
  REAL/SYNTHETIC dependencies stay segregated end to end. Missing authenticity or
  fitting readers cannot be waived by enum flags or a report assertion.
- Only individual U.S. Senate/governor winner markets under supported actual rules.
  Exact candidate, seat/term and settlement mapping required; unsupported rules
  block mapping rather than approximating them.
- Research ledger: at most four distinct filled-entry races, $50 per race and $200
  campaign gross allowance including purchase principal, paid fees, pending debit
  and reserved exit fees. Sale/settlement proceeds never replenish allowance;
  filled races retain slots. Opposite sides/duplicate tickers share race identity.
- D has no live broker, network order endpoint, automatic submission or approval
  mutation. Real BUY and SELL each require exact-order human approval in any future
  separately authorized execution phase. This phase enables no real execution.

## Implementation checklist and integration acceptance

- [x] Inspect baseline architecture, contracts, approval boundary and test inventory.
- [x] Define producer/consumer sidecars, ownership, cutoff and provenance gates.
- [ ] A/B/C/D deliver committed tips, clean/reported worktree state, artifact sample,
  exact test commands/results, deterministic run command and explicit missing inputs.
- [ ] Coordinator records reviewed SHAs/diffs and dependencies; integrate each worker
  through explicit commits only after readiness. Do not modify workers' branches.
- [ ] Compare actual schemas to this target; add minimal integration adapters and
  regression tests for demonstrated incompatibilities. Contract changes require a
  concrete need, separate review and explicit immutable-version migration policy.
- [ ] Reverify real source bytes/normalization, 2015 floor, outcome counts, timestamp
  evidence and race/stage coverage independently; reject test/synthetic promotions.
- [ ] Recompute chronological membership, pre-election and counting metrics; inspect
  supported new fitting readers and check leakage/error-diagnostic availability.
- [ ] Verify D has no dispatch/approval bypass; independently recompute representative
  entry/exit fees, NO bounds, partial fills, budgets, slots and gross/net returns.
- [ ] Run authentic end-to-end research where inputs permit; otherwise publish exact
  missing artifact/field/source by race/cutoff, without synthetic performance claims.
- [ ] Run full pytest, source audit, deterministic forecast/counting/trading replay
  and diff checks; record code/environment and resulting artifact hashes.
- [ ] Publish readiness/blockers, authentic election/replay counts, both forecast
  phase results, market/exit coverage, tests/commits and statistical/operational
  limits. Prepare merge-ready branch; stop before merging into main.

## Baseline readiness

All workers: awaiting phase commits at inspection. Verified authentic complete
historical elections: 0; scored authentic elections: 0; authentic historical
election-night replay races: 0. Seven retained public payloads exist; Minnesota
index explicitly says Test Results, and its result bytes are rejected. They are
not historical training/replay coverage. No production complete-result official
adapter or historical executable market bundle is present. Pre-election/counting
software harnesses exist; empirical readiness is blocked by data, historical
availability and calibration. Trading backtest readiness additionally requires
market depth, historical fees, mapping and exit evidence.

Read-only worktree inspection found work in progress: A has historical source and
history/test changes; B has archive replay additions; C has staged research code,
documentation/readiness report and tests; D has strategy code/tests. None is yet
a committed, reviewed handoff. These files were not modified or integrated here.

Sparse independent cycles, correlated races/snapshots, source selection, changing
geography/ballot methods, unsupported uncertainty and strategy multiple testing
remain limitations even if all software checks pass. Forecast skill and trading
profitability require separate reports. Synthetic tests establish neither.

## Coordinator validation at baseline

- Interpreter: `/Users/cadenchuang/Desktop/rainmaker/.venv/bin/python` (system
  python lacks pytest; no environment or dependency files changed).
- `-m pytest -q`: **361 passed** with localhost socket permission. Initial sandbox
  run: 341 passed, 20 dashboard/stream failures from denied socket access.
- `-m forecasting.sources.audit --database
  /tmp/rainmaker-coordination-20261103-public.sqlite`: seven retained payloads,
  zero accepted live totals.
- `-m forecasting.synthetic_slice --output
  /tmp/rainmaker-coordination-20261103`: both offices replay-identical and complete
  count convergence; repeat against the same store succeeded. Reports remain
  SYNTHETIC/EXPERIMENTAL/RESEARCH_ONLY. Its legacy fictional histories include
  2002–2014: this is a baseline regression check, not a qualifying 2015+ phase run.
- `git diff --check`: passed. Documentation only; no forecasting, approval,
  credentials, execution paths or worker files changed. No worker commits integrated.
