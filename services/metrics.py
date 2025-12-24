from __future__ import annotations

from dataclasses import dataclass
from collections import Counter, defaultdict
from datetime import datetime
from typing import List, Tuple
import math
import statistics

from .bybit_parser import CloseTrade

@dataclass(frozen=True)
class PairStat:
    pair: str
    deals: int
    pnl: float  # после комиссий (net)

@dataclass(frozen=True)
class TimeInsight:
    label: str          # например "08–11"
    pnl: float          # суммарный net
    win_rate: float     # доля плюсовых сделок

@dataclass(frozen=True)
class ReportMetrics:
    period_start: str
    period_end: str

    trades: int
    fees: float                 # сумма комиссий (Fee)
    net_pnl_after_fee: float    # сумма (Realized PNL + Fee)
    win_rate: float
    profit_factor: float
    max_drawdown: float

    gross_profit: float         # сумма положительных net
    gross_loss: float           # сумма отрицательных net (отрицательное число)

    avg_trade: float
    median_trade: float
    avg_win: float
    avg_loss: float

    best_trade_pnl: float       # net
    best_trade_pair: str
    best_trade_dt: str

    worst_trade_pnl: float      # net
    worst_trade_pair: str
    worst_trade_dt: str

    # 12 месяцев (последние 12 месяцев периода)
    month_labels: List[str]     # ["Янв", ...]
    month_keys: List[str]       # ["2025-01", ...]
    month_pnl: List[float]      # net
    month_trades: List[int]

    equity_points: List[Tuple[int, float]]  # (index, equity net)

    top_pairs: List[PairStat]
    worst_pairs: List[PairStat]

    best_time: TimeInsight
    worst_time: TimeInsight

    # --- Совместимость со старым main.py (v9.0) ---
    @property
    def closed_deals(self) -> int:
        return self.trades

    @property
    def net_pnl(self) -> float:
        # В этом постере считаем PnL после комиссий
        return self.net_pnl_after_fee

    @property
    def total_fees(self) -> float:
        return self.fees

    @property
    def net_after_fee(self) -> float:
        return self.net_pnl_after_fee


def _month_add(year: int, month: int, delta: int) -> tuple[int, int]:
    """Добавить delta месяцев к (year, month) (month 1..12)."""
    m = (year * 12 + (month - 1)) + delta
    y2 = m // 12
    m2 = (m % 12) + 1
    return y2, m2

def _month_name_ru(m: int) -> str:
    names = ["Янв","Фев","Мар","Апр","Май","Июн","Июл","Авг","Сен","Окт","Ноя","Дек"]
    return names[m-1]

