"""Actual component exchange; authentic audits and invented forecasts stay separate."""
import ast
from datetime import timedelta
import json
from pathlib import Path

import pytest

from forecasting.archive_replay import ArchiveTiming, instant as archive_instant
from forecasting.contracts import ArtifactRef, ForecastRecord, from_json
from forecasting.evaluation_integrity import fitted_membership, materialize_historical_outcome, verify_outcome, outcome_available_at
from forecasting.phase2 import audit_inputs, synthetic_chain, run
from forecasting.prior import ArtifactStore
from forecasting.research import run_pre_election, Design
from forecasting.evaluation import EvaluationUnavailable
from forecasting.sources.historical.pipeline import available_feature
from strategy.forecast_adapter import nominal_input
from strategy.research import Action, Book, FeeTable, Policy, Portfolio, evaluate


def reference(value):
    return ArtifactRef(**value)


def test_authentic_staging_and_archive_do_not_become_historical_training(tmp_path):
    staged, audit, evaluation, eligible = audit_inputs(tmp_path/'staging')
    assert staged['authentic_checked_elections'] == 5
    assert staged['authentic_election_county_pairs'] == 435
    assert staged['contract_ready_elections'] == staged['certified_elections'] == 0
    assert all(not r['research_eligible'] for r in staged['elections'])
    for election in staged['elections']:
        # Retrieval in 2026 cannot be silently projected to this historical race.
        available = archive_instant(election['source_receipts'][0]['retrieved_at'])
        cutoff = archive_instant(election['election_date']+'T00:00:00+00:00')
        with pytest.raises(ValueError, match='availability'):
            available_feature(cutoff, cutoff, available, cutoff)
    assert (audit['reports'], audit['updates'], audit['final_comparators']) == (20, 30, 10)
    assert eligible == 0
    finals = {(r['unit'], r['office']): r for r in audit['records'] if r['final']}
    # Recompute exact final candidate sums independently of B's evaluation report.
    for office in ('US_SENATE', 'GOVERNOR'):
        state = finals['US:HI', office]
        totals = {c: 0 for c in state['candidates']}
        for (unit, contest), row in finals.items():
            if unit != 'US:HI' and contest == office:
                for label, votes in zip(row['candidates'], row['votes']):
                    totals[label] += votes
        assert totals == dict(zip(state['candidates'], state['votes']))
    assert evaluation['uncertainty_status'] == 'INSUFFICIENT_CONFIRMED_CORRECTION_DATA'
    with pytest.raises(ValueError, match='receipt unknown'):
        ArchiveTiming(archive_instant('2026-11-03T00:00:00+00:00'),
                      archive_instant('2026-11-03T00:00:00+00:00')).available_at()
    def no_fit(*args):
        pytest.fail('Ineligible authentic staging must not trigger fitting')
    research = run_pre_election((), {'ridge': ({'penalty': 2}, no_fit)},
        Design((2015, 2016), (2018,), (2020,), (2022,)), ArtifactStore(tmp_path/'cas'))
    assert research['status'] == 'UNAVAILABLE' and research['selected'] is None


