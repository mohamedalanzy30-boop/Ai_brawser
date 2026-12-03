"""المرحلة ١ (2026-10-16، بقرار الأب): زرّا الحكم عادا، والشكرُ صنفٌ ثالث لا مدح، وردٌّ قصيرٌ على كلّ حكم.

قِيس على نسخة دماغ الأب قبلها: ٢٨٠ حكماً بالزرّ حتى النبضة ٢٩٩ (حكمٌ لكلّ ردٍّ تقريباً)، ثم عشرةٌ فقط بعد حذف الزرّين في
d44e404، ثم لا شيء بعد النبضة ٣٩٢. و«شكرا» بعد أيّ ردٍّ — حتى تحيّة الافتتاح — كانت حكمَ مدحٍ ‎+١ يدرّب الحزامَ والمتكأ
على جودة الجواب، ولا يُردّ عليها. فهذا الملفّ يحرس الثلاثة:

 أ) زرّا «أحسنت» و«خطأ» وحقلُ الصواب تحت **الجواب المعلَّق وحده**، يستدعيان `/api/judge`؛ والقارئُ من الكلام باقٍ كما هو.
 ب) «شكرا، يسلمو، مشكور، تسلم، ممنون» شكرٌ لا مدح: لا يمرّ بالحكم، والجوابُ المعلَّق يبقى، والردُّ «العفو» أو زوجُه في
    `core/conversation.py`، ويذهب إلى حاجة الاجتماع في إرادته.
 ج) ردٌّ قصيرٌ على كلّ حكم — بالكلام أو بالزرّ: المدحُ موجز، والتصحيحُ يعيد ما حُفظ منه بلفظ الأب، ولا يُدَّعى ما لم يقع.
"""

from __future__ import annotations

import json
import subprocess
import sys
import textwrap
from pathlib import Path

import pytest
from conftest import newborn

from zubair.brain.core.verdict import PRAISE_WORDS, THANKS_WORDS, read_verdict
from zubair.motivation.drives import SOCIAL

ROOT = Path(__file__).resolve().parent.parent
T0 = 1_791_500_000_000.0


def _counters(z) -> tuple[int, int, int, int]:
    lobes = z._snapshot()["lobes"]
    return (len(z._verdicts), lobes["cingulate"]["lessons"], lobes["nucleusAccumbens"]["lessons"], lobes["certainty"]["lessons"])


# ————— ب) الشكر —————


@pytest.mark.parametrize(
    "said", ["شكرا", "شكراً", "يسلمو", "مشكور", "تسلم", "ممنون", "شكرا لك", "شكراً جزيلاً", "تسلم ايدك", "يسلمو يا زبير"]
)
def test_الشكرُ_يُقرأ_شكراً_لا_مدحاً(said: str) -> None:
    reading = read_verdict(said)
    assert reading is not None and reading.verdict == "thanks", (said, reading)


def test_ألفاظُ_الشكر_خرجت_من_ألفاظ_المدح_والمدحُ_معها_مدح() -> None:
    assert {"شكرا", "يسلمو", "مشكور", "تسلم", "ممنون"} == THANKS_WORDS
    assert not THANKS_WORDS & PRAISE_WORDS
    for said in ("شكرا أحسنت", "أحسنت، شكراً", "برافو يسلمو"):
        reading = read_verdict(said)
        assert reading is not None and reading.verdict == "praise", (said, reading)
    assert read_verdict("شكرا لك على وقتك اليوم كله") is None


async def test_الشكرُ_لا_يمرّ_بالحكم_والجوابُ_المعلَّق_يبقى() -> None:
    z = await newborn(0x7A1, heritage=True)
    await z.hear("شو القطة؟", T0)
    tick = z.pending_tick
    assert tick is not None
    before = _counters(z)
    reply = await z.thanked("شكرا", T0 + 20_000)
    assert reply is not None and "عفو" in reply, reply
    assert _counters(z) == before, "الشكرُ لا يدرّب شيئاً على جودة الجواب"
    assert z.pending_tick == tick, "والجوابُ المعلَّق يبقى"
    assert await z.judge_from_reply("يسلمو") is None
    judged = await z.judge_from_reply("أحسنت")
    assert judged is not None and judged[0] == "praise", "ويُحكَم بعده على الجواب نفسه"
    assert _counters(z)[0] == before[0] + 1
    # وما لا زوجَ له في المحادثة ردُّه «العفو»، وما ليس شكراً لا يُردّ عليه هنا
    assert await z.thanked("ممنون", T0 + 40_000) == "العفو"
    assert await z.thanked("القطة حيوان", T0 + 60_000) is None


