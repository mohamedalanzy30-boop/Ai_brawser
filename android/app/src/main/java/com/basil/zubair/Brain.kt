package com.basil.zubair

import android.content.Context
import android.util.Log
import com.chaquo.python.PyObject
import com.chaquo.python.Python
import com.chaquo.python.android.AndroidPlatform
import com.zubair.embed.TextEmbedder
import com.zubair.voice.LocalSpeaker

/**
 * ————— إقلاعُ الدماغ من أي سياق (2026-10-01) —————
 *
 * كان `MainActivity` وحده يُقلع بايثون ويضبط الجسور، فكان الدماغ لا يحيا إلا والشاشةُ
 * أمام الأب. وصار له `LifeService` تُقلعه والشاشةُ مطفأة أو بعد إقلاع الجهاز — فالإقلاعُ
 * هنا في موضعٍ واحد يمرّ منه النشاطُ والخدمةُ كلاهما، فلا يُقلَع المفسّر مرّتين ولا يفترق
 * إعدادُ الجسور (`ADSP_LIBRARY_PATH` قبل أي جلسة QNN، وسياقُ التطبيق للتضمين واللسان).
 *
 * وسياقُ التطبيق لا النشاط: يبقى صالحاً طَوَال عمر العملية، ولا تُسرَّب شاشةٌ ماتت.
 */
object Brain {

    @Volatile
    private var module: PyObject? = null

    /** يُقلع المفسّر والدماغ إن لم يكونا مُقلَعين، ويعيد وحدة `zubair.android_boot`. آمنٌ عند التكرار. */
    @Synchronized
    fun boot(context: Context): PyObject {
        module?.let { return it }
        val app = context.applicationContext
        LifeNotice.init(app)
        DeviceState.init(app)
        // ————— مسارُ مكتبات الـDSP قبل أي جلسة QNN —————
        //
        // الـDSP يبحث عن `libQnnHtpV*Skel.so` في `ADSP_LIBRARY_PATH` (بفواصل منقوطة) عند أوّل استعمالٍ لـFastRPC
        // في العملية، فيجب أن يُضبَط **قبل** أن يبني `HexagonRecall.available()` جلسته. ومجلّدُ مكتبات التطبيق
        // أوّلاً (تُستخرَج إليه: `useLegacyPackaging` في build.gradle)، ثم مسارات النظام المعتادة.
        android.system.Os.setenv(
            "ADSP_LIBRARY_PATH",
            "${app.applicationInfo.nativeLibraryDir};/vendor/lib/rfsa/adsp;/vendor/dsp/cdsp;/system/lib/rfsa/adsp;/dsp",
            true,
        )
        // سياقُ التطبيق نفسُه لجسر التضمين الدلاليّ ولسانه — انظر `TextEmbedder.kt` و`LocalSpeaker.kt`.
        TextEmbedder.init(app)
        LocalSpeaker.init(app)
        if (!Python.isStarted()) {
            Python.start(AndroidPlatform(app))
        }
        val brain = Python.getInstance().getModule("zubair.android_boot")
        brain.callAttr("start")
        module = brain
        if (LifeSettings.always(app)) {
            LifeWork.scheduleHeartbeat(app)
        }
        return brain
    }

    /** الوحدةُ إن أُقلعت — أو `null` قبل الإقلاع. */
    fun current(): PyObject? = module

    /** يكتب ما تأجّل من دماغه قبل أن تُقتَل العملية. `false` إن لم يكن مستيقظاً أو لم يكن ما يُكتَب. */
    fun flush(): Boolean =
        try {
            module?.callAttr("flush")?.toBoolean() ?: false
        } catch (error: Throwable) {
            Log.e(TAG, "تعثّر flush", error)
            false
        }

    /** تبدّل حالُ الجهاز: تنبض حياتُه الآن لا بعد دقيقة (`android_boot.poke`). */
    fun poke() {
        try {
            module?.callAttr("poke")
        } catch (error: Throwable) {
            Log.e(TAG, "تعثّر poke", error)
        }
    }

    private const val TAG = "zubair"
}
