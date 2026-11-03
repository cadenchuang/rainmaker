"""Verified-byte, nominal-only ForecastRecord handoff. Always entry-blocked.

There is no supported probability-bound/calibration authentication adapter yet.
Retaining a mapping document checks exact identities, not market authenticity.
This module cannot supply bounds, certify evidence, or dispatch any order.
All strategy times from this adapter are integer Unix nanoseconds.
"""
from datetime import datetime, timezone
from fractions import Fraction
import json

from forecasting.contracts import ForecastRecord, content_id, require
from forecasting.integration import verify_graph
from .research import Forecast


def unix_ns(at):
    require(at.utcoffset() is not None, 'Aware timestamp required')
    delta = at - datetime(1970, 1, 1, tzinfo=timezone.utc)
    return (delta.days * 86400 + delta.seconds) * 10**9 + delta.microseconds * 1000


def nominal_input(record, store, *, mapping_ref, rules_ref):
    """Read retained mapping and exact forecast bytes, without inventing support.

    Mapping schema research-payout-mapping-v1 binds candidate-vs-field winner,
    race definition, office and rules bytes. Every resulting Forecast has null
    bounds and explicit quality faults, including for REAL-enum forecasts.
    """
    require(type(record) is ForecastRecord, 'Canonical ForecastRecord required')
    record = verify_graph(record, store)
    mapping = json.loads(store.get(mapping_ref))
    store.get(rules_ref)
    require(type(mapping) is dict and set(mapping) == {
        'schema', 'race_definition_hash', 'office', 'candidate_id', 'event', 'rules_sha256'},
        'Unsupported payout mapping fields')
    race = record.prior.race
    require(mapping['schema'] == 'research-payout-mapping-v1' and
            mapping['race_definition_hash'] == content_id(race) and
            mapping['office'] == race.office and
            mapping['event'] == 'INDIVIDUAL_WINNER' and
            mapping['rules_sha256'] == rules_ref.sha256, 'Payout mapping mismatch')
    candidates = race.candidates
    ids = tuple(c.candidate_id for c in candidates)
    require(mapping['candidate_id'] in ids, 'Unknown payout candidate')
    require(all(c.kind == 'NAMED' and c.winner_eligibility == 'ELIGIBLE' and
                c.status == 'ACTIVE' for c in candidates), 'Unresolved payout eligibility')
    require(bool(record.output_draws) and record.quality != 'WITHHELD', 'Forecast withheld')
    require(all(d.shares.count(max(d.shares)) == 1 for d in record.output_draws),
            'Unresolved simulated winner')
    index = ids.index(mapping['candidate_id'])
    p = Fraction(sum(d.shares[index] == max(d.shares) for d in record.output_draws),
                 len(record.output_draws))
    return Forecast(
        forecast_id=content_id(record),
        model_version=','.join(content_id(m) for m in record.models),
        counting_state_id=content_id(record.counting_state) if record.counting_state else '',
        evidence_manifest=content_id(record.run.inputs), race=race.race_id,
        rules=rules_ref.sha256, payout_mapping=mapping_ref.sha256,
        cutoff=unix_ns(record.evidence_cutoff), generated=unix_ns(record.created_at),
        yes_nominal=p, yes_lower=None, yes_upper=None, method='UNAVAILABLE', confidence=None,
        calibration_artifact='', validation_report='', supported_regime='',
        quality_flags=('UNVALIDATED_PROBABILITY_UNCERTAINTY', 'UNAUTHENTICATED_MARKET_MAPPING',
                       'SYNTHETIC_INPUT' if record.origin == 'SYNTHETIC' else 'UNVERIFIED_STATISTICAL_SUPPORT'))
