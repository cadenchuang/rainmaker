"""Reproducible original-byte acquisition and strict Minnesota historical staging.

Staged ballot-line identities are NOT candidate-person identities. Promotion needs
an independently reviewed shared RaceDefinition and explicit person crosswalk.
"""
import argparse
import csv
from datetime import date, datetime, timezone
from hashlib import sha256
from io import StringIO
import json
from pathlib import Path
import re
from urllib.request import urlopen

from forecasting.contracts import (STATES, CountingObservation, Coverage, VoteQuantities,
    CompletenessMetric, validate_count, verify_artifact)
from forecasting.sources.minnesota import county_crosswalk, edition_sequence

HERE = Path(__file__).parent
FLOOR = date(2015, 1, 1)
EVENTS = {'2018-11-06': ('US_SENATE', 'GOVERNOR'),
          '2020-11-03': ('US_SENATE',), '2022-11-08': ('GOVERNOR',),
          '2024-11-05': ('US_SENATE',)}
OFFICES = {'US_SENATE': ('0102', 'U.S. Senator', 'ussenate'),
           'GOVERNOR': ('0331', 'Governor & Lt Governor', 'Governor')}


def dump(path, value):
    path.write_text(json.dumps(value, indent=2, sort_keys=True) + '\n')


def acquire(root, key, url):
    """Append-only receipts, actual retrieval clocks; retain even incompatible bytes."""
    root.mkdir(parents=True, exist_ok=True)
    try:
        with urlopen(url, timeout=40) as response:
            raw = response.read()
            at = datetime.now(timezone.utc).isoformat()
            headers = dict(response.headers)
            final = response.geturl()
            status = response.status
        digest = sha256(raw).hexdigest()
        target = root / (digest + '.raw')
        if target.exists() and target.read_bytes() != raw:
            raise ValueError('Raw checksum collision')
        target.write_bytes(raw)
        record = dict(schema_version=1, key=key, url=url, final_url=final,
                      retrieved_at=at, published_at=None, sha256=digest,
                      raw_file=target.name, headers=headers, status=status,
                      source_version=headers.get('Last-Modified'),
                      license='No license grant inferred; public access only; see source terms')
    except Exception as exc:
        record = dict(schema_version=1, key=key, url=url,
                      retrieved_at=datetime.now(timezone.utc).isoformat(),
                      error=f'{type(exc).__name__}: {exc}')
    receipt_id = sha256(json.dumps(record, sort_keys=True).encode()).hexdigest()
    dump(root / (receipt_id + '.receipt.json'), record)
    return record


def read_raw(root, receipt):
    raw = (root / receipt['raw_file']).read_bytes()
    if sha256(raw).hexdigest() != receipt['sha256']:
        raise ValueError('Raw checksum mismatch')
    if receipt['url'] != receipt['final_url']:
        raise ValueError('Unreviewed redirect')
    return raw


def parse(raw, office, *, county):
    """Complete ballot-line totals only; no guessed zeros, winners or certification."""
    oid, name, _ = OFFICES[office]
    groups = {}
    for row in csv.reader(StringIO(raw.decode('cp1252')), delimiter=';'):
        if not row:
            continue
        if len(row) != 16 or row[0] != 'MN':
            raise ValueError('Incompatible race identity/layout')
        if row[3] != oid:
            continue  # Explicit office selection; specials never merged with regular.
        if row[3:5] != [oid, name] or row[2] or row[5]:
            raise ValueError('Incompatible race identity/layout')
        unit = row[1]
        if bool(unit) != county:
            raise ValueError('Wrong county/state scope')
        line = (row[6], row[7], row[10])
        if not all(line) or any(re.search(r'\b(test|synthetic|example)\b', x, re.I) for x in line):
            raise ValueError('Missing/test-labeled candidate')
        if any(re.fullmatch(r'\d+', row[i]) is None for i in (11, 12, 13, 15)):
            raise ValueError('Missing/invalid totals')
        reporting, expected, votes, total = (int(row[i]) for i in (11, 12, 13, 15))
        if expected == 0 or reporting != expected:
            raise ValueError('Partial reporting totals')
        group = groups.setdefault(unit, {'lines': {}, 'total': total, 'precincts': expected})
        if group['total'] != total or group['precincts'] != expected or line in group['lines']:
            raise ValueError('Duplicate/inconsistent totals')
        group['lines'][line] = votes
    if not groups:
        raise ValueError('Missing election')
    for g in groups.values():
        if sum(g['lines'].values()) != g['total'] or g['total'] <= 0:
            raise ValueError('Candidate/state accounting mismatch')
    return groups


