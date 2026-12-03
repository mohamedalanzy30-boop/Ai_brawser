"""فصوص اللغة والفهم الأربعة، على مسار الجوال الحقيقي — لا فصٌّ وحده.

منطقة شكل الكلمة (`Lexicon`) ومنطقة النحو (`Syntax`) والفص الصدغي (`TemporalLobe`) ومنطقة بروكا
(`Broca`). كلُّ حالةٍ هنا تجري كما يجري كلامُ الأب على الجوال: `android_boot.start()` ثم
`android_boot.request("POST", "/api/say")` — أي `say` في `web/app.py` بحكمِها المقروء من كلامه
(`judge_from_reply`) ثم `Zubair.hear`. والدماغُ **دماغ التطبيق عند أول فتح**: ميراثٌ بلا دروس أب،
في منزلٍ معزول، وتُنسَخ نسخةٌ جديدة منه لكلّ حالة فلا تتسرّب حالةٌ إلى غيرها.

والمنهجُ سلوكيٌّ لا وصفيّ: **الفص الصدغي** لا يُقاس بالوسم الذي يخرجه (`TickOutput.intent`)، فذاك
مُصنِّفٌ متعلَّمٌ ضجيجُه معروف (`CLAUDE.md`: انزياح المصنِّف) والقرارُ الفعليّ للجدول في النحو
(`Syntax.request`)؛ بل بما يفعله الدماغ: أيحفظ ما علّمتَه ثم يجيب عنه؟ أيقرأ مدحَك وتصحيحَك حكماً؟ أيردّ
التحيةَ تحيةً؟

وأصلُ هذا الملف قياسٌ (2026-09-19) وجد ثلاثة عشر عطباً كلُّها في لهجات الأب لا في الفصحى ولا الشامية:
أدواتُ استفهامٍ خليجية ومصرية، وألفاظُ مدحٍ وتخطئةٍ وتحيّة، وتعجّبٌ يُقرأ سؤالاً، وثلاثةٌ في لسان زبير.
وقد سُدّت كلُّها، وبقيت حالاتُها هنا اختباراتٍ عادية. **وعلاجُها في التطبيع (`core/text.py`) وجداول
النحو المغلقة لا في أوزان المصنِّف**: ما يصل الفصوصَ كلَّها بعد التطبيع كلمةٌ تعرفها كلُّها.
"""

from __future__ import annotations

import functools
import json
import subprocess
import sys
import textwrap
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parent.parent

# ————— منطقة شكل الكلمة —————

#: نصٌّ ← (كلماته المطبَّعة، أسؤالٌ هو؟)
NORMALIZED: dict[str, tuple[list[str], bool]] = {
    "القِطَّةُ": (["القطه"], False),  # تشكيلٌ وشدّة
    "القطه": (["القطه"], False),  # تاءٌ مربوطة بصورة الهاء
    "القطة": (["القطه"], False),
    "الـــــقطة": (["القطه"], False),  # تطويل
    "أحمد إحمد آحمد": (["احمد", "احمد", "احمد"], False),  # همزاتُ الألف
    "سلاااااااام": (["سلاام"], False),  # تكرارٌ يُقصَّر إلى اثنين
    "١٢٣ قطة 123": (["123", "قطه", "123"], False),  # أرقامٌ هندية وغربية
    "Zubair Hello": (["zubair", "hello"], False),
    "😀 مرحبا!!!": (["مرحبا"], False),  # رمزٌ تعبيري وترقيم
    "ماهو الوقت": (["ما", "هو", "الوقت"], True),  # ما لصق يُفصَل، وهي سؤال
    "شوهي القطة": (["شو", "هي", "القطه"], True),
    "   ": ([], False),
    "": ([], False),
    # أدواتُ الاستفهام بلهجات الأب تُطبَّع إلى «شو» فتصل الفصوصَ كلَّها (والمصنِّفَ المتعلَّم) كلمةً يعرفها
    "ويش هذا": (["شو", "هذا"], True),  # خليجية
    "وش تبي": (["شو", "تبي"], True),  # خليجية، أوّلَ الجملة
    "وش": (["وش"], False),  # وحدها تبقى (بالمصرية «وجه»)
    "ايه ده": (["شو", "ده"], True),  # مصرية: قبل إشارة
    "اسمك ايه": (["اسمك", "شو"], True),  # مصرية: آخر الجملة
    "ايه، القطة حيوان": (["ايه", "القطه", "حيوان"], False),  # بالشامية «نعم» لا «ما»
    "ايه صح": (["ايه", "صح"], False),
    "ايه القطة دي؟": (["شو", "القطه", "دي"], True),  # مصرية: ما + معرَّف + إشارة (`lng-01`)
    "ايه القطة حيوان": (["ايه", "القطه", "حيوان"], False),  # بلا إشارةٍ أخيرة تبقى «نعم» + درساً
    "ما احلى القمر": (["ما", "احلي", "القمر"], False),  # تعجّبٌ لا سؤال
    "ما احلى القمر؟": (["ما", "احلي", "القمر"], True),  # وعلامةُ الاستفهام تُبطل التعجّب
    "ما اكبر حيوان": (["ما", "اكبر", "حيوان"], True),  # لا معرَّفَ بعد صيغة التفضيل: سؤال
}

