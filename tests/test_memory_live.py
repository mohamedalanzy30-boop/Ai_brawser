"""الذاكرة والمعرفة على مسار الجوال: الحُصين، القشرة الانتورينالية، الفصّ الجُداري.

كلُّ حالةٍ تجري كما يجري كلامُ الأب على الجوال (`android_boot.request("/api/say")` و`/api/sleep`) على
دماغ التطبيق عند أول فتح (ميراثٌ بلا دروس أب)، ونسخةٌ جديدة منه لكلّ حالة. وبعضها **يعيد فتح التطبيق**
(عمليةٌ ثانية على المنزل نفسه) لأن الجوال يقتل العملية ويُعيد فتحها.

وأصلُ هذا الملف قياسٌ (2026-09-19) وجد **سبعة أعطاب**، سُدّت كلُّها وبقيت اختباراتُها حرّاسها:

١) **الذكرى تحمل علاقةً بلا طرفين** إن أخطأ المصنِّفُ القصد: الرابطُ في الجُداري يشترط قصداً تعليمياً فيعود
   فارغاً، والحقيقةُ تُحفَظ بالبنية مع ذلك — فيتجاوز النومُ الدرسَ.
٢) **النومُ يمحو نسبةَ الدرس إلى أبيه**: يكتب «التثبيت» فوق «أبوه»، فيقول زبيرُ بعد أول نومة «ما بعرف مين
   علّمني الياقوت» عن درسٍ علّمه أبوه بيده.
٣) **النومُ يُبلِغ الحقيقةَ اليقين من درسٍ واحد**: يُعيد الدرسَ عشراتِ المرّات في ليلةٍ فيُعدّ كلَّ إعادةٍ شاهداً.
٤) **النومُ يُدرِّب المصنِّفَ على وسمه هو** (وسمُ الذكرى تخمينُه لحظتَها) وعلى دروس التعليم وحدها: بعد خمس نومات
   صارت جملٌ عادية (مدحٌ وتحيةٌ وتصحيحٌ) «تعليماً».
٥) **القشرةُ الانتورينالية لا ترجّح شيئاً**: تقيس الجِدّة وتعرضها في الأثر ولا يقرؤها أحد.
٦) **«عندي ثلاث قطط» ثم «كم قطة عندي؟» لا يعمل قطّ**: تُحفَظ `ثلاثه ← قطط` مختلَقةً، ولا يُجاب.
٧) **تعميمٌ بالشبه الحرفي يُخطئ على دماغٍ بحجم دماغ الجوال**: ٢٢ كلمةً مجهولة، ١٠ منها عُمِّمت بأجناسٍ باطلة
   («الثلاجة ← طائر») و١٢ سُئل الأبُ عنها بأسئلةٍ لا معنى لها («تقصد النحو ولا الخباز؟»).
"""

from __future__ import annotations

import functools
import json
import subprocess
import sys
import tempfile
import textwrap
from pathlib import Path

import numpy as np
import pytest

from zubair.brain.core.npu import CpuCompute
from zubair.brain.core.types import DIMS
from zubair.brain.lobes.hippocampus import Entorhinal, Hippocampus
from zubair.brain.lobes.parietal import CONSOLIDATION_CEILING, INITIAL_CONFIDENCE, count_keys, shares_root

ROOT = Path(__file__).resolve().parent.parent

# ————— ما يُطعَم به الدماغ —————

#: كلماتٌ مجهولةٌ لدماغ الجوال، لا صلةَ لأكثرها بأيّ جذرٍ في حقائقه الموروثة
UNKNOWN_WORDS = ["الحاسوب", "الكنغر", "الطبيب", "الجامعة", "القطط", "الكلاب", "الاحصنة", "المطبخ", "الغسالة", "الثلاجة", "المكتبة", "السيارات", "الطائرات", "الشاحنة", "الدراجة", "المسبح", "الملعب", "الحديقة", "الفنجان", "الملعقة", "السكين", "الشوكة", "المقص", "القلم", "الدفتر", "المسطرة", "الممحاة", "السبورة", "الطبشور", "الحقيبة", "الحذاء", "الجورب", "القبعة", "المعطف", "الوشاح", "القفاز", "البركان", "الشلال", "الصحراء", "الغابة", "الجزيرة", "الخليج", "المحيط", "الجبل", "الوادي", "الكهف", "النهر", "الينبوع", "الواحة", "الشاطئ", "الصخرة", "الرمال", "الغيمة", "الرعد", "البرق"]