def normalize_pair(state_raw, county_raw, office, counties):
    state = parse(state_raw, office, county=False)['']
    local = parse(county_raw, office, county=True)
    if set(local) != set(counties):
        raise ValueError('Missing/unknown counties')
    axis = tuple(sorted(state['lines']))
    if any(set(g['lines']) != set(axis) for g in local.values()):
        raise ValueError('Missing county candidate')
    if any(sum(g['lines'][c] for g in local.values()) != state['lines'][c] for c in axis):
        raise ValueError('County/state sums disagree')
    return {'ballot_lines': [dict(source_code=c[0], name=c[1], party=c[2],
                               votes=state['lines'][c]) for c in axis],
            'valid_contest_votes': state['total'],
            'counties': [dict(unit_id=counties[u], votes=[local[u]['lines'][c] for c in axis],
                              valid_contest_votes=local[u]['total']) for u in sorted(local)]}


def promote(raw, evidence, race, lines, counties, *, context_raw, context_evidence, edition_headers):
    """Map acquired bytes into existing v2 observations after official identity review.

    Historical complete precinct returns stay PARTIAL, uncertified. Final-result
    authority must be implemented from retained certification records separately.
    """
    if (race.election_date.isoformat() not in EVENTS
            or race.office not in EVENTS[race.election_date.isoformat()] or race.state != 'MN'):
        raise ValueError('Outside reviewed historical scope')
    for e, b in ((evidence, raw), (context_evidence, context_raw),):
        verify_artifact(e.raw_payload, b)
        if e.origin != 'REAL' or e.quality != 'VERIFIED_OFFICIAL':
            raise ValueError('Authentic official evidence required')
    context = context_raw.decode('utf-8')
    if re.search(r'test\s+results', context, re.I):
        raise ValueError('Test results rejected')
    base = 'https://electionresultsfiles.sos.mn.gov/' + race.election_date.strftime('%Y%m%d') + '/'
    if evidence.source_url not in (base + OFFICES[race.office][2] + 'cty.txt', base + 'allracesbycounty.txt'):
        raise ValueError('Wrong race source URL')
    if (not context_evidence.source_url.startswith('https://electionresults.sos.mn.gov/')
            or race.election_date.strftime('%B %-d, %Y') not in context):
        raise ValueError('Wrong election context')
    if len(lines) != len(set(lines)) or set(lines.values()) != {c.candidate_id for c in race.candidates}:
        raise ValueError('Missing candidate person mapping')
    parsed = parse(raw, race.office, county=True)
    if set(parsed) != set(counties):
        raise ValueError('Missing counties')
    sequence = edition_sequence(edition_headers)
    if sequence > int(evidence.received_at.timestamp()):
        raise ValueError('Future source edition')
    result = []
    for unit, g in sorted(parsed.items()):
        if set(g['lines']) != set(lines):
            raise ValueError('Unmapped ballot lines')
        for line in g['lines']:
            candidate = next(c for c in race.candidates if c.candidate_id == lines[line])
            if line[0] == '9901' and candidate.kind != 'WRITE_IN_AGGREGATE':
                raise ValueError('Write-in aggregate mapped to a person')
        votes = tuple(sum(v for line, v in g['lines'].items() if lines[line] == c.candidate_id)
                      for c in race.candidates)
        obs = CountingObservation(observation_id=f'{evidence.evidence_id}:{counties[unit]}',
            race_id=race.race_id, race_definition=race.ref, evidence=evidence,
            coverage=Coverage(unit_id=counties[unit], ballot_method='ALL'),
            candidate_ids=tuple(c.candidate_id for c in race.candidates), votes=votes,
            quantities=VoteQuantities(valid_contest_votes=g['total']), reporting_status='PARTIAL',
            completeness=(CompletenessMetric(denominator_name='REPORTING_UNITS',
                numerator=g['precincts'], denominator=g['precincts'], basis='EXACT'),),
            source_sequence=sequence, source_as_of=None, semantics='CUMULATIVE', certified=False)
        validate_count(race, obs)
        result.append(obs)
    return tuple(result)


def validate_poll_archive(raw):
    """Reject successful HTTP HTML responses and incompatible archive schemas."""
    text = raw.decode('utf-8-sig')
    if text.lstrip().startswith('<'):
        raise ValueError('HTML response is not a polling archive')
    reader = csv.DictReader(StringIO(text))
    required = {'poll_id', 'question_id', 'start_date', 'end_date', 'state', 'candidate_name', 'pct'}
    if not required <= set(reader.fieldnames or ()):
        raise ValueError('Incompatible polling archive schema')
    rows = list(reader)
    if not rows:
        raise ValueError('Empty polling archive')
    return rows


