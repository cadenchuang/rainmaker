"""Research replay accounting, deliberately separate from forecast accuracy.

This reducer consumes realized fills, not displayed quotes assumed to fill.
Authenticity must be established outside this module. No parameter optimizer.
"""
from dataclasses import dataclass
from fractions import Fraction as F
from .research import exact

EDGE_CANDIDATES = tuple(F(c, 100) for c in (1, 2, 3, 5, 8))
SIZING_CANDIDATES = ('FIXED', 'EDGE', 'KELLY', 'UNCERTAINTY')
EXIT_CANDIDATES = ('INVALIDATION', 'RISK', 'ECONOMIC', 'STOP_LOSS', 'SETTLEMENT')


@dataclass(frozen=True)
class Trial:
    configuration: str
    trained_through: int
    validation_start: int
    validation_end: int
    holdout_start: int
    tested: tuple[str, ...]

    def __post_init__(self):
        if not self.trained_through < self.validation_start <= self.validation_end < self.holdout_start:
            raise ValueError('Chronological whole-cycle splits required')
        if type(self.tested) is not tuple or self.configuration not in self.tested:
            raise ValueError('Retain all tried configurations')


@dataclass(frozen=True)
class Fill:
    time: int
    forecast_available: int
    book_available: int
    outcome_available: int
    race: str
    side: str
    quantity: int
    dollars: F  # actual total principal/proceeds, not a unit price
    fee: F
    provenance: str
    observation_id: str

    def __post_init__(self):
        for name in ('dollars', 'fee'):
            value = exact(getattr(self, name))
            if value < 0:
                raise ValueError('Negative cash amount')
            object.__setattr__(self, name, value)
        if type(self.quantity) is not int or self.quantity <= 0 or not self.observation_id:
            raise ValueError('Invalid fill identity or quantity')
        if self.side not in ('BUY', 'SELL', 'SETTLE') or self.provenance not in ('EXECUTABLE_DEPTH', 'APPROXIMATE_PRICE', 'SYNTHETIC'):
            raise ValueError('Unknown replay semantics')
        if max(self.forecast_available, self.book_available) > self.time:
            raise ValueError('Future forecast/price leakage')
        if self.side == 'SETTLE' and self.outcome_available > self.time:
            raise ValueError('Future outcome leakage')


@dataclass(frozen=True)
class ReplayReport:
    net_cash_pnl: F
    max_cash_drawdown: F
    return_on_committed: F | None
    trades: int
    open_contracts: tuple[tuple[str, int], ...]
    evidence: str
    limitations: tuple[str, ...]


def summarize(fills):
    if type(fills) is not tuple or tuple(sorted(fills, key=lambda f: f.time)) != fills:
        raise ValueError('Immutable chronological fills required')
    if len({f.observation_id for f in fills}) != len(fills):
        raise ValueError('Duplicate fill')
    inventory, cash, peak, drawdown, committed, trades = {}, F(0), F(0), F(0), F(0), 0
    for fill in fills:
        held = inventory.get(fill.race, 0)
        if fill.side == 'BUY':
            inventory[fill.race] = held + fill.quantity
            cash -= fill.dollars + fill.fee
            committed += fill.dollars + fill.fee
            trades += 1
        else:
            if fill.quantity > held:
                raise ValueError('Sale/settlement exceeds replay inventory')
            inventory[fill.race] = held - fill.quantity
            cash += fill.dollars - fill.fee
            committed += fill.fee
            trades += fill.side == 'SELL'
        peak = max(peak, cash)
        drawdown = max(drawdown, peak - cash)
    open_positions = tuple(sorted((r, q) for r, q in inventory.items() if q))
    evidence = 'SYNTHETIC' if not fills or any(f.provenance == 'SYNTHETIC' for f in fills) else (
        'APPROXIMATE_PRICE' if any(f.provenance == 'APPROXIMATE_PRICE' for f in fills) else 'EXECUTABLE_DEPTH')
    return ReplayReport(cash, drawdown, None if not committed or open_positions else cash / committed,
                        trades, open_positions, evidence,
                        ('Cash drawdown is not marked-to-market portfolio drawdown',
                         'Open inventory is unvalued; net cash is P&L only when closed',
                         'Correlation requires independent joint race history; unavailable here',
                         'Provenance labels require independently authenticated source records',
                         'No settings selected or profitability established'))
