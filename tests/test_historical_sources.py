"""Real retained-byte checks plus explicitly mutated negative test inputs."""
from datetime import datetime, timezone
import json
import pytest
from forecasting.sources.historical.pipeline import (
    HERE, EVENTS, read_raw, parse, normalize_pair, build, available_feature)
from forecasting.sources.minnesota import county_crosswalk


def retained(key):
    root = HERE/'evidence'
    matches = [json.loads(p.read_text()) for p in root.glob('*.receipt.json')]
    r = max((r for r in matches if r['key'] == key), key=lambda r:r['retrieved_at'])
    return read_raw(root, r)


def counties():
    p = HERE.parent/'evidence'
    return county_crosswalk((p/'mn-counties.raw').read_bytes(), (p/'census-counties.raw').read_bytes())


def pair():
    return [retained('2024-11-05:US_SENATE:'+s) for s in ('state','county')]


def test_real_2024_candidate_totals_and_county_sums():
    result = normalize_pair(*pair(), 'US_SENATE', counties())
    assert len(result['counties']) == 87
    assert result['valid_contest_votes'] == 3189323
    assert {c['name']:c['votes'] for c in result['ballot_lines']} == {
        'Amy Klobuchar':1792441, 'Royce White':1291712,
        'Rebecca Whiting':55215, 'Joyce Lynne Lacey':46377, 'WRITE-IN':3578}
    # Source order cannot change canonical ballot-line axis or its vote vectors.
    state, local = pair()
    shuffled = b'\r\n'.join(reversed(local.splitlines()))
    assert normalize_pair(state, shuffled, 'US_SENATE', counties()) == result


def test_missing_duplicate_partial_wrong_race_and_sums_rejected():
    state, local = pair()
    mutations = [local+b'\r\n'+local.splitlines()[0],
                 b'\r\n'.join(local.splitlines()[1:]),
                 local.replace(b';51;51;', b';50;51;',1),
                 local.replace(b';0102;U.S. Senator;',b';0102;President;',1),
                 local.replace(b';151;1.47;',b';152;1.47;',1),
                 local.replace(b'Rebecca Whiting',b'TEST candidate',1),
                 local.replace(b';151;1.47;',b';;1.47;',1)]
    for bad in mutations:
        with pytest.raises(ValueError):
            normalize_pair(state,bad,'US_SENATE',counties())


def test_special_not_conflated_with_regular():
    r = parse(retained('2018-11-06:US_SENATE:state'),'US_SENATE',county=False)['']
    assert r['total'] == 2596879
    assert all('Tina Smith' != c[1] for c in r['lines'])


def test_checksum_and_latest_revision_no_fallback(tmp_path):
    root = tmp_path/'raw'; root.mkdir()
    raw = b'incompatible revision'
    from hashlib import sha256
    receipt = dict(key='2024-11-05:US_SENATE:state',retrieved_at='2026-11-03T00:00:00+00:00',
        raw_file='raw',sha256=sha256(raw).hexdigest(),url='https://example.invalid',final_url='https://example.invalid')
    (root/'raw').write_bytes(raw)
    (root/'new.receipt.json').write_text(json.dumps(receipt))
    report = build(root,tmp_path/'report.json')
    assert report['authentic_checked_elections'] == 0
    (root/'raw').write_bytes(b'corrupt')
    with pytest.raises(ValueError,match='checksum'):
        read_raw(root,receipt)


def test_historical_availability_and_floor():
    def t(y): return datetime(y,1,1,tzinfo=timezone.utc)
    assert available_feature(t(2015),t(2016),t(2017),t(2018))
    for times in [(t(2014),t(2016),t(2017),t(2018)),
                  (t(2015),None,t(2017),t(2018)),
                  (t(2015),t(2016),t(2026),t(2024))]:
        with pytest.raises(ValueError): available_feature(*times)


def test_real_coverage_reproducible(tmp_path):
    result=build(HERE/'evidence',tmp_path/'coverage.json')
    assert result == json.loads((HERE/'coverage.json').read_text())
    assert result['contract_ready_elections'] == 0
    assert result['certified_elections'] == 0


def test_html_poll_archive_is_rejected_even_on_http_200():
    from forecasting.sources.historical.pipeline import validate_poll_archive
    with pytest.raises(ValueError, match='HTML'):
        validate_poll_archive(b'\n<!doctype html><html>news</html>')


def test_pre2015_history_rejected():
    from dataclasses import replace
    from datetime import date
    from forecasting.history import HistoricalResult
    from forecast_fixtures import make_race
    race=make_race()
    old=replace(race,election_date=date(2014,11,3),race_id=race.race_id.replace('2026','2014'))
    with pytest.raises(ValueError,match='before 2015'):
        HistoricalResult(old,())


def test_bls_current_vintage_retained_without_backdating():
    from forecasting.sources.historical.pipeline import normalize_bls
    rows=normalize_bls(retained('bls-unemployment'))
    assert len(rows)==120
    assert rows[0]['observed_at']=='2015-01-01'
    assert rows[-1]['observed_at']=='2024-12-01'
    assert all(r['historical_available_at'] is None and not r['research_eligible'] for r in rows)


def test_manifest_binds_original_bytes_and_report():
    from hashlib import sha256
    manifest=json.loads((HERE/'manifest.json').read_text())
    assert manifest['adapter_sha256']==sha256((HERE/'pipeline.py').read_bytes()).hexdigest()
    assert manifest['report_sha256']==sha256((HERE/'coverage.json').read_bytes()).hexdigest()
    for section in ('receipts','raw_files'):
        for item in manifest[section]:
            assert sha256((HERE/'evidence'/item['file']).read_bytes()).hexdigest()==item['sha256']


def test_failed_latest_receipt_does_not_revive_valid_previous(tmp_path):
    import shutil
    root=tmp_path/'evidence'
    shutil.copytree(HERE/'evidence',root)
    failed=dict(schema_version=1,key='2024-11-05:US_SENATE:county',
                retrieved_at='2026-11-04T00:00:00+00:00',error='test-only failure')
    (root/'failure.receipt.json').write_text(json.dumps(failed))
    result=build(root,tmp_path/'coverage.json')
    assert result['authentic_checked_elections']==4
    assert any(e['event']=='2024-11-05:US_SENATE' for e in result['missing'])
