"""————— أعطابٌ عدديةٌ وجدها تدقيقُ 2026-09-23 فأُعيد إنتاجُها ثم سُدّت —————

كلُّ اختبارٍ هنا سقط على الشيفرة قبل إصلاحه، ثم نجح بعده (`.venv312`):

  ١) طولُ مجرى الصورة غيرُ المباشر (`/Length 12 0 R`) كان يُقرأ «1» — فتضيع الصفحة.
  ٢) سلسلةٌ ستّ عشرية بنصفَي زوجٍ بديل (`<D83DDE00>`) كانت تُخرج نصفين يتيمين
     يرمي بهما `encode("utf-8")` — وكتابةُ الدماغ على القرص تمرّ به.
  ٣) ساعةٌ ترجع إلى الوراء كانت تُجمِّد خليةَ المهاد النبضية حتى تلحق بالطابع القديم.
     (وعطبُ المزاج المقابل في `Mood._fade` باقٍ عمداً: إصلاحُه يكسر `test_emotion_words` لأن
     `judge` يختم بساعة الجدار و`hear` بالساعة التي يحقنها الاختبار — انظر رسالةَ الكوميت.)
  ٤) سطرٌ لا تتّسع له CTC (طولُه + تكراراتُه المتجاورة > مواضع المخرج) كان يمرّ من
     مرشّح مدرِّب العين (`tools/letters_train.py`) فيُعطي خسارةً ١e30 وتدرّجاً بلا معنى.
"""

from __future__ import annotations

import json
import zlib
from pathlib import Path

import numpy as np

from zubair.brain.core import letters as L
from zubair.brain.core import pdf
from zubair.brain.core.persist import FileStorage
from zubair.brain.core.spiking import LIF_DEFAULTS, LifNeuron
from zubair.tools import letters_train as T

#: لحظةٌ واقعية بالمللي ثانية
T0 = 1_780_000_000_000.0
HOUR = 60 * 60 * 1000.0
YEAR = 365 * 24 * HOUR

# ————— ١) طولُ المجرى غيرُ المباشر —————


def _gray_pdf_with_length(gray: np.ndarray, length: bytes, tail: bytes = b"") -> bytes:
    height, width = gray.shape
    body = zlib.compress(gray.tobytes())
    return (
        b"%PDF-1.4\n1 0 obj\n<< /Type /Page >>\nendobj\n"
        + f"2 0 obj\n<< /Type /XObject /Subtype /Image /Width {width} /Height {height} "
        "/ColorSpace /DeviceGray /BitsPerComponent 8 /Filter /FlateDecode ".encode()
        + b"/Length " + length + b" >>\nstream\n"
        + body
        + b"\nendstream\nendobj\n"
        + tail.replace(b"{len}", str(len(body)).encode())
        + b"%%EOF\n"
    )


def _pixels(image: pdf.PageImage) -> np.ndarray:
    idat_at = image.data.index(b"IDAT")
    size = int.from_bytes(image.data[idat_at - 4 : idat_at], "big")
    raw = zlib.decompress(image.data[idat_at + 4 : idat_at + 4 + size])
    rows = np.frombuffer(raw, np.uint8).reshape(image.height, image.width + 1)
    return rows[:, 1:]


def test_طولُ_المجرى_بمرجعٍ_غير_مباشر_لا_يُقرأ_رقمَه_الأول() -> None:
    # «12 0 R» كان يُطابَق «1» بالتراجع (والنظرةُ السالبة تفشل على «12» فتنجح على «1»)،
    # و«345 0 R» يُطابَق «34» — فتُقرأ الصورة بايتاً أو اثنين وتضيع الصفحة.
    gray = (np.arange(300 * 320) % 251).astype(np.uint8).reshape(300, 320)
    for ref in (b"12", b"345"):
        data = _gray_pdf_with_length(gray, ref + b" 0 R", ref + b" 0 obj\n{len}\nendobj\n")
        found = pdf.page_images(data)
        assert found.unsupported == [], f"«{ref.decode()} 0 R»: الصورة تُفكّ ({found.unsupported})"
        (image,) = found.images
        assert (_pixels(image) == gray).all(), "والبكسلاتُ كلُّها، لا أوّلُ بايت"


