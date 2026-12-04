# Trading research implementation state

This implements a research-only deterministic evaluator on feature/trading-research.
It does not implement or enable live trading. Every real BUY and SELL requires
explicit human approval of the exact order; the user's override takes precedence
over autonomous language in the canonical handoff. Existing approval, forecasting
integrity, market stream and simulation modules are unchanged.

## Modules and trust boundary

- strategy/research.py: frozen observations, decision records, exact rational
  probability/dollar arithmetic, YES lower / complementary NO upper handling,
  executable depth sweep, strict edge threshold, conservative fee reservations,
  four sizing candidates, gross spending/slot/stress checks and position review.
- strategy/ledger.py: dedicated persistent research reservations, serialized with
  BEGIN IMMEDIATE. Rechecks campaign/race/slot/group caps after locking. Pending
  and unknown intents retain allowances; confirmed zero fills release provisional
  slots. Any fill retains the full reserved debit conservatively forever. No sale
  credits or fee-reserve release exist. This is a research ledger, not a replacement
  for the execution ledger or a reconciler for actual exchange events.
- strategy/replay.py: chronological configuration registry and realized-fill cash
  accounting. Separates executable-depth, approximate-price and synthetic labels.
  Reports cash drawdown, closed-position return on gross committed capital, trade
  count and open inventory, with explicit limits. It does not generate fills from
  quotes or certify provenance. Forecast accuracy remains in forecasting/evaluation.py.

The Forecast input is a proposed strategy-side evidence contract, not a production
adapter for ForecastRecord. Its required references and consistency checks cannot
authenticate an artifact. No production adapter currently verifies bound/calibration
support, contract payout mapping or counting-regime eligibility. Existing forecast
Monte Carlo winner frequencies must NOT be promoted into validated bounds. The
caller must independently authenticate statistical evidence before using these
research inputs. No fixture or flag enables real submission.

FeeTable accepts independently retained per-price/per-quantity applicable fill
fees with version, rules and effective window. There is no bundled actual exchange
fee schedule. The evaluator requires fee coverage for every legal buy price up to
the limit and all possible future sale prices and partial-fill quantities. It
reserves quantity times the largest fee per contract. This bounds fragmentation
and rounding conservatively, but can reject otherwise feasible orders. Unknown
fee coverage blocks. Actual sweep principal is retained separately from maximum
limit debit plus entry and exit fee reserves. Every tail fill must independently
clear the required edge; profitable earlier fills cannot subsidize it.

Sizing uses an explicit allocation beneath the hard caps: FIXED uses that allowance;
EDGE scales it by edge/(edge+required_edge); UNCERTAINTY scales by one minus the
supported interval width; KELLY uses a capped conservative fraction only with an
explicit research assumptions attestation. These are candidate heuristics, not
validated allocation advice. The group gross-debit ceiling is a conservative
single-factor stress constraint, not an estimated correlation matrix. No race
ranking or opportunity allocation optimizer is claimed.

Position review defaults to hold to settlement. Economic sale requires executable
net proceeds strictly above the updated upper settlement bound (a deliberately
cautious research exit policy). Original entry price only affects the separately
requested fixed-percent stop-loss benchmark. Explicit invalidation may recommend
exit; unknown/degraded data blocks entries and requests review. Risk reductions,
exits and entries remain proposals requiring exact-order human approval. Decisions
retain source objects, policy, fee evidence, probabilities, prices, depth, quantity,
maximum debit, risk checks, reasons and expiry. No automatic proposal-to-order
conversion or dispatcher is provided.

## Statistical validation state: unavailable

Registered edge candidates are 1c, 2c, 3c, 5c and 8c. Sizing candidates are fixed,
edge-proportional, conservative fractional Kelly and uncertainty-adjusted. Exit
candidates are invalidation, risk, economic value, fixed-percent stop loss and
settlement. Trial records require chronological training/validation/holdout dates
and all tried configuration identities. No candidate was selected using outcomes.
Whole-cycle membership and authentic historical availability still require the
existing independent lineage evaluator and retained source artifacts; year numbers
alone do not prove split integrity.

No authentic strategy performance comparison has been run. Required dependencies:
validated lower/upper probability evidence (confidence, credible or stress methods
kept distinct), independently authenticated calibration and counting-stage support,
actual applicable versioned fee rows, race/rules allowlists, historical executable
books with source/receipt times, and realized/adverse execution records. There is
no evidence of an optimal edge buffer, uncertainty method, sizing or exit policy.

The replay reducer rejects future-price/forecast use, premature settlement labels,
duplicate fills and overselling. Missing fills can be represented by no fill;
partial fills by their actual quantity. It is not yet a complete order-book replay
engine: queue/fill modeling, adverse latency scenarios, held-position mark-to-market
max drawdown, opposite-outcome inventory identity, joint-race correlation estimates,
automated chronological candidate comparison and untouched holdout enforcement are
unimplemented. Its inventory key requires one selected outcome per canonical race
per replay; do not combine YES and NO inventory in a single run. Net cash must not
be called realized total strategy P&L while inventory is open. Labels on rows do
not establish authentic execution evidence. Synthetic test arithmetic establishes
software behavior only, never profitability or calibration.

## Live activation state: disabled

No network clients, credentials, live adapter imports, notification integration,
autonomous submission, changes to human approval or real orders. ResearchLedger
is isolated from ApprovalService and cannot authorize a trade. No push, merge,
deployment or activation is part of this change.

## Validation

Run with the existing sibling environment:

    /Users/cadenchuang/Desktop/rainmaker/.venv/bin/python -m pytest -q tests/test_strategy_research.py
    /Users/cadenchuang/Desktop/rainmaker/.venv/bin/python -m pytest -q
    git diff --check

New tests cover exact units, strict equality, YES/NO uncertainty, partial-depth
sweeps, worst fragmented-fill fee rounding, missing/late inputs, spending/slot
concurrency, restart retention, correlated gross exposure, invalidation, forward
exit value, stop-loss baseline, sizing assumptions, replay chronology and absence
of broker/approval imports. Existing approval tests retain the buy/sell digest-bound
human authorization checks; no research evaluator output bypasses that service.

Observed November 3, 2026: 14 strategy tests passed; combined strategy/approval
checks passed 94 tests; the full suite passed 375 tests in 79.30 seconds with
localhost socket permission. The initial restricted run had 355 passes and 20
existing dashboard/stream failures from denied socket binding. git diff --check
and the staged equivalent passed. No authentic statistical evaluation was run.
