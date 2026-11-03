from concurrent.futures import ThreadPoolExecutor
from dataclasses import replace
from fractions import Fraction as F
import ast
from pathlib import Path
import pytest
from strategy.research import (Action, Forecast, Book, FeeTable, Policy, Portfolio,
                               Exposure, evaluate, review_position, sweep, exact)
from strategy.ledger import ResearchLedger
from strategy.replay import Fill, Trial, summarize


def inputs(race='PA'):
    forecast = Forecast('f', 'v', 'count', 'manifest', race, 'rules', 'map', 95, 96,
                        '0.3', '0.27', '0.4', 'CONFIDENCE', '.95', 'cal', 'report', 'counting')
    book = Book('b', race, 'rules', 'YES', 97, 98, ((F('.21'), 10), (F('.25'), 10)),
                ((F('.20'), 20),))
    fees = FeeTable('fixture-v1', 'synthetic-only', 'rules', 0, 200,
                    tuple((side, p, q, F('.01') * q) for side in ('BUY', 'SELL')
                          for p in (F(i,100) for i in range(1,100)) for q in range(1, 21)))
    policy = Policy('research-v1', ((race, 'rules', 'US_SENATE'),), F('.03'), F(5),
                    10, 5, 'national', F(100))
    return forecast, book, fees, policy


def decision(race='PA'):
    f, b, fees, p = inputs(race)
    return evaluate(f, b, fees, Portfolio(), p, 100, max_quantity=20)


def test_exact_units_and_strict_three_cent_equality():
    f, b, fees, p = inputs()
    assert decision().action == Action.PROPOSE_ENTRY
    assert decision().quantity == 10
    assert decision().purchase_cost == F('2.1')
    assert evaluate(replace(f, yes_lower=F('.25')), b, fees, Portfolio(), p, 100).action == Action.SKIP
    for bad in (0.3, True):
        with pytest.raises(ValueError):
            exact(bad)
    with pytest.raises(ValueError):
        replace(f, yes_nominal='30')
    assert sweep(b.asks, 11) == (F('2.35'), F('.25'))
    assert sweep(b.asks, 21) is None


def test_no_complement_and_missing_uncertainty():
    f, b, fees, p = inputs()
    assert f.conservative('NO') == F('.6')
    assert evaluate(replace(f, yes_upper=None), replace(b, outcome='NO'), fees, Portfolio(), p, 100).action == Action.BLOCKED
    for changes in ({'calibration_artifact': ''}, {'supported_regime': ''}, {'method': 'MADE_UP'},
                    {'quality_flags': ('CONFLICT',)}, {'yes_lower': None}):
        assert evaluate(replace(f, **changes), b, fees, Portfolio(), p, 100).action == Action.BLOCKED


def test_partial_fill_fee_rounding_and_tail():
    f, b, fees, p = inputs()
    rows = tuple((s, price, q, F('.04') if s == 'BUY' and q == 1 else fee)
                 for s, price, q, fee in fees.rows)
    d = evaluate(f, b, replace(fees, rows=rows), Portfolio(), p, 100)
    assert d.action == Action.SKIP  # 1-contract rounding cannot be averaged away.
    assert decision().quantity == 10  # profitable early levels cannot subsidize .25 tail
    assert evaluate(f, b, replace(fees, rows=()), Portfolio(), p, 100).action == Action.BLOCKED


@pytest.mark.parametrize('mode', ['future', 'stale', 'fees', 'missing', 'risk'])
def test_unknown_data_blocks(mode):
    f, b, fees, p = inputs()
    if mode == 'future':
        b = replace(b, received=101)
    elif mode == 'stale':
        b = replace(b, observed=80)
    elif mode == 'fees':
        fees = replace(fees, expires=100)
    elif mode == 'missing':
        f = None
    else:
        p = replace(p, group_cap=None)
    assert evaluate(f, b, fees, Portfolio(), p, 100).action == Action.BLOCKED


def test_caps_and_correlated_exposure():
    d = decision()
    assert not all(v for _, v in Portfolio((Exposure('PA', 49, 0, 0, True, 'national'),)).checks('PA', 'national', d.maximum_debit, 100))
    rows = tuple(Exposure(str(i), 40, 0, 0, True, 'national') for i in range(4))
    checks = dict(Portfolio(rows).checks('PA', 'national', d.maximum_debit, 100))
    assert not checks['race_slots'] and not checks['correlation_stress']
    assert not dict(Portfolio(rows).checks('PA', 'national', 41, 300))['campaign_gross']