@pytest.mark.parametrize('office', ['US_SENATE', 'GOVERNOR'])
def test_history_fit_replay_record_evaluation_strategy_real_modules(tmp_path, office):
    summary = synthetic_chain(tmp_path, office)
    store = ArtifactStore(tmp_path/'artifacts')
    record = from_json(store.get(reference(summary['forecast_ref'])).decode())
    assert type(record) is ForecastRecord
    assert record.origin == 'SYNTHETIC' and record.eligibility == 'RESEARCH_ONLY'
    assert record.counting_state.materialized_counts.rows[0].votes == (38, 30, 0)
    membership = fitted_membership(record, store)
    assert len(membership) == 6
    assert all(h.race.election_date.year >= 2015 for h in membership)
    counted = json.loads(store.get(reference(summary['counting_report_ref'])))
    row = counted['rows'][0]
    assert counted['authentic_scored_elections'] == 0
    assert row['origin'] == summary['pre_election_score']['origin'] == 'SYNTHETIC'
    assert row['phase'] == 'LIVE_COUNTING'
    assert summary['strategy']['action'] == 'BLOCKED'
    assert summary['strategy']['human_approval_required']
    nominal = nominal_input(record, store, mapping_ref=reference(summary['mapping_ref']),
                            rules_ref=reference(summary['rules_ref']))
    assert float(nominal.yes_nominal) == row['probability']
    assert nominal.yes_lower is nominal.yes_upper is None
    book = Book('fictional', nominal.race, nominal.rules, 'YES', nominal.generated+1,
                nominal.generated+2, (('0.01', 1),), ())
    fees = FeeTable('synthetic', 'synthetic-not-a-fee-schedule', nominal.rules,
                    nominal.generated, nominal.generated+100, ())
    policy = Policy('fixture', ((nominal.race, nominal.rules, office),), '.03', '50',
                    10**12, 10, 'national', '200')
    decision = evaluate(nominal, book, fees, Portfolio(), policy, nominal.generated+3)
    assert decision.action == Action.BLOCKED
    assert 'Missing selected-outcome bound' in decision.reasons
    assert 'Race/rules not allowlisted' not in decision.reasons  # governor spelling aligned
    assert synthetic_chain(tmp_path, office) == summary  # same immutable store, exact rerun

    mapping = json.loads(store.get(reference(summary['mapping_ref'])))
    for field, bad in [('candidate_id', 'unknown'), ('race_definition_hash', '0'*64),
                       ('office', 'PRESIDENT'), ('rules_sha256', '0'*64), ('event', 'PARTY_SWORN_IN')]:
        changed = store.save(dict(mapping, **{field: bad}))
        with pytest.raises(ValueError):
            nominal_input(record, store, mapping_ref=changed, rules_ref=reference(summary['rules_ref']))
    # A tampered model input cannot cross the adapter even though it never trades.
    path = store.root/record.prior.model.parameters.sha256
    path.write_bytes(b'{}')
    with pytest.raises(ValueError, match='hash mismatch'):
        nominal_input(record, store, mapping_ref=reference(summary['mapping_ref']),
                      rules_ref=reference(summary['rules_ref']))


def test_pre_election_orchestrator_rejects_wrong_requested_horizon(tmp_path, monkeypatch):
    from types import SimpleNamespace as N
    import forecasting.research as research
    from forecasting.synthetic_slice import instant
    from datetime import date
    store = ArtifactStore(tmp_path)
    race = N(race_id='fixture', election_date=date(2018, 11, 6),
             election_timezone='America/New_York', office='US_SENATE')
    target = N(race=race, cycle=2018, origin='SYNTHETIC', materialization=store.save({'fixture': True}))
    monkeypatch.setattr(research, 'verify_outcome', lambda *a, **k: {})
    monkeypatch.setattr(research, 'outcome_available_at', lambda *a: instant(2018, 11, 7))
    def predictor(training, race, cutoff, configuration):
        return N(counting_state=None, evidence_cutoff=cutoff+timedelta(days=1))
    with pytest.raises(ValueError, match='exact requested horizon'):
        run_pre_election((target,), {'bad': ({}, predictor)},
            Design((2015, 2016), (2018,), (2020,), (2022,)), store)


