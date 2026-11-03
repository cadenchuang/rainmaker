"""Bounded public official-results collector; no trading/authentication imports.

Default MN collection is an immutable audit capture. Acceptance requires reviewed
contract-v2 definitions/identity maps; discovery labels are never a roster.
"""
import argparse
from datetime import datetime, timezone
from hashlib import sha256
import fcntl
import json
from pathlib import Path
import re
import signal
import sqlite3
import threading
import time
from urllib.error import HTTPError, URLError
from urllib.parse import urlsplit, urljoin
from urllib.request import Request, build_opener, HTTPRedirectHandler
from urllib.robotparser import RobotFileParser

from .store import SourceStore
from . import minnesota as mn

USER_AGENT = 'RainmakerResultsArchive/1.0'
MAX_BYTES = 4 * 1024 * 1024
ENDPOINTS = ((mn.RESULT_URLS[0], 'US_SENATE', '0102'),
             (mn.BASE+'Governor.txt', 'GOVERNOR', '0331'))


def now():
    return datetime.now(timezone.utc)


class NoRedirect(HTTPRedirectHandler):
    def redirect_request(self, req, fp, code, msg, headers, newurl):
        return None


def request(url, timeout):
    """GET original entity bytes, no cookies/netrc/auth/redirect challenges.

    Identity encoding keeps the retained HTTP entity identical to parser input.
    Time and size bounds apply to reads as well as connection setup.
    """
    start = time.monotonic()
    response = None
    chunks = []
    try:
        try:
            response = build_opener(NoRedirect()).open(Request(url, headers={
                'User-Agent': USER_AGENT, 'Accept-Encoding': 'identity'}), timeout=timeout)
        except HTTPError as exc:
            response = exc
        while True:
            # read1 performs one underlying read, so a slow trickle cannot keep
            # read(n) internally waiting to fill a chunk past the wall deadline.
            chunk = response.read1(65536)
            if not chunk:
                break
            chunks.append(chunk)
            if sum(map(len, chunks)) > MAX_BYTES:
                return response.code, dict(response.headers), b''.join(chunks), now(), 'SIZE_LIMIT'
            if time.monotonic()-start > timeout:
                return response.code, dict(response.headers), b''.join(chunks), now(), 'READ_DEADLINE'
        return response.code, dict(response.headers), b''.join(chunks), now(), None
    except (OSError, URLError) as exc:
        return None, dict(response.headers) if response else {}, b''.join(chunks), now(), type(exc).__name__
    finally:
        if response is not None:
            response.close()


def classify_mn(raw, context, office_id):
    """Audit classification, not an acceptance path or candidate identity authority."""
    text = context.decode('utf-8')
    if re.search(r'test\s+results', text, re.I):
        return 'TEST_RESULTS', {}
    valid_context='November 3, 2026' in text and 'Unofficial Results' in text
    rows = list(mn.rows(raw))
    if not rows or any(len(r) != 16 for r in rows):
        return 'INVALID', {}
    relevant = [r for r in rows if r[3] == office_id]
    if not relevant:
        return 'UNAVAILABLE', {}
    if any(r[0] != 'MN' or r[2] or r[5] for r in relevant):
        return 'INVALID', {}
    try:
        for r in relevant:
            for i in (11,12,13,15): mn._integer(r[i])
            if r[11]=='0' and (r[13] not in ('','0') or r[15] not in ('','0')):
                return 'INVALID', {}
    except ValueError:
        return 'INVALID', {}
    details = dict(source_counties=sorted({r[1] for r in relevant if r[1]}),
        scope='COUNTY' if any(r[1] for r in relevant) else 'STATE', ballot_method='ALL',
        candidate_lines=sorted({(r[6],r[7],r[10]) for r in relevant}), rows=len(relevant))
    payload_state='ZERO_REPORTING_PLACEHOLDERS' if all(r[11]=='0' for r in relevant) else 'PARTIAL'
    details['payload_state']=payload_state
    if not valid_context:return 'UNVERIFIED_CONTEXT',details
    return ('ZERO_REPORTING_PLACEHOLDERS' if payload_state=='ZERO_REPORTING_PLACEHOLDERS' else 'LIVE_UNVERIFIED_IDENTITIES'), details


