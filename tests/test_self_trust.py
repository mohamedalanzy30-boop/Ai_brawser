"""ثقته بنفسه: يعتمد على أبيه أوّلاً، ثم يكبر اعتماده على نفسه بقدر ما أصاب.

الثقة مشتقّةٌ من سجلّ أحكام الأب (`Zubair._verdicts`) لا مخزَّنة، ولها سقفٌ
مطلق دون حكم الأب نفسه.
"""

from __future__ import annotations

from conftest import newborn

from zubair.brain.core.forage import FORAGE_FOUND_REWARD, FORAGE_MISSED_REWARD
from zubair.brain.core.growth import (
    SELF_REWARD_CEILING,
    WINDOW,
    scaled_self_reward,
    self_trust,
)


def test_لا_ثقة_قبل_أن_يجرّب() -> None:
    assert self_trust([]) == 0.0
    assert self_trust([1.0] * (WINDOW - 1)) == 0.0


def test_ثقته_بنفسه_هي_نسبة_إصابته_عند_أبيه_بعد_نافذةٍ_كاملة() -> None:
    assert self_trust([1.0] * WINDOW) == 1.0
    assert self_trust([-1.0] * WINDOW) == 0.0
    assert self_trust([1.0, -1.0] * (WINDOW // 2)) == 0.5


def test_مكافأته_كما_هي_بلا_سجلّ_أحكام() -> None:
    """دماغ الامتحان وليدُ اللحظة: لا يتغيّر عنده شيء."""
    assert scaled_self_reward(FORAGE_FOUND_REWARD, []) == FORAGE_FOUND_REWARD
    assert scaled_self_reward(FORAGE_MISSED_REWARD, []) == FORAGE_MISSED_REWARD


def test_تكبر_مكافأته_بثقته_ولا_تبلغ_حكم_أبيه() -> None:
    proven = [1.0] * WINDOW
    found = scaled_self_reward(FORAGE_FOUND_REWARD, proven)
    missed = scaled_self_reward(FORAGE_MISSED_REWARD, proven)

    assert found == FORAGE_FOUND_REWARD * 2
    assert missed == FORAGE_MISSED_REWARD * 2
    assert 0 < found <= SELF_REWARD_CEILING < 1.0
    assert -SELF_REWARD_CEILING <= missed < 0


def test_السقف_يقصّ_ما_زاد() -> None:
    assert scaled_self_reward(0.9, [1.0] * WINDOW) == SELF_REWARD_CEILING
    assert scaled_self_reward(-0.9, [1.0] * WINDOW) == -SELF_REWARD_CEILING


def test_إن_أخطأ_عند_أبيه_رجع_إلى_المكافأة_الأصلية() -> None:
    proven = [1.0] * WINDOW
    slipped = [1.0] * WINDOW + [-1.0] * WINDOW
    assert scaled_self_reward(FORAGE_FOUND_REWARD, proven) > FORAGE_FOUND_REWARD
    assert scaled_self_reward(FORAGE_FOUND_REWARD, slipped) == FORAGE_FOUND_REWARD


async def test_عاطفته_تتحرّك_بأكثر_حين_يثق_بنفسه() -> None:
    """على الدماغ نفسه: سجلٌّ من الإصابات يُحرّك اللوزة أكثر من سجلٍّ فارغ."""
    fresh = await newborn(0x5EED)
    trusting = await newborn(0x5EED)
    trusting._verdicts = [1.0] * WINDOW

    await fresh.self_judge("حيوان", "كائن", FORAGE_FOUND_REWARD)
    await trusting.self_judge("حيوان", "كائن", FORAGE_FOUND_REWARD)

    assert trusting.amygdala.save() != fresh.amygdala.save()
    # ولا يمسّ سجلّ أبيه ولا يخزّن ذكرى: القراءة وحدها تُغيّر التدريب
    assert trusting._verdicts == [1.0] * WINDOW
    assert trusting.hippocampus.count == fresh.hippocampus.count
