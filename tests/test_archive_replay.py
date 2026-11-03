"""Real retained archive tests; fabricated transitions are explicitly synthetic."""
from dataclasses import replace
from datetime import datetime, timedelta, timezone, date
from pathlib import Path
import json
import tempfile
import unittest

from forecasting.archive_replay import (ArchiveTiming, audit_archive, hawaii_2022,
    observations, retain_archive, replay_at)
from forecasting.reporting_discrepancy import compare, pooled_uncertainty, ErrorSample
from forecasting.sources.store import SourceStore
from forecasting.contracts import Candidate, ReportingUnit, VoteQuantities
from forecasting.sources.totals import replay
from forecast_fixtures import make_race, evidence

ROOT = Path(__file__).resolve().parents[1]/'forecasting/archives/hawaii'
NOW = datetime(2026,11,3,tzinfo=timezone.utc)


class ArchiveTests(unittest.TestCase):
    def test_actual_archive_hash_and_counts(self):
        result = audit_archive(ROOT)
        self.assertEqual((result['reports'],result['updates'],result['final_comparators']), (20,30,10))
        self.assertEqual(result, audit_archive(ROOT))
        self.assertEqual(result['sha256'], json.loads((ROOT/'replay-summary.json').read_text())['sha256'])

    def test_timing_refuses_retrospective_backdating(self):
        t = ArchiveTiming(NOW,NOW,estimated_publication_at=NOW-timedelta(days=100),publication_basis='report print time')
        with self.assertRaises(ValueError): t.available_at()
        with self.assertRaises(ValueError): t.available_at('ESTIMATED')
        self.assertEqual(t.available_at('DOWNLOAD'),NOW)
        with self.assertRaises(ValueError): ArchiveTiming(NOW,NOW-timedelta(seconds=1))

    def test_retain_immutable_and_checksum(self):
        e = json.loads((ROOT/'manifest.json').read_text())[0]; raw=(ROOT/e['file']).read_bytes()
        with tempfile.TemporaryDirectory() as d:
            store=SourceStore(Path(d)/'archive.db')
            rid=retain_archive(store,e,raw,ingested_at=datetime(2027,1,1,tzinfo=timezone.utc))
            env=store.candidate_envelope(rid)
            self.assertEqual(env.received_at,datetime.fromisoformat(e['downloaded_at']))
            self.assertEqual(store.raw(env.raw_payload),raw)
            with self.assertRaises(ValueError): retain_archive(store,e,raw+b'x',ingested_at=NOW)
            with self.assertRaises(Exception): store.db.execute('DELETE FROM source_blobs')
            store.close()

    def race_and_map(self, report):
        r=make_race(report.office)
        race=replace(r, race_id=f'US:HI:2022-11-08:{report.office}:{r.seat}:REGULAR',state='HI',
            election_date=date(2022,11,8),election_timezone='Pacific/Honolulu',
            candidates=tuple(Candidate(candidate_id=f'test:{i}',name=label,party='TEST',winner_eligibility='ELIGIBLE') for i,label in enumerate(report.candidates)),
            reporting_units=(ReportingUnit(unit_id='US:HI',state='HI',level='STATE'),),county_partition_complete=False)
        return race,dict(zip(report.candidates,(c.candidate_id for c in race.candidates)))

    def test_contract_handoff_and_no_future_receipt(self):
        # Race definition evidence is synthetic; genuine reports do not make it a real forecast.
        reports=[hawaii_2022((ROOT/f'2022-run-{n}.pdf').read_bytes())[0] for n in [1,2,4]]
        race,mapping=self.race_and_map(reports[0]); history=[]
        for i,report in enumerate(reports):
            env=evidence(f'archived-test-{i}','OFFICIAL_RESULTS',10+i,at=NOW+timedelta(seconds=i))
            history.extend(observations(race,[report],env,mapping))
        ordered,rows=replay_at(race,tuple(reversed(history)),NOW)
        self.assertEqual(len(ordered),1)
        self.assertEqual(rows[0].votes,reports[0].votes)
        self.assertEqual(replay_at(race,history,NOW-timedelta(seconds=1)),((),()))
        self.assertEqual(replay(race,history),replay(race,tuple(reversed(history))))
        missing=dict(mapping);missing.pop(next(iter(missing)))
        with self.assertRaises(KeyError): observations(race,[reports[0]],history[0].evidence,missing)

    def test_synthetic_increment_correction_and_decrease(self):
        report=hawaii_2022((ROOT/'2022-run-1.pdf').read_bytes())[0]
        race,mapping=self.race_and_map(report)
        first=observations(race,[report],evidence('first','OFFICIAL_RESULTS',10),mapping)[0]
        def next_obs(name,votes,semantics):
            return replace(first,observation_id=name,votes=votes,quantities=VoteQuantities(),
                evidence=evidence(name,'OFFICIAL_RESULTS',11,at=NOW+timedelta(seconds=1)),
                source_sequence=first.source_sequence+1,semantics=semantics,
                base_observation_id=first.observation_id if semantics!='CUMULATIVE' else None)
        inc=next_obs('inc',(1,)*5,'INCREMENTAL')
        self.assertEqual(replay(race,[first,inc])[1][-1].votes,tuple(v+1 for v in first.votes))
        lower=tuple(v-1 for v in first.votes)
        with self.assertRaises(ValueError): replay(race,[first,next_obs('bad',lower,'CUMULATIVE')])
        self.assertEqual(replay(race,[first,next_obs('fix',lower,'CORRECTION')])[1][-1].votes,lower)

    def test_certified_comparators_and_missing_candidate_semantics(self):
        from forecasting.archives.evaluate_hawaii import evaluate
        evaluated=evaluate(ROOT)
        self.assertEqual(len(evaluated['comparisons']),30)
        self.assertTrue(all(not any(r['candidate_differences']) for r in evaluated['final_consistency']))
        report=hawaii_2022((ROOT/'2022-run-1.pdf').read_bytes())[0]
        race,mapping=self.race_and_map(report)
        partial=replace(report,candidates=report.candidates[:-1],votes=report.votes[:-1])
        obs=observations(race,[partial],evidence('missing','OFFICIAL_RESULTS',10),mapping)[0]
        self.assertIsNone(obs.votes[-1])
        self.assertEqual(json.loads(json.dumps(evaluated)),json.loads((ROOT/'evaluation.json').read_text()))

    def test_final_difference_is_not_automatically_error(self):
        m=compare((100,50),(200,150),statewide_scale=100000)
        self.assertEqual(m['downward_revision_lower_bound'],0)
        self.assertIsNone(m['confirmed_revision_absolute']);self.assertFalse(m['quality_event'])
        m=compare((100,50),(80,70),statewide_scale=100000)
        self.assertTrue(m['quality_event']);self.assertEqual(m['margin_change_votes'],-40)

    def test_pooling_excludes_future_labels_and_keeps_sparse_uncertainty(self):
        self.assertEqual(pooled_uncertainty([],cutoff=NOW,county='a',period='2022',stage='early')['status'],'INSUFFICIENT_DATA')
        sample=ErrorSample('b','2020','early',NOW,.01,True)
        result=pooled_uncertainty([sample,replace(sample,available_at=NOW+timedelta(days=1),margin_error_rate=.9)],cutoff=NOW,county='a',period='2022',stage='early')
        self.assertEqual(result['n'],0);self.assertEqual(result['pooled_n'],1);self.assertGreater(result['sd'],0)

if __name__=='__main__':unittest.main()