#: (دروس، سؤال، ما يجب أن يظهر في الجواب)
KNOWLEDGE = [
    (["الطير بيطير", "العصفور طير"], "هل العصفور بيطير؟", "اي"),  # يستنتج من جنسه
    (["الطير بيطير", "البطريق طير", "البطريق ما بيطير"], "هل البطريق بيطير؟", "لا"),  # والاستثناءُ يحرس نفسه
    (["الفيل اكبر من الحصان", "الحصان اكبر من القطة"], "مين اكبر الفيل ولا القطة؟", "الفيل"),  # تعدٍّ
    (["الفيل عشرة", "القطة ثلاثة"], "مين اكبر الفيل ولا القطة؟", "الفيل"),  # مفاضلةٌ بالعدد
    (["الثلج بارد لأنه جامد"], "ليش الثلج بارد؟", "جامد"),  # سبب
    (["الحصان يأكل"], "شو بيعمل الحصان؟", "يأكل"),  # فعل
    (["القطة حيوان", "القطة صغيرة", "القطة بتنام"], "كيف القطة؟", "صغيرة"),  # ثلاثُ علاقاتٍ تتعايش
    (["القطة حيوان", "القطة صغيرة", "القطة بتنام"], "شو القطة؟", "حيوان"),
    (["اسمي باسل"], "شو اسمي؟", "باسل"),
    (["اسمك زبير"], "شو اسمك؟", "زبير"),
    (["التفاحة حيوان"], "شو التفاحة؟", "حيوان"),  # كلمةُ الأب تعلو الميراث من أول مرّة
    # العدد: لفظٌ مؤنَّث الصورة، ومعدودٌ بالجمع يُسأل عنه بالمفرد، وأرقامٌ
    (["عندي ثلاث قطط"], "كم قطة عندي؟", "عندك 3"),
    (["عندي ثلاث قطط"], "كم قطط عندي؟", "عندك 3"),
    (["عندي 3 قطط"], "كم قطة عندي؟", "عندك 3"),
    (["عندي خمس تفاحات"], "كم تفاحة عندي؟", "عندك 5"),
    (["عندي ثلاثة اولاد"], "كم ولد عندي؟", "عندك 3"),
    (["عندك ست سيارات"], "كم سيارة عندك؟", "عندي 6"),
]

#: ما لا يُقرأ عدّاً: لا عددَ فيه أو لا معدود
NOT_COUNTING = ["عندي قطة", "الست ماما", "عندي كتاب جميل"]

# ————— العمل في عملية الجوال —————

_HEAD = textwrap.dedent(
    """
    import asyncio, copy, json, os, sys, tempfile, time
    from urllib.parse import urlencode

    data = json.loads(sys.stdin.read())
    home = data.get("home") or tempfile.mkdtemp(prefix="zubair-mem-")
    os.environ["HOME"] = home
    os.environ["USERPROFILE"] = home
    from zubair import android_boot
    android_boot.start()
    deadline = time.time() + 120
    while not android_boot.is_ready() and not android_boot.failure() and time.time() < deadline:
        time.sleep(0.05)
    assert android_boot.is_ready(), android_boot.failure()

    from zubair.brain.core.persist import MemoryStorage
    from zubair.web.app import STATE

    loop = android_boot._loop
    saved = copy.deepcopy(STATE.child)

    def reset():
        child = copy.deepcopy(saved)
        child._storage = MemoryStorage()
        STATE.child = child
        STATE.session.turns.clear()
        return child

    def post(path, fields=None):
        body = urlencode(fields or {}).encode()
        status, _h, _p = android_boot.request(
            "POST", android_boot.ORIGIN + path, "application/x-www-form-urlencoded", body)
        assert status == 200, (path, status)

    def say(text):
        post("/api/say", {"text": text})
        return next((t for t in reversed(STATE.session.turns) if t.role == "child"), None)

    def sleep():
        post("/api/sleep")

    def fact(child, subject, relation="جنس"):
        f = child.parietal.lookup(subject, relation)
        return None if f is None else [f.object, round(f.confidence, 3), f.taught_by]

    def dispute(child, subject, relation="جنس"):
        r = child.parietal._records.get(child.parietal.key_of(subject) + "\\x00" + relation)
        return None if r is None else [
            [r.main.object, round(r.main.confidence, 3)],
            None if r.alt is None else [r.alt.object, round(r.alt.confidence, 3)],
        ]

    out = {}
    """
)