#: (مجهولة، قريبتها الصرفية، غريبة عنها): شكلُ حروف المجهول يقرّبه من قريبته لا من الغريبة
SHAPE_TRIPLES = [
    ("مكتبتنا", "مكتبة", "فيلسوف"),
    ("كتابان", "كتاب", "طائرة"),
    ("يكتبون", "يكتب", "بحيرة"),
    ("سيارتهم", "سيارة", "ملعقة"),
    ("مدرستان", "مدرسة", "تفاحة"),
]

# ————— منطقة النحو —————

#: (نصّ، نوع الجملة، ما يسأل عنه، أفيه نفي، أهي استدراك، الطلب المقروء)
SYNTAX_OK: list[tuple[str, str, str | None, bool, bool, str]] = [
    ("القطة حيوان", "اسمية", None, False, False, "تعليم"),
    ("شو القطة؟", "استفهام", "جنس", False, False, "جنس"),
    ("هل القطة حيوان؟", "استفهام", "تصديق", False, False, "تصديق"),
    ("مين اكبر الفيل ولا القطة", "استفهام", "شخص", False, False, "اختيار"),  # «ولا» عاطفة لا نافية
    ("القطة مش كبيرة", "نفي", None, True, False, "حديث"),
    ("الحوت ليس سمكة", "نفي", None, True, False, "تصحيح"),
    ("لا، القطة حيوان", "اسمية", None, False, True, "تعليم"),  # استدراكٌ يُثبِت لا ينفي
    ("كم قطة عندي؟", "استفهام", "عدد", False, False, "عدد"),
    ("اكل الولد التفاحة", "فعلية", None, False, False, "تعليم"),
    ("كيف حالك", "استفهام", "كيفية", False, False, "حال"),
    ("ليش السما زرقا", "استفهام", "سبب", False, False, "سبب"),
    ("وين البيت", "استفهام", "مكان", False, False, "مكان"),
    ("متى بتجي", "استفهام", "زمان", False, False, "زمان"),
    ("ايش هذا", "استفهام", "جنس", False, False, "جنس"),
    ("فين البيت", "استفهام", "مكان", False, False, "مكان"),
    ("احسنت", "مفردة", None, False, False, "مدح"),
    ("برافو", "مفردة", None, False, False, "مدح"),
    ("قطة", "مفردة", None, False, False, "حديث"),
    ("ويش هذا", "استفهام", "جنس", False, False, "جنس"),  # خليجية
    ("ايه ده", "استفهام", "جنس", False, False, "جنس"),  # مصرية
    ("ما احلى القمر", "اسمية", None, False, False, "حديث"),  # تعجّبٌ لا سؤالٌ ولا نفيٌ ولا درس
    ("ما اكبر حيوان", "استفهام", "جنس", False, False, "جنس"),  # سؤالٌ: لا معرَّفَ بعد صيغة التفضيل
    # المنادى ليس طرفاً: «احسنت يا زبير» كانت تُقرأ تعليماً
    ("احسنت يا زبير", "فعلية", None, False, False, "مدح"),
    ("مرحبا يا زبير", "اسمية", None, False, False, "تحية"),
    ("شلونك يا زبير", "اسمية", None, False, False, "حال"),
    ("كفو يا زبير", "اسمية", None, False, False, "مدح"),
    ("اقعد يا باسل", "فعلية", None, False, False, "حديث"),
    ("ايه صح", "اسمية", None, False, False, "تعليم"),  # «ايه» هنا «نعم»: لا تُقرأ سؤالاً
]

