"""Versioned research orchestration; never promotes forecast/model eligibility.

Adapters return existing evidence-bound records. Unknown estimator lineage continues
 to fail in evaluation_integrity; research transformations are report-only.
"""
from dataclasses import dataclass, asdict
from datetime import date
import math
import random
from pathlib import Path

from .contracts import require, content_id
from .evaluation import (EvaluationUnavailable, cutoff_for, chronological_training,
                         quantile, score)
from .evaluation_integrity import verify_outcome, outcome_available_at, fitted_membership
from .integration import evaluate_record

START = date(2015, 1, 1)


@dataclass(frozen=True)
class Design:
    fit: tuple[int, ...]
    tune: tuple[int, ...]
    calibrate: tuple[int, ...]
    test: tuple[int, ...]
    seed: int = 41
    bootstrap: int = 500
    probability_floor: float = 0.02

    def __post_init__(self):
        phases = (self.fit, self.tune, self.calibrate, self.test)
        require(all(p and tuple(sorted(set(p))) == p for p in phases), 'Ordered nonempty cycles required')
        require(all(type(y) is int and y >= 2015 for p in phases for y in p), 'History starts in 2015')
        require(all(max(a) < min(b) for a, b in zip(phases, phases[1:])), 'Disjoint chronological phases required')
        require(type(self.bootstrap) is int and self.bootstrap >= 100 and type(self.seed) is int,
                'Invalid bootstrap specification')
        require(0 < self.probability_floor < .5, 'Invalid conservative probability floor')


def probability_metrics(p, y):
    q = min(1-1e-15, max(1e-15, p))
    return {'brier': (p-y)**2, 'log_loss': -y*math.log(q)-(1-y)*math.log1p(-q)}


def cluster_summary(rows, *, seed=41, replicates=500):
    """Equal election weight, then resample whole cycles including all races.

    Horizons/stages should be grouped by the caller. Sparse cycles provide no
    defensible bootstrap uncertainty; return null intervals instead.
    """
    races = sorted({r['race_id'] for r in rows})
    cycles = sorted({r['cycle'] for r in rows})
    keys = ('brier', 'log_loss', 'margin_absolute_error', 'covered', 'interval_width')
    def average(sample, key):
        return sum(sum(r[key] for r in sample if r['race_id'] == race)/
                   sum(r['race_id'] == race for r in sample) for race in
                   sorted({r['race_id'] for r in sample}))/len({r['race_id'] for r in sample})
    metrics = {k: average(rows, k) for k in keys} if rows else None
    intervals = None
    if len(cycles) >= 4:
        rng = random.Random(seed)
        samples = {k: [] for k in keys}
        for _ in range(replicates):
            # Relabel sampled clusters so repeated draws retain their multiplicity.
            sample = [dict(r, race_id=f'{i}:{r["race_id"]}')
                      for i, cycle in enumerate(rng.choices(cycles, k=len(cycles)))
                      for r in rows if r['cycle'] == cycle]
            for k in keys:
                samples[k].append(average(sample, k))
        intervals = {k: [quantile(v, .025), quantile(v, .975)] for k, v in samples.items()}
    bins = []
    for b in range(5):
        subset = [r for r in rows if min(4, int(r['probability']*5)) == b]
        ids = {r['race_id'] for r in subset}
        bins.append(dict(lower=b/5, upper=(b+1)/5, snapshots=len(subset), elections=len(ids),
            mean_probability=average(subset, 'probability') if subset else None,
            observed_frequency=average(subset, 'observed') if subset else None))
    return dict(snapshots=len(rows), elections=len(races), cycles=len(cycles), metrics=metrics,
                cycle_bootstrap_95=intervals, calibration=bins,
                calibration_status='INSUFFICIENT_CYCLES' if len(cycles) < 4 else 'EXPLORATORY',
                weighting='equal elections; whole-cycle bootstrap; snapshots are dependent')


def artifact_predictor(records):
    """Frozen vintage adapter. Membership comes from immutable fitted artifacts."""
    index = {}
    for record in records:
        key = (record.prior.race.race_id, record.evidence_cutoff)
        require(key not in index, 'Duplicate forecast vintage')
        index[key] = record
    def predict(training, race, cutoff, configuration):
        try:
            return index[race.race_id, cutoff]
        except KeyError:
            raise EvaluationUnavailable('No retained point-in-time forecast vintage')
    return predict