_MAIN = (
    _HEAD
    + textwrap.dedent(
        """
    # الحُصين: كلُّ رسالةٍ ذكرى، والدرسُ يحمل ما حُفِظ فعلاً
    child = reset()
    before = child.hippocampus.count
    for text in ["مرحبا", "الزرافة حيوان", "الزرافة حيوان", "شو الزرافة؟", "الفيل كبير", "اليوم الجو حلو"]:
        say(text)
    out["episodes"] = child.hippocampus.count - before
    mine = [e for e in child.hippocampus.all[before:]]
    out["lesson_pairs"] = [[e.said, e.subject, e.object, e.relation, e.intent] for e in mine]

    # الانتورينالية: جِدّةُ المكرَّر والجديد، وتُحفَظ مع الذكرى
    tokens = child.lexicon.perceive("الزرافة حيوان", False).tokens
    out["novelty"] = [
        child.entorhinal.novelty(tokens),
        child.entorhinal.novelty(child.lexicon.perceive("الكركدن ضخم جدا", False).tokens),
        [round(e.novelty, 2) for e in mine],
    ]

    # النوم: النسبةُ والثقةُ بعد درسٍ واحد له طرفان صريحان («هو»)
    child = reset()
    say("الياقوت هو حجر")
    steps = []
    for _ in range(4):
        sleep()
        steps.append(fact(child, "الياقوت"))
    out["sleep_single"] = steps
    out["provenance"] = say("مين علّمك الياقوت؟").text

    # وتكرارُ الأب الحقيقيّ يشتري ما فوق سقف التذكّر، ولا يخفضه النوم
    child = reset()
    for _ in range(5):
        say("الزرافة حيوان")
    high = fact(child, "الزرافة")
    sleep()
    out["repeated"] = [high, fact(child, "الزرافة")]

    # وما سُبق بدرسٍ أحدث لا يُحيى بالنوم: النزاعُ يبقى كما هو
    child = reset()
    say("الكركدن هو حيوان")
    say("الكركدن هو نبات")
    out["dispute_before"] = dispute(child, "الكركدن")
    for _ in range(3):
        sleep()
    out["dispute_after"] = dispute(child, "الكركدن")

    # وتصحيحُ الأب يبقى بعد النوم
    child = reset()
    say("الحوت هو سمكة")
    say("شو الحوت؟")
    say("لا، الحوت حيوان")
    for _ in range(3):
        sleep()
    out["corrected"] = [fact(child, "الحوت"), say("شو الحوت؟").text]

    # النوم لا يُنجِف المصنِّفَ: قصدُ جملٍ عاديةٍ قبل النوم وبعد خمسٍ منه، بعد جلسة تعليمٍ صِرفة
    child = reset()
    for i, line in enumerate(data["lessons"]):
        say(line)
    probes = data["probes"]

    async def intents(kid):
        result = {}
        for text in probes:
            c = copy.deepcopy(kid)
            result[text] = (await c.hear(text)).intent
        return result

    def run(coro):
        return asyncio.run_coroutine_threadsafe(coro, loop).result(120)

    first = run(intents(child))
    for _ in range(5):
        sleep()
    second = run(intents(child))
    out["drift"] = [[t, first[t], second[t]] for t in probes]

    # المعرفة
    out["knowledge"] = []
    for lines, question, _want in data["knowledge"]:
        reset()
        for line in lines:
            say(line)
        answer = say(question)
        out["knowledge"].append([answer.text, answer.kind])

    # العدد: ما ليس عدّاً لا يُحفَظ عدّاً، ولا تُختلَق حقيقةٌ باسم العدد
    out["not_counting"] = []
    for line in data["not_counting"]:
        child = reset()
        say(line)
        counts = [k for k, r in child.parietal._records.items() if r.relation == "عدد"]
        junk = [k.split("\\x00")[0] for k, r in child.parietal._records.items()
                if r.main.taught_by == "أبوه" and k.split("\\x00")[0] in ("ثلاث", "ثلاثه", "خمس", "خمسه", "ست", "سته")]
        out["not_counting"].append([line, len(counts), junk])
    child = reset()
    say("عندي ثلاث قطط")
    out["count_junk"] = [
        k.split("\\x00")[0] for k, r in child.parietal._records.items()
        if r.main.taught_by == "أبوه" and k.split("\\x00")[0] in ("ثلاث", "ثلاثه")
    ]

    # التعميم بالشبه الحرفي على دماغٍ بحجم دماغ الجوال
    child = saved
    lex, par = child.lexicon, child.parietal
    words = [w for w in data["unknown"] if lex.perceive(w, False).unknown]
    generalized, asked = [], []
    for w in words:
        key = par.key_of(w)
        g = par.generalize(key, lex)
        a = par.ambiguous_kin(key, lex)
        if g:
            generalized.append([w, g.fact.taught_by])
        if a:
            asked.append(w)
    out["kin"] = [len(words), generalized, asked, len(par.category_facts())]
    reset()
    out["kin_true"] = [say("شو الكلاب؟").text, say("شو الطائرات؟").text]

    print("RESULT" + json.dumps(out, ensure_ascii=False))
    """
    )
)