# ————— الفص الصدغي: يفهم القصد فيفعل —————

#: (تعليم، سؤال بعده، ما يجب أن يظهر في الجواب) — مفرداتٌ جديدةٌ كلُّها فلا يُنقَذ من الميراث
TEACH_THEN_ASK = [
    ("المرنجل آلة", "شو المرنجل؟", "آلة"),
    ("الزرافة حيوان", "شو الزرافة؟", "حيوان"),
    ("الياقوت حجر كريم", "شو الياقوت؟", "حجر"),
    ("الفراشة حشرة جميلة", "شو الفراشة؟", "حشرة"),
    ("الوعل حيوان حلو وايد", "شو الوعل؟", "حيوان"),  # تعليمٌ بلسان خليجي
    ("القنفذ حيوان شوكي", "شو القنفذ", "حيوان"),  # سؤالٌ بلا علامة استفهام
    ("القِنْدِيلُ مِصْبَاحٌ", "شو القنديل؟", "مصباح"),  # مشكَّل: يجدها بتطبيعها
    ("الجاموسة حيوان كبير اوي", "ايه الجاموسة؟", "حيوان"),  # سؤالٌ بلسانٍ مصري
    ("الجاموسة حيوان كبير اوي", "ايه الجاموسة", "حيوان"),  # وبلا علامة استفهام
    ("الغزال حيوان سريع", "ويش الغزال", "حيوان"),  # سؤالٌ بلسانٍ خليجي
]

#: كلامُ الأب بعد جوابٍ حقيقيٍّ («شو القطة؟» ← «القطة حيوان»): حكمٌ يُقرأ من الجملة
PRAISE_OK = [
    "أحسنت", "أحسنت يا زبير", "برافو عليك", "ممتاز", "شاطر", "عفارم", "صح", "صح عليك", "تمام هيك", "كفو",
]
CORRECT_OK = [
    "لا، القطة حيوان اليف", "خطأ", "مش صح", "لا، القطة حيوان مو نبات", "لا غلط", "لا مو هيك",
]

GREET_OK = ["مرحبا", "السلام عليكم", "هلا", "صباح الخير", "اهلين", "هلا والله", "مرحبا يا زبير"]
#: السؤالُ عن حاله بأربع لهجات: جوابُه من الجزيرة (حاله هو) لا تحيةٌ ولا درس
HOW_ARE_YOU = ["كيفك", "شلونك", "شلونك يا زبير", "ازيك", "شخبارك"]

# ————— منطقة بروكا —————

DIALECTS: dict[str, list[str]] = {
    "شامية": ["شو بدك تعمل اليوم", "هيك منيح كتير", "ليش هيك بتحكي", "وين رحت مبارح", "كيفك يا حبيبي", "هلق بدنا نلعب",
              "شو هاد", "منيح هيك"],
    "خليجية": ["شلونك اليوم", "وايد حلو هالشي", "ويش تبي تسوي", "هالحين نلعب", "مب زين هذا", "شلون رحت", "ابي اروح",
               "يالله ياخوي"],
    "مصرية": ["ازيك النهاردة", "عايز اروح دلوقتي", "ايه ده يا ابني", "ده حلو اوي", "مش كده خالص", "فين رحت امبارح",
              "كده تمام", "عاوز اعرف ايه ده"],
    "فصحى": ["ماذا تريد أن تفعل اليوم", "لقد ذهبت إلى المدرسة", "هل تعرف ما هذا", "سوف نتعلم شيئا جديدا",
             "إن هذا الأمر مهم جدا", "لماذا تسأل عن ذلك", "يجب أن نكتب الدرس", "كيف حالك أيها الصغير"],
}

