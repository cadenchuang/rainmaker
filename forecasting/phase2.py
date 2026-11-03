"""Offline phase-two evidence audit and explicit synthetic component exercise.

Never downloads data, invents authentic histories/trades, or submits orders.
Run with --output in a dedicated directory; --synthetic adds a labeled fixture.
"""
from datetime import timedelta
from hashlib import sha256
import json
from pathlib import Path
import platform
import sys
from importlib.metadata import version

from .archive_replay import audit_archive, ArchiveTiming, instant as archive_instant, replay_at
from .archives.evaluate_hawaii import evaluate as evaluate_hawaii
from .contracts import Coverage, canonical_json, content_id, require
from .counting import CountingConfig, forecast, replay
from .evaluation import Outcome
from .evaluation_integrity import materialize_outcome
from .integration import evaluate_record, verify_graph
from .prior import ArtifactStore
from .research import run_counting
from .sources.historical.pipeline import HERE, build
from .synthetic_slice import prepare, instant


def ref_dict(ref):
    return {'uri': ref.uri, 'sha256': ref.sha256}


def integration_code(store):
    root = Path(__file__).resolve().parents[1]
    paths = ('forecasting/phase2.py', 'forecasting/research.py', 'forecasting/integration.py',
             'forecasting/evaluation.py', 'forecasting/evaluation_integrity.py',
             'forecasting/archive_replay.py', 'forecasting/reporting_discrepancy.py',
             'forecasting/archives/evaluate_hawaii.py', 'forecasting/synthetic_slice.py',
             'strategy/forecast_adapter.py', 'strategy/research.py', 'strategy/ledger.py',
             'strategy/replay.py', 'requirements.txt', 'forecasting/archives/requirements.txt',
             'forecasting/sources/live.py', 'forecasting/sources/live_markets.py',
             'forecasting/sources/live_export.py', 'discover.py',
             'forecasting/sources/historical/certified/adapter.py')
    return {name: ref_dict(store.put((root/name).read_bytes())) for name in paths}


def audit_inputs(output):
    """Recompute worker artifacts from retained bytes, keeping eligibility blocked."""
    output = Path(output)
    output.mkdir(parents=True, exist_ok=True)
    manifest = json.loads((HERE/'manifest.json').read_bytes())
    require(sha256((HERE/'pipeline.py').read_bytes()).hexdigest() == manifest['adapter_sha256'],
            'Historical adapter hash mismatch')
    require(sha256((HERE/'coverage.json').read_bytes()).hexdigest() == manifest['report_sha256'],
            'Historical coverage hash mismatch')
    for section in ('raw_files', 'receipts'):
        for item in manifest[section]:
            require(sha256((HERE/'evidence'/item['file']).read_bytes()).hexdigest() == item['sha256'],
                    'Historical input hash mismatch')
    staging = build(HERE/'evidence', output/'coverage.json')
    require(staging == json.loads((HERE/'coverage.json').read_bytes()), 'Historical staging drift')
    directory = Path(__file__).parent/'archives/hawaii'
    audit = audit_archive(directory)
    require(audit == json.loads((directory/'replay-summary.json').read_bytes()), 'Archive replay drift')
    evaluation = json.loads(json.dumps(evaluate_hawaii(directory)))
    require(evaluation == json.loads((directory/'evaluation.json').read_bytes()), 'Archive evaluation drift')
    entries = json.loads((directory/'manifest.json').read_bytes())
    # No fallback from missing historical receipts to PDF generation timestamps.
    eligible = 0
    for entry in entries:
        timing = ArchiveTiming(archive_instant(entry['downloaded_at']), archive_instant(entry['downloaded_at']),
            original_received_at=entry['received_at'], published_at=entry['published_at'],
            publication_basis=entry.get('publication_basis'))
        if timing.original_received_at is not None and entry['role'] == 'ARCHIVED_UPDATE':
            timing.available_at()
            eligible += 1
    return staging, audit, evaluation, eligible


