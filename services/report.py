from __future__ import annotations

import os
from pathlib import Path
import math
from PIL import Image, ImageDraw, ImageFont, ImageFilter

from .metrics import ReportMetrics

# Палитра
BG = (241, 245, 251)        # очень светлый серо-голубой
CARD = (255, 255, 255)
BORDER = (225, 230, 238)
TEXT = (20, 24, 31)
MUTED = (110, 118, 130)

POS = (34, 156, 102)        # мягкий зелёный
NEG = (214, 75, 66)         # мягкий красный
ACCENT = (52, 105, 255)     # акцент для линии equity
ACT_BAR = (120, 150, 210)   # активность


def _load_font(size: int, bold: bool = False, mono: bool = False):
    """
    Надёжная загрузка шрифта (кириллица на хостинге).

    Приоритет:
    1) assets/fonts/DejaVu* (кириллица гарантирована)
    2) assets/fonts/Inter* / JetBrainsMono* (если есть)
    3) системные пути Linux/Windows
    4) ImageFont.load_default() (последний шанс; без кириллицы)
    """
    root = Path(__file__).resolve().parents[1]  # корень проекта (рядом с main.py)
    fonts_dir = root / "assets" / "fonts"

    def try_truetype(path: Path | str):
        try:
            p = Path(path)
            if p.exists():
                return ImageFont.truetype(str(p), size=size)
        except Exception:
            return None
        return None

    def try_many(paths):
        for p in paths:
            if not p:
                continue
            f = try_truetype(p)
            if f:
                return f
        return None

    # --- 1) Локальные шрифты в проекте ---
    # Поддерживаем и .ttf и .otf (на случай если ты положил otf)
    if mono:
        local_candidates = [
            # DejaVu Mono — сначала (кириллица)
            fonts_dir / ("DejaVuSansMono-Bold.ttf" if bold else "DejaVuSansMono.ttf"),
            fonts_dir / ("DejaVuSansMono-Bold.otf" if bold else "DejaVuSansMono.otf"),

            # JetBrains Mono — потом
            fonts_dir / ("JetBrainsMono-Bold.ttf" if bold else "JetBrainsMono-Regular.ttf"),
            fonts_dir / ("JetBrainsMono-Bold.otf" if bold else "JetBrainsMono-Regular.otf"),
        ]
    else:
        local_candidates = [
            # DejaVu Sans — сначала (кириллица)
            fonts_dir / ("DejaVuSans-Bold.ttf" if bold else "DejaVuSans.ttf"),
            fonts_dir / ("DejaVuSans-Bold.otf" if bold else "DejaVuSans.otf"),

            # Inter — потом (иногда бывает latin-only)
            fonts_dir / ("Inter-Bold.ttf" if bold else "Inter-Regular.ttf"),
            fonts_dir / ("Inter-Bold.otf" if bold else "Inter-Regular.otf"),
        ]

    f = try_many(local_candidates)
    if f:
        return f

    # --- 2) Windows fallback ---
    win_regular = r"C:\Windows\Fonts\arial.ttf"
    win_bold = r"C:\Windows\Fonts\arialbd.ttf"
    win_mono = r"C:\Windows\Fonts\consola.ttf"
    win_mono_b = r"C:\Windows\Fonts\consolab.ttf"

    if mono:
        candidates = [
            win_mono_b if (bold and os.path.exists(win_mono_b)) else None,
            win_mono if os.path.exists(win_mono) else None,
        ]
    else:
        candidates = [
            win_bold if (bold and os.path.exists(win_bold)) else None,
            win_regular if os.path.exists(win_regular) else None,
        ]

    f = try_many([c for c in candidates if c])
    if f:
        return f

    # --- 3) Linux fallback (разные распространённые пути) ---
    if mono:
        linux_candidates = [
            "/usr/share/fonts/truetype/dejavu/DejaVuSansMono-Bold.ttf" if bold else "/usr/share/fonts/truetype/dejavu/DejaVuSansMono.ttf",
            "/usr/share/fonts/dejavu/DejaVuSansMono-Bold.ttf" if bold else "/usr/share/fonts/dejavu/DejaVuSansMono.ttf",
            "/usr/share/fonts/TTF/DejaVuSansMono-Bold.ttf" if bold else "/usr/share/fonts/TTF/DejaVuSansMono.ttf",
        ]
    else:
        linux_candidates = [
            "/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf" if bold else "/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf",
            "/usr/share/fonts/dejavu/DejaVuSans-Bold.ttf" if bold else "/usr/share/fonts/dejavu/DejaVuSans.ttf",
            "/usr/share/fonts/TTF/DejaVuSans-Bold.ttf" if bold else "/usr/share/fonts/TTF/DejaVuSans.ttf",
        ]

    f = try_many(linux_candidates)
    if f:
        return f

    # --- 4) Последний шанс ---
    return ImageFont.load_default()