#: جلسةُ تعليمٍ صِرفة، ثم جملٌ عاديةٌ من كلّ صنف يُقاس ثباتُ قصدها بعد النوم
LESSONS = [
    "الفيل هو كبير", "الجمل هو صبور", "القنفذ شوكي", "الحصان يأكل", "الياقوت هو حجر", "الزرافة حيوان", "الذئب حيوان",
    "الطاولة اثاث", "دمشق مدينة", "التفاح فاكهة", "الصحراء واسعة", "اسمك زبير", "اسمي باسل", "الحوت هو حيوان", "القمر جميل",
]
PROBES = [
    "القطة حيوان", "الشمس نجم", "البحر واسع", "الوردة زهرة", "الذهب معدن",
    "شو القطة؟", "مين انت؟", "ليش السما زرقا", "وين البيت", "هل القطة حيوان؟",
    "أحسنت", "برافو", "ممتاز", "شاطر", "لا غلط", "خطأ", "مش صح",
    "مرحبا", "السلام عليكم", "هلا", "صباح الخير", "اليوم الجو حلو", "تعبت من الشغل", "الحمد لله",
]


def _run(script: str, payload: dict) -> dict:
    done = subprocess.run(
        [sys.executable, "-c", script],
        input=json.dumps(payload, ensure_ascii=False),
        cwd=ROOT,
        capture_output=True,
        text=True,
        encoding="utf-8",
        timeout=900,
    )
    assert done.returncode == 0, done.stderr[-3000:]
    line = next(ln for ln in done.stdout.splitlines() if ln.startswith("RESULT"))
    return json.loads(line[len("RESULT") :])


@functools.cache
def _live() -> dict:
    return _run(
        _MAIN,
        {
            "lessons": LESSONS,
            "probes": PROBES,
            "knowledge": KNOWLEDGE,
            "not_counting": NOT_COUNTING,
            "unknown": UNKNOWN_WORDS,
        },
    )


# ————— الحُصين —————


def test_كلّ_رسالةٍ_ذكرى_في_الحُصين() -> None:
    assert _live()["episodes"] == 6


def test_الذكرى_تحمل_ما_حُفِظ_فعلاً_ولو_أخطأ_المصنِّفُ_القصد() -> None:
    """الدرسُ الأول من «الزرافة حيوان» كان يخرج بلا موضوعٍ فيتجاوزه النوم."""
    rows = {tuple(r[:4]) for r in _live()["lesson_pairs"]}
    assert ("الزرافة حيوان", "زرافه", "حيوان", "جنس") in rows
    for said, subject, obj, relation, _intent in _live()["lesson_pairs"]:
        if said in ("الزرافة حيوان", "الفيل كبير"):
            assert subject and obj and relation, said


def test_قصدُ_الذكرى_ما_ثبت_بالبنية_لا_تخمينُ_المصنِّف() -> None:
    intents = {r[0]: r[4] for r in _live()["lesson_pairs"]}
    assert intents["الزرافة حيوان"] == "TEACH_FACT" or intents["الزرافة حيوان"] in ("TEACH_WORD", "TEACH_NAME")
    assert intents["الفيل كبير"] in ("TEACH_FACT", "TEACH_WORD")
    assert intents["شو الزرافة؟"] == "ASK"
    assert intents["مرحبا"] == "GREET"