#: (ما يُعلَّمه بلحنٍ في المطابقة، سؤالان، جوابا زبير الصحيحان)
AGREEMENT = [
    (["الولد طويل", "البنت طويل"], ["كيف الولد؟", "كيف البنت؟"], ["الولد طويل", "البنت طويلة"]),
    (["الفيل كبير", "القطة كبير"], ["كيف الفيل؟", "كيف القطة؟"], ["الفيل كبير", "القطة كبيرة"]),
    (["الشمس ساخنة", "القمر ساخنة"], ["كيف الشمس؟", "كيف القمر؟"], ["الشمس ساخنة", "القمر ساخن"]),
]

#: كلامٌ غريب: لا يُسقط الجوال — الحالُ ٢٠٠ دائماً، وزبير لا يعطب
WEIRD = ["😀", "؟؟؟", "ا" * 300, chr(0x200F) * 3, "'; DROP TABLE facts; --", "a" * 3000, "١٢٣٤٥", " ", "ـ" * 50]

# ————— العمل في عملية الجوال —————

_SCRIPT = textwrap.dedent(
    """
    import asyncio, copy, json, os, sys, tempfile, time
    from urllib.parse import urlencode

    data = json.loads(sys.stdin.read())
    home = tempfile.mkdtemp(prefix="zubair-lang-")
    os.environ["HOME"] = home
    os.environ["USERPROFILE"] = home
    from zubair import android_boot
    android_boot.start()
    deadline = time.time() + 120
    while not android_boot.is_ready() and not android_boot.failure() and time.time() < deadline:
        time.sleep(0.05)
    assert android_boot.is_ready(), android_boot.failure()

    from zubair.brain.core.persist import MemoryStorage
    from zubair.brain.core.tensor import cosine
    from zubair.web.app import STATE

    saved = copy.deepcopy(STATE.child)

    def reset():
        child = copy.deepcopy(saved)
        child._storage = MemoryStorage()
        STATE.child = child
        STATE.session.turns.clear()
        return child

    def say(text):
        body = urlencode({"text": text}).encode()
        status, _h, _p = android_boot.request(
            "POST", android_boot.ORIGIN + "/api/say", "application/x-www-form-urlencoded", body)
        turn = next((t for t in reversed(STATE.session.turns) if t.role == "child"), None)
        return status, turn

    out = {}
    lexicon, syntax = saved.lexicon, saved.syntax

    # منطقة شكل الكلمة
    out["normalized"] = {}
    for text in data["normalized"]:
        p = lexicon.perceive(text, False)
        out["normalized"][text] = [p.tokens, p.is_question]
    t = time.time()
    big = lexicon.perceive(" ".join(["القطة حيوان جميل"] * 3000), False)
    out["big"] = [len(big.tokens), round(time.time() - t, 2)]
    out["shape"] = []
    for odd, kin, stranger in data["shape"]:
        vo, vk, vs = (lexicon.perceive(w, False).token_vecs[0] for w in (odd, kin, stranger))
        out["shape"].append([odd, float(cosine(vo, vk)), float(cosine(vo, vs))])

    # منطقة النحو
    out["syntax"] = {}
    for text in data["syntax"]:
        p = lexicon.perceive(text, False)
        parse = syntax.parse(p)
        out["syntax"][text] = [parse.kind, parse.asks, parse.negated, parse.corrects, syntax.request(p, parse)]

    # الفص الصدغي: علّمه ثم اسأله
    out["teach"] = {}
    for teach, ask in data["teach"]:
        reset()
        say(teach)
        status, turn = say(ask)
        out["teach"][teach + "|" + ask] = [status, turn.text, turn.kind]

    # حكمُ الأب بكلامه، وقد سبقه جوابٌ حقيقي
    out["verdict"] = {}
    for text in data["verdict"]:
        reset()
        _, first = say("شو القطة؟")
        status, _ = say(text)
        out["verdict"][text] = [status, first.text, first.verdict]

    # التحية والسؤال عن الحال
    out["greet"] = {}
    for text in data["greet"]:
        reset()
        status, turn = say(text)
        out["greet"][text] = [status, turn.text, turn.kind]

    # بروكا: اللهجة
    out["dialect"] = {}
    for name, lines in data["dialects"].items():
        child = reset()
        for line in lines:
            say(line)
        # كلمةٌ لا يعرفها: يُقاس لسانُ **الإقرار بالجهل**. كان «ما هو الأرنب؟» يُقرّ بجهلٍ لأن «هو» صار موضوعاً (عطبٌ سُدّ
        # 2026-10-25: ضميرُ الفصل بعد الأداة)، والأرنبُ في ميراثه فيُجاب الآن «الأرنب حيوان» بلا لهجة
        _, admission = say("ما هو الزقفوط؟")
        out["dialect"][name] = [child.broca.dialect_ar, child.broca.speaks_shami, admission.text]

    # بروكا: المطابقة
    out["agreement"] = []
    for teach, asks, _want in data["agreement"]:
        reset()
        for line in teach:
            say(line)
        out["agreement"].append([say(q)[1].text for q in asks])

    # بروكا: أشكالٌ قِيست
    reset()
    out["compare"] = say("مين اكبر الفيل ولا القطة؟")[1].text
    reset()
    say("الـــحـــصان حيوان")
    out["tatweel"] = say("شو الحصان؟")[1].text

    # التعجّب: لا حقيقةَ تُحفَظ
    child = reset()
    before = len(child.parietal._records)
    _, wonder = say("ما احلى القمر")
    out["wonder"] = [wonder.kind, len(child.parietal._records) - before]

    # كلامٌ غريب
    out["weird"] = {}
    for text in data["weird"]:
        reset()
        status, turn = say(text)
        out["weird"][text[:12]] = status

    print("RESULT" + json.dumps(out, ensure_ascii=False))
    """
)