def _col(x: float):
    if x > 0:
        return POS
    if x < 0:
        return NEG
    return TEXT


def _fmt(x: float) -> str:
    return f"{x:,.2f}".replace(",", " ")


def _fmt_signed(x: float) -> str:
    s = _fmt(abs(x))
    return ("+" if x >= 0 else "−") + s


def _shadow_card(img: Image.Image, box, radius=16):
    x0, y0, x1, y1 = box
    shadow = Image.new("RGBA", img.size, (0, 0, 0, 0))
    sd = ImageDraw.Draw(shadow)
    sd.rounded_rectangle([x0, y0 + 6, x1, y1 + 8], radius=radius, fill=(0, 0, 0, 35))
    shadow = shadow.filter(ImageFilter.GaussianBlur(12))
    img.alpha_composite(shadow)

    d = ImageDraw.Draw(img)
    d.rounded_rectangle(box, radius=radius, fill=CARD, outline=BORDER, width=2)


def _text(d: ImageDraw.ImageDraw, x: int, y: int, s: str, font, fill=TEXT):
    d.text((x, y), s, font=font, fill=fill)


def _text_r(d: ImageDraw.ImageDraw, xr: int, y: int, s: str, font, fill=TEXT):
    w = d.textlength(s, font=font)
    d.text((xr - w, y), s, font=font, fill=fill)


def _chart_area(box):
    x0, y0, x1, y1 = box
    return (x0 + 28, y0 + 78, x1 - 28, y1 - 36)


def _plot_equity(img: Image.Image, box, points: list[tuple[int, float]]):
    d = ImageDraw.Draw(img)
    ax0, ay0, ax1, ay1 = _chart_area(box)
    # grid
    for i in range(6):
        yy = ay0 + i * (ay1 - ay0) / 5
        d.line([(ax0, yy), (ax1, yy)], fill=(236, 239, 245), width=1)
    if not points:
        return

    xs = [p[0] for p in points]
    ys = [p[1] for p in points]
    xmin, xmax = xs[0], xs[-1] if len(xs) > 1 else xs[0] + 1
    ymin, ymax = min(ys), max(ys)
    pad = max(200.0, (ymax - ymin) * 0.08)
    ymin -= pad
    ymax += pad
    if abs(ymax - ymin) < 1e-9:
        ymin -= 1
        ymax += 1

    def map_x(x):
        return ax0 + (x - xmin) / (xmax - xmin) * (ax1 - ax0)

    def map_y(v):
        return ay1 - (v - ymin) / (ymax - ymin) * (ay1 - ay0)

    # zero line
    zy = map_y(0.0)
    d.line([(ax0, zy), (ax1, zy)], fill=(210, 216, 226), width=2)

    poly = [(map_x(x), map_y(v)) for x, v in points]
    # fill
    fill = Image.new("RGBA", img.size, (0, 0, 0, 0))
    fd = ImageDraw.Draw(fill)
    fd.polygon(poly + [(ax1, ay1), (ax0, ay1)], fill=ACCENT + (40,))
    img.alpha_composite(fill)
    # line
    d.line(poly, fill=ACCENT, width=3)


