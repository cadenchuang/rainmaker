"""Authentic archives, conservative availability, and existing-contract handoff.

A source's report-generation timestamp is NOT a historical receipt. Audit replay
can display that sequence; forecast replay requires documented actual receipts.
No changes to the shared interchange contracts are needed.
"""
from dataclasses import dataclass
from datetime import datetime, timezone
from hashlib import sha256
from io import BytesIO
import json
from pathlib import Path
import re
from zoneinfo import ZoneInfo

from .contracts import (CountingObservation, Coverage, VoteQuantities, validate_count)
from .sources.totals import replay


def instant(value):
    at = datetime.fromisoformat(value) if isinstance(value, str) else value
    if not isinstance(at, datetime) or at.utcoffset() is None:
        raise ValueError('Aware timestamp required')
    return at.astimezone(timezone.utc)


@dataclass(frozen=True)
class ArchiveTiming:
    downloaded_at: datetime
    ingested_at: datetime
    original_received_at: datetime | None = None
    published_at: datetime | None = None
    estimated_publication_at: datetime | None = None
    publication_basis: str | None = None

    def __post_init__(self):
        for name in ('downloaded_at', 'ingested_at', 'original_received_at',
                     'published_at', 'estimated_publication_at'):
            if getattr(self, name) is not None:
                object.__setattr__(self, name, instant(getattr(self, name)))
        if self.downloaded_at > self.ingested_at:
            raise ValueError('Ingest precedes download')
        if self.original_received_at and self.original_received_at > self.downloaded_at:
            raise ValueError('Original receipt after download')
        if (self.published_at or self.estimated_publication_at) and not self.publication_basis:
            raise ValueError('Publication provenance required')
        if self.published_at and self.published_at > (self.original_received_at or self.downloaded_at):
            raise ValueError('Publication after receipt')

    def available_at(self, mode='ACTUAL_RECEIPT'):
        if mode == 'ACTUAL_RECEIPT':
            if self.original_received_at is None:
                raise ValueError('Historical receipt unknown; point-in-time backtest refused')
            return self.original_received_at
        if mode == 'DOWNLOAD':
            return self.downloaded_at
        raise ValueError('Estimated publication is audit-only, never a forecast receipt')


@dataclass(frozen=True)
class HawaiiReport:
    unit_id: str
    office: str
    generated_at: datetime
    sequence: int
    candidates: tuple[str, ...]
    votes: tuple[int, ...]
    blanks: int
    overvotes: int
    final: bool


SCOPES = {'Statewide': 'US:HI', 'County of Hawaii': 'US:HI:15001',
          'County of Maui': 'US:HI:15009', 'County of Kauai': 'US:HI:15007',
          'City and County of Honolulu': 'US:HI:15003',
          'City & County of Honolulu': 'US:HI:15003'}


def hawaii_2022(raw):
    """Parse first-page 2022 official summary PDF; no OCR or inferred identities.

    Report ordering can change with vote rank. Candidate labels are preserved,
    then a reviewed identity map must bind them to the caller's race roster.
    """
    from pypdf import PdfReader
    text = PdfReader(BytesIO(raw)).pages[0].extract_text()
    lines = [line.strip() for line in text.splitlines() if line.strip()]
    match = re.fullmatch(r'GENERAL ELECTION 2022 - State of Hawaii - (.+)', lines[0])
    if not match or match[1] not in SCOPES or lines[1] != 'November 8, 2022':
        raise ValueError('Unsupported election/geography')
    stamp = re.search(r'Printed on: (\d{2}/\d{2}/\d{4} at \d{2}:\d{2}:\d{2} [ap]m)', text)
    if not stamp:
        raise ValueError('Missing generation timestamp')
    at = datetime.strptime(stamp[1], '%m/%d/%Y at %I:%M:%S %p').replace(tzinfo=ZoneInfo('Pacific/Honolulu'))
    final = 'FINAL REPORT' in lines
    run = re.search(r'\bRun (\d+)\b', text)
    if not final and not run:
        raise ValueError('Missing official run')
    result = []
    for title, office in [('U.S. Senator', 'US_SENATE'),
                          ('Governor and Lieutenant Governor', 'GOVERNOR')]:
        start = lines.index(title) + 1
        end = lines.index('Blank Votes:', start)
        block = lines[start:end]
        candidates, votes = [], []
        i = 0
        while i < len(block):
            if not re.match(r'^\([A-Z]+\) ', block[i]):
                raise ValueError('Unrecognized candidate layout')
            label = block[i]
            i += 1
            if office == 'GOVERNOR':
                if i + 3 >= len(block) or block[i] != 'For GOVERNOR' or block[i+2] != 'For LIEUTENANT GOVERNOR':
                    raise ValueError('Unexpected governor ticket')
                label += ' / ' + block[i+1]
                i += 3
            if i+1 >= len(block) or not re.fullmatch(r'[\d,]+', block[i]) or not re.fullmatch(r'\d+\.\d+%', block[i+1]):
                raise ValueError('Invalid candidate count')
            candidates.append(label); votes.append(int(block[i].replace(',', ''))); i += 2
        if len(candidates) != len(set(candidates)):
            raise ValueError('Duplicate candidate')
        over = lines.index('Over Votes:', end)
        result.append(HawaiiReport(SCOPES[match[1]], office, at.astimezone(timezone.utc),
            int(at.timestamp()), tuple(candidates), tuple(votes),
            int(lines[end+1].replace(',', '')), int(lines[over+1].replace(',', '')), final))
    return tuple(result)


