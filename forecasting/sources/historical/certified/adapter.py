"""Evaluator-installed official archive decoder, never configured by model artifacts.

The checked-in review is the trust root: changed official bytes require a new
human/code review, not automatic promotion. Hashes alone do not prove authority.
"""
import csv
from datetime import date, datetime
from functools import cached_property
from hashlib import sha256
from io import BytesIO, StringIO
import json
from pathlib import Path
import re

from pypdf import PdfReader

from forecasting.contracts import (ArtifactRef, Candidate, CountingObservation, Coverage,
    EvidenceEnvelope, EvidenceSelection, RaceDefinition, ReportingUnit, VoteQuantities,
    canonical_json, require, content_id)
from forecasting.evaluation_integrity import OfficialResult, materialize_historical_outcome, verify_outcome
from forecasting.history import HistoricalResult, historical_payload, party_axis
from forecasting.prior import ArtifactStore
from ..pipeline import read_raw, parse, dump

HERE = Path(__file__).parent
ARCHIVE = HERE.parent


def digest(raw):
    return sha256(raw).hexdigest()


def clean(text):
    return re.sub(r'\s+', ' ', text).strip()


def pdf_pages(raw):
    require(raw.startswith(b'%PDF'), 'Official PDF required, not HTML/error payload')
    return [p.extract_text() or '' for p in PdfReader(BytesIO(raw)).pages]


def county_registry(state, census_raw):
    rows = list(csv.DictReader(StringIO(census_raw.decode('utf-8-sig')), delimiter='|'))
    result = {r['COUNTYNAME'].removesuffix(' County').casefold():
              f"US:{state}:"+r['STATEFP']+r['COUNTYFP'] for r in rows if r['STATE'] == state}
    require(len(result) == {'MN':87,'CA':58}[state], 'Incomplete official county registry')
    return result


def table(text, width, names):
    """Read exact county-name/integer rows; missing cells never become zeros."""
    result, totals = {}, []
    pattern = re.compile(r'^(.+?)\s+(' + r'\s+'.join([r'[\d,]+']*width) + r')\s*$')
    for line in text.splitlines():
        m = pattern.fullmatch(line.strip())
        if not m:
            continue
        name = m[1].strip().casefold()
        if name not in names and name not in ('total', 'state totals'):
            continue
        values = tuple(int(x.replace(',','')) for x in m[2].split())
        if name in ('total','state totals'):
            totals.append(values)
        else:
            require(name not in result, 'Duplicate county in official canvass')
            result[name] = values
    require(set(result) == set(names), 'Incomplete county evidence (not zero counts)')
    require(len(totals) == 1, 'Missing/ambiguous statewide canvass total')
    require(tuple(sum(v[j] for v in result.values()) for j in range(width)) == totals[0],
            'County/state canvass reconciliation failed')
    return result, totals[0]


def decode_mn2018(raw, names):
    pages = pdf_pages(raw)
    certificate = clean(pages[0])
    for phrase in ('November 27, 2018', 'certified copies', 'November 6, 2018',
                   'highest number of votes', 'hereby declared elected'):
        require(phrase in certificate, 'Incomplete official certification authority')
    section = '\n'.join(pages[5:10]).split('U.S. Senator Special Election')[0]
    require(section.count('U.S. Senator') == 1, 'Wrong Minnesota contest')
    for name in ('Jim Newberger','Amy Klobuchar','Dennis Schuller','Paula M Overby'):
        require(name in clean(section), 'Official candidate roster mismatch')
    named, writein = section.split('WRITE-IN**')
    first, total = table(named,4,names)
    last, wi_total = table(writein,1,names)
    return {names[k]:first[k]+last[k] for k in names}, total+wi_total


def decode_ca2024(raw, names):
    pages = pdf_pages(raw)
    require('NOVEMBER 5, 2024' in clean(pages[0]), 'Wrong California election')
    # PDF page 17 is a signed image: the reviewed raw checksum binds the signature.
    require(len(pages) == 67, 'Unreviewed California report revision')
    section = '\n'.join(pages[20:23])
    require(section.count('United States Senator (Full Term)') == 3 and
            'Partial/Unexpired' not in section, 'Full/special term conflation')
    for page in pages[20:23]:
        require('Adam B. Schiff Steve Garvey DEM REP' in clean(page), 'Wrong ordered Senate roster')
    local,total=table(section,2,names)
    return {names[k]:v for k,v in local.items()},total