class Collector:
    def __init__(self, store, *, timeout=15, retries=2, transport=request, stop=None, identities=()):
        if not 1 <= timeout <= 30 or not 0 <= retries <= 3:
            raise ValueError('Timeout/retry bounds exceeded')
        self.store, self.timeout, self.retries, self.transport = store, timeout, retries, transport
        self.stop = stop or threading.Event()
        self.policy_cache = {}
        self.delays = {}
        self.identities = {i.race.office:i for i in identities}
        if len(self.identities) != len(identities): raise ValueError('Duplicate office identity map')
        for i in identities:
            if any(e.origin!='REAL' or e.quality!='VERIFIED_OFFICIAL' for e in
                   (i.race.definition_evidence,i.race.rules_evidence)):
                raise ValueError('Reviewed REAL official race evidence required')
            i.validate()
            store.put_race(i.race)
        with store.db:
            store.db.execute('''CREATE TABLE IF NOT EXISTS collector_events (
                ordinal INTEGER PRIMARY KEY AUTOINCREMENT, at TEXT NOT NULL, url TEXT NOT NULL,
                state TEXT NOT NULL, receipt_id TEXT, details TEXT NOT NULL)''')
            for action in ('UPDATE','DELETE'):
                store.db.execute(f'''CREATE TRIGGER IF NOT EXISTS collector_events_{action.lower()}
                    BEFORE {action} ON collector_events BEGIN SELECT RAISE(ABORT,'immutable collector history'); END''')

    def event(self, url, state, receipt=None, **details):
        with self.store.db:
            self.store.db.execute('INSERT INTO collector_events(at,url,state,receipt_id,details) VALUES (?,?,?,?,?)',
                (now().isoformat(),url,state,receipt,json.dumps(details,sort_keys=True)))
        print(json.dumps(dict(at=now().isoformat(),url=url,state=state,receipt_id=receipt,**details)),flush=True)

    def blocked(self, url):
        host = urlsplit(url).netloc
        return any(urlsplit(row[0]).netloc == host for row in self.store.db.execute(
            "SELECT url FROM collector_events WHERE state IN ('ACCESS_BLOCKED','ROBOTS_DENIED')"))

    def fetch(self, url):
        if self.blocked(url):
            self.event(url,'BLOCKED_PERSISTED');return None
        for attempt in range(self.retries+1):
            host=urlsplit(url).netloc
            delay=self.delays.get(host,0)
            if delay:
                last=self.store.db.execute('SELECT received_at FROM source_receipts WHERE url LIKE ? ORDER BY ordinal DESC LIMIT 1',
                    (f'https://{host}/%',)).fetchone()
                remaining=max(0,delay-(now()-datetime.fromisoformat(last[0])).total_seconds()) if last else 0
                if self.stop.wait(remaining):return None
            if self.stop.is_set():return None
            status,headers,raw,at,error = self.transport(url,self.timeout)
            rid=self.store.retain('mn-sos-2026',url,url,raw,received_at=at,
                metadata=dict(status=status,headers=headers,error=error,complete=error is None,
                              ingested_at=now().isoformat(),collector='live-v1'))
            if status in (401,403) or re.search(br'captcha|cf-chl-|challenge-platform',raw,re.I):
                self.event(url,'ACCESS_BLOCKED',rid,status=status);return None
            if status==200 and error is None:
                self.event(url,'FETCHED',rid,status=status);return rid,raw,headers,at
            transient=error is not None or status in (408,429,500,502,503,504)
            self.event(url,'SOURCE_ERROR' if transient else 'UNAVAILABLE',rid,status=status,error=error)
            if not transient or attempt==self.retries:return None
            # Honor Retry-After; never retry sooner than requested. Long delays
            # end this source attempt instead of violating the bounded run.
            retry=next((v for k,v in headers.items() if k.lower()=='retry-after'),None)
            delay=2**attempt
            if retry:
                try:delay=max(delay,float(retry))
                except ValueError:return None
                if delay>30:return None
            if self.stop.wait(delay):return None
        return None

    def policy(self, url):
        if self.blocked(url):return False
        origin=f'{urlsplit(url).scheme}://{urlsplit(url).netloc}'
        if origin in self.policy_cache:
            policy=self.policy_cache[origin]
            return policy is True or policy.can_fetch(USER_AGENT,url)
        robots=origin+'/robots.txt'
        # Robots retrieval uses the same archival request path. 404 is no policy;
        # same-host redirects are followed normally, never around a denial.
        for _ in range(3):
            before=self.store.db.execute('SELECT COALESCE(MAX(ordinal),0) FROM source_receipts').fetchone()[0]
            got=self.fetch(robots)
            if got:
                rp=RobotFileParser();rp.parse(got[1].decode('utf-8').splitlines())
                allowed=rp.can_fetch(USER_AGENT,url)
                # Enforce spacing for every host request. Decline policies beyond
                # the supported delay bound rather than polling too quickly.
                crawl=rp.crawl_delay(USER_AGENT) or rp.crawl_delay('*') or 0
                frequency=rp.request_rate(USER_AGENT) or rp.request_rate('*')
                delay=max(crawl,frequency.seconds/frequency.requests if frequency else 0)
                if delay>180:allowed=False
                self.delays[urlsplit(url).netloc]=delay
                self.policy_cache[origin]=rp
                if not allowed:self.event(url,'ROBOTS_DENIED',got[0])
                return allowed
            row=self.store.db.execute('SELECT metadata FROM source_receipts WHERE ordinal>? AND url=? ORDER BY ordinal DESC LIMIT 1',(before,robots)).fetchone()
            if not row:return False
            meta=json.loads(row[0]);status=meta['status']
            if status in (404,410):
                self.policy_cache[origin]=True
                return True
            location=next((v for k,v in meta['headers'].items() if k.lower()=='location'),None)
            if status in (301,302,307,308) and location:
                target=urljoin(robots,location)
                if urlsplit(target).scheme=='https' and urlsplit(target).netloc==urlsplit(url).netloc:
                    robots=target;continue
                self.event(url,'ACCESS_BLOCKED',reason='External robots redirect; no challenge followed')
            return False
        return False

    def envelope(self,rid,quality,kind='OFFICIAL_RESULTS'):
        candidate=self.store.candidate_envelope(rid)
        prior=sorted((e for e in self.store.artifacts('evidence') if
            (e.source_id,e.source_object_id)==(candidate.source_id,candidate.source_object_id)),key=lambda e:e.receipt_key)
        same=next((e for e in prior if e.evidence_id==candidate.evidence_id),None)
        if same:return same
        options=dict(revision=prior[-1].revision+1,supersedes_id=prior[-1].evidence_id) if prior else {}
        return self.store.envelope(rid,quality=quality,source_kind=kind,**options)

    def cycle(self, policies=None):
        policies=policies or {u:True for u in (mn.INDEX_URL,*(e[0] for e in ENDPOINTS))}
        context=self.fetch(mn.INDEX_URL) if policies.get(mn.INDEX_URL) else None
        context_id,context_raw=(context[0],context[1]) if context else (None,b'')
        valid_context=(b'November 3, 2026' in context_raw and b'Unofficial Results' in context_raw
                       and not re.search(br'test\s+results',context_raw,re.I))
        if context:self.envelope(context_id,'VERIFIED_OFFICIAL' if valid_context else 'REJECTED')
        for url,office,office_id in ENDPOINTS:
            if not policies.get(url):continue
            got=self.fetch(url)
            if not got:continue
            rid,raw,headers,at=got
            try:state,details=classify_mn(raw,context_raw,office_id)
            except (ValueError,UnicodeError):state,details='INVALID',{}
            previous=self.store.db.execute("SELECT sha256 FROM source_receipts WHERE url=? AND receipt_id<>? ORDER BY ordinal DESC LIMIT 1",(url,rid)).fetchone()
            duplicate=bool(previous and previous[0]==sha256(raw).hexdigest())
            accepted=()
            # Duplicate downloads are retained, never re-added as vote increments.
            latest=sorted((e for e in self.store.artifacts('evidence') if e.source_object_id==url),key=lambda e:e.receipt_key)
            consumed=bool(latest and latest[-1].quality=='VERIFIED_OFFICIAL' and
                latest[-1].raw_payload.sha256==sha256(raw).hexdigest() and
                any(o.evidence==latest[-1] for o in self.store.artifacts('observation')))
            if state=='LIVE_UNVERIFIED_IDENTITIES' and office in self.identities and not consumed:
                accepted=mn.ingest_receipt(self.store,rid,self.identities[office],context_receipt_id=context_id)
                state='ACCEPTED_REAL' if accepted else 'QUARANTINED'
            else:
                # Rejected latest editions invalidate stale accepted selection.
                # A duplicate accepted payload is a receipt only, not a new edition.
                if not consumed or state!='LIVE_UNVERIFIED_IDENTITIES' or office not in self.identities:
                    self.envelope(rid,'REJECTED')
            if consumed and state=='LIVE_UNVERIFIED_IDENTITIES':state='DUPLICATE_ACCEPTED_EDITION'
            self.event(url,state,rid,office=office,duplicate=duplicate,accepted=len(accepted),**details)


