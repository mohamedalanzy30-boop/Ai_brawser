"""————— حارس الامتحان —————

سائر الاختبارات تحرس الفصوص واحداً واحداً. هذا وحده يحرس **زبير**: يعيد
الورقة المجمَّدة كما هي، ويقارن النتيجة بالمحفوظة في `exam-baseline.json`.

وهو أبطأ اختبارٍ في المشروع. وتلك كلفةٌ مقصودة: أرخص من أن يصير زبير أغبى ولا
يقول ذلك رقم.

ولا يُطالَب بالكمال بل بألّا ينحدر. فإن ارتفعت النسبة فاحفظ أساساً جديداً — وإن
هبطت، فقد كسر تغييرُك شيئاً لم يكسر اختبار وحدة.
"""

from __future__ import annotations

import json
import math
from pathlib import Path
from typing import Any

from zubair.brain.exam.paper import EXAM, SECTIONS
from zubair.brain.exam.run import ExamReport, baseline_of, run_exam

BASELINE: dict[str, Any] = json.loads(
    (Path(__file__).resolve().parents[1] / "exam-baseline.json").read_text(encoding="utf-8")
)

# تشغيلٌ واحد تتقاسمه الاختبارات: إعادته لكل اختبار تعني دقائقَ بلا فائدة
_cached: ExamReport | None = None


async def once() -> ExamReport:
    global _cached
    if _cached is None:
        _cached = await run_exam(BASELINE["seeds"])
    return _cached


def test_الورقة_نفسها_لم_تُمسّ_البنود_والأبواب_ثابتة() -> None:
    assert len(EXAM) * len(BASELINE["seeds"]) == BASELINE["total"], (
        "عدد الأجوبة تغيّر — إن أضفتَ بنداً فاحفظ أساساً جديداً"
    )
    for section in {item.section for item in EXAM}:
        assert section in SECTIONS, f"بابٌ خارج ترتيب التقرير: {section}"
    ids = {item.id for item in EXAM}
    assert len(ids) == len(EXAM), "معرّفٌ مكرّر: المقارنة عبر النسخ تقوم على المعرّف"


async def test_النسبة_لم_تنحدر_عن_الأساس() -> None:
    report = await once()
    assert report.passed >= BASELINE["passed"], (
        f"{report.passed}/{report.total} بعد أن كانت {BASELINE['passed']}/{BASELINE['total']}"
    )


async def test_ولا_بابٌ_واحدٌ_انحدر_وحده() -> None:
    report = await once()
    for score in report.sections:
        was = BASELINE["sections"].get(score.section, 0)
        assert score.passed >= was, f"«{score.section}»: {score.passed} بعد {was}"


async def test_ولا_بندٌ_كان_يمرّ_فصار_يسقط() -> None:
    report = await once()
    known = set(BASELINE["failed"])
    fresh = [item_id for item_id in baseline_of(report).failed if item_id not in known]
    assert fresh == [], f"سقط ما كان يمرّ: {'، '.join(fresh)}"


# ————— نزاهة المقياس نفسه —————
#
# وهذا أهمّ ما في هذا الملف، وأسبقُ من كل نسبةٍ فيه.
#
# كلُّ قانونٍ أُضيف — الفراغ، النوع، الغريزة — يزيد امتناع زبير. فإن لم يكن في
# الورقة بندٌ **يسقط** إذا قال «لا أعرف»، صارت سلّماً في اتّجاهٍ واحد: كلُّ
# تشدّدٍ يرفع النسبة، حتى يبلغ نظاماً يمتنع عن كل شيء ويسجّل مئةً على ما تبقّى.


async def test_أكثرُ_الورقة_يعاقب_الامتناع() -> None:
    report = await once()
    punished, saved = report.silence.punished, report.silence.saved
    assert len(punished) >= len(saved) * 2, (
        f"{len(punished)} بنداً يُسقطها الصمت مقابل {len(saved)} ينجو بها — المقياس يميل إلى الصمت"
    )


async def test_ولا_بندَ_وُسم_لا_يُمتنَع_عنه_ثم_نجا_بالصمت() -> None:
    report = await once()
    # العلامة نيّةٌ حتى تُدقَّق: يُقيَّم على كل بندٍ صمتٌ مصطنع، فإن نجا به بندٌ
    # موسومٌ فالعلامة كاذبة ولا تحرس شيئاً.
    assert report.silence.mislabelled == []


async def test_ولم_يزدد_امتناعه_عمّا_يجب_أن_يجيبه() -> None:
    report = await once()
    assert report.silence.abstained <= BASELINE["abstainedOnMustAnswer"], (
        f"امتنع عن {report.silence.abstained} بعد أن كان {BASELINE['abstainedOnMustAnswer']}"
    )
    assert report.silence.of_must_answer == BASELINE["mustAnswerCount"]


# ————— الرتب: الدعوى التي حلّت محلّ الرقم —————
#
# الرقم لا يفصل صوابه عن خطئه، فحلّت الرتبة محلّه في المراجعة. ودعواها واحدة:
# **أعلاها أصوبُ من أدناها**. فإن انكسر ترتيبُها فهي كالرقم — اسمٌ جديد لعدم
# تمييز.


async def test_ورتبُه_لم_ينكسر_ترتيبُها() -> None:
    report = await once()
    assert report.ranks_ordered == BASELINE["ranksOrdered"]


# ————— المعايرة —————
#
# لا يُطالَب اليوم بأن تكون ثقته احتمالاً — الأساس المحفوظ يشهد أنها ليست كذلك.
# لكن لا يجوز أن تزداد بُعداً بلا أن يتحسّن شيء.


async def test_فارق_المعايرة_لم_يتّسع() -> None:
    report = await once()
    assert report.calibration.error <= BASELINE["calibrationError"] + 0.02, (
        f"فارق المعايرة {report.calibration.error:.3f} بعد {BASELINE['calibrationError']:.3f}"
    )


# ————— أسبقُ من المعايرة: أيتغيّر رقمه أصلاً؟ —————
#
# الجواب اليوم: يتغيّر بين أن يعرف وألّا يعرف، ولا يتغيّر بين أن يصيب وأن يخطئ —
# لأن قرار الكلام استهلك التمييز كلَّه قبل أن يصل إلى الرقم.
#
# فهذا الاختبار يحرس الحقيقة كما هي اليوم: إن صار رقمه يفصل صوابه عن خطئه،
# فشِلَ هذا الاختبار — وذاك فشلٌ مطلوب، عنده يُفتح باب الترجيح العددي.


async def test_ثقته_لا_تفصل_صوابه_عن_خطئه_بعد() -> None:
    report = await once()
    separation = report.calibration.separation
    assert math.isnan(separation) or separation <= 0.05, (
        f"صار فصلُ ثقته {separation:.3f} — راجع الحَكَم: قد يصلح الترجيح العددي الآن"
    )


async def test_وكل_ما_جزم_به_دخل_جدول_المعايرة() -> None:
    report = await once()
    asserted = len([r for r in report.results if r.asserted])
    assert report.calibration.asserted == asserted
    assert asserted > 0, "ورقةٌ لا جزمَ فيها لا تقيس معايرة"