def _plot_month_pnl(img: Image.Image, box, labels: list[str], vals: list[float]):
    d = ImageDraw.Draw(img)
    bx0, by0, bx1, by1 = _chart_area(box)

    # grid
    for i in range(6):
        yy = by0 + i * (by1 - by0) / 5
        d.line([(bx0, yy), (bx1, yy)], fill=(236, 239, 245), width=1)

    vmax = max(1.0, max(abs(min(vals)), abs(max(vals))))
    zero = by0 + (by1 - by0) * 0.52
    d.line([(bx0, zero), (bx1, zero)], fill=(210, 216, 226), width=2)

    f_month = _load_font(15, bold=False, mono=False)
    f_val = _load_font(14, bold=False, mono=True)

    n = len(vals)
    bw = (bx1 - bx0) / n
    for i, v in enumerate(vals):
        x0 = bx0 + i * bw + bw * 0.18
        x1 = bx0 + (i + 1) * bw - bw * 0.18
        h = (abs(v) / vmax) * (by1 - by0) * 0.44
        if v >= 0:
            y0, y1 = zero - h, zero
            label_y = y0 - 18
        else:
            y0, y1 = zero, zero + h
            label_y = y1 + 4
        d.rounded_rectangle([x0, y0, x1, y1], radius=7, fill=_col(v))

        # подпись месяца
        _text(d, int(bx0 + i * bw + bw * 0.34), int(by1 + 8), labels[i], f_month, MUTED)

        # подпись значения
        s = _fmt_signed(v)
        if len(s) > 9:
            s = ("+" if v >= 0 else "−") + f"{abs(v):,.0f}".replace(",", " ")
        w = d.textlength(s, font=f_val)
        _text(d, int((x0 + x1) / 2 - w / 2), int(label_y), s, f_val, _col(v))


def _plot_activity(img: Image.Image, box, labels: list[str], counts: list[int]):
    d = ImageDraw.Draw(img)
    cx0, cy0, cx1, cy1 = _chart_area(box)
    for i in range(6):
        yy = cy0 + i * (cy1 - cy0) / 5
        d.line([(cx0, yy), (cx1, yy)], fill=(236, 239, 245), width=1)

    max_cnt = max(counts) if counts else 1
    f_month = _load_font(15, bold=False, mono=False)
    f_cnt = _load_font(14, bold=False, mono=True)

    n = len(counts)
    bw = (cx1 - cx0) / n
    for i, cnt in enumerate(counts):
        x0 = cx0 + i * bw + bw * 0.18
        x1 = cx0 + (i + 1) * bw - bw * 0.18
        h = (cnt / max_cnt) * (cy1 - cy0) * 0.88
        y0 = cy1 - h
        d.rounded_rectangle([x0, y0, x1, cy1], radius=7, fill=ACT_BAR)

        s = str(cnt)
        w = d.textlength(s, font=f_cnt)
        _text(d, int((x0 + x1) / 2 - w / 2), int(y0 - 18), s, f_cnt, MUTED)

        _text(d, int(cx0 + i * bw + bw * 0.34), int(cy1 + 8), labels[i], f_month, MUTED)


