"""Authentic retained sources; all adversarial changes below are test-only."""
from dataclasses import replace
from datetime import datetime, timezone
import json
from pathlib import Path
import pytest

from forecasting.contracts import canonical_json, from_json, validate_count, EvidenceSelection
from forecasting.history import HistoricalResult, available_history, party_axis
from forecasting.prior import ArtifactStore
from forecasting.evaluation import chronological_training
from forecasting.evaluation_integrity import (
    materialize_historical_outcome, verify_outcome, outcome_available_at, verify_sources)
from forecasting.sources.historical.certified.adapter import (
    CertifiedArchive, decode_ca2024, decode_mn2018, county_registry, table, HERE, build)


@pytest.fixture(scope='module')
def archive():
    return CertifiedArchive()


@pytest.fixture(scope='module')
def cases(archive):
    return {k:archive.history(k) for k in archive.review['elections']}


def stored(archive,key,tmp_path):
    store=ArtifactStore(tmp_path/'artifacts')
    selection=archive.selection(key)
    for e in selection.catalog:
        store.put(archive.raw(e.source_id.removeprefix('official:')))
    return store,selection


def test_real_certified_counties_rosters_and_sums(archive,cases):
    mn=cases['MN-2018-SENATE'];ca=cases['CA-2024-SENATE']
    assert len(mn.observations)==87 and mn.votes==(940437,1566174,66236,23101,931)
    assert len(ca.observations)==58 and ca.votes==(9036252,6312594)
    for h in cases.values():
        assert all(o.certified and o.reporting_status=='COMPLETE' for o in h.observations)
        assert len({o.coverage.unit_id for o in h.observations})==len(h.observations)
        assert all(o.evidence.origin=='REAL' for o in h.observations)
        assert from_json(canonical_json(h.race))==h.race
    assert ca.race.term_end.isoformat()=='2031-01-03'
    assert mn.race.term_end.isoformat()=='2025-01-03'
    assert len({c.candidate_id for h in cases.values() for c in h.race.candidates})==7
    assert party_axis(ca.race)==('DEM','REP')
    with pytest.raises(ValueError,match='candidate continuity'): party_axis(mn.race)


@pytest.mark.parametrize('key',['MN-2018-SENATE','CA-2024-SENATE'])
def test_materialized_real_outcome_reverified(archive,cases,key,tmp_path):
    store,selection=stored(archive,key,tmp_path)
    outcome=materialize_historical_outcome(cases[key],selection,store,official_adapter=archive)
    doc=verify_outcome(outcome,store,official_adapter=CertifiedArchive())
    assert outcome.origin==doc['origin']=='REAL'
    assert outcome_available_at(outcome,doc)==max(e.received_at for e in selection.catalog)
    assert outcome_available_at(outcome,doc).year==2026
    with pytest.raises(ValueError,match='Official outcome adapter unavailable'):
        verify_outcome(outcome,store)
    wrong=replace(outcome,votes=(outcome.votes[0]+1,*outcome.votes[1:]))
    with pytest.raises(ValueError,match='differ'): verify_outcome(wrong,store,official_adapter=archive)


def test_candidate_person_mapping_order_provenance_and_counts_rejected(archive,cases,tmp_path):
    h=cases['CA-2024-SENATE'];o=h.observations[0]
    spec=archive.review['elections']['CA-2024-SENATE'];raw=archive.raw(spec['results'])
    bad=replace(o,votes=(o.votes[0]+1,o.votes[1]-1))
    with pytest.raises(ValueError,match='normalization/provenance'): archive.result(h.race,bad,raw)
    with pytest.raises(ValueError,match='candidate order'):
        validate_count(h.race,replace(o,candidate_ids=tuple(reversed(o.candidate_ids))))
    wrong=replace(h.race,candidates=(replace(h.race.candidates[0],candidate_id='test-only-person'),h.race.candidates[1]))
    with pytest.raises(ValueError,match='person/rule/roster'):
        archive.definition(wrong,archive.raw(spec['rules']),archive.raw(spec['roster']))
    wrong=replace(o,evidence=replace(o.evidence,source_url='https://example.invalid/test'))
    with pytest.raises(ValueError,match='normalization/provenance'): archive.result(h.race,wrong,raw)
    with pytest.raises(ValueError,match='release bytes'):
        archive.result(h.race,o,raw+b'\n')
    with pytest.raises(ValueError,match='Incomplete statewide'):
        HistoricalResult(h.race,h.observations[:-1])


