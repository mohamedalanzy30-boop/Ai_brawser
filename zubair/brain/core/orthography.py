"""————— يكتب كما يكتب محدِّثُه: همزةُ الألف والتشكيل عادتان تُتعلَّمان (2026-09-25) —————

قال صاحبُ المشروع: «نحن في الأغلب لا نكتب الألف مع همزة». وكان زبير يكتب «أتوقّع» و«أنا» و«أقدر» بهمزاتها وشدّاتها
لمن يكتب «اتوقع» و«انا» و«اقدر». وفهمُه لم يكن فيه عطب — التطبيعُ (`text.normalize_arabic`) يطوي الهمزاتِ والتشكيلَ
قبل كلِّ فصّ — وإنما في **كتابته**. فصار يتعلّم عادةَ محدِّثه في الكتابة كما يتعلّم لهجتَه (`Broca`)، تحت «تعلّمُ الآلة
أوّلاً»: **تقديرٌ بيزي** (Beta–Bernoulli بعدٍّ متناقص) لعادتين من كلامه نفسه:

 * **همزةُ الألف**: في كلِّ كلمةٍ حقُّها الهمزةُ في الإملاء المعياري («انا»، «ان»، «الى»، «او»، «احسنت»… — `HAMZA_WORDS`)
   فرصةٌ؛ فإن كتبها بلا همزةٍ عُدّت عليها. وحين يرجح أنه لا يكتبها (`writes_hamza`) صارت «أ» و«إ» و«آ» في كلامه ألفاً.
 * **التشكيل** (الحركاتُ والشدّةُ والتنوين): كلُّ رسالةٍ من كلمتين فأكثر فرصةٌ، وفيها تشكيلٌ أو لا. ومن لا يشكّل يُكتَب
   له بلا تشكيل («اتوقع» لا «اتوقّع»).

والعدُّ يتناقص (`DECAY`) فيتبع من يكلّمه الآن لا من كلّمه قبل سنة، ولا يُحكَم بعادةٍ قبل `MIN_CHANCES` فرص: يولد يكتب
الإملاءَ المعياري، ويتبعك بعد رسائلَ قليلة. والتحويلُ للعرض وحده (`Turn` في `web/app.py`): ما يقوله الدماغُ نفسُه
(`TickOutput.text`) باقٍ بإملائه — فلا يمسّ الامتحانَ ولا الجبهة.
"""

from __future__ import annotations

import math
import re
from typing import Any

from .text import normalize_arabic

#: كلماتٌ شائعةٌ حقُّها همزةُ الألف في الإملاء المعياري — بصورتها المطبَّعة. ولا يُدرَج ما يُكتَب بلا همزةٍ صواباً
#: («اسم»، «ابن»، «اثنان» همزتُها همزةُ وصل)، ولا ما يلتبس بغيره بلا همزة
HAMZA_WORDS: frozenset[str] = frozenset(
    normalize_arabic(word)
    for word in (
        "أنا", "أنت", "أنتِ", "أنتم", "إنت", "إنتي", "إلى", "أو", "أن", "إن", "أنه", "إنه", "أنها", "إنها", "أنو", "إنو",
        "لأن", "لأنه", "لأنها", "أين", "أي", "أيش", "أيضا", "أكثر", "أقل", "أول", "أحد", "أبو", "أبي", "أمي", "أم", "أخ",
        "أخت", "أخوي", "أختي", "أمس", "أريد", "أعرف", "أحب", "أكل", "أهلا", "إذا", "أيام", "أمام", "أحسن", "أحسنت",
        "أكيد", "أسأل", "أسألك", "أقدر", "أبغى", "أبغي", "أتوقع", "أظن", "أسد", "أرض", "أرنب", "إنسان", "أزرق", "أحمر",
        "أخضر", "أصفر", "أبيض", "أسود", "أكبر", "أصغر", "أطول", "أجمل", "أشياء", "أطفال", "أولاد", "ألوان", "أسئلة",
        "أيوه", "إيش", "أنتي", "إحنا", "أحنا", "أمبارح", "أستاذ", "أخبار", "أكلت", "أشوف", "أعمل", "أقول", "أروح",
    )
)  # fmt: skip
_HAMZA_ALEF = re.compile("[أإآ]")
_MARKS = re.compile("[ً-ْ]")  # الحركاتُ والتنوينُ والشدّةُ والسكون
_LETTERS = re.compile(r"[^\W\d_]+")
_PREFIXES = "وفبل"

