from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime
from typing import Any
import openpyxl

REQUIRED_HEADERS = [
    "Time(UTC+8)",
    "Pair",
    "Type",
    "Fee",
    "Realized PNL",
]

# Закрытия в выгрузке Bybit
CLOSE_TYPES = {"Close Long", "Close Short", "Liquidation Long", "Liquidation Short"}

@dataclass(frozen=True)
class CloseTrade:
    dt: datetime
    pair: str
    trade_type: str
    fee: float
    pnl: float  # realized pnl (без комиссии)

def _to_float(x: Any) -> float:
    if x is None:
        return 0.0
    if isinstance(x, (int, float)):
        return float(x)
    s = str(x).strip().replace(" ", "").replace(",", ".")
    if not s:
        return 0.0
    try:
        return float(s)
    except Exception:
        return 0.0

def _to_dt(x: Any) -> datetime:
    if isinstance(x, datetime):
        return x
    s = str(x).strip()
    return datetime.strptime(s, "%Y-%m-%d %H:%M:%S")

def load_close_trades_xlsx(path: str) -> tuple[list[str], list[CloseTrade], str]:
    # ВАЖНО: read_only=False (иначе ваш файл может читаться как 1 колонка UID)
    wb = openpyxl.load_workbook(path, data_only=True, read_only=False)
    ws = wb[wb.sheetnames[0]]
    sheet_name = ws.title

    headers = [str(c).strip() if c is not None else "" for c in next(ws.iter_rows(min_row=1, max_row=1, values_only=True))]

    missing = [h for h in REQUIRED_HEADERS if h not in headers]
    if missing:
        preview = ", ".join(headers)
        raise ValueError(
            "Файл не похож на ожидаемый Order History.\n"
            f"Не хватает колонок: {', '.join(missing)}\n"
            f"Лист: {sheet_name}\n"
            f"Заголовки: {preview}"
        )

    idx = {h: headers.index(h) for h in headers}

    trades: list[CloseTrade] = []
    for row in ws.iter_rows(min_row=2, values_only=True):
        if not row or row[0] is None:
            continue

        ttype = row[idx["Type"]]
        if ttype not in CLOSE_TYPES:
            continue

        dt = _to_dt(row[idx["Time(UTC+8)"]])
        pair = str(row[idx["Pair"]]).strip()
        fee = _to_float(row[idx["Fee"]])
        pnl = _to_float(row[idx["Realized PNL"]])

        trades.append(CloseTrade(dt=dt, pair=pair, trade_type=str(ttype), fee=fee, pnl=pnl))

    if not trades:
        raise ValueError("В файле не найдено закрытых сделок (Close/Liquidation).")

    # сортируем по времени
    trades.sort(key=lambda t: t.dt)
    return headers, trades, sheet_name