async def test_والشكرُ_يُشبع_حاجةَ_الاجتماع_في_إرادته() -> None:
    z = await newborn(0x7A2, heritage=True)
    social = z.will.engine.drives.drives[SOCIAL]
    social.need = 0.9
    await z.thanked("مشكور", T0)
    assert social.need < 0.9, social.need
    assert z.will.last_talk_ms == T0, "وكلامُه يُحسَب كلاماً من محدِّثه"


# ————— ج) الردُّ القصير على الحكم —————


async def test_ردٌّ_قصيرٌ_على_المدح_وعلى_التصحيح_بما_وقع_وحده() -> None:
    z = await newborn(0x7A3, heritage=True)
    await z.hear("شو القطة؟", T0)
    verdict, result = await z.judge_from_reply("أحسنت")
    assert z.verdict_reply(verdict, result) in ("شكراً", "شكراً لك")

    await z.hear("شو الشمس؟", T0 + 20_000)
    verdict, result = await z.judge_from_reply("لا، الشمس كوكب")
    assert verdict == "correct" and result.restated == ("الشمس", "كوكب"), result.restated
    assert "الشمس كوكب" in z.verdict_reply(verdict, result)

    # «غلط» وحدها على ما جزم به: هُدمت ثقتُه ولم يُتعلَّم بديل — فلا يُدَّعى صواب، ولا يُقال حالُ يقينه
    # (كان «طيب، ما عدت متأكّد منها» (مبدأ «لا تمثيل»، 2026-10-18))
    await z.hear("شو التفاحة؟", T0 + 40_000)
    verdict, result = await z.judge_from_reply("غلط")
    assert result.doubted and result.restated is None
    assert z.verdict_reply(verdict, result) in ("طيب", "حسناً")

    # وصوابٌ لا خزانةَ له يُقال إنه سُمع ولم يُحفَظ
    await z.hear("وين الزرافة؟", T0 + 60_000)
    verdict, result = await z.judge_from_reply("لا، الزرافة بأفريقيا")
    assert result.homeless and result.restated is None
    assert "سمعت" in z.verdict_reply(verdict, result)


# ————— أ وب وج على مسار الجوال —————