def observations(race, reports, evidence, identity_map, *, corrections=None):
    """Bind authentic reports to reviewed race and retained actual/download receipt.

    Missing candidate labels stay None, never zero. No automatic correction
    authority is inferred from a decrease. Source generation times remain as-of.
    """
    if race.election_date.year < 2015 or race.election_date.isoformat() != '2022-11-08' or race.state != 'HI':
        raise ValueError('Unsupported historical race')
    corrections = corrections or {}
    result = []
    roster = tuple(c.candidate_id for c in race.candidates)
    for report in reports:
        if report.office != race.office:
            continue
        mapped = {}
        for label, count in zip(report.candidates, report.votes):
            candidate = identity_map[label]  # Unknown identity fails closed.
            if candidate not in roster or candidate in mapped:
                raise ValueError('Invalid/duplicate candidate mapping')
            mapped[candidate] = count
        base = corrections.get(report.unit_id)
        obs = CountingObservation(observation_id=f'{evidence.evidence_id}:{race.office}:{report.unit_id}',
            race_id=race.race_id, race_definition=race.ref, evidence=evidence,
            coverage=Coverage(unit_id=report.unit_id, ballot_method='ALL'), candidate_ids=roster,
            votes=tuple(mapped.get(c) for c in roster),
            quantities=VoteQuantities(valid_contest_votes=sum(report.votes),
                undervotes=report.blanks, overvotes=report.overvotes),
            reporting_status='PARTIAL', completeness=(), source_sequence=report.sequence,
            source_as_of=report.generated_at, semantics='CORRECTION' if base else 'CUMULATIVE',
            base_observation_id=base, certified=False)
        validate_count(race, obs)
        result.append(obs)
    return tuple(result)


def retain_archive(store, entry, raw, *, ingested_at):
    """Import original bytes without backdating the SourceStore receipt."""
    if sha256(raw).hexdigest() != entry['sha256']:
        raise ValueError('Archive checksum mismatch')
    timing = ArchiveTiming(instant(entry['downloaded_at']), instant(ingested_at),
                           original_received_at=entry.get('received_at'), published_at=entry.get('published_at'),
                           publication_basis=entry.get('publication_basis'))
    return store.retain('hi-official-2022-archive', entry['url'], entry['url'], raw,
        received_at=timing.downloaded_at, receipt_id='archive:'+sha256(json.dumps(entry, sort_keys=True).encode()).hexdigest(),
        metadata=dict(entry, ingested_at=timing.ingested_at.isoformat(),
                      timing_policy='DOWNLOAD; original receipt unknown unless separately documented'))


def replay_at(race, history, cutoff):
    """Contract-compatible replay strictly by evidence receipt; no final side input."""
    cutoff = instant(cutoff)
    return replay(race, tuple(o for o in history if o.evidence.received_at <= cutoff))


def audit_archive(directory):
    """Offline authentic report sequence and deterministic digest, NOT backtest inputs."""
    directory = Path(directory)
    entries = json.loads((directory/'manifest.json').read_text())
    records = []
    for entry in entries:
        raw = (directory/entry['file']).read_bytes()
        if sha256(raw).hexdigest() != entry['sha256']:
            raise ValueError('Archive checksum mismatch')
        for report in hawaii_2022(raw):
            records.append(dict(file=entry['file'], unit=report.unit_id, office=report.office,
                generated_at=report.generated_at.isoformat(), final=entry.get('role') == 'FINAL_COMPARATOR',
                candidates=list(report.candidates), votes=list(report.votes)))
    records.sort(key=lambda r: (r['generated_at'], r['unit'], r['office'], r['file']))
    encoded = json.dumps(records, sort_keys=True, separators=(',', ':')).encode()
    return dict(reports=len(entries), updates=sum(not r['final'] for r in records),
                final_comparators=sum(r['final'] for r in records), sha256=sha256(encoded).hexdigest(), records=records)


if __name__ == '__main__':
    import sys
    print(json.dumps(audit_archive(sys.argv[1] if len(sys.argv)>1 else Path(__file__).parent/'archives/hawaii'), indent=2))
