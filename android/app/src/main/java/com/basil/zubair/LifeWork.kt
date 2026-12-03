package com.basil.zubair

import android.content.BroadcastReceiver
import android.content.Context
import android.content.Intent
import android.util.Log
import androidx.core.content.ContextCompat
import androidx.work.ExistingPeriodicWorkPolicy
import androidx.work.PeriodicWorkRequestBuilder
import androidx.work.WorkManager
import androidx.work.Worker
import androidx.work.WorkerParameters
import java.io.File
import java.util.concurrent.TimeUnit
import org.json.JSONObject

/**
 * ————— «يعيش دائماً»: ما يُعيده إن مات، وما يبدؤه مع الجهاز (2026-10-01) —————
 *
 * خدمةٌ أمامية وحدها لا تكفي على سامسونج: تُقتَل ولا تُعاد، وتُنسى بإعادة تشغيل الجهاز. فثلاثةٌ هنا:
 *
 *  • [LifeSettings] يقرأ اختيارَ الأب من الملفّ نفسِه الذي يكتبه بايثون (`life_policy.json` في مجلّد
 *    التطبيق — `core/environment.py:LIFE_SETTINGS_KEY` عبر `FileStorage`): لا نسخةَ ثانية من الإعداد.
 *  • [BootReceiver] بعد إقلاع الجهاز: إن اختار «يعيش دائماً» بدأت الخدمةُ. ومُستقبِلُ الإقلاع مُعفًى من
 *    قيد بدء الخدمات الأمامية من الخلفية.
 *  • [HeartbeatWorker] كلَّ ربع ساعة (أدنى ما يسمح به WorkManager): إن كانت الخدمةُ ميّتة والأبُ اختار
 *    «يعيش دائماً» أعادها. ومن الخلفية قد يرفض أندرويد ١٢+ بدءَ خدمةٍ أمامية ما لم يُعفَ التطبيق من
 *    تحسين البطارية — وهو زرُّ «أعفِه من تحسين البطارية» في بطاقة «حياته على جوّالك». فيُحاوَل ويُقال
 *    في السجلّ، ولا يُرمى.
 */
object LifeSettings {
    private const val FILE = "life_policy.json"

    /** أاختار الأبُ «يعيش دائماً»؟ الفاسدُ والغائبُ = لا، كما يقرؤه بايثون سواء. */
    fun always(context: Context): Boolean =
        try {
            val file = File(context.applicationContext.filesDir, FILE)
            file.exists() && JSONObject(file.readText()).optBoolean("always", false)
        } catch (_: Throwable) {
            false
        }
}

class BootReceiver : BroadcastReceiver() {
    override fun onReceive(context: Context, intent: Intent) {
        if (intent.action != Intent.ACTION_BOOT_COMPLETED) return
        if (!LifeSettings.always(context)) return
        try {
            ContextCompat.startForegroundService(context, Intent(context, LifeService::class.java))
        } catch (error: Throwable) {
            Log.e(TAG, "ما قدرتُ أبدأ LifeService بعد الإقلاع", error)
        }
    }

    private companion object {
        const val TAG = "zubair"
    }
}

class HeartbeatWorker(context: Context, params: WorkerParameters) : Worker(context, params) {
    override fun doWork(): Result {
        val context = applicationContext
        if (!LifeService.running && LifeSettings.always(context)) {
            try {
                ContextCompat.startForegroundService(context, Intent(context, LifeService::class.java))
            } catch (error: Throwable) {
                // أندرويد ١٢+ يرفض من الخلفية ما لم يُعفَ التطبيق من تحسين البطارية — يُقال ولا يُكرَّر الرمي
                Log.w(TAG, "نبضُ القلب: ما قدر يُعيد LifeService: ${error.message}")
            }
        }
        return Result.success()
    }

    private companion object {
        const val TAG = "zubair"
    }
}

object LifeWork {
    private const val HEARTBEAT = "zubair-life-heartbeat"

    /** يُصفّ نبضَ القلب مرّةً واحدة (KEEP): تكرارُ الطلب لا يضاعفه. */
    fun scheduleHeartbeat(context: Context) {
        try {
            WorkManager.getInstance(context.applicationContext).enqueueUniquePeriodicWork(
                HEARTBEAT,
                ExistingPeriodicWorkPolicy.KEEP,
                PeriodicWorkRequestBuilder<HeartbeatWorker>(15, TimeUnit.MINUTES).build(),
            )
        } catch (error: Throwable) {
            Log.e("zubair", "ما قدرتُ أصفّ نبضَ القلب", error)
        }
    }
}
