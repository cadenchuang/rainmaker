"""Deterministic research decisions, using rational dollars and probabilities.

Inputs are immutable research observations, NOT trade eligibility certificates.
No object in this module can authorize an order. Production evidence adapters
are deliberately absent; callers must independently verify retained artifacts.
"""
from dataclasses import dataclass, replace
from enum import Enum
from fractions import Fraction as F


def exact(value):
    if type(value) not in (str, int, F):
        raise ValueError('Use integer, rational or decimal-string units; never floats')
    return F(value)


def probability(value):
    value = exact(value)
    if not 0 <= value <= 1:
        raise ValueError('Probability outside [0,1]')
    return value


class Action(str, Enum):
    PROPOSE_ENTRY = 'PROPOSE_ENTRY'
    SKIP = 'SKIP'
    BLOCKED = 'BLOCKED'
    HOLD = 'HOLD'
    RECOMMEND_REDUCE = 'RECOMMEND_REDUCE'
    RECOMMEND_EXIT = 'RECOMMEND_EXIT'


@dataclass(frozen=True)
class Forecast:
    forecast_id: str
    model_version: str
    counting_state_id: str
    evidence_manifest: str
    race: str
    rules: str
    payout_mapping: str
    cutoff: int
    generated: int
    yes_nominal: F
    yes_lower: F | None
    yes_upper: F | None
    method: str
    confidence: F | None
    calibration_artifact: str
    validation_report: str
    supported_regime: str
    stress_results: tuple[str, ...] = ()
    quality_flags: tuple[str, ...] = ()
    invalidated: bool = False

    def __post_init__(self):
        for name in ('yes_nominal', 'yes_lower', 'yes_upper', 'confidence'):
            if getattr(self, name) is not None:
                object.__setattr__(self, name, probability(getattr(self, name)))
        if ((self.yes_lower is not None and self.yes_lower > self.yes_nominal) or
                (self.yes_upper is not None and self.yes_upper < self.yes_nominal)):
            raise ValueError('Inconsistent probability interval')
        for name in ('stress_results', 'quality_flags'):
            if type(getattr(self, name)) is not tuple:
                raise ValueError('Immutable evidence required')

    def conservative(self, side):
        if side == 'YES':
            return self.yes_lower
        if side == 'NO':
            return None if self.yes_upper is None else 1 - self.yes_upper
        raise ValueError('Unknown outcome')

    def faults(self):
        required = (self.forecast_id, self.model_version, self.counting_state_id,
                    self.evidence_manifest, self.race, self.rules, self.payout_mapping,
                    self.calibration_artifact, self.validation_report, self.supported_regime)
        faults = []
        if not all(required):
            faults.append('Missing statistical support or counting lineage')
        if self.method not in ('CONFIDENCE', 'CREDIBLE', 'STRESS'):
            faults.append('Unsupported uncertainty method')
        if self.method in ('CONFIDENCE', 'CREDIBLE') and self.confidence is None:
            faults.append('Missing uncertainty level')
        if self.method == 'STRESS' and not self.stress_results:
            faults.append('Missing stress evidence')
        if self.invalidated or self.quality_flags:
            faults.append('Forecast invalidated or degraded')
        if self.cutoff > self.generated:
            faults.append('Invalid forecast chronology')
        return tuple(faults)


@dataclass(frozen=True)
class Book:
    book_id: str
    race: str
    rules: str
    outcome: str
    observed: int
    received: int
    asks: tuple[tuple[F, int], ...]
    bids: tuple[tuple[F, int], ...]
    synchronized: bool = True
    provenance: str = 'SYNTHETIC'
    tick: F = F(1, 100)

    def __post_init__(self):
        object.__setattr__(self, 'tick', exact(self.tick))
        if not F(1, 10000) <= self.tick < 1 or (1 / self.tick).denominator != 1:
            raise ValueError('Unsupported exact price tick')
        if self.outcome not in ('YES', 'NO'):
            raise ValueError('Unknown outcome')
        for name in ('asks', 'bids'):
            levels = getattr(self, name)
            if type(levels) is not tuple or any(type(x) is not tuple for x in levels):
                raise ValueError('Immutable depth required')
            normalized = tuple((probability(p), q) for p, q in levels)
            if any(type(q) is not int or q <= 0 for _, q in normalized):
                raise ValueError('Invalid whole-contract depth')
            prices = [p for p, _ in normalized]
            if any(not 0 < p < 1 or (p / self.tick).denominator != 1 for p in prices):
                raise ValueError('Off-tick executable price')
            if len(set(prices)) != len(prices) or prices != sorted(prices, reverse=name == 'bids'):
                raise ValueError('Unsorted or duplicate levels')
            object.__setattr__(self, name, normalized)
        if self.asks and self.bids and self.bids[0][0] > self.asks[0][0]:
            raise ValueError('Crossed book')