def run_pre_election(outcomes, candidates, design, store, *, official_adapter=None):
    """candidate: {id: (JSON configuration, predict(training,race,cutoff,config))}.

    Fits use only the fixed fitting cycles. Tune, calibration and final cycles
    never enter fitting membership, including local allocation/feature history.
    Candidate comparisons require identical eligible race/horizon coverage.
    """
    require(len({o.race.race_id for o in outcomes}) == len(outcomes), 'Duplicate outcome')
    require(all(o.race.election_date >= START for o in outcomes), 'Pre-2015 outcome')
    availability = {o.race.race_id: outcome_available_at(o, verify_outcome(o, store,
        official_adapter=official_adapter)) for o in outcomes}
    report = dict(schema='rainmaker-research-v1', design=asdict(design), attempts=[],
                  exclusions=[], scorecards={}, authentic_scored_elections=0,
                  status='UNAVAILABLE', selected=None)
    report['study_origin'] = 'SYNTHETIC' if any(o.origin == 'SYNTHETIC' for o in outcomes) else 'REAL'
    report['implementation'] = store.put(Path(__file__).read_bytes()).sha256
    report['dataset'] = sorted(o.materialization.sha256 for o in outcomes)
    # Persist the complete search space before any validation outcome is scored.
    report['search_space'] = store.save({k: v[0] for k, v in sorted(candidates.items())}).sha256
    def phase(candidate, cycles):
        configuration, predict = candidates[candidate]
        rows = []
        for target in sorted(outcomes, key=lambda o: (o.cycle, o.race.race_id)):
            if target.cycle not in cycles:
                continue
            for days in (30, 7, 1):
                cutoff = cutoff_for(target.race, days)
                training = tuple(o for o in chronological_training(outcomes, target, cutoff,
                    availability=availability) if o.cycle in design.fit and o.race.office == target.race.office)
                try:
                    record = predict(training, target.race, cutoff, configuration)
                    require(record.counting_state is None and record.evidence_cutoff == cutoff,
                            'Pre-election research requires the exact requested horizon')
                    actual = fitted_membership(record, store, official_adapter=official_adapter)
                    allowed = {o.race.race_id for o in training}
                    require(all(h.race.race_id in allowed and h.race.election_date >= START
                                for h in actual), 'Fitting consumes non-fit cycle or pre-2015 history')
                    used = tuple(o for o in training if o.race.race_id in {h.race.race_id for h in actual})
                    row = evaluate_record(record, target, store, training=used, official_adapter=official_adapter)
                except EvaluationUnavailable as exc:
                    report['exclusions'].append(dict(candidate=candidate, race_id=target.race.race_id,
                        days=days, reason=str(exc)))
                    continue
                if report['study_origin'] == 'SYNTHETIC':
                    row['origin'] = 'SYNTHETIC'
                rows.append(dict(row, days=days, cycle=target.cycle, office=target.race.office))
        return rows
    validation = {}
    for candidate in sorted(candidates):
        rows = phase(candidate, design.tune)
        validation[candidate] = rows
        report['attempts'].append(dict(candidate=candidate, configuration=candidates[candidate][0],
            rows=rows, summary=cluster_summary(rows, seed=design.seed, replicates=design.bootstrap)))
    coverage = [{(r['race_id'], r['days']) for r in rows} for rows in validation.values()]
    if not coverage or not coverage[0] or any(c != coverage[0] for c in coverage):
        report['reason'] = 'No common complete validation coverage; selection withheld'
        return report
    selected = min(validation, key=lambda k: (cluster_summary(validation[k])['metrics']['brier'], k))
    if any(r['origin'] == 'SYNTHETIC' for rs in validation.values() for r in rs):
        report['study_origin'] = 'SYNTHETIC'
    calibration = phase(selected, design.calibrate)
    if not calibration:
        report['reason'] = 'No independent calibration vintages; final test untouched'
        return report
    if any(r['origin'] == 'SYNTHETIC' for r in calibration):
        report['study_origin'] = 'SYNTHETIC'
    # Equal election weight when estimating shrinkage toward 0.5.
    counts = {r['race_id']: sum(x['race_id'] == r['race_id'] for x in calibration) for r in calibration}
    numerator = sum((r['probability']-.5)*(r['observed']-.5)/counts[r['race_id']] for r in calibration)
    denominator = sum((r['probability']-.5)**2/counts[r['race_id']] for r in calibration)
    weight = max(0., min(1., numerator/denominator)) if denominator else 0.
    lock = dict(selected=selected, configuration=candidates[selected][0], shrink_weight=weight,
                calibration_rows=calibration, attempts=report['attempts'], dataset=report['dataset'],
                implementation=report['implementation'],
                search_space=report['search_space'], design=asdict(design))
    report['selection_lock'] = store.save(lock).sha256
    report['selected'] = selected
    rows = phase(selected, design.test)  # first access to final prediction/score path
    if any(r['origin'] == 'SYNTHETIC' for r in rows):
        report['study_origin'] = 'SYNTHETIC'
    if report['study_origin'] == 'SYNTHETIC':
        for row in rows:
            row['origin'] = 'SYNTHETIC'
    for row in rows:
        p = .5 + weight*(row['probability']-.5)
        row['raw_probability'] = row['probability']
        row['raw_scores'] = probability_metrics(row['probability'], row['observed'])
        row['probability'] = p
        row.update(probability_metrics(p, row['observed']))
        bounded = min(1-design.probability_floor, max(design.probability_floor, p))
        row['conservative_probability'] = bounded
        row['conservative_scores'] = probability_metrics(bounded, row['observed'])
    report['rows'] = rows
    for origin in ('REAL', 'SYNTHETIC'):
        for office in ('US_SENATE', 'GOVERNOR'):
            for days in (30, 7, 1):
                subset = [r for r in rows if r['origin'] == origin and r['office'] == office and r['days'] == days]
                report['scorecards'][f'{origin}/{office}/{days}'] = cluster_summary(subset,
                    seed=design.seed, replicates=design.bootstrap)
    report['probability_experiments'] = {}
    for variant in ('raw', 'conservative'):
        variant_rows = [dict(r, probability=r[f'{variant}_probability'], **r[f'{variant}_scores']) for r in rows]
        report['probability_experiments'][variant] = cluster_summary(variant_rows,
            seed=design.seed, replicates=design.bootstrap)
    report['authentic_scored_elections'] = len({r['race_id'] for r in rows if r['origin'] == 'REAL'})
    report['status'] = 'EXPLORATORY' if report['authentic_scored_elections'] else 'UNVALIDATED'
    report['limitations'] = [
        'Probability clipping is a conservative experiment, not a confidence bound.',
        'Margin intervals describe predictive vote margins, not uncertainty about win probability.',
        'Cycle bootstrap describes sampling variability; few cycles cannot establish calibration.',
        'Counting noise, misspecification and parameter uncertainty are not separately identified by these scores.',
        'Polling-only and combined estimators require independently reviewed lineage adapters; unsupported methods fail closed.']
    return report