def test_real_certified_labels_to_chronological_research_remain_unavailable(tmp_path):
    from forecasting.sources.historical.certified.adapter import CertifiedArchive
    from forecasting.history import party_axis
    archive = CertifiedArchive()
    store = ArtifactStore(tmp_path/'artifacts')
    outcomes = []
    for key in archive.review['elections']:
        history = archive.history(key)
        selection = archive.selection(key)
        for e in selection.catalog:
            store.put(archive.raw(e.source_id.removeprefix('official:')))
        outcome = materialize_historical_outcome(history, selection, store, official_adapter=archive)
        binding = verify_outcome(outcome, store, official_adapter=CertifiedArchive())
        assert binding['origin'] == 'REAL'
        assert outcome_available_at(outcome, binding) == max(e.received_at for e in selection.catalog)
        assert outcome_available_at(outcome, binding).year == 2026
        assert all(e.published_at is None for e in selection.catalog)
        if key == 'MN-2018-SENATE':
            with pytest.raises(ValueError, match='candidate continuity'):
                party_axis(history.race)
        else:
            assert party_axis(history.race) == ('DEM', 'REP')
        outcomes.append(outcome)
    calls = []
    def unavailable(training, race, cutoff, configuration):
        assert training == ()  # Actual 2026 receipts cannot enter 2018/2024 cutoffs.
        calls.append((race.race_id, cutoff))
        raise EvaluationUnavailable('No point-in-time fitting examples/vintage; original receipts are 2026')
    report = run_pre_election(tuple(outcomes), {'ridge': ({'penalty': 2}, unavailable)},
        Design((2015, 2016), (2018,), (2020,), (2024,)), store, official_adapter=archive)
    assert len(calls) == len(report['exclusions']) == 3
    assert all('2018-11-06' in race for race, cutoff in calls)  # Final CA holdout untouched.
    assert report['status'] == 'UNAVAILABLE' and report['selected'] is None
    assert report['authentic_scored_elections'] == 0
    policy = Policy('blocked', (), '.03', '50', 100, 10, 'national', '200')
    decision = evaluate(None, None, None, Portfolio(), policy, 0)
    assert decision.action == Action.BLOCKED and decision.human_approval_required


def test_offline_readiness_is_reproducible_and_no_dispatch_imports(tmp_path):
    report = run(tmp_path)
    assert run(tmp_path) == report
    assert report['status'] == 'BLOCKED'
    assert report['contract_ready_training_elections'] == report['authentic_scored_elections'] == 0
    assert report['certified_label_eligible_elections'] == 2
    assert report['certified_election_county_pairs'] == 145
    assert report['fitter_axis_compatible_label_elections'] == 1
    assert report['fitted_real_training_examples'] == 0
    assert report['archive']['point_in_time_eligible_update_reports'] == 0
    assert report['strategy_performance'] == 'UNAVAILABLE' and report['live_dispatch'] == 'DISABLED'
    assert report['limits']['max_races'] == 4
    assert report['limits']['campaign_gross_usd'] == '200'
    assert report['limits']['race_gross_usd'] == '50'
    prospective = report['prospective_capture']
    assert prospective['successful_result_retrievals'] == 4
    assert prospective['distinct_result_payloads'] == 2
    assert prospective['all_result_payloads_zero_reporting']
    assert prospective['accepted_vote_observations'] == prospective['strategy_eligible_markets'] == 0
    assert prospective['watchlist_markets'] == prospective['unsupported_person_winner_payouts'] == 12
    assert not prospective['recorded_collector_running'] and not prospective['collector_started_by_coordinator']
    # Strategy's reachable import graph stays offline and has no broker/approval API.
    pending = list(Path('strategy').glob('*.py'))
    visited = set()
    forbidden = ('requests', 'urllib', 'http', 'socket', 'websockets', 'approval',
                 'approval_dashboard', 'simulation', 'monitor', 'market_stream', 'subprocess', 'importlib')
    while pending:
        path = pending.pop()
        if path in visited:
            continue
        visited.add(path)
        for node in ast.walk(ast.parse(path.read_text())):
            if not isinstance(node, (ast.Import, ast.ImportFrom)):
                continue
            if isinstance(node, ast.Import):
                modules = [a.name for a in node.names]
            else:
                parent = '.'.join(path.with_suffix('').parts[:-1])
                prefix = '.'.join(parent.split('.')[:len(parent.split('.'))-node.level+1]) if node.level else ''
                modules = ['.'.join(x for x in (prefix, node.module or '') if x)]
            for module in modules:
                assert not module.startswith(forbidden), (path, module)
                local = Path(*module.split('.')).with_suffix('.py')
                if local.exists():
                    pending.append(local)
