"""Research orchestration tests; all observations remain invented fixtures."""
import json

import pytest

from forecasting.research import Design, cluster_summary, run_pre_election, run_counting, artifact_predictor
from forecasting.prior import ArtifactStore
from forecasting.contracts import ArtifactRef
from forecasting.synthetic_slice import prepare, instant
from forecasting.evaluation import EvaluationUnavailable, Outcome
from forecasting.evaluation_integrity import materialize_outcome
from forecasting.counting import forecast, CountingConfig


def test_design_rejects_overlap_order_and_old_history():
    Design((2015, 2016), (2018,), (2020,), (2022,))
    for phases in [((2014,), (2018,), (2020,), (2022,)),
                   ((2016,), (2016,), (2020,), (2022,)),
                   ((2020,), (2018,), (2022,), (2024,))]:
        with pytest.raises(ValueError):
            Design(*phases)


def test_empty_authentic_inputs_fail_closed_and_track_search(tmp_path):
    store = ArtifactStore(tmp_path)
    def never(*args):
        raise AssertionError('No dataset means no fit')
    report = run_pre_election((), {'fundamentals': ({'penalty': 2}, never)},
        Design((2015, 2016), (2018,), (2020,), (2022,)), store)
    assert report['status'] == 'UNAVAILABLE'
    assert report['authentic_scored_elections'] == 0
    assert report['selected'] is None
    assert json.loads(store.get(ArtifactRef(uri='sha256:'+report['search_space'],
        sha256=report['search_space']))) == {'fundamentals': {'penalty': 2}}


def test_cluster_summary_does_not_claim_independent_snapshots():
    row = dict(race_id='one', cycle=2020, probability=.7, observed=1,
        brier=.09, log_loss=.35, margin_absolute_error=.02, covered=1, interval_width=.2)
    result = cluster_summary([row]*100)
    assert result['snapshots'] == 100 and result['elections'] == result['cycles'] == 1
    assert result['cycle_bootstrap_95'] is None
    assert result['calibration_status'] == 'INSUFFICIENT_CYCLES'
    assert result['metrics']['brier'] == pytest.approx(.09)


def test_cycle_bootstrap_reproducible():
    rows = [dict(race_id=str(i), cycle=2016+2*i, probability=.6, observed=i % 2,
        brier=.2+i/20, log_loss=.5, margin_absolute_error=.1, covered=1, interval_width=.3)
        for i in range(4)]
    assert cluster_summary(rows, replicates=100) == cluster_summary(rows, replicates=100)


def test_adapter_missing_vintage_is_explicit():
    class Race:
        race_id = 'absent'
    with pytest.raises(EvaluationUnavailable):
        artifact_predictor(())((), Race(), None, {})


def test_live_adapter_keeps_synthetic_and_frozen_prior(tmp_path):
    case = prepare(tmp_path, 'US_SENATE')
    try:
        at = instant(2026, 11, 4)
        obs = case.report('partial-research', (40, 30, 0), at)
        state = case.state((obs,), (obs.observation_id,), at)
        result = forecast(case.prior, state, created_at=at, config=CountingConfig(draws=16))
        for raw in result.artifacts.values():
            case.artifacts.put(raw)
        from datetime import timedelta
        final = case.report('final-research', (900, 650, 160), at+timedelta(hours=1), status='COMPLETE', sequence=2)
        outcome = materialize_outcome(case.state((obs, final), (final.observation_id,),
            final.evidence.received_at, complete=True), case.artifacts)
        training = tuple(Outcome(h.race, h.race.election_date.year,
            tuple(c.candidate_id for c in h.race.candidates), h.votes, h.observations[0].evidence) for h in case.history)
        # A's integrated fixture now starts in 2015. Exercise the real scorer,
        # keeping all invented inputs in the synthetic group.
        report = run_counting(((result.record, outcome, training),), case.artifacts)
        assert report['authentic_scored_elections'] == 0
        assert report['rows'][0]['origin'] == 'SYNTHETIC'
        assert report['rows'][0]['frozen_prior_scores']['probability'] == 1.0
    finally:
        case.sources.close()


