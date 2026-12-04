"""Invented transport responses test prospective collection; no network or credentials."""
from dataclasses import replace
from datetime import datetime, timezone, timedelta
import json
from pathlib import Path
import tempfile
from unittest.mock import Mock

import pytest

from forecasting.sources.live import Collector, classify_mn, ENDPOINTS, status, load_identities
from forecasting.sources.store import SourceStore
from forecasting.sources import minnesota as mn
from test_official_sources import mn_fixture

AT=datetime(2026,11,3,21,tzinfo=timezone.utc)
CTX=b'Unofficial Results November 3, 2026'


def transport(raw, context=CTX, status_code=200):
    count=0
    def get(url,timeout):
        nonlocal count
        count+=1
        body=context if url==mn.INDEX_URL else raw
        return status_code,{'Last-Modified':'Tue, 03 Nov 2026 20:00:00 GMT'},body,AT+timedelta(seconds=count),None
    return get


def real_test_map():
    # Fabricated evidence for unit testing only, not installed by the CLI.
    race,mapping,raw,_=mn_fixture()
    race=replace(race,definition_evidence=replace(race.definition_evidence,origin='REAL',quality='VERIFIED_OFFICIAL'),
                 rules_evidence=replace(race.rules_evidence,origin='REAL',quality='VERIFIED_OFFICIAL'))
    return replace(mapping,race=race),raw


def latest(store,url):
    return store.db.execute('SELECT state,details FROM collector_events WHERE url=? ORDER BY ordinal DESC LIMIT 1',(url,)).fetchone()


def test_test_placeholder_partial_invalid_and_missing():
    _,_,raw,_=mn_fixture()
    assert classify_mn(raw,b'Test Results November 3, 2026','0102')[0]=='TEST_RESULTS'
    assert classify_mn(raw,CTX,'0102')[0]=='LIVE_UNVERIFIED_IDENTITIES'
    assert classify_mn(b'bad',CTX,'0102')[0]=='INVALID'
    assert classify_mn(raw,CTX,'0331')[0]=='UNAVAILABLE'
    assert classify_mn(raw,b'','0102')[0]=='UNVERIFIED_CONTEXT'
    zero=raw.replace(b';P;1;2;',b';P;0;2;')
    assert classify_mn(zero,CTX,'0102')[0]=='INVALID'
    for v in [4,3,2]:zero=zero.replace(f';{v};0;9'.encode(),b';0;0;0')
    assert classify_mn(zero,CTX,'0102')[0]=='ZERO_REPORTING_PLACEHOLDERS'


def test_no_reviewed_map_never_accepts_and_restart_retains_receipts(tmp_path):
    _,_,raw,_=mn_fixture();path=tmp_path/'live.sqlite'
    for _ in range(2):
        store=SourceStore(path);collector=Collector(store,transport=transport(raw));collector.cycle()
        assert not store.artifacts('observation')
        store.close()
    info=status(path)
    assert info['accepted_observations']==0 and info['receipts']==6
    store=SourceStore(path)
    assert json.loads(latest(store,ENDPOINTS[0][0])[1])['duplicate']
    with pytest.raises(Exception):store.db.execute('DELETE FROM collector_events')
    store.close()


def test_403_persists_across_restart_and_no_bypass(tmp_path):
    path=tmp_path/'live.sqlite';url=ENDPOINTS[0][0]
    blocked=Mock(return_value=(403,{},b'access denied',AT,None))
    store=SourceStore(path);c=Collector(store,transport=blocked);assert c.fetch(url) is None
    assert blocked.call_count==1;store.close()
    store=SourceStore(path);blocked.reset_mock();c=Collector(store,transport=blocked)
    assert c.fetch(url) is None;blocked.assert_not_called()
    assert store.db.execute('SELECT COUNT(*) FROM source_receipts').fetchone()[0]==1;store.close()


def test_timeout_retry_limit_and_429_delay(tmp_path):
    store=SourceStore(tmp_path/'live.sqlite')
    get=Mock(return_value=(None,{},b'partial',AT,'TimeoutError'))
    stop=Mock();stop.is_set.return_value=False;stop.wait.return_value=False
    c=Collector(store,retries=2,transport=get,stop=stop)
    assert c.fetch(ENDPOINTS[0][0]) is None and get.call_count==3
    assert store.db.execute('SELECT COUNT(*) FROM source_receipts').fetchone()[0]==3
    get.return_value=(429,{'Retry-After':'100'},b'limit',AT,None);get.reset_mock()
    assert c.fetch(ENDPOINTS[0][0]) is None and get.call_count==1
    store.close()