#: كم يبقى من العدّ مع كلِّ فرصةٍ جديدة — يتبع من يكلّمه الآن
DECAY = 0.95
#: لا يُحكَم بعادةٍ قبل هذا من الفرص (بعد التناقص): ثلاثُ كلماتٍ أو رسائل
MIN_CHANCES = 2.5
#: دون هذا الاحتمال لا يكتب الهمزة
HAMZA_BELOW = 0.5
#: ومن يشكّل يشكّل في بعض رسائله لا كلِّها — فدون هذا لا يشكّل
MARKS_BELOW = 0.25


def _rate(seen: float, chances: float) -> float:
    """تقديرُ لابلاس: ما رآه ونصفُ قبلية — فلا يحكم بفرصةٍ واحدة."""
    return (seen + 1.0) / (chances + 2.0)


class Orthography:
    """عادتا محدِّثه في الكتابة، وكتابتُه على قدرهما."""

    __slots__ = ("hamza_chances", "hamza_seen", "mark_chances", "mark_seen")

    def __init__(self) -> None:
        self.hamza_seen = 0.0
        self.hamza_chances = 0.0
        self.mark_seen = 0.0
        self.mark_chances = 0.0

    def observe(self, text: str) -> None:
        """رسالةٌ منه كما كتبها: كم كلمةً حقُّها الهمزةُ كتبها بها، وأشكّلها أم لا."""
        if not isinstance(text, str):
            return
        words = [w for w in text.split() if _LETTERS.search(w)]
        for word in words:
            norm = normalize_arabic(word).strip("؟?!.،,؛;:«»\"'()-—…")
            if norm not in HAMZA_WORDS and not (len(norm) > 2 and norm[0] in _PREFIXES and norm[1:] in HAMZA_WORDS):
                continue
            self.hamza_seen = self.hamza_seen * DECAY + (1.0 if _HAMZA_ALEF.search(word) else 0.0)
            self.hamza_chances = self.hamza_chances * DECAY + 1.0
        if len(words) >= 2:
            self.mark_seen = self.mark_seen * DECAY + (1.0 if _MARKS.search(text) else 0.0)
            self.mark_chances = self.mark_chances * DECAY + 1.0

    @property
    def hamza_rate(self) -> float:
        return _rate(self.hamza_seen, self.hamza_chances)

    @property
    def mark_rate(self) -> float:
        return _rate(self.mark_seen, self.mark_chances)

    @property
    def writes_hamza(self) -> bool:
        return self.hamza_chances < MIN_CHANCES or self.hamza_rate >= HAMZA_BELOW

    @property
    def writes_marks(self) -> bool:
        return self.mark_chances < MIN_CHANCES or self.mark_rate >= MARKS_BELOW

    def write(self, text: str) -> str:
        """ما يقوله بعادة محدِّثه في الكتابة."""
        if not text:
            return text
        if not self.writes_marks:
            text = _MARKS.sub("", text)
        if not self.writes_hamza:
            text = _HAMZA_ALEF.sub("ا", text)
        return text

    def save(self) -> dict[str, float]:
        return {
            "hamzaSeen": self.hamza_seen,
            "hamzaChances": self.hamza_chances,
            "markSeen": self.mark_seen,
            "markChances": self.mark_chances,
        }

    def load(self, state: Any) -> None:
        if not isinstance(state, dict):
            return
        values = [state.get(k) for k in ("hamzaSeen", "hamzaChances", "markSeen", "markChances")]
        if not all(isinstance(v, int | float) and not isinstance(v, bool) and math.isfinite(v) and v >= 0 for v in values):
            return
        hamza_seen, hamza_chances, mark_seen, mark_chances = (float(v) for v in values)
        if hamza_seen > hamza_chances or mark_seen > mark_chances:
            return
        self.hamza_seen, self.hamza_chances, self.mark_seen, self.mark_chances = (
            hamza_seen,
            hamza_chances,
            mark_seen,
            mark_chances,
        )
