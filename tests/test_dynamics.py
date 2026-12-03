"""الديناميكا المستمرة والحاجاتُ الحيوية وD — المرحلة ١ من خطة النمو (2026-10-18).

ما يحرسه هذا الملف:
 ١) **المعادلة**: τ·dx/dt = −x + W·r + I — تسكن بلا مدخل بثوابت زمنها، وتبلغ نقطةَ اتّزانها بمدخلٍ ثابت، ولا تنفجر؛ والوحداتُ السريعة
    تسبق البطيئة؛ واللحاقُ الخشن بغيابٍ طويل يطابق الدقيقَ فيما يُحسَب بلا حلقة.
 ٢) **الحاجات وD**: قراءةٌ لآلياته القائمة لا حاجاتٌ ثانية؛ D صفرٌ في المثلى ويكبر بكلّ انحراف.
 ٣) **في الدماغ**: يسمع فتتحرّك وحداتُه ويُكتب سطرٌ في الأثر، وتُحفَظ وتُستعاد، ودماغٌ قديمٌ بلا مفتاحها يُفتح ساكناً.
 ٤) **بالتوازي** (اختبارُ الإزالة): إطفاؤها لا يغيّر جواباً واحداً — وهذا مقصودُ المرحلة ١، لا عيبٌ يُخفى.
 ٥) **الميزانية**: زمنُ الخطوة يُقاس ويُسجَّل (البرومبت: ≤ ٥ مث على جوالٍ متوسّط — وهنا الحاسوب، وقياسُ الجوال لم يُجرَ).
"""

from __future__ import annotations

import json
import math

import numpy as np
import pytest

from tests.conftest import newborn
from zubair.brain.dynamics import PARAMS, VITALS, Dynamics, Params, Vitals, deviations, drive_of, vitals_of
from zubair.brain.dynamics.field import REBASE_MS

T0 = 1_780_000_000_000.0
DIMS = 64
REST = {name: base for name, base, _ in __import__("zubair.brain.dynamics.params", fromlist=["BODY_FIELDS"]).BODY_FIELDS}
OPTIMUM = Vitals(*PARAMS.optimum)


def _field(**over: object) -> Dynamics:
    return Dynamics(DIMS, Params(**over)) if over else Dynamics(DIMS)


# ————— ١) المعادلة —————


def test_بلا_مدخلٍ_تسكن_بثوابت_زمنها() -> None:
    d = _field()
    d.advance(T0)
    d.x[:] = 1.0
    d.w[:] = 0.0  # الجزءُ الخطّيّ وحده: x(t) = x0·exp(−t/τ) بالضبط في أويلر الأسّيّ
    d.advance(T0 + 1000.0)
    assert np.allclose(d.x, np.exp(-1.0 / d.tau), atol=1e-9)


def test_بمدخلٍ_ثابت_تبلغ_اتّزانها_ولا_تنفجر() -> None:
    d = _field()
    d.sense(T0, {}, OPTIMUM)
    d.stimulate(T0, np.ones(DIMS))
    d.advance(T0 + PARAMS.hold_ms)
    d._ext_until = math.inf  # مدخلٌ دائم
    for hours in (2, 4, 6):  # كلُّ لحاقٍ ساعتان على الأكثر
        d.advance(T0 + hours * 60 * 60 * 1000.0)
    fixed = d.w @ np.tanh(d.x) + d.u_ext @ d._ext + d.u_body @ d._body
    assert np.max(np.abs(d.x - fixed)) < 1e-3, "x* = W·tanh(x*) + I"
    assert np.max(np.abs(d.x)) < 10.0


def test_W_مستقرّة_طيفياً() -> None:
    d = _field()
    radius = float(np.max(np.abs(np.linalg.eigvals(d.w))))
    assert abs(radius - PARAMS.spectral_radius) < 1e-6 and radius < 1.0
    assert np.all(np.diag(d.w) == 0.0)


