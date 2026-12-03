"""حارسُ مقاييس الآليات (`zubair/tools/mechanisms.py`): أن يرى كلُّ مقياسٍ ما وُضع ليراه.

مقياسٌ لا يسقط على الباطل لا يقيس شيئاً — فلكلّ واحدٍ هنا شاهدٌ سالب.
"""

from __future__ import annotations

import asyncio

from zubair.tools import mechanisms as m


def _turn(topic: str, asserted: str, strategy: str = "ANSWER_MEMORY") -> m.Turn:
    return m.Turn(
        asked=f"شو {topic}؟", kind="answer", strategy=strategy, rank="راجح", text=f"{topic} {asserted}",
        topic=topic, asserted=asserted, relation="جنس", ms=0.0,
    )


def _key(word: str) -> str:
    return word.removeprefix("ال").rstrip("ة").rstrip("ه")


def test_يقول_الكلمةَ_كاملةً_لا_حرفاً_داخلها() -> None:
    assert m.says("القطة حيوان، أتوقّع", "حيوان")
    assert m.says("والنبات أخضر", "نبات")
    assert not m.says("ايش هذا", "اي")
    assert not m.says("الحيوانات كثيرة", "حيوان")


def test_الجزمُ_بلا_سندٍ_يُعَدّ_اختلاقاً_والمسنودُ_لا() -> None:
    facts = {"قط": {"حيوان": "أبوه"}}
    episodes = {"فيل": {"كبير"}}
    assert m.support_of(_turn("القطة", "حيوان"), facts, episodes, _key) == ("direct", "أبوه")
    assert m.support_of(_turn("الفيل", "كبير"), facts, episodes, _key) == ("episode", None)
    assert m.support_of(_turn("الزقفوط", "نبات", "ANSWER_GENERAL"), facts, episodes, _key) == ("general", None)
    # الشاهد السالب: محمولٌ لا يقوله الجُداري ولا الحُصين ولا يعلن نفسه تعميماً
    assert m.support_of(_turn("القطة", "نبات"), facts, episodes, _key) == ("none", None)


def test_التعميمُ_بالشكل_ينجح_على_وليدٍ_ولا_يُخرّف_على_الغريب() -> None:
    async def run() -> dict:
        make, _ = await m.maker(None)
        return await m.generalization(make)

    result = asyncio.run(run())
    assert result["بالشكل"]["أصاب"] is True
    assert result["تخريف_على_الغريب"] == 0


def test_اللسانُ_الغائب_يُقال_غائباً_لا_صفراً() -> None:
    out = m.voice_fabrication([], None)
    assert out["متاح"] is False and out["السبب"]


class _Inventor:
    """لسانٌ مصطنَع يزيد كلمةً على كلّ مسودّة — يجب أن يُعَدّ زيادةً كلَّه."""

    def generate(self, system: str, examples: list[tuple[str, str]], prompt: str, max_tokens: int) -> str:
        draft = prompt.split("DRAFT:", 1)[1].strip()
        return f"{draft} والزرافة"

    def details(self) -> str:
        return "مصطنَع"


def test_لسانٌ_يزيد_على_ما_أُعطي_يُعَدّ_كلُّه() -> None:
    drafts = [m.voice.Draft(heard="شو القطة؟", text="القطة حيوان", kind="answer")] * 3
    out = m.voice_fabrication(drafts, _Inventor())
    assert out["صياغات"] == 3
    assert out["زادت_على_ما_أُعطي"] == 3
    assert out["مرّت_الفحص"] == 0


def test_تقريرُ_الصيغة_فارغٌ_لوليدٍ_ويرى_ما_تعلّمته_سياسةٌ_مدرَّبة() -> None:
    from zubair.brain.core.phrasing import CORRECT_REWARD, FEATURES, PRAISE_REWARD, Phrasing
    from zubair.brain.core.tensor import Rng

    assert m.phrasing_report(Phrasing()) == {"دروس": 0, "سياقات": 0, "أقوى_ميل": []}

    options = ("لأنها حيوان", "لأن القطة حيوان، وهذا ما أعرفه عنها من قبل")
    trained = Phrasing()
    rng = Rng(7)
    for _ in range(40):
        trained.pick("ANSWER_MEMORY|سبب", options, rng)
        assert trained.last is not None
        trained.learn(trained.last, PRAISE_REWARD if trained.last.chosen == 0 else CORRECT_REWARD)
    report = m.phrasing_report(trained)
    assert report["دروس"] == 40 and report["سياقات"] == 1
    top = report["أقوى_ميل"][0]
    assert top["السياق"] == "ANSWER_MEMORY|سبب" and top["الوزن"] != 0 and top["الخاصية"] in FEATURES


def test_المدحُ_على_جوابٍ_بصيغتين_يُرى_تعلّماً_في_المقياس() -> None:
    async def run() -> dict:
        make, _ = await m.maker(None)
        return await m.phrasing(make)

    result = asyncio.run(run())
    assert result["على_النسخة"]["دروس"] == 0, "وليدٌ لم يُحكَم على جوابه"
    after = result[f"بعد_مدحٍ_×{m.PHRASING_PRAISES}"]
    assert after["دروس"] > 0 and after["أقوى_ميل"], "ومدحٌ عشرين مرّةً على جوابٍ بصيغتين يُرى"