def test_selection_is_locked_before_final_and_retains_membership(tmp_path, monkeypatch):
    """Orchestrator unit test; fake scorer is never evidence of accuracy."""
    from types import SimpleNamespace as N
    import forecasting.research as research
    store = ArtifactStore(tmp_path)
    outcomes = []
    for year in (2016, 2018, 2020, 2022):
        race = N(race_id=str(year), election_date=__import__('datetime').date(year, 11, 1), office='US_SENATE', election_timezone='America/Indiana/Indianapolis')
        outcomes.append(N(race=race, cycle=year, origin='SYNTHETIC', materialization=store.save({'year': year})))
    monkeypatch.setattr(research, 'verify_outcome', lambda *a, **k: {})
    monkeypatch.setattr(research, 'outcome_available_at', lambda o, b: instant(o.cycle, 11, 2))
    monkeypatch.setattr(research, 'chronological_training', lambda os, target, cutoff, **k: tuple(o for o in os if o.cycle < target.cycle))
    monkeypatch.setattr(research, 'fitted_membership', lambda r, *a, **k: r.members)
    def evaluate(record, target, *a, training, **k):
        assert [o.race.race_id for o in training] == ['2016']
        p = record.p
        return dict(race_id=target.race.race_id, origin='SYNTHETIC', probability=p, observed=1,
            margin_absolute_error=.1, covered=1, interval_width=.3, **research.probability_metrics(p, 1))
    monkeypatch.setattr(research, 'evaluate_record', evaluate)
    calls = []
    def predictor(training, race, cutoff, config):
        calls.append((config['name'], race.race_id))
        assert all(o.cycle == 2016 for o in training)
        if race.race_id == '2022':
            locks = []
            for path in tmp_path.iterdir():
                try:
                    locks.append(json.loads(path.read_bytes()))
                except json.JSONDecodeError:
                    pass
            assert any(x.get('selected') == 'good' and 'calibration_rows' in x for x in locks)
        return N(p=config['p'], members=(N(race=outcomes[0].race),),
                 counting_state=None, evidence_cutoff=cutoff)
    report = run_pre_election(outcomes, {
        'bad': ({'name': 'bad', 'p': .2}, predictor),
        'good': ({'name': 'good', 'p': .8}, predictor)},
        Design((2016,), (2018,), (2020,), (2022,)), store)
    assert report['selected'] == 'good'
    assert ('bad', '2022') not in calls and ('bad', '2020') not in calls
    assert report['authentic_scored_elections'] == 0
    assert report['status'] == 'UNVALIDATED'
    assert len(report['attempts']) == 2 and len(report['rows']) == 3
    # Even a plausible declared training set cannot hide a retained target member.
    monkeypatch.setattr(research, 'fitted_membership', lambda r, *a, **k: (N(race=outcomes[1].race),))
    with pytest.raises(ValueError, match='non-fit cycle'):
        run_pre_election(outcomes, {'good': ({'name': 'good', 'p': .8}, predictor)},
            Design((2016,), (2018,), (2020,), (2022,)), store)


def test_synthetic_final_forecast_taints_entire_study(tmp_path, monkeypatch):
    """Orchestrator unit test only; fake outcomes/scorer establish no real skill."""
    from types import SimpleNamespace as N
    from datetime import date
    import forecasting.research as research
    store = ArtifactStore(tmp_path)
    outcomes = []
    for year, suffix in ((2018, ''), (2020, ''), (2022, 'a'), (2022, 'b')):
        race = N(race_id=str(year)+suffix, election_date=date(year, 11, 1),
                 office='US_SENATE', election_timezone='America/New_York')
        outcomes.append(N(race=race, cycle=year, origin='REAL',
                          materialization=store.save({'fake_outcome': race.race_id})))
    monkeypatch.setattr(research, 'verify_outcome', lambda *a, **k: {})
    monkeypatch.setattr(research, 'outcome_available_at', lambda o, b: instant(o.cycle, 11, 2))
    monkeypatch.setattr(research, 'chronological_training', lambda *a, **k: ())
    monkeypatch.setattr(research, 'fitted_membership', lambda *a, **k: ())
    def predictor(training, race, cutoff, config):
        return N(counting_state=None, evidence_cutoff=cutoff, synthetic=race.race_id == '2022a')
    def evaluate(record, target, *a, **k):
        return dict(race_id=target.race.race_id,
            origin='SYNTHETIC' if record.synthetic else 'REAL', probability=.8, observed=1,
            margin_absolute_error=.1, covered=1, interval_width=.3,
            **research.probability_metrics(.8, 1))
    monkeypatch.setattr(research, 'evaluate_record', evaluate)
    report = run_pre_election(outcomes, {'one': ({}, predictor)},
        Design((2016,), (2018,), (2020,), (2022,)), store)
    assert report['study_origin'] == 'SYNTHETIC'
    assert report['authentic_scored_elections'] == 0
    assert report['status'] == 'UNVALIDATED'
    assert all(r['origin'] == 'SYNTHETIC' for r in report['rows'])
    assert all(s['elections'] == 0 for k, s in report['scorecards'].items() if k.startswith('REAL/'))