def audit_prospective():
    """Read B's completed capture exports offline; never instantiate a collector."""
    from .sources.minnesota import rows
    directory = Path(__file__).parent/'sources/live_evidence'
    for line in (directory/'SHA256SUMS').read_text().splitlines():
        digest, name = line.split(maxsplit=1)
        require(sha256((directory/name).read_bytes()).hexdigest() == digest,
                'Prospective capture hash mismatch')
    watch = json.loads((directory.parent/'live_watchlist.json').read_bytes())
    for market in watch['markets']:
        name = market['event_ticker'].split('-')[0].lower()+'.raw'
        raw = (directory/name).read_bytes()
        require(sha256(raw).hexdigest() == market['raw_sha256'], 'Market snapshot hash mismatch')
        original = next(m for m in json.loads(raw)['markets'] if m['ticker'] == market['ticker'])
        require(all(original[k] == market[k] for k in ('rules_primary', 'rules_secondary')),
                'Market payout text changed')
    receipts = {}
    for manifest in sorted((directory/'prospective').glob('receipts-*.json')):
        for entry in json.loads(manifest.read_bytes()):
            require(sha256((manifest.parent/entry['file']).read_bytes()).hexdigest() == entry['sha256'],
                    'Prospective receipt hash mismatch')
            prior = receipts.get(entry['receipt_id'])
            require(prior is None or prior == entry, 'Conflicting prospective receipt')
            receipts[entry['receipt_id']] = entry
    captures = [r for r in receipts.values() if r['metadata']['status'] == 200 and
                r['url'].endswith(('/ussenatecty.txt', '/Governor.txt'))]
    placeholders = all(all(r[11] == '0' for r in rows(
        (directory/'prospective'/entry['file']).read_bytes())) for entry in captures)
    health = json.loads((directory/'collection-status.json').read_bytes())
    # No party inauguration/sworn-in proposition is promoted to person-winner mapping.
    unsupported = sum(m['settlement_basis'] != 'INDIVIDUAL_WINNER' or
                      not m.get('direct_candidate_person_settlement', False) for m in watch['markets'])
    return dict(successful_result_retrievals=len(captures),
        distinct_result_payloads=len({r['sha256'] for r in captures}),
        all_result_payloads_zero_reporting=placeholders,
        accepted_vote_observations=health['accepted_observations'],
        recorded_collector_running=health['running'], collector_started_by_coordinator=False,
        watchlist_markets=len(watch['markets']), unsupported_person_winner_payouts=unsupported,
        strategy_eligible_markets=0, status='BLOCKED',
        reason='Placeholder results; no reviewed identities/context or individual-person payout mapping')


def audit_certified(output):
    """Explicit evaluator trust configuration; reproduce both pinned REAL labels."""
    from .sources.historical.certified.adapter import build as build_certified, HERE as certified_root
    result = build_certified(Path(output))
    require(result == json.loads((certified_root/'eligibility.json').read_bytes()),
            'Certified label reproduction drift')
    for election in result['elections']:
        for field in ('definition', 'history', 'materialization'):
            name = election[field]+'.json'
            require((Path(output)/'normalized'/name).read_bytes() ==
                    (certified_root/'normalized'/name).read_bytes(), 'Certified normalized artifact drift')
    return result