def test_robots_denial_and_redirect_challenge(tmp_path):
    store=SourceStore(tmp_path/'live.sqlite')
    c=Collector(store,transport=Mock(return_value=(200,{},b'User-agent: *\nDisallow: /',AT,None)))
    assert not c.policy(ENDPOINTS[0][0]);assert c.blocked(ENDPOINTS[0][0])
    store.close()
    store=SourceStore(tmp_path/'other.sqlite')
    get=Mock(return_value=(302,{'Location':'https://challenge.example/'},b'',AT,None))
    c=Collector(store,transport=get)
    assert not c.policy(mn.INDEX_URL);assert get.call_count==1;assert c.blocked(mn.INDEX_URL)
    store.close()


def test_acceptance_duplicate_restart_and_missing_candidate(tmp_path):
    mapping,raw=real_test_map();path=tmp_path/'live.sqlite'
    for _ in range(2):
        store=SourceStore(path);c=Collector(store,transport=transport(raw),identities=(mapping,));c.cycle();store.close()
    assert status(path)['accepted_observations']==1
    store=SourceStore(path)
    assert latest(store,ENDPOINTS[0][0])[0]=='DUPLICATE_ACCEPTED_EDITION'
    assert store.artifacts('observation')[0].votes==(4,3,2)
    store.close()
    store=SourceStore(tmp_path/'partial.sqlite');c=Collector(store,transport=transport(b'\n'.join(raw.splitlines()[:2])),identities=(mapping,));c.cycle()
    assert store.artifacts('observation')[0].votes==(4,3,None);store.close()


def test_unprocessed_download_does_not_suppress_acceptance_after_crash(tmp_path):
    mapping,raw=real_test_map();store=SourceStore(tmp_path/'live.sqlite')
    c=Collector(store,transport=transport(raw),identities=(mapping,))
    c.fetch(ENDPOINTS[0][0]) # crash after retention, before normalization
    c.cycle();assert len(store.artifacts('observation'))==1;store.close()


def test_decrease_quarantined_no_automatic_correction(tmp_path):
    mapping,raw=real_test_map();store=SourceStore(tmp_path/'live.sqlite')
    c=Collector(store,transport=transport(raw),identities=(mapping,));c.cycle()
    lower=raw.replace(b';4;0;9',b';3;0;8').replace(b';0;9',b';0;8')
    get=transport(lower)
    def later(url,timeout):
        code,h,b,at,e=get(url,timeout);h['Last-Modified']='Tue, 03 Nov 2026 20:01:00 GMT'
        return code,h,b,at+timedelta(minutes=1),e
    c.transport=later;c.cycle()
    assert latest(store,ENDPOINTS[0][0])[0]=='QUARANTINED'
    assert len(store.artifacts('observation'))==1
    assert any(e.quality=='REJECTED' for e in store.artifacts('evidence') if e.source_url==ENDPOINTS[0][0])
    store.close()


def test_bounds_and_synthetic_definition_refused(tmp_path):
    store=SourceStore(tmp_path/'live.sqlite')
    with pytest.raises(ValueError):Collector(store,timeout=100)
    with pytest.raises(ValueError):Collector(store,retries=9)
    with pytest.raises(ValueError):Collector(store,identities=(mn_fixture()[1],))
    store.close()


def test_export_is_deterministic_and_preserves_error_bytes(tmp_path):
    from forecasting.sources.live_export import export
    path=tmp_path/'live.sqlite';store=SourceStore(path)
    c=Collector(store,transport=Mock(return_value=(404,{},b'not ready',AT,None)))
    c.fetch(ENDPOINTS[0][0]);store.close()
    one=export(path,tmp_path/'export');two=export(path,tmp_path/'export')
    assert one==two
    entries=json.loads((tmp_path/'export'/one['manifest']).read_text())
    assert (tmp_path/'export'/entries[0]['file']).read_bytes()==b'not ready'
    assert entries[0]['metadata']['status']==404