def load_identities(paths):
    from ..contracts import from_json, RaceDefinition
    result=[]
    for path in paths:
        data=json.loads(Path(path).read_text())
        race=from_json(json.dumps(data['race']))
        if type(race) is not RaceDefinition or any(e.origin!='REAL' or e.quality!='VERIFIED_OFFICIAL'
            for e in (race.definition_evidence,race.rules_evidence)):
            raise ValueError('Reviewed REAL official race evidence required')
        result.append(mn.IdentityMap(race,data['office_id'],tuple((tuple(k),v) for k,v in data['candidate_lines']),
                                     tuple(tuple(x) for x in data['counties'])))
    return tuple(result)


def status(database):
    db=sqlite3.connect(f'file:{Path(database).resolve()}?mode=ro',uri=True)
    try:
        events=[dict(zip(('ordinal','at','url','state','receipt_id','details'),row)) for row in db.execute(
            'SELECT * FROM collector_events WHERE ordinal IN (SELECT MAX(ordinal) FROM collector_events GROUP BY url) ORDER BY ordinal')]
        for event in events:event['details']=json.loads(event['details'])
        counts=db.execute("SELECT COUNT(*) FROM source_artifacts WHERE kind='observation'").fetchone()[0]
        running=False
        lockpath=Path(str(database)+'.lock')
        if lockpath.exists():
            with lockpath.open('a') as handle:
                try:fcntl.flock(handle,fcntl.LOCK_EX|fcntl.LOCK_NB)
                except BlockingIOError:running=True
        return dict(running=running,accepted_observations=counts,source_health=events,
                    receipts=db.execute('SELECT COUNT(*) FROM source_receipts').fetchone()[0])
    finally:db.close()