def run_counting(cases, store, *, official_adapter=None, seed=41, bootstrap=500):
    """Agent B handoff: iterable of (frozen live record, final Outcome, training).

    Records contain only observations received by their cutoff. Completeness is
    computed after scoring using final totals and is never passed to an estimator.
    County diagnostics require future county labels: statewide totals alone cannot
    validate a county error distribution or remaining-vote uncertainty model.
    """
    rows = []
    seen = set()
    for record, outcome, training in cases:
        require(record.counting_state is not None, 'Live counting state required')
        require(outcome.race.election_date >= START, 'Pre-2015 outcome')
        require(content_id(record) not in seen, 'Duplicate counting snapshot')
        seen.add(content_id(record))
        actual = fitted_membership(record, store, official_adapter=official_adapter)
        require(all(h.race.election_date >= START for h in actual), 'Pre-2015 fitting history')
        row = evaluate_record(record, outcome, store, training=training, official_adapter=official_adapter)
        state = record.counting_state
        # Only exhaustive known vectors support a measured counted-vote subtotal.
        # Partial vectors/unknown method extent cannot silently become zeros.
        active = state.materialized_counts.rows
        known = all(all(v is not None for v in r.votes) and r.coverage.method_status != 'UNKNOWN'
                    for r in active)
        counted = sum(sum(r.votes) for r in active) if known else None
        total = sum(outcome.votes)
        completeness = counted/total if counted is not None else None
        stage = ('UNKNOWN' if completeness is None else
                 'CORRECTION_ABOVE_FINAL' if completeness > 1 else
                 str(min(4, int(completeness*5))))
        prior_scores = score(type('FrozenPriorView', (), {
            'prior': record.prior, 'output_draws': record.prior.draws})(), outcome,
            outcome.candidate_ids[:2], store=store, official_adapter=official_adapter)
        row.update(race_id=outcome.race.race_id, cycle=outcome.cycle, office=outcome.race.office,
                   stage=stage, retrospective_completeness=completeness,
                   frozen_prior_scores=prior_scores,
                   brier_improvement=prior_scores['brier']-row['brier'],
                   remaining_votes_actual=total-counted if counted is not None else None,
                   remaining_votes_mean=(sum(d.total_valid_votes for d in record.output_draws)/
                       len(record.output_draws)-counted) if counted is not None else None)
        if counted is not None:
            row['remaining_votes_absolute_error'] = abs(row['remaining_votes_mean']-row['remaining_votes_actual'])
            remaining = [d.total_valid_votes-counted for d in record.output_draws]
            low, high = quantile(remaining, .05), quantile(remaining, .95)
            row['remaining_votes_interval_90'] = [low, high]
            row['remaining_votes_covered'] = int(low <= total-counted <= high)
        rows.append(row)
    groups = {}
    for origin in ('REAL', 'SYNTHETIC'):
        for office in ('US_SENATE', 'GOVERNOR'):
            for stage in ('0', '1', '2', '3', '4', 'UNKNOWN', 'CORRECTION_ABOVE_FINAL'):
                subset = [r for r in rows if (r['origin'], r['office'], r['stage']) == (origin, office, stage)]
                groups[f'{origin}/{office}/{stage}'] = cluster_summary(subset, seed=seed, replicates=bootstrap)
    n = len({r['race_id'] for r in rows if r['origin'] == 'REAL'})
    return dict(schema='rainmaker-counting-research-v1', rows=rows, scorecards=groups,
        authentic_scored_elections=n, status='EXPLORATORY' if n else 'UNAVAILABLE',
        county_error_distribution=None,
        uncertainty_components=dict(counting='Predictive simulation only; not independently calibrated',
            misspecification='Not identified without authentic county residual archives',
            parameter_estimation='Not represented by existing fixed-parameter simulator'),
        limitations=['Completeness bins use final-known valid contest votes only after prediction.',
            'Corrections can put counted totals above final totals; these are reported separately.',
            'Snapshots share an election; cycle errors share a bootstrap cluster.',
            'No county labels supplied; county error distributions cannot be estimated.'])


def persist_report(report, store):
    """CAS-backed versioned report; caller retains returned reference."""
    return store.save(report)


def main():
    import argparse
    import json
    parser = argparse.ArgumentParser(description='Fail-closed Rainmaker research readiness report')
    parser.add_argument('--output', required=True)
    args = parser.parse_args()
    # No default data downloads, invented histories or inferred receipt timestamps.
    report = dict(schema='rainmaker-research-readiness-v1', status='UNAVAILABLE',
        authentic_scored_elections=0, best_supported_method=None,
        pre_election='No authenticated point-in-time dataset configured',
        live_counting='No authentic time-sequenced county archive configured',
        requirements=['Explicit Design with separate whole-cycle phases',
            'Official outcome adapter and retained artifact store',
            'Pre-registered candidate configurations and point-in-time predictors',
            'Agent A/B evidence-bound inputs; fixtures do not validate accuracy'])
    Path(args.output).write_text(json.dumps(report, sort_keys=True, indent=2)+'\n')


if __name__ == '__main__':
    main()