def sweep(levels, quantity):
    if type(quantity) is not int or quantity <= 0:
        raise ValueError('Positive whole quantity required')
    left, cost, tail = quantity, F(0), None
    for price, available in levels:
        take = min(left, available)
        cost += take * price
        left -= take
        tail = price
        if left == 0:
            return cost, tail
    return None  # No invented liquidity.


@dataclass(frozen=True)
class FeeTable:
    """Retained, applicable per-fill fee quotes (not a hardcoded venue schedule).

    Each row is (BUY/SELL, exact price, quantity, fee in dollars). Consumers
    must supply ALL possible fill quantities at the limit. Missing rows block.
    This deliberately restrictive adapter bounds arbitrary IOC partial fills by
    reserving the sum of the worst per-contract fee for each contract.
    """
    version: str
    artifact: str
    rules: str
    effective: int
    expires: int
    rows: tuple[tuple[str, F, int, F], ...]

    def __post_init__(self):
        if type(self.rows) is not tuple or any(type(r) is not tuple for r in self.rows):
            raise ValueError('Immutable fee rows required')
        rows = tuple((s, probability(p), q, exact(f)) for s, p, q, f in self.rows)
        if any(s not in ('BUY', 'SELL') or type(q) is not int or q <= 0 or fee < 0
               for s, _, q, fee in rows):
            raise ValueError('Invalid fee row')
        if len({r[:3] for r in rows}) != len(rows):
            raise ValueError('Duplicate fee row')
        object.__setattr__(self, 'rows', rows)

    def reserve(self, side, prices, quantity):
        table = {(s, p, q): fee for s, p, q, fee in self.rows}
        rates = []
        for price in prices:
            for q in range(1, quantity + 1):
                fee = table.get((side, price, q))
                if fee is None:
                    return None
                rates.append(fee / q)
        return quantity * max(rates) if rates else None


@dataclass(frozen=True)
class Exposure:
    race: str
    spent: F
    pending: F
    exit_reserve: F
    entered: bool
    group: str

    def __post_init__(self):
        for name in ('spent', 'pending', 'exit_reserve'):
            value = exact(getattr(self, name))
            if value < 0:
                raise ValueError('Negative gross debit')
            object.__setattr__(self, name, value)

    @property
    def committed(self):
        return self.spent + self.pending + self.exit_reserve


@dataclass(frozen=True)
class Portfolio:
    exposures: tuple[Exposure, ...] = ()
    reconciled: bool = True

    def __post_init__(self):
        if type(self.exposures) is not tuple or len({e.race for e in self.exposures}) != len(self.exposures):
            raise ValueError('Unique immutable canonical race exposures required')

    def checks(self, race, group, debit, group_cap):
        rows = self.exposures
        existing = next((e for e in rows if e.race == race), None)
        slots = {e.race for e in rows if e.entered or e.pending > 0}
        return (
            ('reconciled', self.reconciled),
            ('campaign_gross', sum((e.committed for e in rows), F(0)) + debit <= 200),
            ('race_gross', (existing.committed if existing else 0) + debit <= 50),
            ('race_slots', len(slots | {race}) <= 4),
            ('correlation_stress', bool(group) and group_cap is not None and
             (existing is None or existing.group == group) and
             sum((e.committed for e in rows if e.group == group), F(0)) + debit <= group_cap),
        )