def test_مرجعُ_طولٍ_لا_يوجد_جسمُه_يعود_إلى_endstream() -> None:
    gray = (np.arange(300 * 300) % 199).astype(np.uint8).reshape(300, 300)
    found = pdf.page_images(_gray_pdf_with_length(gray, b"77 0 R"))
    (image,) = found.images
    assert (_pixels(image) == gray).all()


def test_الطولُ_المباشر_ما_زال_يُقرأ_كما_هو() -> None:
    gray = np.full((300, 300), 90, np.uint8)
    body_len = len(zlib.compress(gray.tobytes()))
    found = pdf.page_images(_gray_pdf_with_length(gray, str(body_len).encode()))
    (image,) = found.images
    assert (_pixels(image) == 90).all()


# ————— ٢) لا نصفَ زوجٍ بديلٍ يتيماً في النصّ المستخرَج —————


def _text_pdf(content: bytes) -> bytes:
    return (
        b"%PDF-1.4\n1 0 obj\n<< /Type /Page >>\nendobj\n"
        + f"2 0 obj\n<< /Length {len(content)} >>\nstream\n".encode()
        + content
        + b"\nendstream\nendobj\n%%EOF\n"
    )


def test_السلسلة_الستّ_عشرية_لا_تُخرج_بدائلَ_يتيمة() -> None:
    # زوجٌ كامل (وجهٌ ضاحك) يُجمَع حرفاً واحداً، ونصفُ زوجٍ وحده يصير U+FFFD
    assert pdf._decode_string("<D83DDE00>") == "\U0001F600"
    lone = pdf._decode_string("<D83D0627>")
    assert lone == "�ا", repr(lone)
    lone.encode("utf-8")

    text = pdf.read_pdf(_text_pdf(b"BT <D83DDE00> Tj <DE000627D83D> Tj ET")).text
    text.encode("utf-8")  # كلُّ ما يخرج من التطبيق UTF-8: الدماغُ على القرص وأجوبةُ الشاشة
    assert "\U0001F600" in text and "ا" in text


async def test_نصُّ_الملف_لا_يكسر_كتابةَ_الدماغ_على_القرص(tmp_path: Path) -> None:
    # الطريقُ الذي كان يسقط: الدماغُ يُكتب `json.dumps(..., ensure_ascii=False)` إلى ملفٍّ
    # بـUTF-8، ونصفُ الزوج اليتيم يرمي `UnicodeEncodeError` — وليس `OSError` فلا يُحوَّل
    # إلى الذاكرة، فيسقط الحفظُ كلُّه بجملةٍ واحدةٍ قُرئت من ملف
    said = pdf.read_pdf(_text_pdf(b"BT <D83D0627> Tj ET")).text
    store = FileStorage(tmp_path)
    await store.write("brain", json.dumps({"sentence": said}, ensure_ascii=False))
    assert json.loads(await store.read("brain") or "{}")["sentence"] == said


def test_العربيةُ_الستّ_عشرية_لم_تتغيّر() -> None:
    assert pdf._decode_string("<0628064A062A>") == "بيت"
    assert pdf._decode_string("<41>") == "A", "والبايتُ الواحد يُقرأ مباشرةً كما كان"
    assert pdf._decode_string("<0628064A06>") == "بي", "والبايتُ الأخير بلا زوجه يسقط كما كان"


# ————— ٣) ساعةٌ ترجع إلى الوراء —————


def test_الخليةُ_النبضية_لا_تبقى_في_جموحها_حين_ترجع_الساعة() -> None:
    cell = LifNeuron()
    assert cell.charge(1.0, T0 + HOUR) is True
    # ضُبطت ساعةُ الجهاز ساعةً إلى الوراء: الجموحُ ١٢٠ مث لا ساعةٌ كاملة
    assert cell.charge(1.0, T0) is True, "شحنةٌ قويّة تُطلق ولا تُردّ طوال الساعة المستعادة"
    assert cell.charge(1.0, T0 + LIF_DEFAULTS.refractory_ms / 2) is False, "والجموحُ نفسُه باقٍ"