def normalize_bls(raw):
    """Current-vintage observations, explicitly ineligible for historical fitting."""
    payload = json.loads(raw)
    if payload.get('status') != 'REQUEST_SUCCEEDED':
        raise ValueError('BLS request did not succeed')
    series = payload['Results']['series']
    if len(series) != 1 or series[0]['seriesID'] != 'LNS14000000':
        raise ValueError('Wrong fundamental series')
    rows, seen = [], set()
    for item in series[0]['data']:
        year, period = int(item['year']), item['period']
        if not 2015 <= year <= 2024 or not re.fullmatch(r'M(0[1-9]|1[0-2])', period):
            raise ValueError('Out-of-window fundamental')
        key = f"{year}-{period[1:]}-01"
        if key in seen or not re.fullmatch(r'\d+(\.\d+)?', item['value']):
            raise ValueError('Duplicate/invalid fundamental')
        seen.add(key)
        rows.append(dict(observed_at=key, value=item['value'], unit='percent',
                         published_at=None, historical_available_at=None, research_eligible=False))
    if not rows:
        raise ValueError('Missing fundamentals')
    return sorted(rows, key=lambda r:r['observed_at'])


def available_feature(observed_at, published_at, retrieved_at, cutoff):
    """Conservative historical eligibility: never backdate modern archive receipts."""
    values = (observed_at, published_at, retrieved_at, cutoff)
    if any(v is None or v.utcoffset() is None for v in values):
        raise ValueError('Known timezone-aware availability required')
    if any(v.date() < FLOOR for v in values) or not observed_at <= published_at <= retrieved_at <= cutoff:
        raise ValueError('Feature outside availability window')
    return True