# ————— القشرة الانتورينالية: تقيس وتُرجِّح —————


def test_الانتورينالية_تقيس_الجدة_وتُحفَظ_مع_الذكرى() -> None:
    repeated, fresh, stored = _live()["novelty"]
    # والجِدّةُ خطأُ تنبّؤ (المرحلة ٥) لا عدُّ ما لم يُرَ: المكرَّرُ لا يصير صفراً بسماعٍ واحد (أوّلُ كلمةٍ في جملةٍ لا تُتوقَّع
    # تماماً)، لكنه دون الجديد ويهبط بالتكرار — وكان هنا «صفر» بالعدّ
    assert repeated < 0.5 and fresh == 1.0
    # أوّلُ «الزرافة حيوان» جديدٌ كلُّه، وثانيها مكرَّرٌ حرفاً حرفاً فجِدّتُه دونه
    assert stored[1] == 1.0 and stored[2] < stored[1]


def test_ويُنسى_المكرَّرُ_حرفياً_قبل_الجديد_عند_الامتلاء() -> None:
    h = Hippocampus(4)
    rng_meaning = np.random.default_rng(1)

    def store(said: str, novelty: float, tick: int) -> None:
        meaning = rng_meaning.normal(size=DIMS.meaning).astype(np.float32)
        h.store(
            said=said, tokens=[said], meaning=meaning, intent="CHITCHAT", subject=None, object=None,
            tick=tick, novelty=novelty,
        )

    store("جديد١", 1.0, 1)
    store("مكرَّر", 0.0, 2)
    store("جديد٢", 1.0, 3)
    store("جديد٣", 1.0, 4)
    store("جديد٤", 1.0, 5)  # يمتلئ فيُنسى أضعفُهم قيمةً
    assert "مكرَّر" not in [e.said for e in h.all]
    assert h.count == 4


def test_وتقلّ_إعادةُ_المكرَّر_في_النوم() -> None:
    from zubair.brain.core.tensor import Rng

    h = Hippocampus(8)
    meaning = np.random.default_rng(2)
    for i in range(2):
        h.store(
            said=("جديد" if i == 0 else "مكرَّر"), tokens=["x"], meaning=meaning.normal(size=DIMS.meaning).astype(np.float32),
            intent="CHITCHAT", subject=None, object=None, tick=5, novelty=1.0 if i == 0 else 0.0,
        )
    counts = {"جديد": 0, "مكرَّر": 0}
    rng = Rng(7)
    for _ in range(600):
        for episode in h.replay_batch(1, rng):
            counts[episode.said] += 1
        for episode in h.all:
            episode.replays = 0  # يُثبَّت الإعادةُ عن المزاحمة: نقيس الجِدّة وحدها
    assert counts["جديد"] > counts["مكرَّر"]


def test_ذكرى_محفوظةٌ_قبل_حقل_الجِدّة_تُقرأ_بجِدّةٍ_كاملة_ولا_تُنسى_به() -> None:
    h = Hippocampus(4)
    m = np.zeros(DIMS.meaning, dtype=np.float32)
    m[0] = 1.0
    h.store(said="قديم", tokens=["قديم"], meaning=m, intent="CHITCHAT", subject=None, object=None, tick=1, novelty=0.3)
    state = h.save()
    assert state["episodes"][0]["novelty"] == pytest.approx(0.3)
    del state["episodes"][0]["novelty"]  # دماغٌ حُفِظ قبل الحقل
    other = Hippocampus(4)
    other.load(state)
    assert other.all[0].novelty == 1.0


def test_والانتورينالية_تحفظ_ما_رأته_وتستعيده() -> None:
    e = Entorhinal()
    e.record(["قطه", "حيوان"])
    e2 = Entorhinal()
    e2.load(e.save())
    # الجِدّةُ نفسُها بعد الاستعادة، وما سُمع دون ما لم يُسمع قطّ (المرحلة ٥: خطأُ تنبّؤ لا صفرٌ بالعدّ)
    assert e2.novelty(["قطه"]) == e.novelty(["قطه"]) < 1.0 and e2.novelty(["فيل"]) == 1.0