def synthetic_chain(output, office):
    """All election data/mapping are fictional; real modules and integrity checks."""
    from strategy.forecast_adapter import nominal_input, unix_ns
    from strategy.research import Policy, Portfolio, evaluate

    case = prepare(Path(output), office)
    try:
        at = instant(2026, 11, 4)
        coverage = Coverage(unit_id=case.prior.local_allocation.unit_ids[0], ballot_method='ALL')
        first = case.report(f'{office}-phase2-initial', (40, 30, 0), at, coverage=coverage)
        correction = case.report(f'{office}-phase2-correction', (38, 30, 0), at+timedelta(minutes=1),
            coverage=coverage, sequence=2, semantics='CORRECTION', base=first.observation_id)
        observations = (first, correction)
        ordered, rows = replay_at(case.race, tuple(reversed(observations)), correction.evidence.received_at)
        require(ordered == observations and rows[-1].votes == correction.votes, 'Producer replay mismatch')
        require(replay_at(case.race, observations, at)[0] == (first,), 'Future receipt entered replay')
        state = case.state(ordered, (correction.observation_id,), correction.evidence.received_at,
                           precedence='COUNTY_TOTALS')
        live = forecast(case.prior, state, created_at=state.evidence_cutoff, config=CountingConfig(draws=32))
        for raw in live.artifacts.values():
            case.artifacts.put(raw)
        verify_graph(live.record, case.artifacts)
        require(canonical_json(replay(live.record, live.artifacts).record) == canonical_json(live.record),
                'Forecast replay mismatch')
        final = case.report(f'{office}-phase2-final', (900, 650, 160), at+timedelta(hours=1), status='COMPLETE')
        outcome = materialize_outcome(case.state((*observations, final), (final.observation_id,),
            final.evidence.received_at, complete=True), case.artifacts)
        training = tuple(Outcome(h.race, h.race.election_date.year,
            tuple(c.candidate_id for c in h.race.candidates), h.votes, h.observations[0].evidence)
            for h in case.history)
        pre_score = evaluate_record(case.pre_record, outcome, case.artifacts, training=training)
        counting = run_counting(((live.record, outcome, training),), case.artifacts)
        rules_ref = case.artifacts.put(b'SYNTHETIC individual candidate winner payout; not venue rules')
        mapping_ref = case.artifacts.save(dict(schema='research-payout-mapping-v1',
            race_definition_hash=content_id(case.race), office=office,
            candidate_id=case.race.candidates[0].candidate_id, event='INDIVIDUAL_WINNER',
            rules_sha256=rules_ref.sha256))
        nominal = nominal_input(live.record, case.artifacts, mapping_ref=mapping_ref, rules_ref=rules_ref)
        policy = Policy('phase2-blocked-research-v1', ((case.race.race_id, rules_ref.sha256, office),),
                        '0.03', '50', 10**12, 10**9, 'national', '200')
        decision = evaluate(nominal, None, None, Portfolio(), policy, unix_ns(live.record.created_at))
        require(decision.action.value == 'BLOCKED' and decision.human_approval_required,
                'Unsupported strategy input was not blocked')
        report = dict(schema='phase2-synthetic-chain-v1', origin='SYNTHETIC', office=office,
            integration_code_refs=integration_code(case.artifacts),
            historical_years=[h.race.election_date.year for h in case.history],
            historical_evidence_refs=[ref_dict(case.artifacts.save(h.race)) for h in case.history],
            prior_ref=ref_dict(case.artifacts.save(case.prior)),
            state_ref=ref_dict(case.artifacts.save(state)),
            forecast_ref=ref_dict(case.artifacts.save(live.record)),
            outcome_ref=ref_dict(outcome.materialization), pre_election_score=pre_score,
            counting_report_ref=ref_dict(case.artifacts.save(counting)),
            nominal_probability=str(nominal.yes_nominal),
            mapping_ref=ref_dict(mapping_ref), rules_ref=ref_dict(rules_ref),
            strategy=dict(action=decision.action.value, reasons=list(decision.reasons),
                quality_flags=list(nominal.quality_flags), human_approval_required=True),
            replay_identical=True, authentic_scored_elections=0,
            limitation='Synthetic component verification; no historical skill or profitability claim')
        report['report_ref'] = ref_dict(case.artifacts.save(report))
        return report
    finally:
        case.sources.close()