def _draw_table(img: Image.Image, box, title: str, rows: list[tuple[str, int, float]]):
    d = ImageDraw.Draw(img)
    x0, y0, x1, y1 = box
    f_title = _load_font(26, bold=True)
    f_head = _load_font(17, bold=False)
    f_cell = _load_font(19, bold=True, mono=True)
    f_cell_n = _load_font(19, bold=False, mono=True)

    _text(d, x0 + 28, y0 + 24, title, f_title, TEXT)

    tx0, ty0 = x0 + 28, y0 + 78
    tw = x1 - x0 - 56

    _text(d, tx0, ty0, "Инструмент", f_head, MUTED)
    _text_r(d, int(tx0 + tw * 0.78), ty0, "Сделок", f_head, MUTED)
    _text_r(d, int(tx0 + tw), ty0, "PnL", f_head, MUTED)
    d.line([(tx0, ty0 + 30), (tx0 + tw, ty0 + 30)], fill=BORDER, width=2)

    row_y = ty0 + 42
    row_h = 70
    for i, (inst, deals, pnl) in enumerate(rows[:5]):
        if i > 0:
            d.line([(tx0, row_y - 10), (tx0 + tw, row_y - 10)], fill=(238, 241, 246), width=2)
        _text(d, tx0, row_y, inst, f_cell, TEXT)
        _text_r(d, int(tx0 + tw * 0.78), row_y, str(deals), f_cell_n, TEXT)
        s = _fmt(pnl) if pnl >= 0 else "−" + _fmt(abs(pnl))
        _text_r(d, int(tx0 + tw), row_y, s, f_cell, _col(pnl))
        row_y += row_h