def test_الحُصين_يستدعي_الذكرى_الصحيحة_بعد_النسيان_والحذف() -> None:
    """فهرسُ الذكرى في المصفوفة هو رقمُ شقّها في كتلة المفاتيح — وكلُّ حذفٍ ملزَمٌ بحفظ التقابل."""
    h = Hippocampus(6)
    axis = np.eye(DIMS.meaning, dtype=np.float32)
    for i in range(6):
        h.store(said=f"ذكرى{i}", tokens=[f"t{i}"], meaning=axis[i], intent="CHITCHAT", subject=None, object=None,
                tick=i, novelty=1.0)
    h.store(said="ذكرى٦", tokens=["t6"], meaning=axis[6], intent="CHITCHAT", subject=None, object=None, tick=6)
    kept = {e.said for e in h.all}
    for i in range(7):
        recalled = h.recall(axis[i], 1, CpuCompute())
        if f"ذكرى{i}" in kept or (i == 6 and "ذكرى٦" in kept):
            said = "ذكرى٦" if i == 6 else f"ذكرى{i}"
            assert recalled.best is not None and recalled.best.said == said


def test_ما_حكم_عليه_الأب_لا_يُنسى_ولو_امتلأ_الحُصين() -> None:
    h = Hippocampus(5)
    axis = np.eye(DIMS.meaning, dtype=np.float32)
    for i in range(5):
        h.store(said=f"ذكرى{i}", tokens=["x"], meaning=axis[i], intent="CHITCHAT", subject=None, object=None,
                tick=i, reward=1.0 if i == 0 else 0.0)
    for i in range(5, 12):
        h.store(said=f"ذكرى{i}", tokens=["x"], meaning=axis[i], intent="CHITCHAT", subject=None, object=None, tick=i)
    assert "ذكرى0" in [e.said for e in h.all]


# ————— النوم: يُثبّت ولا يُعلّم من جديد —————


def test_النوم_يُبقي_نسبة_الدرس_إلى_أبيه() -> None:
    steps = _live()["sleep_single"]
    assert all(step[2] == "أبوه" for step in steps), steps
    assert any(said in _live()["provenance"] for said in ("بابا علّمني", "أبي علّمني"))


def test_النوم_لا_يُبلغ_الحقيقة_اليقين_من_درسٍ_واحد() -> None:
    confidences = [step[1] for step in _live()["sleep_single"]]
    assert confidences[0] > INITIAL_CONFIDENCE  # يُثبّت: ترتفع الثقة خطوةً
    assert max(confidences) <= CONSOLIDATION_CEILING + 1e-9
    assert confidences == sorted(confidences)  # ولا تهبط


def test_وتكرار_الأب_الحقيقي_يبقى_فوق_سقف_التذكّر() -> None:
    before, after = _live()["repeated"]
    assert before[1] > CONSOLIDATION_CEILING
    assert after[1] >= before[1] and after[2] == "أبوه"


def test_وما_سُبق_بدرسٍ_أحدث_لا_يُحيى_بالنوم() -> None:
    assert _live()["dispute_before"] == _live()["dispute_after"]


def test_وتصحيح_الأب_يبقى_بعد_النوم() -> None:
    fact, answer = _live()["corrected"]
    assert fact[0] == "حيوان" and "حيوان" in answer


def test_النوم_لا_يُنجِف_المصنِّف_إلى_قصدٍ_واحد_بعد_جلسة_تعليمٍ_صِرفة() -> None:
    """قِيس: ١١ جملةً من ٢٤ صارت «تعليماً» بعد خمس نومات (مدحٌ وتحيةٌ وتصحيحٌ وسؤال)."""
    # الذي قِيس عطباً هو **الانجرافُ إلى «تعليم»** (١١ من ٢٤) — فيُعدّ ما انتقل إليه وحده. وكانت العبارةُ «كلُّ ما تبدّل» فبدّلت
    # الحقائقُ الإضافية (قواعد العربية ٢٠٢٦-٩-٢٠) قصدَ جملتين حدّيّتين **نحو الصواب** (`القطة حيوان` ← تعليم، `لا غلط` ← تصحيح)
    # فسقط الحدُّ الحرفيُّ على حركةٍ ليست انجرافاً. والانتقالُ إلى غير التعليم يُسجَّل ولا يُعدّ هنا.
    moved_to_teach = [row for row in _live()["drift"] if row[1] != row[2] and row[2] == "TEACH_FACT"]
    assert len(moved_to_teach) <= 1, moved_to_teach