def _downsample_equity(equity: list[float], max_points: int = 280) -> List[Tuple[int, float]]:
    n = len(equity)
    if n == 0:
        return []
    if n <= max_points:
        return [(i, float(equity[i])) for i in range(n)]
    step = max(1, n // max_points)
    pts = [(i, float(equity[i])) for i in range(0, n, step)]
    if pts[-1][0] != n - 1:
        pts.append((n - 1, float(equity[-1])))
    return pts

def compute_report(trades: List[CloseTrade]) -> ReportMetrics:
    if not trades:
        raise ValueError("Нет закрытых сделок.")

    # ВАЖНО: считаем всё ПОСЛЕ КОМИССИЙ (net = pnl + fee)
    net = [float(t.pnl + t.fee) for t in trades]
    fees = [float(t.fee) for t in trades]
    n = len(trades)

    net_sum = float(sum(net))
    fees_sum = float(sum(fees))

    wins = sum(1 for x in net if x > 0)
    losses = sum(1 for x in net if x < 0)
    win_rate = wins / n if n else 0.0

    gross_profit = float(sum(x for x in net if x > 0))
    gross_loss = float(sum(x for x in net if x < 0))  # отрицательное

    profit_factor = (gross_profit / abs(gross_loss)) if abs(gross_loss) > 1e-12 else float("inf")

    avg_trade = float(statistics.mean(net)) if n else 0.0
    median_trade = float(statistics.median(net)) if n else 0.0
    avg_win = float(statistics.mean([x for x in net if x > 0])) if wins else 0.0
    avg_loss = float(statistics.mean([x for x in net if x < 0])) if losses else 0.0  # отрицательное

    # лучшая/худшая сделка по net
    best_i = max(range(n), key=lambda i: net[i])
    worst_i = min(range(n), key=lambda i: net[i])

    best_trade = trades[best_i]
    worst_trade = trades[worst_i]

    # equity + max drawdown
    equity = []
    s = 0.0
    for x in net:
        s += x
        equity.append(s)

    peak = -1e18
    max_dd = 0.0
    for e in equity:
        peak = max(peak, e)
        max_dd = min(max_dd, e - peak)
    max_dd = float(max_dd)

    equity_points = _downsample_equity(equity)

    # период
    period_start = trades[0].dt.strftime("%Y-%m-%d")
    period_end = trades[-1].dt.strftime("%Y-%m-%d")

    # 12 месяцев, заканчивая месяцем period_end
    end_y = trades[-1].dt.year
    end_m = trades[-1].dt.month
    # список ключей от (end - 11) до end
    keys = []
    labels = []
    for i in range(-11, 1):
        yy, mm = _month_add(end_y, end_m, i)
        keys.append(f"{yy:04d}-{mm:02d}")
        labels.append(_month_name_ru(mm))

    month_sum = {k: 0.0 for k in keys}
    month_cnt = {k: 0 for k in keys}
    for i, t in enumerate(trades):
        k = t.dt.strftime("%Y-%m")
        if k in month_sum:
            month_sum[k] += net[i]
            month_cnt[k] += 1

    month_pnl = [float(month_sum[k]) for k in keys]
    month_trades = [int(month_cnt[k]) for k in keys]

    # топы по инструментам (по net)
    pair_sum = defaultdict(float)
    pair_cnt = Counter()
    for i, t in enumerate(trades):
        pair_sum[t.pair] += net[i]
        pair_cnt[t.pair] += 1

    pair_stats = [PairStat(pair=p, deals=pair_cnt[p], pnl=float(pair_sum[p])) for p in pair_sum.keys()]
    pair_stats_sorted = sorted(pair_stats, key=lambda x: x.pnl, reverse=True)
    top_pairs = pair_stats_sorted[:5]
    worst_pairs = list(reversed(pair_stats_sorted[-5:]))

    # Интересная метрика: время суток (UTC+8 в выгрузке)
    bucket_labels = ["00–03","04–07","08–11","12–15","16–19","20–23"]
    bucket_sum = [0.0]*6
    bucket_cnt = [0]*6
    bucket_wins = [0]*6
    for i, t in enumerate(trades):
        b = t.dt.hour // 4
        bucket_sum[b] += net[i]
        bucket_cnt[b] += 1
        if net[i] > 0:
            bucket_wins[b] += 1
    bucket_wr = [(bucket_wins[i]/bucket_cnt[i] if bucket_cnt[i] else 0.0) for i in range(6)]
    best_b = max(range(6), key=lambda i: bucket_sum[i])
    worst_b = min(range(6), key=lambda i: bucket_sum[i])

    best_time = TimeInsight(label=bucket_labels[best_b], pnl=float(bucket_sum[best_b]), win_rate=float(bucket_wr[best_b]))
    worst_time = TimeInsight(label=bucket_labels[worst_b], pnl=float(bucket_sum[worst_b]), win_rate=float(bucket_wr[worst_b]))

    return ReportMetrics(
        period_start=period_start,
        period_end=period_end,

        trades=n,
        fees=float(fees_sum),
        net_pnl_after_fee=float(net_sum),
        win_rate=float(win_rate),
        profit_factor=float(profit_factor),
        max_drawdown=float(max_dd),

        gross_profit=float(gross_profit),
        gross_loss=float(gross_loss),

        avg_trade=float(avg_trade),
        median_trade=float(median_trade),
        avg_win=float(avg_win),
        avg_loss=float(avg_loss),

        best_trade_pnl=float(net[best_i]),
        best_trade_pair=best_trade.pair or "—",
        best_trade_dt=best_trade.dt.strftime("%Y-%m-%d %H:%M"),

        worst_trade_pnl=float(net[worst_i]),
        worst_trade_pair=worst_trade.pair or "—",
        worst_trade_dt=worst_trade.dt.strftime("%Y-%m-%d %H:%M"),

        month_labels=labels,
        month_keys=keys,
        month_pnl=month_pnl,
        month_trades=month_trades,

        equity_points=equity_points,

        top_pairs=top_pairs,
        worst_pairs=worst_pairs,

        best_time=best_time,
        worst_time=worst_time,
    )