@functools.cache
def _live() -> dict:
    payload = {
        "normalized": list(NORMALIZED),
        "shape": SHAPE_TRIPLES,
        "syntax": [c[0] for c in SYNTAX_OK],
        "teach": [(t, q) for t, q, _ in TEACH_THEN_ASK],
        "verdict": PRAISE_OK + CORRECT_OK,
        "greet": GREET_OK + HOW_ARE_YOU,
        "dialects": DIALECTS,
        "agreement": AGREEMENT,
        "weird": WEIRD,
    }
    done = subprocess.run(
        [sys.executable, "-c", _SCRIPT],
        input=json.dumps(payload, ensure_ascii=False),
        cwd=ROOT,
        capture_output=True,
        text=True,
        encoding="utf-8",
        timeout=600,
    )
    assert done.returncode == 0, done.stderr[-3000:]
    line = next(ln for ln in done.stdout.splitlines() if ln.startswith("RESULT"))
    return json.loads(line[len("RESULT") :])


# ————— منطقة شكل الكلمة —————


@pytest.mark.parametrize("text", list(NORMALIZED))
def test_شكل_الكلمة_يطبّع_ويجزّئ_كما_يكتب_الأب_على_الجوال(text: str) -> None:
    tokens, is_question = NORMALIZED[text]
    assert _live()["normalized"][text] == [tokens, is_question]


def test_شكل_الكلمة_يجزّئ_نصّاً_طويلاً_في_ثوانٍ_لا_دقائق() -> None:
    count, seconds = _live()["big"]
    assert count == 9000
    assert seconds < 3


def test_شكل_الكلمة_يقرّب_المجهولة_من_قريبتها_لا_من_الغريبة() -> None:
    for odd, kin, stranger in _live()["shape"]:
        assert kin > stranger + 0.15, f"{odd}: قريبتها {kin:.3f} مقابل غريبةٍ {stranger:.3f}"


# ————— منطقة النحو —————


@pytest.mark.parametrize("case", SYNTAX_OK, ids=[c[0] for c in SYNTAX_OK])
def test_النحو_يفكّ_تركيب_الجملة(case: tuple[str, str, str | None, bool, bool, str]) -> None:
    text, kind, asks, negated, corrects, request = case
    assert _live()["syntax"][text] == [kind, asks, negated, corrects, request]


# ————— الفص الصدغي —————


@pytest.mark.parametrize("case", TEACH_THEN_ASK, ids=[f"{c[0]}|{c[1]}" for c in TEACH_THEN_ASK])
def test_الصدغي_يفهم_التعليم_فيحفظه_ثم_يجيب_عنه(case: tuple[str, str, str]) -> None:
    teach, ask, want = case
    status, text, kind = _live()["teach"][f"{teach}|{ask}"]
    assert status == 200
    assert kind == "answer" and want in text