# ————— الجُداري: المعرفة —————


@pytest.mark.parametrize("index", range(len(KNOWLEDGE)), ids=[f"{k[0][-1]}|{k[1]}" for k in KNOWLEDGE])
def test_الجُداري_يستدلّ_ويحفظ_ويجيب(index: int) -> None:
    lines, question, want = KNOWLEDGE[index]
    text, _kind = _live()["knowledge"][index]
    # والأساسُ فصيح (2026-09-24): «اي» الشامية تُقال «نعم» حتى يسمع لهجةَ محدِّثه
    wants = (want, "نعم") if want == "اي" else (want,)
    assert any(w in text for w in wants), f"{lines} ← «{question}» = {text!r}"


@pytest.mark.parametrize("index", range(len(NOT_COUNTING)), ids=NOT_COUNTING)
def test_ما_ليس_عدّاً_لا_يُحفَظ_عدّاً(index: int) -> None:
    _line, counts, junk = _live()["not_counting"][index]
    assert counts == 0 and junk == []


def test_ولا_تُختلَق_حقيقةٌ_باسم_العدد_نفسه() -> None:
    """كانت «عندي ثلاث قطط» تُحفَظ `ثلاثه ← قطط` و`ثلاثه ← 3`."""
    assert _live()["count_junk"] == []


def test_المعدود_يُحفَظ_بصورتَيه_ويُسأل_عنه_بأيّهما() -> None:
    assert count_keys("قطط") == ["قطط", "قطه"]
    assert count_keys("تفاحات") == ["تفاحات", "تفاحه"]
    assert count_keys("اولاد") == ["اولاد", "ولد"]


def test_التعميم_الحرفي_لا_يُخطئ_ولا_يستوضح_ضجيجاً_على_دماغٍ_بحجم_دماغ_الجوال() -> None:
    total, generalized, asked, categories = _live()["kin"]
    assert categories > 300  # حجمُ دماغ الجوال لا دماغ الاختبار الصغير
    assert asked == [], f"سُئل الأبُ عن {asked}"
    # وما عُمِّم فبجذرٍ مشترك مع أصله (`shares_root`) لا بضجيج ملامح
    assert len(generalized) <= total // 3
    assert all("تعميم عن" in taught for _word, taught in generalized)


def test_والقرابة_الحقيقية_تُعمَّم_والصدفة_لا_تُعمَّم() -> None:
    assert shares_root("الكلاب", "كلب")
    assert shares_root("الطائرات", "طائره")
    assert shares_root("القطط", "قطه")
    assert shares_root("الاحصنه", "حصان")
    assert not shares_root("الثلاجه", "دجاجه")
    assert not shares_root("البركان", "دكان")
    assert not shares_root("الرمان", "الرمال")
    assert not shares_root("المسبح", "امس")
    assert not shares_root("الواحه", "واحد")


def test_قرابةُ_الجذر_الصحيحة_لا_تنتج_أسئلةً_بلا_معنى() -> None:
    """«شو الكلاب؟»: إقرارٌ بالجهل (قانونُ الفراغ يمنع التعميمَ عن سؤال «ما هذا») — لا «تقصد الكلب ولا الأب؟»."""
    text_dogs, text_planes = _live()["kin_true"]
    assert "تقصد" not in text_dogs and "تقصد" not in text_planes


# ————— يقتله الجوال ويعيد فتحه —————

_RESTART_WRITE = (
    _HEAD
    + textwrap.dedent(
        """
    for line in data["lines"]:
        say(line)
    sleep()
    sleep()
    child = STATE.child
    out["before"] = {
        "facts": len(child.parietal._records),
        "episodes": child.hippocampus.count,
        "zarafa": fact(child, "الزرافة"),
        "count": fact(child, "قطط", "عدد"),
        "vocab": child.lexicon.size,
    }
    print("RESULT" + json.dumps(out, ensure_ascii=False))
    """
    )
)

_RESTART_READ = (
    _HEAD
    + textwrap.dedent(
        """
    child = STATE.child
    out["after"] = {
        "facts": len(child.parietal._records),
        "episodes": child.hippocampus.count,
        "zarafa": fact(child, "الزرافة"),
        "count": fact(child, "قطط", "عدد"),
        "vocab": child.lexicon.size,
        "novelty": [round(e.novelty, 2) for e in child.hippocampus.all[-4:]],
    }
    out["answers"] = [say("شو الزرافة؟").text, say("كم قطة عندي؟").text, say("مين علّمك الزرافة؟").text]
    print("RESULT" + json.dumps(out, ensure_ascii=False))
    """
    )
)