def test_atomic_reservation_restart_unknown_and_slots(tmp_path):
    ledger = ResearchLedger(tmp_path / 'research.sqlite')
    d = replace(decision(), maximum_debit=F(40))
    with ThreadPoolExecutor(max_workers=8) as pool:
        def reserve(i):
            try:
                return ledger.reserve(str(i), d, 100)
            except ValueError:
                return 'REFUSED'
        results = list(pool.map(reserve, range(8)))
    assert results.count('PENDING') == 1  # race cap, serialized
    intent = str(results.index('PENDING'))
    ledger.resolve(intent, 'UNKNOWN')
    restarted = ResearchLedger(ledger.path)
    assert restarted.snapshot().exposures[0].pending == 40
    restarted.resolve(intent, 'FILLED')
    with pytest.raises(ValueError):
        restarted.resolve(intent, 'ZERO_FILL_CONFIRMED')
    assert restarted.snapshot().exposures[0].entered
    for i in range(3):
        other = replace(decision(str(i)), maximum_debit=F(1))
        ledger.reserve('race' + str(i), other, 100)
    with pytest.raises(ValueError):
        ledger.reserve('fifth', decision('fifth'), 100)
    ledger.resolve('race0', 'ZERO_FILL_CONFIRMED')
    ledger.reserve('fifth', decision('fifth'), 100)


def test_exit_forward_value_and_invalidation():
    f, b, fees, p = inputs()
    assert review_position(f, b, fees, p, 100, 2).action == Action.HOLD
    assert review_position(None, b, fees, p, 100, 2).action == Action.BLOCKED
    assert review_position(replace(f, invalidated=True), b, fees, p, 100, 2,
                           invalidation_exit=True).action == Action.RECOMMEND_EXIT
    assert review_position(f, b, fees, p, 100, 2, risk_reduce=True).action == Action.RECOMMEND_REDUCE
    high = replace(b, asks=((F('.51'), 20),), bids=((F('.5'), 20),))
    fee2 = fees
    for entry in ('0.1', '0.9'):
        assert review_position(f, high, fee2, p, 100, 2, entry_unit_cost=entry,
                               economic_exit=True).action == Action.RECOMMEND_EXIT
    assert review_position(f, b, fees, p, 100, 2, stop_loss='.1', entry_unit_cost='.5').action == Action.RECOMMEND_EXIT


def test_kelly_needs_support_and_sizing_candidates():
    f,b,fees,p = inputs()
    assert evaluate(f,b,fees,Portfolio(),replace(p,sizing='KELLY'),100).action == Action.BLOCKED
    for sizing in ('FIXED', 'EDGE', 'UNCERTAINTY'):
        assert evaluate(f,b,fees,Portfolio(),replace(p,sizing=sizing),100).quantity <= 10


def test_replay_cash_accounting_leakage_and_split_registry():
    buy = Fill(10, 8, 9, 30, 'PA', 'BUY', 2, '.4', '.02', 'SYNTHETIC', 'buy')
    settle = Fill(30, 8, 9, 30, 'PA', 'SETTLE', 2, 2, 0, 'SYNTHETIC', 'settle')
    r = summarize((buy, settle))
    assert r.net_cash_pnl == F('1.58') and r.max_cash_drawdown == F('.42')
    assert r.evidence == 'SYNTHETIC' and not r.open_contracts
    assert summarize((buy,)).return_on_committed is None
    with pytest.raises(ValueError):
        replace(buy, book_available=11)
    with pytest.raises(ValueError):
        replace(settle, time=29)
    with pytest.raises(ValueError):
        Trial('a', 2020, 2022, 2024, 2024, ('a',))
    assert Trial('a', 2020, 2022, 2024, 2026, ('a', 'b')).configuration == 'a'


def test_no_execution_or_approval_bypass_surface():
    for path in Path('strategy').glob('*.py'):
        tree = ast.parse(path.read_text())
        imports = [n for n in ast.walk(tree) if isinstance(n, (ast.Import, ast.ImportFrom))]
        for n in imports:
            names = [a.name for a in n.names] if isinstance(n, ast.Import) else [n.module or '']
            assert not any(x.startswith(('requests', 'http', 'socket', 'approval', 'simulation')) for x in names)
    assert decision().human_approval_required
