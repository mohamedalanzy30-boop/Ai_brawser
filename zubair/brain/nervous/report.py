"""————— التقرير: ما جرى في التجربة كما يُقال للأب، بأرقامه ورسومه —————

لا شيء هنا يحسب الأحياء؛ هنا تُكتب نتيجةُ الحساب: محطّاتٌ بأزمنتها، وما تُثبته التجربة، ورسمٌ للجهد أو للهرمون،
وحدُّ ما يُقال. والرسمُ SVG يُبنى في بايثون (كبقية الواجهة) فلا منطقَ عرضٍ في جافاسكربت.
"""

from __future__ import annotations

import html
from dataclasses import dataclass, field
from typing import Final


@dataclass(slots=True)
class Step:
    """محطّةٌ في المسار أو لحظةٌ في الزمن: أين، وماذا جرى، ومتى."""

    place: str
    text: str
    at_ms: float | None = None


@dataclass(slots=True)
class Series:
    label: str
    xs: list[float]
    ys: list[float]


@dataclass(slots=True)
class Chart:
    title: str
    x_label: str
    y_label: str
    series: list[Series]
    #: خطوطٌ أفقية مرجعية: (القيمة، الوصف) — العتبة، والراحة، والصفر
    marks: list[tuple[float, str]] = field(default_factory=list)


@dataclass(slots=True)
class Grid:
    """صورةٌ صغيرة (رقعةٌ من المجال البصري): كلُّ خانةٍ سطوعُها ٠–١، وhole خاناتٌ تُؤطَّر (البقعة العمياء)."""

    title: str
    cells: list[list[float]]
    hole: list[tuple[int, int]] = field(default_factory=list)


@dataclass(slots=True)
class Report:
    key: str
    title: str
    #: الطبقة: إحساس، أو إدراك، أو شعور، أو وعي
    layer: str
    question: str
    steps: list[Step] = field(default_factory=list)
    findings: list[str] = field(default_factory=list)
    charts: list[Chart | Grid] = field(default_factory=list)
    #: ما لا يُقال: حدُّ المحاكاة في هذه التجربة بعينها
    limits: str = ""
    #: أرقامٌ تحرسها الاختبارات (لا تُعرَض كما هي)
    numbers: dict[str, float] = field(default_factory=dict)
    elapsed_s: float = 0.0

    def to_dict(self) -> dict[str, object]:
        return {
            "key": self.key,
            "title": self.title,
            "layer": self.layer,
            "question": self.question,
            "steps": [{"place": s.place, "text": s.text, "at_ms": s.at_ms} for s in self.steps],
            "findings": list(self.findings),
            "limits": self.limits,
            "numbers": dict(self.numbers),
            "elapsed_s": self.elapsed_s,
            "charts": [chart_svg(c) for c in self.charts],
        }


def thin(xs: list[float], ys: list[float], most: int = 360) -> tuple[list[float], list[float]]:
    """يُبقي من السلسلة ما يكفي للرسم: كلُّ نقطةٍ k مع الحفاظ على القمم (لا تضيع نبضةٌ عُرضها نصفُ مث)."""
    n = len(xs)
    if n <= most:
        return xs, ys
    k = n / most
    out_x: list[float] = []
    out_y: list[float] = []
    i = 0.0
    while int(i) < n:
        a = int(i)
        b = min(n, int(i + k) + 1)
        chunk = ys[a:b]
        j = max(range(len(chunk)), key=lambda q: abs(chunk[q] - chunk[0])) if chunk else 0
        out_x.append(xs[a + j])
        out_y.append(chunk[j])
        i += k
    return out_x, out_y


#: ألوانُ السلاسل: متغيّراتُ CSS في التطبيق (فاتحٌ وداكن)
PALETTE: Final = (
    "var(--accent)",
    "var(--warn, #d9822b)",
    "var(--good, #3f9b6b)",
    "var(--muted, #8a8f98)",
    "#7b6cd9",
    "#c2477a",
)


def grid_svg(grid: Grid, cell: int = 14) -> str:
    rows = len(grid.cells)
    cols = len(grid.cells[0]) if rows else 0
    width, height = cols * cell, rows * cell + 16
    parts = [
        f'<svg class="nerve-grid" viewBox="0 0 {width} {height}" role="img" aria-label="{html.escape(grid.title)}">',
        f'<text x="0" y="11" class="nc-title">{html.escape(grid.title)}</text>',
    ]
    for r, row in enumerate(grid.cells):
        for c, value in enumerate(row):
            v = min(max(float(value), 0.0), 1.0)
            parts.append(
                f'<rect x="{c * cell}" y="{16 + r * cell}" width="{cell - 1}" height="{cell - 1}" '
                f'fill="var(--accent)" fill-opacity="{0.08 + 0.92 * v:.2f}"/>'
            )
    for r, c in grid.hole:
        parts.append(
            f'<rect x="{c * cell}" y="{16 + r * cell}" width="{cell - 1}" height="{cell - 1}" fill="none" class="nc-hole"/>'
        )
    parts.append("</svg>")
    return "".join(parts)


