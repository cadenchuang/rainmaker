# Chronological calibration research (v1)

`research.py` is an orchestration layer over the independently reviewed evaluator.
It leaves shared contracts, integrity rules, publication eligibility and trading
systems unchanged. There is no validated historical performance yet: **zero
authentic elections scored**. See `reports/readiness-v1.json`.

Run the readiness check with:

```sh
python3 -m forecasting.research --output forecasting/reports/readiness-v1.json
```

For a dataset-backed experiment, call `run_pre_election(outcomes, candidates,
design, store, official_adapter=...)`, then `persist_report(report, store)`.
Outcomes must come from the existing independently authenticated materializers.
Each candidate is `(JSON_configuration, predictor)`, keyed by stable configuration
ID. The predictor receives `(eligible_fitting_outcomes, race_definition, cutoff,
configuration)` and returns a supported `ForecastRecord`. `artifact_predictor`
adapts retained frozen forecast vintages. Missing vintages must raise
`EvaluationUnavailable`; integrity errors abort rather than becoming exclusions.
Retain the returned report and all CAS bytes. Configuration IDs must identify every
attempt, including failed/unsupported attempts; adding a candidate starts a new
research experiment, never changes a completed final report.

`Design` explicitly assigns disjoint whole election years to fitting, tuning,
calibration and final testing. It rejects pre-2015 years and unordered phases.
Only fitting-cycle outcomes may enter any retained fitted model, local allocation
or historical feature input. Original receipt cutoffs and office membership are
checked. Hyperparameters are compared on earlier tuning cycles with identical
race/horizon coverage, using election-weighted Brier score. Training is fixed
across those forward validation cycles; no tuning or calibration labels are used
to refit the base estimator. The calibration phase estimates one constrained
shrinkage coefficient toward 50%; this is a report transformation and does not
publish a new calibrated model. The CAS selection lock includes every attempt,
calibration row, dataset label hash, design and implementation hash before final
prediction scoring begins. Callers must sequester the final archive operationally:
a Python callback cannot prevent its author from reading external data.

Forecast horizons use the existing 30/7/1 local-midnight cutoffs. Scorecards retain
office, horizon and synthetic/authentic provenance. A study with any synthetic
outcome is tainted synthetic, including selection and calibration. Repeated
snapshots receive equal weight within each election; uncertainty resamples entire
election years to retain cross-race cycle dependence. Fewer than four cycles
returns no bootstrap interval and an insufficient-calibration status. Four cycles
is only an exploratory computation threshold, not evidence of adequate calibration.
Calibration bins report both snapshot and election counts.

Probability-floor clipping is evaluated beside raw and shrunk probabilities. These
are experimental conservative point probabilities, **not probability confidence
bounds**. Vote-margin intervals remain predictive margin intervals. Genuine
confidence bounds for probability require an identified parameter model and much
more independent historical information; none are claimed here.

For Agent B, `run_counting` accepts `(live ForecastRecord, final Outcome, retained
training declarations)` tuples. All existing source/partition/lineage checks apply.
The live predictor never receives final-known completeness. The evaluator computes
retrospective counted/final valid-vote bins after scoring, compares to the frozen
prior, and reports mean remaining-vote estimates. Unknown candidate totals or
unknown method extent get an unknown bin. Corrections exceeding the final count
get a separate bin. Stage summaries weight elections equally and cluster by cycle.
Authentic time-sequenced county observations must first be normalized to existing
CountingState/ForecastRecord contracts by A/B; this runner never fabricates them.

Supported software baseline: the existing historical ridge prior with its known
limitations (in-sample residuals and no coefficient uncertainty). Polling-only
currently provides a decided-response point benchmark, not a predictive winner
model. Polling-only and combined probabilistic baselines remain unavailable until
they have audited immutable fitting lineage; this runner does not bypass the
integrity reader to admit them. No method is empirically preferred yet.

County error distributions and county remaining-vote intervals require authentic
final county labels and matching allocation geometry. Statewide outcomes cannot
supply them. Counting uncertainty is currently heuristic simulator variation;
misspecification and coefficient-estimation uncertainty are not separately fitted
or identified. The live report explicitly leaves county diagnostics unavailable.
Fixture integration tests demonstrate software behavior only. They do not satisfy
historical calibration, uncertainty decomposition or model comparison requirements.