@dataclass(frozen=True)
class Policy:
    version: str
    allowlist: tuple[tuple[str, str, str], ...]  # canonical race, rules hash, US office
    edge: F
    allocation: F
    max_age: int
    lifetime: int
    group: str
    group_cap: F | None
    sizing: str = 'FIXED'
    fraction: F = F(1, 10)
    kelly_supported: bool = False

    def __post_init__(self):
        for name in ('edge', 'allocation', 'fraction', 'group_cap'):
            if getattr(self, name) is not None:
                value = exact(getattr(self, name))
                if value < 0:
                    raise ValueError('Negative policy value')
                object.__setattr__(self, name, value)
        if type(self.allowlist) is not tuple or any(type(x) is not tuple for x in self.allowlist):
            raise ValueError('Immutable allowlist required')
        if self.edge not in tuple(F(c, 100) for c in (1, 2, 3, 5, 8)):
            raise ValueError('Unregistered edge candidate')
        if not 0 < self.fraction <= 1 or self.max_age <= 0 or self.lifetime <= 0:
            raise ValueError('Invalid sizing or freshness')


@dataclass(frozen=True)
class Decision:
    action: Action
    forecast: Forecast | None
    book: Book | None
    fees: FeeTable | None
    policy: Policy
    created: int
    expires: int
    conservative_probability: F | None = None
    edge: F | None = None
    quantity: int | None = None
    purchase_cost: F | None = None
    limit: F | None = None
    maximum_debit: F | None = None
    exit_reserve: F | None = None
    risk_checks: tuple[tuple[str, bool], ...] = ()
    reasons: tuple[str, ...] = ()
    human_approval_required: bool = True


def evaluate(forecast, book, fees, portfolio, policy, now, *, max_quantity=100):
    """Proposals only. Worst-limit partial fills must independently clear edge.

    The sweep cost is displayed exactly; limit * quantity and conservative fee
    reserves govern the proposal. A cheaper early fill never subsidizes a tail.
    """
    result = Decision(Action.BLOCKED, forecast, book, fees, policy, now, now + policy.lifetime)
    if type(max_quantity) is not int or not 0 < max_quantity <= 10000:
        raise ValueError('Bounded positive quantity required')
    if forecast is None or book is None or fees is None:
        return replace(result, reasons=('Missing forecast, executable depth or applicable fees',))
    faults = list(forecast.faults())
    if not any((forecast.race, forecast.rules, office) in policy.allowlist
               for office in ('US_SENATE', 'US_GOVERNOR')):
        faults.append('Race/rules not allowlisted')
    if (book.race, book.rules) != (forecast.race, forecast.rules) or fees.rules != book.rules:
        faults.append('Race/rules mismatch')
    if not (forecast.cutoff <= forecast.generated <= book.received <= now and
            book.observed <= book.received and now - book.observed <= policy.max_age and
            now - forecast.cutoff <= policy.max_age and book.synchronized):
        faults.append('Stale, future or unsynchronized observations')
    if not (fees.version and fees.artifact and fees.effective <= book.observed <= now < fees.expires):
        faults.append('Unknown or expired fee policy')
    p = forecast.conservative(book.outcome)
    if p is None:
        faults.append('Missing selected-outcome bound')
    if not portfolio.reconciled or not policy.group or policy.group_cap is None:
        faults.append('Missing reconciled portfolio/stress policy')
    if policy.sizing not in ('FIXED', 'EDGE', 'KELLY', 'UNCERTAINTY'):
        faults.append('Unknown sizing policy')
    if policy.sizing == 'KELLY' and not policy.kelly_supported:
        faults.append('Unsupported Kelly assumptions')
    if faults:
        return replace(result, reasons=tuple(faults))
    result = replace(result, conservative_probability=p, expires=min(result.expires,
                     fees.expires, book.observed + policy.max_age, forecast.cutoff + policy.max_age))
    candidates, missing_fees, failed_checks = [], False, ()
    for q in range(1, max_quantity + 1):
        swept = sweep(book.asks, q)
        if swept is None:
            break
        cost, limit = swept
        # Include price improvement and any fragmentation at every legal tick.
        prices = tuple(i * book.tick for i in range(1, int(limit / book.tick) + 1))
        fee = fees.reserve('BUY', prices, q)
        exit_fee = fees.reserve('SELL', tuple(i * book.tick for i in range(1, int(1 / book.tick))), q)
        if fee is None or exit_fee is None:
            missing_fees = True
            continue
        edge = p - limit - fee / q
        if edge <= policy.edge:
            continue
        debit = q * limit + fee + exit_fee
        allocation = policy.allocation
        if policy.sizing == 'EDGE':
            allocation *= edge / (edge + policy.edge)
        elif policy.sizing == 'UNCERTAINTY':
            if forecast.yes_lower is None or forecast.yes_upper is None:
                missing_fees = True
                continue
            allocation *= 1 - (forecast.yes_upper - forecast.yes_lower)
        elif policy.sizing == 'KELLY':
            unit = limit + fee / q
            if not 0 < unit < 1:
                continue
            allocation *= policy.fraction * max(F(0), (p - unit) / (1 - unit))
        checks = portfolio.checks(book.race, policy.group, debit, policy.group_cap)
        if debit <= allocation and all(ok for _, ok in checks):
            candidates.append(replace(result, action=Action.PROPOSE_ENTRY, quantity=q,
                edge=edge, purchase_cost=cost, limit=limit, maximum_debit=debit,
                exit_reserve=exit_fee, risk_checks=checks,
                reasons=('Research IOC proposal; exact-order human approval required',)))
        else:
            failed_checks = checks
    if candidates:
        return candidates[-1]
    return replace(result, action=Action.BLOCKED if missing_fees or any(not ok for _, ok in failed_checks) else Action.SKIP,
                   risk_checks=failed_checks,
                   reasons=('Incomplete fill-fee coverage' if missing_fees else 'No feasible quantity clears strict edge, sizing and risk',))