def test_نبضةٌ_مختومة_في_المستقبل_لا_تُعَدّ_ولا_تُمرِّر() -> None:
    cell = LifNeuron()
    for i in range(5):
        cell.charge(1.0, T0 + HOUR + i * 200)
    # بعد الرجوع لم يصلها شيء: فلا «أطلقت للتوّ» ولا تردّدَ من نبضاتٍ لا يُعرَف زمنُها
    assert cell.fired_within(T0 + 60_000, 5000) is False
    assert cell.rate_hz(T0 + 60_000, 5000) == 0.0

    cell.charge(1.0, T0 + 60_000)
    assert cell.rate_hz(T0 + 60_000, 5000) == 1000 / 5000, "وما بعد الرجوع يُعَدّ وحده"


def test_حالةٌ_محفوظةٌ_بطوابعَ_في_المستقبل_تُفتَح_سليمة() -> None:
    old = LifNeuron()
    for i in range(4):
        old.charge(1.0, T0 + YEAR + i * 200)
    restored = LifNeuron()
    restored.load(json.loads(json.dumps(old.save())))
    assert restored.fired_within(T0, 5000) is False
    assert restored.charge(1.0, T0) is True


def test_الساعةُ_المتقدّمة_لا_تمسّ_الخليةَ_كما_كانت() -> None:
    # ضابط: الزمنُ الذي يتقدّم كعادته لا يُنسى فيه شيء
    cell = LifNeuron()
    assert cell.charge(1.0, T0) is True
    assert cell.charge(1.0, T0 + 50) is False, "جموح"
    assert cell.fired_within(T0 + 4000, 5000) is True
    assert cell.rate_hz(T0 + 4000, 5000) == 1000 / 5000


# ————— ٤) سطرٌ لا تتّسع له CTC —————


def test_مرشّح_المدرّب_يطابق_ما_تتّسع_له_CTC() -> None:
    label = [5, 5, 5]  # ثلاثةُ حروفٍ متماثلة متجاورة: بين كلّ اثنين فراغٌ لازم
    assert len(label) <= 4, "المرشّحُ القديم (الطولُ وحده) كان يُمرّره على ٤ مواضع"

    # وعلى ٤ مواضع لا محاذاةَ أصلاً: خسارتُه ١e30 تُغرق سطراً سليماً معه، وتدرّجُه بلا معنى
    logits = np.random.default_rng(0).normal(size=(2, 4, L.CLASSES)).astype(np.float32)
    loss, grad, _ = L.ctc_loss_grad(logits, np.array([4, 4]), [label, [5, 6, 7]])
    alone, _, _ = L.ctc_loss_grad(logits[1:], np.array([4]), [[5, 6, 7]])
    assert loss > 1e29 and alone < 1e3
    assert float(np.abs(grad[1].sum(axis=1)).max()) < 1e-4, "تدرّجُ السليم صفوفُه مجموعُها صفر"
    assert float(np.abs(grad[0].sum(axis=1)).max()) > 1, "وتدرّجُ المستحيل ليس تدرّجاً"
    possible, _, _ = L.ctc_loss_grad(np.zeros((1, 5, L.CLASSES), np.float32), np.array([5]), [label])
    assert possible < 1e3, "وعلى ٥ مواضع يتّسع"

    assert T.ctc_fits(label, 4) is False
    assert T.ctc_fits(label, 5) is True
    assert T.ctc_fits([1, 2, 3], 3) is True, "بلا تكرارٍ يكفي الطولُ"
    assert T.ctc_fits([1, 2, 2, 3, 3], 6) is False
    assert T.ctc_fits([1, 2, 2, 3, 3], 7) is True
    assert T.ctc_fits([], 1) is True