@pytest.mark.parametrize("text", PRAISE_OK)
def test_يقرأ_مدح_أبيه_حكماً(text: str) -> None:
    status, _answer, verdict = _live()["verdict"][text]
    assert status == 200 and verdict == "praise"


@pytest.mark.parametrize("text", CORRECT_OK)
def test_ويقرأ_تصحيحه_حكماً(text: str) -> None:
    status, _answer, verdict = _live()["verdict"][text]
    assert status == 200 and verdict == "correct"


@pytest.mark.parametrize("text", GREET_OK)
def test_يردّ_التحية_تحية(text: str) -> None:
    status, _said, kind = _live()["greet"][text]
    assert status == 200 and kind == "greeting"


@pytest.mark.parametrize("text", HOW_ARE_YOU)
def test_السؤال_عن_حاله_بأي_لهجةٍ_يُعرَف_سؤالاً_عن_حاله_لا_تعلّماً(text: str) -> None:
    """وكانت الجزيرةُ تُجيبه بعبارةٍ من قوائم («منيح، الحمدلله») — حُذفت (مبدأ «لا تمثيل»، 2026-10-18): يُقال فراغُ مالك «حال» المحايد."""
    from zubair.brain.core.ownership import void_answer

    status, said, kind = _live()["greet"][text]
    assert status == 200 and said in {void_answer("حال", shami=True), void_answer("حال", shami=False)}, (said, kind)


# ————— منطقة بروكا —————


@pytest.mark.parametrize("name", list(DIALECTS))
def test_بروكا_تتعرّف_لهجة_أبيها_من_ثماني_جمل(name: str) -> None:
    recognized, _shami, _admission = _live()["dialect"][name]
    assert recognized == name


def test_وينطق_عامّيةً_لكل_لهجةٍ_عامّية_وفصحى_للفصحى() -> None:
    """تعرّفٌ لا نطق (`CLAUDE.md`): الخليجية والمصرية تُجابان بالشامية بقصد، والفصحى بالفصحى."""
    live = _live()["dialect"]
    assert [live[n][1] for n in ("شامية", "خليجية", "مصرية", "فصحى")] == [True, True, True, False]


@pytest.mark.parametrize("case", AGREEMENT, ids=lambda c: c[0][1])
def test_بروكا_تطابق_الصفة_موصوفها_ولو_لحن_أبوه(case: tuple[list[str], list[str], list[str]]) -> None:
    teach, _asks, want = case
    index = AGREEMENT.index(case)
    assert _live()["agreement"][index] == want, f"علّمه {teach}"


def test_بروكا_تُقرّ_بجهلها_بلهجة_أبيها_الفصحى() -> None:
    """كان إقرارُه عامّياً «ما بعرف شو هاد» وسائرُ كلامه فصيح. والشاميُّ يبقى شامياً: لا فرطَ في الإصلاح."""
    live = _live()["dialect"]
    assert "بعرف" not in live["فصحى"][2] and "شو" not in live["فصحى"][2]
    # والشاميُّ يُقرّ أو يستوضح بلسانه: «ما بعرف» أو «يعني شو؟»
    assert "بعرف" in live["شامية"][2] or "شو" in live["شامية"][2]


def test_بروكا_تصوغ_ضمير_المفاضلة_بلا_تأنيثٍ_مفروض() -> None:
    """«أفاضل بينهن» (جمعُ المؤنث) لمفاضلةٍ بين مذكَّرٍ ومؤنَّث."""
    assert "بينهن" not in _live()["compare"]


def test_بروكا_لا_تردّد_التطويل() -> None:
    """«الـــحـــصان» صورةُ الأب عن «الحصان»: زخرفٌ لا إملاء."""
    assert "ـ" not in _live()["tatweel"]


def test_التعجّب_لا_يُحفَظ_حقيقةً_ولا_يُسأل_عنه() -> None:
    kind, learned = _live()["wonder"]
    assert learned == 0
    # ولا يُسأل عنه: تلقٍّ، أو ردٌّ اجتماعي (قِيس بعد الأساس الفصيح: قصدُه المتعلَّم قرأه تحيةً بهذه البذرة)
    assert kind in ("acknowledge", "greeting")


# ————— كلامٌ غريب —————


def test_كلامٌ_غريب_لا_يسقط_الجوال() -> None:
    assert set(_live()["weird"].values()) == {200}