def run(output, *, synthetic=False):
    output = Path(output)
    store = ArtifactStore(output/'artifacts')
    staging, archive, evaluation, eligible = audit_inputs(output/'historical-staging')
    prospective = audit_prospective()
    certified = audit_certified(output/'certified-labels')
    root = Path(__file__).resolve().parents[1]
    inputs = {str(path.relative_to(root)): ref_dict(store.put(path.read_bytes())) for path in (
        root/'INTEGRATION_MANIFEST.json', HERE/'manifest.json', HERE/'coverage.json',
        root/'forecasting/archives/hawaii/manifest.json',
        root/'forecasting/sources/live_watchlist.json',
        root/'forecasting/sources/live_evidence/SHA256SUMS',
        root/'forecasting/sources/live_evidence/collection-status.json',
        root/'forecasting/sources/historical/certified/review.json',
        root/'forecasting/sources/historical/certified/eligibility.json')}
    report = dict(schema='rainmaker-phase2-readiness-v1', status='BLOCKED',
        input_refs=inputs,
        implementation_ref=ref_dict(store.put(Path(__file__).read_bytes())),
        integration_code_refs=integration_code(store),
        environment=dict(python=sys.version, platform=platform.platform(), pypdf=version('pypdf')),
        authentic_staged_elections=staging['authentic_checked_elections'],
        authentic_election_county_pairs=staging['authentic_election_county_pairs'],
        contract_ready_training_elections=staging['contract_ready_elections'],
        certified_label_eligible_elections=certified['certified_label_eligible_elections'],
        certified_election_county_pairs=certified['certified_election_county_pairs'],
        fitter_axis_compatible_label_elections=certified['current_fitter_axis_compatible_elections'],
        fitted_real_training_examples=certified['historical_fit_examples'],
        certified_labels_ref=ref_dict(store.save(certified)),
        authentic_scored_elections=0,
        prospective_capture=prospective,
        archive=dict(reports=archive['reports'], update_observations=archive['updates'],
            final_comparator_observations=archive['final_comparators'],
            sequence_digest=archive['sha256'], audit_races=len({r['office'] for r in archive['records']}),
            point_in_time_eligible_update_reports=eligible,
            audit_ref=ref_dict(store.save(archive)), evaluation_ref=ref_dict(store.save(evaluation))),
        pre_election='UNAVAILABLE', counting_model_backtest='UNAVAILABLE',
        strategy_performance='UNAVAILABLE', live_dispatch='DISABLED',
        blockers=[
            'A: only MN-2018/CA-2024 Senate labels promoted; other staged contests lack completed certification/identity review',
            'A: MN aggregate write-ins/unresolved eligibility block fitting/scoring; CA alone lacks sufficient comparable histories',
            'A: historically available polls and fundamental vintages unavailable',
            'B: original historical receipts/publication availability unknown; print time is not availability',
            'B: Hawaii reporting-jurisdiction/FIPS partition and roster/rules require independent review',
            'C: sufficient point-in-time fitting histories and independent calibration vintages unavailable; label receipts are 2026',
            'C: probability bounds, county error model and parameter uncertainty not validated',
            'D: authenticated winner-market mapping, executable depth, historical fees/fills/exit history unavailable',
            'B/D: retained watchlist settles party swearing-in/inauguration, not individual-person election winner',
            'D: full historical strategy selection/holdout and joint-outcome inventory replay unimplemented'],
        synthetic_chains=[synthetic_chain(output/office.lower(), office)
                          for office in ('US_SENATE', 'GOVERNOR')] if synthetic else [],
        limits=dict(campaign_gross_usd='200', race_gross_usd='50', max_races=4,
                    every_real_buy_sell_requires_exact_order_human_approval=True))
    report['report_ref'] = ref_dict(store.save(report))
    path = output/'readiness.json'
    raw = json.dumps(report, sort_keys=True, indent=2, allow_nan=False).encode()+b'\n'
    if path.exists():
        require(path.read_bytes() == raw, 'Immutable run differs; choose a new output directory')
    else:
        path.write_bytes(raw)
    return report


def main():
    import argparse
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--output', required=True, type=Path)
    parser.add_argument('--synthetic', action='store_true')
    args = parser.parse_args()
    print(json.dumps(run(args.output, synthetic=args.synthetic), sort_keys=True, indent=2))


if __name__ == '__main__':
    main()