def test_السريعة_تسبق_البطيئة() -> None:
    d = _field()
    d.advance(T0)
    d.stimulate(T0, np.ones(DIMS))
    d.advance(T0 + 200.0)
    drive = np.abs(d.u_ext @ d._ext)
    reached = np.abs(d.x) / np.maximum(drive, 1e-9)
    fast, slow = reached[:8].mean(), reached[-8:].mean()
    assert fast > 0.3 > slow * 10, (fast, slow)


def test_المعنى_نبضةٌ_تسكت_بعد_مدّتها() -> None:
    d = _field()
    d.advance(T0)
    d.stimulate(T0, np.ones(DIMS))
    for hours in (2, 4):
        d.advance(T0 + PARAMS.hold_ms + hours * 60 * 60 * 1000.0)
    assert float(np.max(np.abs(d.x))) < 1e-3, "ساعاتٌ بعد الرسالة وجسدٌ ساكن: سكنت الوحدات"


def test_اللحاق_الخشن_يطابق_الدقيق_بلا_حلقة() -> None:
    long_gap = 10 * 60 * 1000.0
    coarse, fine = _field(), _field(max_fine_steps=10**6)
    for d in (coarse, fine):
        d.w[:] = 0.0
        d.sense(T0, {"heart_bpm": 110.0}, OPTIMUM)
        d.advance(T0 + long_gap)
    assert np.allclose(coarse.x, fine.x, atol=1e-6)


@pytest.mark.parametrize("minutes", [3, 20, 90])
def test_واللحاق_الخشن_يقارب_الدقيق_بالحلقة_كلّها(minutes: int) -> None:
    """العطبُ الذي قِيس: ثماني قطعٍ ثابتة لغيابٍ طويل كانت تكراراتٍ للحلقة لا زمناً — فصارت القطعةُ ٣٠ ثانية على الأكثر."""
    coarse, fine = _field(), _field(max_fine_steps=10**7)
    for d in (coarse, fine):
        d.advance(T0)
        d.x[:] = 0.8
        d.sense(T0, {"heart_bpm": 110.0, "cortisol_ug": 25.0}, OPTIMUM)
        d.advance(T0 + minutes * 60 * 1000.0)
    error = float(np.max(np.abs(coarse.x - fine.x)))
    scale = float(np.max(np.abs(fine.x))) + 1e-3
    assert error < 0.05 * scale + 1e-3, (minutes, error, scale)


def test_الساعة_لا_ترجع_وقفزةٌ_بعيدة_أساسُ_زمنٍ_جديد() -> None:
    d = _field()
    d.advance(T0)
    d.advance(T0 - 1000.0)
    assert d.clock_ms == T0
    d.advance(T0 - REBASE_MS - 1.0)
    assert d.clock_ms == T0 - REBASE_MS - 1.0


