"""————— عينُه على الشبكة: من أين تجيء الصورة، وبأيّ صفة تُقال —————

زبير يملك جهاز إبصارٍ كاملاً ولا يستعمله: شبكيةٌ ٣٢×٣٢ في `senses.py`، وقشرةٌ
بصرية تُخرج ٦٤ بُعداً في `visual_cortex.py`، وقشرةٌ تحت صدغية تقرن الشكل بالاسم
من عرضةٍ واحدة في `inferotemporal.py`. والذي كان ينقص شيءٌ واحد: **صورةٌ تصل
إليه**. هذا الملف هو ذلك الطريق، ولا شيء غيره — لا تفسيرَ هنا ولا تعلّم.

——— ولماذا لا يُفَكّ الترميز في بايثون ———

فكُّ JPEG وPNG يحتاج مكتبةً بامتدادٍ أصليّ (Pillow وأمثالها). وقد سقط بناءُ
تطبيق أندرويد من قبلُ على `pydantic-core` لهذا السبب بعينه — عجلةٌ لا توجد في
مستودع Chaquopy. والمخرج أن الجهاز الذي يعرض الواجهة **متصفّحٌ كامل**: يفكّ
JPEG وPNG وWebP بلا مكتبة، ويصغّرها على `canvas` بمقاس شبكيته، ويرسل البكسلات
خاماً. فما يصل إلى هنا أرقامٌ لا صورة، ولا اعتمادية جديدة في التطبيق كلِّه.

——— وصفةُ الصورة تُقال ولا تُخفى ———

`Picture.drawn` تفصل **صورة الشيء** عن **رسمٍ عنه**: صورةُ ويكيبيديا قطٌّ حقيقي
صوّره إنسان، وصورةُ المولِّد تخيّلُ نموذجٍ لِما يظنّه قطاً. والاثنتان تُدخلان
عينَه أشكالاً، لكن الأب يجب أن يعرف أيَّهما رأى ابنُه — وهذه هي قاعدة المشروع
نفسها: لا يُقدَّم المختلَق على أنه الأصل.
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import Protocol

import httpx
import numpy as np

from .senses import SENSE_DIMS, RawFrame

#: مهلةُ جلب الصورة. أطولُ من مهلة النصّ لأن الصورة أثقل، وأقصرُ من صبر أبٍ
#: ينتظر على جواله.
TIMEOUT_SECONDS = 20.0

#: أكبر ما يُقبَل. وصورةٌ أكبر من هذا لا تفيد شبكيةً ٣٢×٣٢ في شيء، وإنما تأكل
#: بيانات الجوال وذاكرته.
MAX_BYTES = 4 * 1024 * 1024

#: ما يفكّه المتصفّح فكّاً مأموناً. وSVG ليست منها بقصد: ملفُّ SVG نصٌّ قد يحمل
#: سكربتاً، ولا حاجة لعينِ طفلٍ به.
ALLOWED_TYPES = ("image/jpeg", "image/png", "image/webp", "image/gif")

#: ما يصل من المتصفّح: ضعفُ الشبكية، فتؤدّي الشبكيةُ متوسّطَها كما تفعل الخلايا
#: العقدية حقاً بدل أن تنسخ بكسلاً بكسل. ونظيرُه `RETINA_PIXELS` في `app.js`.
FRAME_PIXELS = SENSE_DIMS.retina * 2

#: ترويسةُ التطبيق نفسها في `web.py` — خادمٌ يعرف من يسأله أرفقُ بمن يسأل.
USER_AGENT = "Zubair/2.0 (personal educational app; +https://github.com/basil/zubair)"


@dataclass(slots=True)
class Picture:
    """صورةٌ وصلت، وما يُقال عنها للأب."""

    #: بايتاتُ الملف كما وصلت — لا تُفَكّ هنا
    data: bytes
    #: نوعُه كما أعلنه الخادم
    mime: str
    #: من أين جاءت، بعبارةٍ تُعرَض: «ويكيبيديا: قط» أو «مولَّدة من وصف: قط»
    origin: str
    #: أمولَّدةٌ هي؟ فتُسمّى «رسماً» لا «صورة»، ولا يُخلَط الأمران على الأب
    drawn: bool

    @property
    def kind_ar(self) -> str:
        return "رسم" if self.drawn else "صورة"


class Eyes(Protocol):
    """من يجلب صورةً لكلمة. ومنفذٌ لا صنف: يومَ يتبدّل المصدر لا يُمَسّ الدماغ."""

    #: اسمُ المصدر كما يُكتب في سجلّ ما رآه
    name: str

    async def picture(self, word: str, hint: str | None = None) -> Picture | None:
        """صورةٌ لهذه الكلمة، أو None إن لم يجد. ولا يرمي: الشبكة تسقط كثيراً."""
        ...


async def _get(client: httpx.AsyncClient, url: str) -> tuple[bytes, str] | None:
    """يجلب ملفاً ويتحقّق أنه صورةٌ مقبولةُ النوع والحجم، أو None."""
    try:
        response = await client.get(url, headers={"User-Agent": USER_AGENT})
    except httpx.HTTPError:
        return None
    if not response.is_success:
        return None
    mime = (response.headers.get("content-type") or "").split(";")[0].strip().lower()
    if mime not in ALLOWED_TYPES:
        return None
    data = response.content
    if not data or len(data) > MAX_BYTES:
        return None
    return data, mime


class ArticleEyes:
    """صورةُ المقالة نفسها: تجيء مع ردٍّ يُطلَب أصلاً، بلا طلبٍ زائد ولا حدٍّ يوميّ.

    ونداءُ `summary` في `web.py` يحمل `thumbnail` في الرَّدّ الذي يُقرأ منه النصّ
    — أي أن الصورة كانت تصل إلى زبير من قبلُ وتُرمى. وهذه صورةُ الشيء لا رسمٌ
    عنه: قطُّ ويكيبيديا قطٌّ صوّره إنسان.
    """

    name = "ويكيبيديا"

    async def picture(self, word: str, hint: str | None = None) -> Picture | None:
        if not hint:
            return None
        async with httpx.AsyncClient(
            timeout=TIMEOUT_SECONDS, follow_redirects=True
        ) as client:
            got = await _get(client, hint)
        if got is None:
            return None
        data, mime = got
        return Picture(data=data, mime=mime, origin=f"ويكيبيديا: {word}", drawn=False)


def frame_from_rgba(width: int, height: int, data: bytes) -> RawFrame | None:
    """يبني إطاراً من بكسلاتٍ فكّها المتصفّح — أو None إن لم تكن بكسلات.

    والتحقّق هنا لا في المسار: ما يصل من الواجهة يُصدَّق بقدر ما يُقاس. وطولٌ
    لا يساوي `عرض × ارتفاع × ٤` ليس صورةً مهما ادّعى المُرسِل.
    """
    if width <= 0 or height <= 0:
        return None
    if width > 512 or height > 512:
        return None
    if len(data) != width * height * 4:
        return None
    return RawFrame(
        width=width,
        height=height,
        rgba=np.frombuffer(data, dtype=np.uint8),
    )