def test_الجوال_يقتل_العملية_ويعيد_فتحها_فلا_يضيع_شيءٌ_ممّا_تعلّمه() -> None:
    home = tempfile.mkdtemp(prefix="zubair-restart-")
    lines = ["الزرافة حيوان", "الزرافة حيوان", "عندي ثلاث قطط", "الفيل كبير", "الياقوت هو حجر"]
    wrote = _run(_RESTART_WRITE, {"home": home, "lines": lines})["before"]
    read = _run(_RESTART_READ, {"home": home})
    after = read["after"]
    for key in ("facts", "episodes", "zarafa", "count", "vocab"):
        assert after[key] == wrote[key], (key, wrote[key], after[key])
    assert "حيوان" in read["answers"][0]
    assert "عندك 3" in read["answers"][1]
    # ويكتب كما يكتب أبوه (`core/orthography.py`): خمسُ رسائل بلا تشكيل فلا شدّةَ في جوابه
    assert any(said in read["answers"][2].replace("ّ", "") for said in ("بابا علمني", "أبي علمني", "ابي علمني"))


# ————— حقُّ نقض المعنى للتعميم الحرفي (الجوال وحده) —————


class _FakeEmbedder:
    """نموذجُ تضمينٍ مصطنع: متجهٌ لكلّ نصّ من قاموسٍ صريح، ومتعامدٌ فيما عداه."""

    def __init__(self, same: dict[str, str] | None = None) -> None:
        self._same = same or {}
        self._known: dict[str, np.ndarray] = {}

    async def embed(self, text: str, *, cache_key: str | None = None):
        key = self._same.get(text, text)
        if key not in self._known:
            vector = np.zeros(768, dtype=np.float32)
            vector[len(self._known) % 768] = 1.0
            self._known[key] = vector
        return self._known[key]


async def test_المعنى_ينقض_تعميماً_حرفياً_بجذرٍ_مشترك_ولا_ينقض_قرابةً_حقيقية(monkeypatch) -> None:
    from conftest import newborn

    import zubair.brain.brain as brain_module

    z = await newborn(0x5E1F, heritage=True)
    island = z.parietal.generalize(z.parietal.key_of("الجزيرة"), z.lexicon)
    dogs = z.parietal.generalize(z.parietal.key_of("الكلاب"), z.lexicon)
    assert island is not None and island.origin == "جزار"  # جذرٌ مشترك، وجنسٌ مختلف
    assert dogs is not None and dogs.origin == "كلب"

    async def absent():
        return None

    monkeypatch.setattr(brain_module, "best_embedder", absent)
    assert not await z._meaning_vetoes("جزيره", island), "بلا نموذج تضمين لا نقضَ ولا ادّعاء"

    fake = _FakeEmbedder(same={"كلاب": "كلب"})  # «الكلاب» و«الكلب» متّحدا المعنى، و«جزيرة»/«جزّار» متعامدان

    async def present():
        return fake

    monkeypatch.setattr(brain_module, "best_embedder", present)
    assert await z._meaning_vetoes("جزيره", island)
    assert not await z._meaning_vetoes("كلاب", dogs)


# ————— النداء الملتصق —————


async def test_النداء_الملتصق_يُفصَل_للاسمين_المعروفين_وحدهما() -> None:
    from conftest import newborn

    z = await newborn(0x5E1F, heritage=True)
    assert z._split_vocative("يازبير تعال") == "يا زبير تعال"  # اسمُه هو
    assert z._split_vocative("ياباسل تعال") == "ياباسل تعال"  # اسمُ أبيه لم يُعلَّم بعد
    await z.hear("اسمي باسل")
    assert z._split_vocative("ياباسل تعال") == "يا باسل تعال"
    # وكلماتٌ تبدأ بـ«يا» ليست نداءً: تبقى
    for word in ("ياسمين زهرة", "ياقوت حجر", "يانصيب لعبة"):
        assert z._split_vocative(word) == word
    before = len(z.parietal._records)
    await z.hear("ياباسل تعال")
    assert z.parietal.lookup("ياباسل") is None
    assert len(z.parietal._records) == before