class CertifiedArchive:
    """Fixed evaluator policy authenticates full definitions and redecodes raw results."""
    def __init__(self):
        self.review = json.loads((HERE/'review.json').read_text())
        self.source_urls = {}
        # Validate all pinned successful and failed receipts, including context.
        for key, record in self.review['sources'].items():
            base = self.base(record)
            receipt_raw = (base/'evidence'/record['receipt']).read_bytes()
            require(digest(receipt_raw) == record['receipt_sha256'], 'Receipt provenance mismatch')
            _, receipt = self.receipt(key)
            if 'raw_file' in receipt:
                raw = (base/'evidence'/receipt['raw_file']).read_bytes()
                require(digest(raw) == record['sha256'] == receipt['sha256'], 'Pinned source bytes mismatch')
            self.source_urls['official:'+key] = (receipt['url'],)
        self._histories = {}

    @staticmethod
    def base(record):
        return {'certified':HERE,'historical':ARCHIVE,'sources':ARCHIVE.parent}[record['location']]

    def receipt(self,key):
        record = self.review['sources'][key]
        base = self.base(record)
        r = json.loads((base/'evidence'/record['receipt']).read_text())
        if record['location']=='sources':
            # View of the earlier retained receipt format; never rewrite or resample it.
            r = dict(r, raw_file=record['raw_file'],sha256=record['sha256'],
                     retrieved_at=r['received_at'],final_url=r['url'])
        return base,r

    def raw(self,key):
        base, r = self.receipt(key)
        return read_raw(base/'evidence',r)

    def envelope(self,key,kind):
        _,r=self.receipt(key)
        require('raw_file' in r, 'Unavailable official evidence')
        role={'OFFICIAL_RULES':1,'OFFICIAL_ROSTER':2,'OFFICIAL_RESULTS':3,'OTHER':4}[kind]
        record=self.review['sources'][key]
        return EvidenceEnvelope(evidence_id=f"official:{key}:{kind}:{record['receipt_sha256']}",
            source_id='official:'+key, source_object_id=key+':'+kind, source_url=r['url'],
            source_kind=kind,origin='REAL',quality='UNVERIFIED' if kind=='OTHER' else 'VERIFIED_OFFICIAL',published_at=None,
            received_at=datetime.fromisoformat(r['retrieved_at']),
            receipt_order=record['order']*10+role,
            raw_payload=ArtifactRef(uri='sha256:'+r['sha256'],sha256=r['sha256']))

    @cached_property
    def census(self):
        raw=self.raw('county-census')
        require(digest(raw)==self.review['census_sha256'],'County registry provenance mismatch')
        return raw

    def history(self,key):
        if key in self._histories:
            return self._histories[key]
        spec=self.review['elections'][key]
        seat_registry=self.raw('senate-class1').decode()
        require('Class I terms run' in seat_registry and {'CA':'California','MN':'Minnesota'}[spec['state']] in seat_registry,
                'Official Senate seat identity unavailable')
        names=county_registry(spec['state'],self.census)
        raw=self.raw(spec['results'])
        decoder=decode_mn2018 if key=='MN-2018-SENATE' else decode_ca2024
        local, statewide=decoder(raw,names)
        candidates=tuple(Candidate(**c) for c in spec['candidates'])
        require(len(candidates)==len(statewide),'Candidate axis mismatch')
        require(len({c.candidate_id for c in candidates})==len(candidates),'Duplicate person mapping')
        if spec['state']=='CA':
            require(tuple((c.name,c.party,c.kind,c.winner_eligibility) for c in candidates)==
                    (('Adam B. Schiff','DEM','NAMED','ELIGIBLE'),('Steve Garvey','REP','NAMED','ELIGIBLE')),
                    'Candidate-to-person mapping does not match certified roster')
            roster=pdf_pages(self.raw(spec['roster']))
            text=clean(roster[1]).split('United States Senator (Full Term)')[1].split('United States Senator (Partial/Unexpired Term)')[0]
            require(text.strip()=='Adam B. Schiff Democratic United States Representative Steve Garvey Republican Professional Baseball Representative',
                    'Certified candidate roster changed')
            rules=clean(pdf_pages(self.raw(spec['rules']))[16])
            require(rules.startswith('10 UNITED STATES SENATOR QUALIFICATIONS') and
                    'the candidate with the most votes will be elected.' in rules and
                    'New Term Begins: January 3, 2025. Length of Term: 6 years' in rules,
                    'Incomplete official office/rule/term evidence')
            authority=self.raw('ca-2024-authority').decode()
            require('December 13, 2024' in authority and 'has certified' in authority,
                    'Missing independent final-results authority')
        else:
            # Separate county/state media editions are verification inputs, not final authority.
            county = parse(self.raw('mn-2018-county'),'US_SENATE',county=True)
            state = parse(self.raw('mn-2018-state'),'US_SENATE',county=False)['']
            county_raw=self.raw('mn-county-crosswalk')
            require(digest(county_raw)==self.review['mn_counties_sha256'],'Minnesota county identity provenance mismatch')
            oss_names={r[0]:r[1].casefold() for r in csv.reader(StringIO(
                county_raw.decode()),delimiter=';')}
            axis=spec['source_lines']
            require(tuple((c.name,c.party) for c in candidates)==tuple((c[1],c[2]) for c in axis),
                    'Ballot/person crosswalk field mismatch')
            require(set(county)==set(oss_names), 'Missing source counties')
            require(set(state['lines'])=={tuple(c) for c in axis},'Ballot/person crosswalk mismatch')
            require(tuple(state['lines'][tuple(c)] for c in axis)==statewide,'Final statewide revision differs')
            for unit,g in county.items():
                require(set(g['lines'])=={tuple(c) for c in axis},'Missing candidate source line')
                require(tuple(g['lines'][tuple(c)] for c in axis)==local[names[oss_names[unit]]],
                        'Final canvass/county media revision differs')
        rules=self.envelope(spec['rules'],'OFFICIAL_RULES')
        roster=self.envelope(spec['roster'],'OFFICIAL_ROSTER')
        day=date.fromisoformat(spec['date'])
        require(day>=date(2015,1,1),'Pre-2015 election rejected')
        race=RaceDefinition(race_id=f"US:{spec['state']}:{spec['date']}:US_SENATE:CLASS1:REGULAR",
            revision=0,previous_definition_hash=None,state=spec['state'],office='US_SENATE',
            election_date=day,election_timezone=spec['timezone'],seat='CLASS1',
            term_end=date.fromisoformat(spec['term_end']),contest='REGULAR',rules='SINGLE_SEAT_PLURALITY',
            rules_evidence=rules,definition_evidence=roster,candidates=candidates,
            reporting_units=(ReportingUnit(unit_id='US:'+spec['state'],state=spec['state'],level='STATE'),
                *(ReportingUnit(unit_id=u,state=spec['state'],level='COUNTY',parent_id='US:'+spec['state'])
                  for u in sorted(names.values()))),county_partition_complete=True,ballot_methods=('COMBINED',))
        e=self.envelope(spec['results'],'OFFICIAL_RESULTS')
        observations=tuple(CountingObservation(observation_id=f'{e.evidence_id}:{unit}',
            race_id=race.race_id,race_definition=race.ref,evidence=e,coverage=Coverage(unit_id=unit,ballot_method='ALL'),
            candidate_ids=tuple(c.candidate_id for c in candidates),votes=local[unit],
            quantities=VoteQuantities(valid_contest_votes=sum(local[unit])),reporting_status='COMPLETE',
            completeness=(),source_sequence=0,source_as_of=None,semantics='CUMULATIVE',certified=True)
            for unit in sorted(local))
        h=HistoricalResult(race,observations)
        require(h.votes==statewide,'Normalized county/state sums mismatch')
        self._histories[key]=h
        return h

    def definition(self,race,rules,roster):
        for key,spec in self.review['elections'].items():
            expected=self.history(key).race
            if race.race_id==expected.race_id:
                require(rules==self.raw(spec['rules']) and roster==self.raw(spec['roster']),
                        'Official definition raw evidence mismatch')
                require(race==expected,'Official person/rule/roster definition mismatch')
                return expected
        raise ValueError('Unreviewed official election')

    def result(self,race,observation,raw):
        for key,spec in self.review['elections'].items():
            h=self.history(key)
            if h.race==race:
                require(raw==self.raw(spec['results']),'Official final release bytes mismatch')
                expected=next((o for o in h.observations if o.coverage==observation.coverage),None)
                require(expected is not None and observation==expected,'Official result normalization/provenance mismatch')
                return OfficialResult(expected,True,'FINAL')
        raise ValueError('Unreviewed official result')

    def validate_selection(self,race,selection,store):
        key=next((k for k in self.review['elections'] if self.history(k).race==race),None)
        require(key is not None and selection==self.selection(key),
                'Missing/changed supporting official evidence selection')
        for e in selection.catalog:
            require(store.get(e.raw_payload)==self.raw(e.source_id.removeprefix('official:')),
                    'Missing supporting official raw evidence')

    def reconciliation(self,*args):
        raise ValueError('No external source reconciliation authority installed')

    def selection(self,key):
        h=self.history(key); spec=self.review['elections'][key]
        envelopes={e.evidence_id:e for e in h.evidence}
        for source in spec['supporting_sources']:
            e=self.envelope(source,'OTHER');envelopes[e.evidence_id]=e
        catalog=tuple(sorted(envelopes.values(),key=lambda e:e.receipt_key))
        return EvidenceSelection(cutoff=max(e.received_at for e in catalog),catalog=catalog,
                                 selected_ids=tuple(e.evidence_id for e in catalog))