def test_incomplete_or_unavailable_official_evidence_rejected(archive,cases,tmp_path):
    h=cases['CA-2024-SENATE'];store,selection=stored(archive,'CA-2024-SENATE',tmp_path)
    removed=selection.catalog[-1]
    catalog=tuple(e for e in selection.catalog if e!=removed)
    missing=EvidenceSelection(cutoff=selection.cutoff,catalog=catalog,selected_ids=tuple(e.evidence_id for e in catalog))
    with pytest.raises(ValueError): materialize_historical_outcome(h,missing,store,official_adapter=archive)
    support=next(e for e in selection.catalog if e.source_kind=='OTHER')
    (store.root/support.raw_payload.sha256).unlink()
    with pytest.raises(FileNotFoundError): materialize_historical_outcome(h,selection,store,official_adapter=archive)
    names=county_registry('MN',archive.census)
    with pytest.raises(ValueError,match='PDF'): decode_mn2018(b'<html>metadata only</html>',names)
    names=county_registry('CA',archive.census)
    with pytest.raises(ValueError,match='Wrong California election'):
        decode_ca2024(archive.raw('mn-2018-canvass'),names)


def test_partial_duplicate_and_county_total_mismatch():
    names={'a':'id-a','b':'id-b'}
    assert table('a 0 3\nb 1 2\nTOTAL 1 5',2,names)[0]['a']==(0,3)
    for text in ('a 0 3\nTOTAL 0 3','a 0 3\nb 1 2\nTOTAL 2 5',
                 'a 0 3\na 0 3\nb 1 2\nTOTAL 1 5','a 0\nb 1 2\nTOTAL 1 2'):
        with pytest.raises(ValueError): table(text,2,names)


def test_no_backdated_receipts_training_or_feature_leakage(archive,cases,tmp_path):
    h=cases['CA-2024-SENATE'];store,selection=stored(archive,'CA-2024-SENATE',tmp_path)
    o=materialize_historical_outcome(h,selection,store,official_adapter=archive)
    historical=datetime(2024,10,1,tzinfo=timezone.utc)
    assert chronological_training((o,),o,historical)==()
    future=replace(h.race,election_date=h.race.election_date.replace(year=2028),race_id=h.race.race_id.replace('2024','2028'))
    empty=EvidenceSelection(cutoff=historical,catalog=(),selected_ids=())
    assert available_history((h,),future,empty)==()
    assert all(e.published_at is None and e.received_at.year==2026 for e in selection.catalog)
    assert 'official:county-census' in {e.source_id for e in selection.catalog}
    mn_selection=archive.selection('MN-2018-SENATE')
    assert 'official:mn-county-crosswalk' in {e.source_id for e in mn_selection.catalog}


def test_synthetic_and_test_release_cannot_promote(archive,cases,tmp_path):
    h=cases['CA-2024-SENATE'];store,_=stored(archive,'CA-2024-SENATE',tmp_path)
    e=replace(h.observations[0].evidence,origin='SYNTHETIC',quality='SYNTHETIC')
    bad=replace(h.observations[0],evidence=e)
    with pytest.raises(ValueError,match='Mixed source provenance'):
        verify_sources(h.race,(bad,),store,archive)
    with pytest.raises(ValueError,match='PDF'):
        decode_ca2024(b'test results',county_registry('CA',archive.census))


def test_committed_normalized_artifacts_and_report_are_reproducible(tmp_path):
    report=build(tmp_path/'reproduced')
    assert report==json.loads((HERE/'eligibility.json').read_text())
    assert report['certified_label_eligible_elections']==2
    assert report['certified_election_county_pairs']==report['unique_counties']==145
    assert report['current_fitter_axis_compatible_elections']==1
    assert report['historical_fit_examples']==0
    for e in report['elections']:
        for field in ('definition','history','materialization'):
            name=e[field]+'.json'
            assert (HERE/'normalized'/name).read_bytes()==(tmp_path/'reproduced'/'normalized'/name).read_bytes()