def make_report_png(metrics: ReportMetrics, out_path: str, title: str = "Отчёт по трейдингу") -> str:
    # Размер под “постер”
    W, H = 1600, 2550
    img = Image.new("RGBA", (W, H), BG + (255,))
    d = ImageDraw.Draw(img)

    f_title = _load_font(56, bold=True)
    f_sub = _load_font(24, bold=False)
    f_kpi_label = _load_font(20, bold=False)
    f_kpi_value = _load_font(44, bold=True, mono=True)

    f_detail_label = _load_font(17, bold=False)
    f_detail_value = _load_font(24, bold=True, mono=True)

    margin = 80
    _text(d, margin, 70, title, f_title, TEXT)
    _text(d, margin, 138, f"Период: {metrics.period_start} — {metrics.period_end}", f_sub, MUTED)

    # KPI card
    kpi_box = (margin, 200, W - margin, 720)
    _shadow_card(img, kpi_box, radius=16)
    x0, y0, x1, y1 = kpi_box
    inner = 36
    cols = 4
    col_w = (x1 - x0 - inner * 2) / cols

    kpis = [
        ("Чистый PnL (после комиссий)", _fmt(metrics.net_pnl_after_fee), _col(metrics.net_pnl_after_fee)),
        ("Винрейт", f"{metrics.win_rate * 100:.1f}%", TEXT),
        ("Профит-фактор", ("∞" if not math.isfinite(metrics.profit_factor) else f"{metrics.profit_factor:.2f}"), TEXT),
        ("Макс. просадка", _fmt(metrics.max_drawdown), _col(metrics.max_drawdown)),
    ]
    top_y = y0 + 30
    for i, (lab, val, c) in enumerate(kpis):
        x = x0 + inner + i * col_w
        _text(d, int(x), top_y, lab, f_kpi_label, MUTED)
        _text(d, int(x), top_y + 32, val, f_kpi_value, c)
        if i < cols - 1:
            vx = int(x + col_w - 18)
            d.line([(vx, y0 + 22), (vx, y0 + 152)], fill=BORDER, width=2)

    div1 = y0 + 180
    d.line([(x0, div1), (x1, div1)], fill=BORDER, width=2)
    _text(d, x0 + inner, div1 + 14, "Детали", _load_font(19, bold=True), MUTED)

    details = [
        ("Сделок", str(metrics.trades)),
        ("Комиссии", _fmt(metrics.fees)),
        ("Валовая прибыль", _fmt(metrics.gross_profit)),
        ("Валовый убыток", _fmt(metrics.gross_loss)),
        ("Средняя сделка", _fmt(metrics.avg_trade)),
        ("Медиана", _fmt(metrics.median_trade)),
        ("Средний плюс", _fmt(metrics.avg_win)),
        ("Средний минус", _fmt(metrics.avg_loss)),
    ]
    grid_x0 = x0 + inner
    grid_y0 = div1 + 52
    grid_w = (x1 - x0) - inner * 2
    gc = 4
    gcw = grid_w / gc
    rh = 56

    for c in range(1, gc):
        vx = int(grid_x0 + c * gcw)
        d.line([(vx, grid_y0 - 10), (vx, grid_y0 + rh * 2 + 10)], fill=(238, 241, 246), width=2)

    for i, (lab, val) in enumerate(details):
        r = i // 4
        c = i % 4
        x = grid_x0 + c * gcw
        y = grid_y0 + r * rh
        _text(d, int(x), int(y), lab, f_detail_label, MUTED)

        vv = 0.0
        try:
            vv = float(val.replace(" ", "").replace("−", "-"))
        except Exception:
            vv = 0.0
        _text(d, int(x), int(y + 20), val, f_detail_value, _col(vv))

    div2 = grid_y0 + rh * 2 + 24
    d.line([(x0, div2), (x1, div2)], fill=BORDER, width=2)

    extra = [
        ("Лучшая сделка", f"{_fmt_signed(metrics.best_trade_pnl)}  {metrics.best_trade_pair}"),
        ("Худшая сделка", f"{_fmt_signed(metrics.worst_trade_pnl)}  {metrics.worst_trade_pair}"),
        ("Лучшее время (UTC+8)", f"{metrics.best_time.label}  {_fmt_signed(metrics.best_time.pnl)}"),
        ("Худшее время (UTC+8)", f"{metrics.worst_time.label}  {_fmt_signed(metrics.worst_time.pnl)}"),
    ]
    f_extra_val = _load_font(20, bold=True, mono=True)
    extra_y = div2 + 18
    for i, (lab, val) in enumerate(extra):
        x = x0 + inner + i * col_w
        _text(d, int(x), int(extra_y), lab, f_detail_label, MUTED)

        n = 0.0
        try:
            s = val.split()[0].replace("−", "-")
            n = float(s.replace("+", ""))
        except Exception:
            n = 0.0
        _text(d, int(x), int(extra_y + 20), val, f_extra_val, _col(n))
        if i < cols - 1:
            vx = int(x + col_w - 18)
            d.line([(vx, div2 + 8), (vx, y1 - 16)], fill=(238, 241, 246), width=2)

    charts_y = 760
    gap = 24
    card_w = (W - margin * 2 - gap) // 2
    card_h = 520
    eq_box = (margin, charts_y, margin + card_w, charts_y + card_h)
    pm_box = (margin + card_w + gap, charts_y, margin + card_w + gap + card_w, charts_y + card_h)

    _shadow_card(img, eq_box, radius=16)
    _shadow_card(img, pm_box, radius=16)

    f_card_title = _load_font(26, bold=True)
    _text(d, eq_box[0] + 28, eq_box[1] + 24, "Эквити", f_card_title, TEXT)
    _text(d, pm_box[0] + 28, pm_box[1] + 24, "PnL по месяцам (12 мес.)", f_card_title, TEXT)

    _plot_equity(img, eq_box, metrics.equity_points)
    _plot_month_pnl(img, pm_box, metrics.month_labels, metrics.month_pnl)

    tables_y = charts_y + card_h + 40
    table_h = 520
    left_box = (margin, tables_y, margin + card_w, tables_y + table_h)
    right_box = (margin + card_w + gap, tables_y, margin + card_w + gap + card_w, tables_y + table_h)
    _shadow_card(img, left_box, radius=16)
    _shadow_card(img, right_box, radius=16)

    _draw_table(img, left_box, "Инструменты — Топ по PnL", [(p.pair, p.deals, p.pnl) for p in metrics.top_pairs])
    _draw_table(img, right_box, "Анти-топ монет", [(p.pair, p.deals, p.pnl) for p in metrics.worst_pairs])

    act_y = tables_y + table_h + 40
    act_box = (margin, act_y, W - margin, H - 80)
    _shadow_card(img, act_box, radius=16)
    _text(d, act_box[0] + 28, act_box[1] + 24, "Активность по месяцам (сделок)", f_card_title, TEXT)
    _plot_activity(img, act_box, metrics.month_labels, metrics.month_trades)

    img.convert("RGB").save(out_path, "PNG")
    return out_path