def build(output):
    """Offline promotion: verify every byte, decode, materialize, independently reverify."""
    output.mkdir(parents=True,exist_ok=True)
    adapter=CertifiedArchive(); store=ArtifactStore(output/'artifacts'); results=[]
    for key,spec in adapter.review['elections'].items():
        h=adapter.history(key); selection=adapter.selection(key)
        for e in selection.catalog:
            source=e.source_id.removeprefix('official:')
            require(store.put(adapter.raw(source))==e.raw_payload,'Stored source mismatch')
        outcome=materialize_historical_outcome(h,selection,store,official_adapter=adapter)
        # A fresh policy instance redecodes original official bytes.
        verified=verify_outcome(outcome,store,official_adapter=CertifiedArchive())
        definition_ref=store.save(h.race)
        history_ref=store.save(historical_payload(h))
        compatible=True
        try: party_axis(h.race)
        except ValueError: compatible=False
        results.append(dict(key=key,race_id=h.race.race_id,origin=outcome.origin,
            county_count=len(h.observations),votes=list(h.votes),candidate_ids=list(outcome.candidate_ids),
            definition=definition_ref.sha256,history=history_ref.sha256,materialization=outcome.materialization.sha256,
            certified_label_eligible=True,current_fitter_axis_compatible=compatible,
            current_scorer_roster_eligible=all(c.winner_eligibility=='ELIGIBLE' for c in h.race.candidates),
            available_at=max(e.received_at for e in selection.catalog).isoformat(),
            historical_preelection_replay_eligible=False,
            selection=json.loads(canonical_json(selection))))
    report=dict(schema_version=1,adapter_version='reviewed-official-canvass-v1',
        adapter_sha256=digest(Path(__file__).read_bytes()),review_sha256=digest((HERE/'review.json').read_bytes()),
        certified_label_eligible_elections=len(results),
        unique_counties=len({o.coverage.unit_id for k in adapter.review['elections'] for o in adapter.history(k).observations}),
        parser_version=__import__('pypdf').__version__,certified_election_county_pairs=sum(r['county_count'] for r in results),
        current_fitter_axis_compatible_elections=sum(r['current_fitter_axis_compatible'] for r in results),
        current_scorer_roster_eligible_elections=sum(r['current_scorer_roster_eligible'] for r in results),
        historical_fit_examples=0,historical_preelection_replay_eligible_elections=0,
        elections=results,blockers=adapter.review['blockers'])
    dump(output/'eligibility.json',report)
    # Keep small normalized artifacts separately, without duplicating source PDFs.
    normalized=output/'normalized'; normalized.mkdir(exist_ok=True)
    for entry in results:
        for field in ('definition','history','materialization'):
            digest_value=entry[field]
            raw=store.get(ArtifactRef(uri='sha256:'+digest_value,sha256=digest_value))
            target=normalized/(digest_value+'.json')
            if target.exists(): require(target.read_bytes()==raw,'Immutable normalized artifact conflict')
            else: target.write_bytes(raw)
    return report