def review_position(forecast, book, fees, policy, now, quantity, *,
                    invalidation_exit=False, risk_reduce=False, entry_unit_cost=None,
                    stop_loss=None, economic_exit=False):
    """Forward value uses the upper settlement bound as a cautious sell hurdle.

    Entry cost is used ONLY by the explicitly selected stop-loss benchmark.
    Unknown data prompts review, never forced liquidation.
    """
    base = Decision(Action.BLOCKED, forecast, book, fees, policy, now, now + policy.lifetime,
                    quantity=quantity, reasons=('Block new entries; review position: unknown data',))
    if forecast is None or book is None or fees is None:
        return base
    if forecast.invalidated and invalidation_exit:
        return replace(base, action=Action.RECOMMEND_EXIT, reasons=('Forecast invalidated; human review of exit required',))
    validated = evaluate(forecast, book, fees, Portfolio(), policy, now, max_quantity=1)
    if validated.action == Action.BLOCKED:
        return replace(base, reasons=validated.reasons)
    if risk_reduce:
        return replace(base, action=Action.RECOMMEND_REDUCE, reasons=('Portfolio risk reduction proposal',))
    sale = sweep(book.bids, quantity)
    if sale is None:
        return base
    fee = fees.reserve('SELL', tuple(i * book.tick for i in range(int(sale[1] / book.tick), int(1 / book.tick))), quantity)
    if fee is None:
        return base
    net = sale[0] - fee
    upper = forecast.yes_upper if book.outcome == 'YES' else (None if forecast.yes_lower is None else 1 - forecast.yes_lower)
    if economic_exit and upper is None:
        return base
    if economic_exit and net > quantity * upper:
        return replace(base, action=Action.RECOMMEND_EXIT, reasons=('Executable net sale exceeds upper settlement value',))
    if stop_loss is not None:
        loss = probability(stop_loss)
        if entry_unit_cost is None:
            return base
        if net < quantity * exact(entry_unit_cost) * (1 - loss):
            return replace(base, action=Action.RECOMMEND_EXIT, reasons=('Fixed-percent stop-loss benchmark only',))
    return replace(base, action=Action.HOLD, reasons=('Hold-to-settlement baseline',))
