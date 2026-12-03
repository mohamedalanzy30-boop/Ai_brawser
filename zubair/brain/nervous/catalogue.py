"""————— فهرسُ التجارب: أسماؤها وطبقاتها وحدها، بلا حسابها —————

بطاقةُ «جهازُه العصبي» تعرض أزرارَ التجارب كلّما فُتح تبويب «دماغه»، والتجاربُ نفسُها (`experiments.py` ومعها `pathway`
و`membrane` و`synapse` و`perception` و`consciousness`: نحو أربعة آلاف سطر) لا يحتاجها إلا من ضغط زرّاً. فكان استيرادُها
عند الإقلاع يُحمّلها على الجوال كلَّ مرّة لبطاقة أسماء. فصار الفهرسُ هنا، والتجاربُ تُحمَّل عند أوّل ضغطة
(`NervousSystem.experiment`) — 2026-10-13.

والمفاتيحُ هنا والدوالُّ في `experiments.RUNNERS`: اختبارٌ يحرس تطابقَهما (`tests/test_nervous.py`).
"""

from __future__ import annotations

from dataclasses import dataclass

SENSATION = "إحساس"
PERCEPTION = "إدراك"
EMOTION = "شعور (عاطفة)"
AWARENESS = "شعور (وعي)"

#: ترتيبُ الطبقات في البطاقة
LAYERS: tuple[str, ...] = (SENSATION, PERCEPTION, EMOTION, AWARENESS)


@dataclass(frozen=True, slots=True)
class Entry:
    key: str
    title: str
    layer: str


ENTRIES: tuple[Entry, ...] = (
    Entry("touch", "لمسةٌ على الإصبع", SENSATION),
    Entry("heat", "حرارةُ ٤٨ درجة", SENSATION),
    Entry("capsaicin", "فلفلٌ حارّ", SENSATION),
    Entry("lidocaine", "ليدوكائين", SENSATION),
    Entry("morphine", "مورفين والألم", SENSATION),
    Entry("rubbing", "فركُ موضع الألم", SENSATION),
    Entry("light", "ومضةُ ضوء", SENSATION),
    Entry("press_eye", "الضغط على العين", SENSATION),
    Entry("sound", "نغمةٌ في الأذن", SENSATION),
    Entry("smell", "رائحةُ قهوة", SENSATION),
    Entry("taste", "سكّرٌ على اللسان", SENSATION),
    Entry("blind_spot", "البقعة العمياء", PERCEPTION),
    Entry("phantom", "الطرف الشبحي", PERCEPTION),
    Entry("prosopagnosia", "عمى الوجوه", PERCEPTION),
    Entry("color", "اللونُ بناء", PERCEPTION),
    Entry("rope_snake", "حبلٌ أم أفعى", EMOTION),
    Entry("fear_learning", "تعلّمُ الخوف", EMOTION),
    Entry("dopamine", "الدوبامين", EMOTION),
    Entry("stress", "الكربُ والكورتيزول", EMOTION),
    Entry("ssri", "السيروتونين ومضادُّ الاكتئاب", EMOTION),
    Entry("calm_bond", "التهدئة واللمس الحنون", EMOTION),
    Entry("awareness", "متى يصير الشيءُ واعياً", AWARENESS),
    Entry("anesthesia", "التخدير العام", AWARENESS),
)

BY_KEY: dict[str, Entry] = {e.key: e for e in ENTRIES}

__all__ = ["AWARENESS", "BY_KEY", "EMOTION", "ENTRIES", "LAYERS", "PERCEPTION", "SENSATION", "Entry"]
