"""Dedicated research reservation ledger; never used by a broker or approval UI.

Filled/unknown reservations retain their FULL allowance conservatively, including
exit fees. No sale or settlement credits exist. Use a fresh research-only DB.
"""
from fractions import Fraction as F
import hashlib
import sqlite3
from .research import Action, Exposure, Portfolio


class ResearchLedger:
    def __init__(self, path):
        self.path = str(path)
        with sqlite3.connect(self.path) as db:
            tables = {r[0] for r in db.execute("SELECT name FROM sqlite_master WHERE type='table'")}
            if tables and tables != {'research_reservations_v1'}:
                raise ValueError('Use a dedicated research database')
            db.execute('''CREATE TABLE IF NOT EXISTS research_reservations_v1
                (intent TEXT PRIMARY KEY, digest TEXT NOT NULL, race TEXT NOT NULL,
                 risk_group TEXT NOT NULL, debit TEXT NOT NULL, state TEXT NOT NULL)''')

    @staticmethod
    def _portfolio(db):
        groups = {}
        for race, group, debit, state in db.execute(
                "SELECT race,risk_group,debit,state FROM research_reservations_v1 WHERE state != 'ZERO_FILL_CONFIRMED'"):
            if state not in ('PENDING', 'UNKNOWN', 'FILLED'):
                raise ValueError('Unknown research accounting state')
            amount = F(debit)
            if amount <= 0:
                raise ValueError('Invalid reservation')
            prior = groups.get(race, (group, F(0), F(0), False))
            if prior[0] != group:
                raise ValueError('Conflicting correlation group')
            groups[race] = (group, prior[1] + (amount if state == 'FILLED' else 0),
                            prior[2] + (amount if state != 'FILLED' else 0),
                            prior[3] or state == 'FILLED')
        return Portfolio(tuple(Exposure(r, spent, pending, F(0), entered, group)
                               for r, (group, spent, pending, entered) in sorted(groups.items())))

    def snapshot(self):
        with sqlite3.connect(self.path) as db:
            return self._portfolio(db)

    def reserve(self, intent, decision, now):
        if (decision.action != Action.PROPOSE_ENTRY or decision.maximum_debit is None or
                decision.book is None or not decision.created <= now < decision.expires or
                not decision.human_approval_required):
            raise ValueError('Unusable research proposal')
        digest = hashlib.sha256(repr(decision).encode()).hexdigest()
        with sqlite3.connect(self.path, timeout=30) as db:
            db.execute('BEGIN IMMEDIATE')
            prior = db.execute('SELECT digest,state FROM research_reservations_v1 WHERE intent=?', (intent,)).fetchone()
            if prior:
                if prior[0] != digest:
                    raise ValueError('Intent content conflict')
                return prior[1]
            checks = self._portfolio(db).checks(decision.book.race, decision.policy.group,
                                                decision.maximum_debit, decision.policy.group_cap)
            if not all(ok for _, ok in checks):
                raise ValueError('Atomic research budget/slot/stress refusal')
            db.execute('INSERT INTO research_reservations_v1 VALUES (?,?,?,?,?,?)',
                       (intent, digest, decision.book.race, decision.policy.group,
                        str(decision.maximum_debit), 'PENDING'))
        return 'PENDING'

    def resolve(self, intent, state):
        if state not in ('UNKNOWN', 'FILLED', 'ZERO_FILL_CONFIRMED'):
            raise ValueError('Explicit reconciliation result required')
        with sqlite3.connect(self.path) as db:
            db.execute('BEGIN IMMEDIATE')
            old = db.execute('SELECT state FROM research_reservations_v1 WHERE intent=?', (intent,)).fetchone()
            if old is None or (old[0] in ('FILLED', 'ZERO_FILL_CONFIRMED') and old[0] != state):
                raise ValueError('Terminal or missing intent')
            db.execute('UPDATE research_reservations_v1 SET state=? WHERE intent=?', (state, intent))