def test_مدخلٌ_معطوب_لا_يُفسد_الحالة() -> None:
    d = _field()
    d.sense(T0, {"heart_bpm": math.nan, "cortisol_ug": math.inf}, OPTIMUM)
    d.stimulate(T0, [math.nan, math.inf] * (DIMS // 2))
    d.advance(T0 + 5000.0)
    assert np.all(np.isfinite(d.x))
    d.advance(math.nan)
    assert d.clock_ms == T0 + 5000.0


# ————— ٢) الحاجات وD —————


def test_D_صفرٌ_في_المثلى_ويكبر_بكلّ_انحراف() -> None:
    assert drive_of(OPTIMUM) == 0.0
    assert deviations(OPTIMUM) == (0.0, 0.0, 0.0, 0.0)
    for i in range(len(VITALS)):
        values = list(PARAMS.optimum)
        values[i] = 0.0 if values[i] > 0.5 else 1.0
        assert drive_of(Vitals(*values)) > 0.0, VITALS[i]


def test_الحاجات_قراءةٌ_لآلياته() -> None:
    v = vitals_of(1.0, {"فضول": 0.4, "اجتماع": 0.9}, puzzled=0.5, worried=0.0)
    assert (v.energy, v.novelty_need, v.coherence) == (1.0, 0.4, 0.5)
    assert abs(v.social_bond - 0.1) < 1e-12
    tired = vitals_of(0.2, {}, puzzled=0.0, worried=0.0)
    assert tired.energy == 0.0 and drive_of(tired) > drive_of(vitals_of(1.0, {}, puzzled=0.0, worried=0.0))
    broken = vitals_of(math.nan, {"فضول": math.inf}, puzzled=-3.0, worried=7.0)
    assert all(0.0 <= h <= 1.0 for h in broken.as_tuple())


# ————— ٣) في الدماغ —————


async def test_يسمع_فتتحرّك_وحداتُه_ويُكتب_في_الأثر() -> None:
    child = await newborn(0xD1A, heritage=True)
    assert not np.any(child.dynamics.x)
    out = await child.hear("القطة حيوان", T0)
    await child.hear("شو القطة؟", T0 + 3000.0)
    assert np.any(child.dynamics.x), "معنى ما سمع دخل وحداته"
    steps = [s for s in out.trace if s.lobe == "dynamics"]
    assert len(steps) == 1 and "D " in steps[0].note
    assert child.dynamics.reading().steps > 0


async def test_تُحفَظ_وتُستعاد_ودماغٌ_قديمٌ_يُفتح_ساكناً() -> None:
    child = await newborn(0xD1A, heritage=True)
    await child.hear("القطة حيوان", T0)
    await child.hear("شو القطة؟", T0 + 3000.0)
    state = json.loads(child.serialize())
    again = await newborn(0xD1B, heritage=True)
    again.dynamics.load(state["lobes"]["dynamics"])
    assert np.allclose(again.dynamics.x, child.dynamics.x, atol=1e-6)
    assert again.dynamics.clock_ms == child.dynamics.clock_ms
    old = await newborn(0xD1C)
    old.dynamics.load(None)
    old.dynamics.load({"units": 3, "x": [1, 2, 3]})  # بنيةٌ أخرى: لا تُحمَّل
    assert not np.any(old.dynamics.x) and old.dynamics.clock_ms is None


# ————— ٤) بالتوازي: إطفاؤها لا يغيّر جواباً —————

DIALOGUE = ("مرحبا", "القطة حيوان", "شو القطة؟", "الفيل كبير", "كيف الفيل؟", "أحسنت", "شو الزقفوط؟", "كيفك؟")


async def _answers(seed: int, monkeypatch: pytest.MonkeyPatch | None) -> list[tuple[str, str]]:
    if monkeypatch is not None:
        from zubair.brain.brain import Zubair

        monkeypatch.setattr(Zubair, "_sense_dynamics", lambda self, moment: None)
        monkeypatch.setattr(Dynamics, "stimulate", lambda self, now, meaning: None)
    child = await newborn(seed, heritage=True)
    out = []
    for i, line in enumerate(DIALOGUE):
        said = await child.hear(line, T0 + i * 20_000.0)
        out.append((said.text, said.strategy))
    return out


@pytest.mark.parametrize("seed", [0x11, 0x5EED])
async def test_إطفاؤها_لا_يغيّر_جواباً_في_المرحلة_١(seed: int, monkeypatch: pytest.MonkeyPatch) -> None:
    with_dynamics = await _answers(seed, None)
    without = await _answers(seed, monkeypatch)
    assert with_dynamics == without


# ————— ٥) الميزانية —————


def test_زمنُ_الخطوة_يُقاس_ويُسجَّل_ودون_الميزانية_على_هذا_الجهاز() -> None:
    d = _field()
    d.sense(T0, REST, OPTIMUM)
    d.stimulate(T0, np.ones(DIMS))
    for i in range(1, 21):
        d.advance(T0 + i * PARAMS.hold_ms)
    reading = d.reading()
    assert reading.steps >= 400
    assert 0.0 < reading.step_ms_mean < PARAMS.step_budget_ms, reading.to_dict()