def build(root, output):
    receipts = [json.loads(p.read_text()) for p in sorted(root.glob('*.receipt.json'))]
    # Latest receipt only: incompatible revisions never silently revive older bytes.
    latest = {}
    for r in sorted(receipts, key=lambda r: r['retrieved_at']):
        latest[r['key']] = r
    census = HERE.parent / 'evidence'
    counties = county_crosswalk((census/'mn-counties.raw').read_bytes(), (census/'census-counties.raw').read_bytes())
    elections, missing = [], []
    for day, offices in EVENTS.items():
        for office in offices:
            key = day + ':' + office
            try:
                pair = [read_raw(root, latest[key + ':' + scope]) for scope in ('state', 'county')]
                row = normalize_pair(*pair, office, counties)
                row.update(election_date=day, state='MN', office=office,
                           source_event_key=key,
                           race_id=f'US:MN:{day}:{office}:' + ('GOVERNOR' if office == 'GOVERNOR' else 'CLASS2' if day.startswith('2020') else 'CLASS1') + ':REGULAR',
                           candidate_person_mapping=None, certification='NOT_ESTABLISHED',
                           research_eligible=False, blockers=['Official rules, person IDs, certification and historical availability review required'],
                           source_receipts=[latest[key+':'+s] for s in ('state', 'county')])
                elections.append(row)
            except (KeyError, ValueError) as exc:
                missing.append(dict(event=key, reason=str(exc)))
    checks = []
    try:
        independent = read_raw(root, latest['independent-amy']).decode('utf-8')
        text = re.sub(r'\s+', ' ', re.sub('<[^>]+>', ' ', independent))
        if '11/05/2024 U.S. Senate General Democratic-Farmer-Labor 1,792,441' not in text:
            raise ValueError('Independent archive disagrees or changed layout')
        target = next(e for e in elections if e['source_event_key'] == '2024-11-05:US_SENATE')
        if next(c['votes'] for c in target['ballot_lines'] if c['name'] == 'Amy Klobuchar') != 1792441:
            raise ValueError('Independent candidate vote discrepancy')
        checks.append(dict(event=target['source_event_key'], candidate='Amy Klobuchar', votes=1792441,
                           scope='Winning candidate vote total only; not certification or full-roster validation',
                           receipt=latest['independent-amy']))
    except (KeyError, ValueError, StopIteration) as exc:
        checks.append(dict(error=str(exc)))
    archive_status = []
    for key in ('polls-senate', 'polls-governor'):
        r = latest.get(key)
        try:
            raw = read_raw(root, r)
            validate_poll_archive(raw)
            reason = 'CSV retained; explicit candidate mapping and historical receipt evidence still required'
        except (KeyError, ValueError, TypeError) as exc:
            reason = str(exc)
        archive_status.append(dict(key=key, accepted_observations=0, reason=reason, receipt=r))
    fundamentals = dict(series_id='LNS14000000', observations=[], accepted_historical_observations=0)
    try:
        r = latest['bls-unemployment']
        fundamentals.update(receipt=r, observations=normalize_bls(read_raw(root, r)),
            limitation='Current vintage only; original release instants and historical revision vintages unknown')
    except (KeyError, ValueError) as exc:
        fundamentals['error'] = str(exc)
    report = dict(schema_version=1, minimum_input_date=FLOOR.isoformat(),
                  authentic_checked_elections=len(elections),
                  authentic_election_county_pairs=sum(len(e['counties']) for e in elections),
                  unique_counties=len({c['unit_id'] for e in elections for c in e['counties']}),
                  contract_ready_elections=0, certified_elections=0,
                  historically_available_poll_observations=0, historically_available_fundamental_observations=0,
                  elections=elections, missing=missing, independent_checks=checks, polling_archives=archive_status, fundamentals=fundamentals,
                  yearly_state_missingness=[dict(year=y, checked_elections=sum(e['election_date'].startswith(str(y)) for e in elections),
                      states_with_checked_data=sorted({e['state'] for e in elections if e['election_date'].startswith(str(y))}),
                      states_without_checked_data=sorted(set(STATES)-{e['state'] for e in elections if e['election_date'].startswith(str(y))})) for y in range(2015,2025)],
                  coverage_limit='Minnesota selected regular elections only; all other states, specials and 2015/2017/2019/2021/2023/2026 unacquired; no national coverage claim',
                  acquisition_failures=[r for r in receipts if 'error' in r])
    dump(output, report)
    dump(output.with_name('manifest.json'), dict(schema_version=1, adapter_version='mn-historical-v1',
        adapter_sha256=sha256(Path(__file__).read_bytes()).hexdigest(),
        report_sha256=sha256(output.read_bytes()).hexdigest(),
        receipts=[dict(file=p.name, sha256=sha256(p.read_bytes()).hexdigest())
                  for p in sorted(root.glob('*.receipt.json'))],
        raw_files=[dict(file=p.name, sha256=sha256(p.read_bytes()).hexdigest())
                   for p in sorted(root.glob('*.raw'))]))
    return report


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument('command', choices=('download', 'build'))
    p.add_argument('--root', type=Path, default=HERE/'evidence')
    p.add_argument('--output', type=Path, default=HERE/'coverage.json')
    a = p.parse_args()
    if a.command == 'download':
        for day, offices in EVENTS.items():
            for office in offices:
                stem = OFFICES[office][2]
                for scope, name in (('state', stem+'.txt'), ('county', 'allracesbycounty.txt' if office == 'GOVERNOR' else stem+'cty.txt')):
                    r = acquire(a.root, day+':'+office+':'+scope,
                        'https://electionresultsfiles.sos.mn.gov/'+day.replace('-', '')+'/'+name)
                    print(r['key'], r.get('status', r.get('error')))
        for key, url in (
            ('mit-senate-metadata', 'https://dataverse.harvard.edu/api/datasets/:persistentId/?persistentId=doi:10.7910/DVN/PEJ5QU'),
            ('polls-senate', 'https://projects.fivethirtyeight.com/polls-page/data/senate_polls_historical.csv'),
            ('polls-governor', 'https://projects.fivethirtyeight.com/polls-page/data/governor_polls_historical.csv'),
            ('538-raw-polls', 'https://raw.githubusercontent.com/fivethirtyeight/data/master/pollster-ratings/raw-polls.csv'),
            ('bls-unemployment', 'https://api.bls.gov/publicAPI/v2/timeseries/data/LNS14000000?startyear=2015&endyear=2024'),
            ('independent-amy', 'https://mn.electionarchives.lib.umn.edu/candidate/amy-klobuchar/'),
            ('mn-2024-summary', 'https://www.sos.mn.gov/elections-voting/election-results/2024/2024-general-election-results/'),
            ('mn-2024-context', 'https://electionresults.sos.mn.gov/Select/MediaFiles/Index?ersElectionId=170')):
            r = acquire(a.root, key, url)
            print(key, r.get('status', r.get('error')))
    else:
        r = build(a.root, a.output)
        print(json.dumps({k:v for k,v in r.items() if k in ('authentic_checked_elections', 'authentic_election_county_pairs', 'unique_counties', 'contract_ready_elections', 'certified_elections', 'missing')}, indent=2))

if __name__ == '__main__':
    main()