def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('command',choices=('run','status','stop'))
    parser.add_argument('--database',required=True)
    parser.add_argument('--interval',type=float,default=900)
    parser.add_argument('--cycles',type=int,default=32)
    parser.add_argument('--timeout',type=float,default=15)
    parser.add_argument('--retries',type=int,default=2)
    parser.add_argument('--identity-map',action='append',default=[])
    args=parser.parse_args()
    path=Path(args.database);stopfile=Path(str(path)+'.stop')
    if args.command=='stop':stopfile.write_text(now().isoformat());return
    if args.command=='status':print(json.dumps(status(path),indent=2));return
    if not 180<=args.interval<=3600 or not 1<=args.cycles<=96 or args.interval*args.cycles>86400:
        parser.error('interval 180..3600s, cycles 1..96, total scheduled duration <=24h required')
    path.parent.mkdir(parents=True,exist_ok=True)
    with Path(str(path)+'.lock').open('a') as lock:
        try:fcntl.flock(lock,fcntl.LOCK_EX|fcntl.LOCK_NB)
        except BlockingIOError:parser.error('Collector already running for database')
        stopfile.unlink(missing_ok=True)
        stopped=threading.Event()
        for sig in (signal.SIGINT,signal.SIGTERM):signal.signal(sig,lambda *_:stopped.set())
        store=SourceStore(path)
        collector=Collector(store,timeout=args.timeout,retries=args.retries,stop=stopped,
                            identities=load_identities(args.identity_map))
        try:
            collector.event('collector','STARTED',pid=__import__('os').getpid(),cycles=args.cycles,interval=args.interval)
            policies={u:collector.policy(u) for u in (mn.INDEX_URL,*(e[0] for e in ENDPOINTS))}
            if not all(policies.values()):
                collector.event('collector','POLICY_UNAVAILABLE',allowed=policies)
            for cycle in range(args.cycles):
                if stopped.is_set() or stopfile.exists():break
                collector.cycle(policies)
                if cycle+1<args.cycles:
                    deadline=time.monotonic()+args.interval
                    while time.monotonic()<deadline and not stopped.is_set() and not stopfile.exists():
                        stopped.wait(min(1,max(0,deadline-time.monotonic())))
            collector.event('collector','STOPPED',requested=stopped.is_set() or stopfile.exists())
        finally:store.close()


if __name__=='__main__':main()
