package com.basil.zubair

import android.content.Context
import android.content.Intent
import android.util.Log
import androidx.core.content.ContextCompat

/**
 * ————— الجسر الذي يستدعيه بايثون وحده (كان `ForageNotice` حتى 2026-10-01) —————
 *
 * على نمط `HexagonRecall` نفسِه: كائنٌ يُنادى بـ`jclass` من `zubair/web/app.py`، لا يُستدعى من
 * Kotlin نفسه بحال. والقرارُ بيد بايثون لا Kotlin عمداً: حلقةُ الحياة و«يذهب بعيداً» وسياسةُ
 * الجهاز (`core/environment.py`) هي التي تعرف حقاً متى يبدأ ومتى يقف وماذا يفعل الآن —
 * فتبدأ الخدمةَ وتوقفها وتكتب نصَّ إشعارها من هناك، ولا يُخمّن Kotlin شيئاً.
 *
 * وما تغيّر عن `ForageNotice`: الخدمةُ صارت لحياته كلِّها لا للرعي وحده (`LifeService.kt`)،
 * و`update(text)` يبدّل نصَّ الإشعار الواحد بدل خدمةٍ ثانية، و`hold()`/`release()` قفلُ يقظةٍ
 * لدقائق النوم وحدها.
 *
 * `@JvmStatic` لا تزيين: بلا هذا التصريح تُصرَّف الدوالُّ دوالَّ نسخةٍ فقط، وjclass من بايثون
 * تنادي دالّةً ساكنة فلا تجدها فيرمي الاستدعاءُ استثناءً يبتلعه `contextlib.suppress` بصمت —
 * فيظنّ الجسر عاملاً وهو معطَّلٌ فعلاً. انظر `HexagonRecall` ففيه الدرس نفسه.
 */
object LifeNotice {
    private var appContext: Context? = null

    @JvmStatic
    fun init(context: Context) {
        appContext = context.applicationContext
    }

    /** يبدأ الخدمةَ الأمامية إن لم تكن تعمل. ومن الخلفية بلا خدمةٍ قائمة قد يرفضها أندرويد ١٢+ — فيُقال في السجلّ لا يُرمى. */
    @JvmStatic
    fun start() {
        val context = appContext ?: return
        try {
            ContextCompat.startForegroundService(context, Intent(context, LifeService::class.java))
        } catch (error: Throwable) {
            Log.e(TAG, "ما قدرتُ أبدأ LifeService من هنا", error)
        }
    }

    @JvmStatic
    fun stop() {
        val context = appContext ?: return
        context.stopService(Intent(context, LifeService::class.java))
    }

    /** نصُّ الإشعار: ما يفعله الآن وحالُ جهازه — يكتبه بايثون كلَّ نبضة. */
    @JvmStatic
    fun update(text: String) {
        LifeService.update(text)
    }

    @JvmStatic
    fun running(): Boolean = LifeService.running

    /** سطرُ القياس كلَّ نبضة بوسم `zubair-life` (خطة ١ أكتوبر ٣٫١٠): `adb logcat -s zubair-life` يُخرج الليلةَ كلَّها. */
    @JvmStatic
    fun log(line: String) {
        Log.i(LIFE_TAG, line)
    }

    /** قفلُ يقظةٍ لدقائق النوم أو المراجعة وحدها، بسقفٍ لا يُتجاوَز — انظر `LifeService.hold`. */
    @JvmStatic
    fun hold() {
        LifeService.hold()
    }

    @JvmStatic
    fun release() {
        LifeService.release()
    }

    private const val TAG = "zubair"
    private const val LIFE_TAG = "zubair-life"
}