def chart_svg(chart: Chart | Grid, width: int = 340, height: int = 150) -> str:
    """رسمٌ خطّيٌّ بسيط: محوران وخطوطٌ مرجعية وسلاسل — بلا مكتبة."""
    if isinstance(chart, Grid):
        return grid_svg(chart)
    # المفتاحُ فوق الرسم لا فوق الخطوط: سطرٌ لكل سلسلة تحت العنوان
    pad_l, pad_r, pad_b = 34, 8, 26
    pad_t = 20 + 11 * len(chart.series)
    xs = [x for s in chart.series for x in s.xs]
    ys = [y for s in chart.series for y in s.ys] + [m[0] for m in chart.marks]
    if not xs or not ys:
        return ""
    x0, x1 = min(xs), max(xs)
    y0, y1 = min(ys), max(ys)
    if x1 == x0:
        x1 = x0 + 1
    if y1 == y0:
        y1 = y0 + 1
    span = y1 - y0
    y0 -= 0.05 * span
    y1 += 0.05 * span
    w = width - pad_l - pad_r
    h = height - pad_t - pad_b

    def px(x: float) -> float:
        return pad_l + (x - x0) / (x1 - x0) * w

    def py(y: float) -> float:
        return pad_t + (1.0 - (y - y0) / (y1 - y0)) * h

    parts = [
        f'<svg class="nerve-chart" viewBox="0 0 {width} {height}" role="img" aria-label="{html.escape(chart.title)}">',
        f'<text x="{pad_l}" y="12" class="nc-title">{html.escape(chart.title)}</text>',
        f'<line x1="{pad_l}" y1="{pad_t + h}" x2="{pad_l + w}" y2="{pad_t + h}" class="nc-axis"/>',
        f'<line x1="{pad_l}" y1="{pad_t}" x2="{pad_l}" y2="{pad_t + h}" class="nc-axis"/>',
        f'<text x="{pad_l - 4}" y="{pad_t + 8}" class="nc-tick" text-anchor="end">{_fmt(y1)}</text>',
        f'<text x="{pad_l - 4}" y="{pad_t + h}" class="nc-tick" text-anchor="end">{_fmt(y0)}</text>',
        f'<text x="{pad_l}" y="{height - 6}" class="nc-tick">{_fmt(x0)}</text>',
        f'<text x="{pad_l + w}" y="{height - 6}" class="nc-tick" text-anchor="end">{_fmt(x1)} {html.escape(chart.x_label)}</text>',
        f'<text x="{pad_l + w / 2}" y="{height - 6}" class="nc-tick" text-anchor="middle">{html.escape(chart.y_label)}</text>',
    ]
    for value, label in chart.marks:
        y = py(value)
        parts.append(f'<line x1="{pad_l}" y1="{y:.1f}" x2="{pad_l + w}" y2="{y:.1f}" class="nc-mark"/>')
        parts.append(
            f'<text x="{pad_l + w - 2}" y="{y - 2:.1f}" class="nc-tick" text-anchor="end">{html.escape(label)}</text>'
        )
    for i, series in enumerate(chart.series):
        sx, sy = thin(series.xs, series.ys)
        points = " ".join(f"{px(x):.1f},{py(y):.1f}" for x, y in zip(sx, sy, strict=True))
        color = PALETTE[i % len(PALETTE)]
        parts.append(f'<polyline points="{points}" fill="none" stroke="{color}" stroke-width="1.4"/>')
    legend_y = 24
    for i, series in enumerate(chart.series):
        color = PALETTE[i % len(PALETTE)]
        parts.append(
            f'<text x="{pad_l + 6}" y="{legend_y + 11 * i}" class="nc-legend" fill="{color}">{html.escape(series.label)}</text>'
        )
    parts.append("</svg>")
    return "".join(parts)


_SUPERSCRIPT = str.maketrans("0123456789-", "⁰¹²³⁴⁵⁶⁷⁸⁹⁻")


def sci(x: float, digits: int = 2) -> str:
    """عددٌ كبيرٌ كما يُكتب للقارئ: ٣٫٤×١٠⁸ لا 3.4e+08."""
    if 100 <= abs(x) < 1e5:
        return f"{x:.0f}"
    if x == 0 or 1e-3 <= abs(x) < 100:
        return f"{x:.{digits}g}"
    exponent = int(f"{x:e}".split("e")[1])
    mantissa = x / 10**exponent
    return f"{mantissa:.{max(digits - 1, 0)}f}×10{str(exponent).translate(_SUPERSCRIPT)}"


def _fmt(x: float) -> str:
    if abs(x) >= 100 or float(x).is_integer():
        return f"{x:.0f}"
    return f"{x:.1f}"