def test_market_snapshot_uses_no_credentials_and_preserves_rules(monkeypatch):
    import discover
    response=Mock(status_code=200,content=b'{"cursor":"","markets":[]}',url='https://public.example/',headers={})
    response.json.return_value={'cursor':'','markets':[{'ticker':'SENATEMN-26-D','rules_primary':'party sworn in'}]}
    session=Mock();session.__enter__=Mock(return_value=session);session.__exit__=Mock(return_value=False)
    session.get.return_value=response;monkeypatch.setattr(discover.requests,'Session',lambda:session)
    snap=discover.fetch_market_snapshot('SENATEMN')
    assert session.trust_env is False and snap['raw']==response.content
    assert snap['markets'][0]['rules_primary']=='party sworn in'
    assert session.get.call_args.kwargs['allow_redirects'] is False
    response.json.return_value={'cursor':'more','markets':[]}
    with pytest.raises(ValueError,match='Incomplete'):discover.fetch_market_snapshot('SENATEMN')


def test_status_detects_running_lock_and_stop_command(tmp_path):
    import fcntl
    import subprocess
    import sys
    path=tmp_path/'live.sqlite';store=SourceStore(path);Collector(store);store.close()
    with Path(str(path)+'.lock').open('a') as lock:
        fcntl.flock(lock,fcntl.LOCK_EX|fcntl.LOCK_NB)
        assert status(path)['running'] is True
        subprocess.run([sys.executable,'-m','forecasting.sources.live','stop','--database',str(path)],check=True)
        assert Path(str(path)+'.stop').exists()
    assert status(path)['running'] is False


def test_market_refresh_only_exact_2026_single_race_events(monkeypatch,tmp_path):
    import forecasting.sources.live_markets as markets
    def snapshot(series):
        return dict(url='https://public.example/'+series,raw=b'raw '+series.encode(),received_at=AT.isoformat(),headers={},sha256='a'*64,
            markets=[dict(ticker=series+'-26-D',event_ticker=series+'-26',market_type='binary',rules_primary='party sworn in',yes_sub_title='Test label'),
                     dict(ticker='HOUSE-26-D',event_ticker='HOUSE-26',market_type='binary',rules_primary='wrong'),
                     dict(ticker=series+'-28-D',event_ticker=series+'-28',market_type='binary',rules_primary='future')])
    monkeypatch.setattr(markets,'fetch_market_snapshot',snapshot)
    store=SourceStore(tmp_path/'markets.sqlite');result=markets.discover(store)
    assert len(result)==6 and all(m['event_ticker'].endswith('-26') for m in result)
    assert store.db.execute('SELECT COUNT(*) FROM source_receipts').fetchone()[0]==6
    store.close()


def test_retained_watchlist_and_prospective_hashes():
    from hashlib import sha256
    root=Path(__file__).resolve().parents[1]/'forecasting/sources'
    watch=json.loads((root/'live_watchlist.json').read_text())
    assert len(watch['markets'])==12
    for m in watch['markets']:
        raw=(root/'live_evidence'/(m['event_ticker'].split('-')[0].lower()+'.raw')).read_bytes()
        assert sha256(raw).hexdigest()==m['raw_sha256']
        original=next(x for x in json.loads(raw)['markets'] if x['ticker']==m['ticker'])
        assert original['rules_primary']==m['rules_primary']
    for manifest in (root/'live_evidence/prospective').glob('receipts-*.json'):
        for e in json.loads(manifest.read_text()):
            assert sha256((manifest.parent/e['file']).read_bytes()).hexdigest()==e['sha256']


def test_bounded_transport_retains_http_error_body(monkeypatch):
    from io import BytesIO
    from urllib.error import HTTPError
    import forecasting.sources.live as live
    response=Mock(code=200,headers={'Last-Modified':'known'})
    response.read1.side_effect=[b'one',b'two',b'']
    opener=Mock();opener.open.return_value=response
    monkeypatch.setattr(live,'build_opener',lambda *_:opener)
    code,headers,raw,at,error=live.request('https://official.example/results',1)
    assert code==200 and raw==b'onetwo' and at.utcoffset() is not None and error is None
    assert opener.open.call_args.args[0].get_header('Accept-encoding')=='identity'
    opener.open.side_effect=HTTPError('https://official.example/results',404,'missing',{},BytesIO(b'not ready'))
    code,_,raw,_,error=live.request('https://official.example/results',1)
    assert code==404 and raw==b'not ready' and error is None