_APP = textwrap.dedent(
    """
    import json, os, sys, tempfile, time
    from urllib.parse import urlencode
    home = tempfile.mkdtemp(prefix="zubair-stage1-")
    os.environ["HOME"] = home
    os.environ["USERPROFILE"] = home
    os.environ["ZUBAIR_LIFE"] = "off"
    os.environ["ZUBAIR_SOURCES"] = "wikipedia"
    for k in ("HTTPS_PROXY", "HTTP_PROXY"):
        os.environ[k] = "http://127.0.0.1:9"
    from zubair import android_boot
    android_boot.start()
    deadline = time.time() + 120
    while not android_boot.is_ready() and not android_boot.failure() and time.time() < deadline:
        time.sleep(0.05)
    assert android_boot.is_ready(), android_boot.failure()
    from zubair.web.app import STATE

    def post(path, fields):
        status, _h, _p = android_boot.request(
            "POST", android_boot.ORIGIN + path, "application/x-www-form-urlencoded", urlencode(fields).encode())
        assert status == 200, (path, status)

    def chat():
        status, _h, body = android_boot.request("GET", android_boot.ORIGIN + "/?tab=chat")
        assert status == 200
        html = body.decode("utf-8")
        where = [part.rsplit('data-index="', 1)[1].split('"', 1)[0] for part in html.split('data-judge="praise"')[:-1]]
        return {"buttons": html.count('data-judge="praise"'), "at": [int(i) for i in where]}

    def last_child():
        return next(t.text for t in reversed(STATE.session.turns) if t.role == "child")

    def answer_index():
        tick = STATE.child.pending_tick
        return next(i for i in range(len(STATE.session.turns) - 1, -1, -1)
                    if STATE.session.turns[i].role == "child" and STATE.session.turns[i].tick == tick)

    out = {}
    post("/api/say", {"text": "القطة حيوان"})  # درسٌ أوّل: فلا تكون أوّلَ جلسةٍ بلا حكم
    post("/api/say", {"text": "شو القطة؟"})
    out["asked"] = {"chat": chat(), "answer_at": answer_index(), "turns": len(STATE.session.turns)}
    v = len(STATE.child._verdicts)
    post("/api/judge", {"verdict": "praise", "correction": ""})
    out["praised_by_button"] = {"verdicts": len(STATE.child._verdicts) - v, "reply": last_child(), "chat": chat()}

    post("/api/say", {"text": "شو الشمس؟"})
    answer = answer_index()
    v = len(STATE.child._verdicts)
    post("/api/say", {"text": "شكرا"})
    out["thanked"] = {"verdicts": len(STATE.child._verdicts) - v, "reply": last_child(), "chat": chat(), "answer_at": answer,
                      "last_index": len(STATE.session.turns) - 1}
    post("/api/judge", {"verdict": "correct", "correction": "الشمس كوكب"})
    out["corrected_by_button"] = {"verdicts": len(STATE.child._verdicts) - v, "reply": last_child(), "chat": chat()}

    post("/api/say", {"text": "شو التفاحة؟"})
    v = len(STATE.child._verdicts)
    post("/api/say", {"text": "لا، التفاحة ثمرة"})
    out["corrected_by_text"] = {"verdicts": len(STATE.child._verdicts) - v, "reply": last_child()}
    android_boot.stop()
    print("RESULT" + json.dumps(out, ensure_ascii=False))
    """
)


@pytest.fixture(scope="module")
def app_run() -> dict:
    done = subprocess.run(
        [sys.executable, "-c", _APP], cwd=ROOT, capture_output=True, text=True, encoding="utf-8", timeout=600
    )
    assert done.returncode == 0, done.stderr[-3000:]
    line = next(ln for ln in done.stdout.splitlines() if ln.startswith("RESULT"))
    return json.loads(line[len("RESULT") :])


def test_زرّا_الحكم_تحت_الجواب_المعلَّق_وحده(app_run: dict) -> None:
    asked = app_run["asked"]
    assert asked["chat"]["buttons"] == 1, asked
    assert asked["chat"]["at"] == [asked["answer_at"]], "تحت الجواب الذي يقع عليه الحكم لا غيره"


def test_والزرُّ_يحكم_ويردّ_ويختفي(app_run: dict) -> None:
    praised = app_run["praised_by_button"]
    assert praised["verdicts"] == 1
    assert praised["reply"] in ("شكراً", "شكراً لك"), praised["reply"]
    assert praised["chat"]["buttons"] == 0, "حُكم عليه فلا زرَّ بعده"


def test_والشكرُ_يُردّ_عليه_ولا_يُسقط_الجوابَ_ولا_زرَّيه(app_run: dict) -> None:
    thanked = app_run["thanked"]
    assert thanked["verdicts"] == 0, "الشكرُ ليس حكماً"
    assert "عفو" in thanked["reply"], thanked["reply"]
    assert thanked["chat"]["at"] == [thanked["answer_at"]] and thanked["answer_at"] != thanked["last_index"], (
        "الزرّان باقيان تحت الجواب لا تحت «العفو»"
    )
    corrected = app_run["corrected_by_button"]
    assert corrected["verdicts"] == 1, "والحكمُ بعده على الجواب نفسه"
    assert "الشمس كوكب" in corrected["reply"], corrected["reply"]
    assert corrected["chat"]["buttons"] == 0


def test_والتصحيحُ_بالكلام_يردّ_بما_حُفظ(app_run: dict) -> None:
    by_text = app_run["corrected_by_text"]
    assert by_text["verdicts"] == 1
    assert "التفاحة ثمرة" in by_text["reply"], by_text["reply"]


def test_ومعالجُ_الزرّين_في_جسر_الواجهة() -> None:
    js = (ROOT / "zubair" / "web" / "static" / "app.js").read_text(encoding="utf-8")
    assert "[data-judge]" in js and "/api/judge" in js and "[data-correction]" in js
