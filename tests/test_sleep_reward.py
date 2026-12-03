"""مكافأةُ النوم تُحسَب قبل تصفير النعاس (البند ١ من المرحلة ٣، 2026-10-24).

كان `will_act` يصفّر حاجةَ النوم (`will.slept()`) قبل أن يتعلّم منها، فيحسب المحرّكُ خفضَ الحاجة على صفر — مكافأةٌ صفر،
فلا يتعلّم النومَ من خفض النعاس (`docs/plans/self-drive-acceptance-spec-2026-10-22.md` §٤).
"""

from __future__ import annotations

from tests.conftest import newborn
from zubair.brain.core.will import SLEEP_ACT, Choice, Will, slept_outcome

CLOCK = 1.7e12


async def test_النومُ_يُكافأ_بخفض_نعاسه_لا_بصفر() -> None:
    z = await newborn(0x31)
    z.will.engine.drives.drives["نوم"].need = 0.8
    reports = []
    learn = Will.learn

    def spy(self, choice, outcome, next_situation_state=None):
        report = learn(self, choice, outcome, next_situation_state)
        reports.append((choice.action, report))
        return report

    Will.learn = spy
    try:
        await z.will_act(Choice("وحده|-|-|نوم", SLEEP_ACT, (SLEEP_ACT,), "نوم"), now=CLOCK)
    finally:
        Will.learn = learn
    rewards = [report.total_reward for action, report in reports if action == SLEEP_ACT]
    assert rewards and rewards[0] > 0.1, ("قبل الإصلاح كانت صفراً: صُفّرت الحاجةُ قبل التعلّم", rewards)
    assert z.will.needs()["نوم"] == 0.0, "وبعد التعلّم يُصفَّر النعاسُ كما كان"


def test_شاهدٌ_سالب_الترتيبُ_القديم_يُعطي_صفراً() -> None:
    will = Will(seed=0x32)
    will.engine.drives.drives["نوم"].need = 0.8
    choice = Choice("وحده|-|-|نوم", SLEEP_ACT, (SLEEP_ACT,), "نوم")
    will.slept()
    assert will.learn(choice, slept_outcome(0.8)).total_reward == 0.0, "هذا ما كان يقع: لا حاجةَ تُخفَض بعد تصفيرها"
