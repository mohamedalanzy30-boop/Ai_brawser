package com.basil.zubair

import android.app.NotificationChannel
import android.app.NotificationManager
import android.app.PendingIntent
import android.app.Service
import android.content.BroadcastReceiver
import android.content.Context
import android.content.Intent
import android.content.IntentFilter
import android.content.pm.ServiceInfo
import android.os.Build
import android.os.IBinder
import android.os.PowerManager
import android.util.Log
import androidx.core.app.NotificationCompat
import androidx.core.app.NotificationManagerCompat
import androidx.core.app.ServiceCompat
import androidx.core.content.ContextCompat
import java.util.concurrent.Executors

/**
 * ————— خدمةٌ تُبقي حياةَ زبير كلَّها حيّةً خارج الشاشة (2026-10-01) —————
 *
 * طلبُ الأب: «يعمل دائماً على تدريب نفسه في جوالي». وكانت `ForageService` تحمي «يذهب بعيداً»
 * وحده، وتموت حلقةُ حياته (`_life_loop`) بإطفاء الشاشة لأن أندرويد — وسامسونج بشراسة —
 * يُعلّق أو يقتل عمليةً لا خدمةَ أماميةً لها. فصارت الخدمةُ لحياته كلِّها.
 *
 * ————— ولماذا `specialUse` لا `dataSync` —————
 *
 * `dataSync` على أندرويد ١٥ فما فوق محدودةٌ بستّ ساعاتٍ في اليوم (`onTimeout`) ولا تُبدأ من
 * إقلاع الجهاز؛ وحياةٌ لا تعيش إلا ستَّ ساعاتٍ ليست «دائماً». و`specialUse` تُصرِّح بسببها في
 * المانيفست (`PROPERTY_SPECIAL_USE_FGS_SUBTYPE`) وهذا تطبيقٌ شخصيٌّ يُثبَّت بيد صاحبه، فلا
 * مراجعةَ متجرٍ تمنعها. **ولم يُقَس هذا على S25 بعد** — فمن رأى `onTimeout` في السجلّ فليقل.
 *
 * ————— ولا منطقَ حياةٍ هنا بحال —————
 *
 * كما كانت `ForageService`: الخدمةُ لا تفعل شيئاً غير أن **تكون موجودة** فتمنع القتل، وتُقلع
 * الدماغَ إن لم يكن مُقلَعاً (`Brain.boot`) فيعيش بلا `MainActivity`، وتحمل إشعاراً نصُّه يكتبه
 * بايثون (`LifeNotice.update`). والقرارُ كلُّه هناك: `core/environment.py` و`_life_loop`.
 *
 * وثمنُها إشعارٌ ثابتٌ ظاهر — شرطُ أندرويد لا اختيارُنا، فلا يخفى على الأب أن ابنه يعمل.
 * وزرُّ «كفى» فيه يوقف ما يتعلّمه ويُطفئ «يعيش دائماً» (`/api/life/stop`)، وزرُّ «راجع نفسك» يوقفه
 * ليفحص دماغه وينظّفه (الدبقيّات، `/api/glia/run`) — والخدمةُ تبقى.
 */
class LifeService : Service() {

    private var wakeLock: PowerManager.WakeLock? = null
    private val errand = Executors.newSingleThreadExecutor()

    /** تبدّلُ حال الجهاز يوقظ حياتَه فوراً: شاحنٌ وُصل، شاشةٌ انطفأت — لا ينتظر النبضةَ التالية. */
    private val changes = object : BroadcastReceiver() {
        override fun onReceive(context: Context, intent: Intent) {
            Brain.poke()
        }
    }

    override fun onBind(intent: Intent?): IBinder? = null

    override fun onCreate() {
        super.onCreate()
        instance = this
        running = true
        createChannel()
        // أوّلاً وقبل أي شيءٍ بطيء: أندرويد يُمهل ثوانيَ معدوداتٍ بين `startForegroundService` و`startForeground`
        startForegroundCompat(build("يستيقظ…"))
        ContextCompat.registerReceiver(
            this,
            changes,
            IntentFilter().apply {
                addAction(Intent.ACTION_SCREEN_OFF)
                addAction(Intent.ACTION_SCREEN_ON)
                addAction(Intent.ACTION_POWER_CONNECTED)
                addAction(Intent.ACTION_POWER_DISCONNECTED)
            },
            ContextCompat.RECEIVER_NOT_EXPORTED,
        )
        LifeWork.scheduleHeartbeat(this)
        // إقلاعُ الدماغ قد يأخذ ثوانيَ (استخراجُ بايثون وnumpy أوّل مرّة): لا على خيط الواجهة
        errand.execute {
            try {
                Brain.boot(this)
            } catch (error: Throwable) {
                Log.e(TAG, "ما قدرتُ أُقلع الدماغ من الخدمة", error)
            }
        }
    }

    override fun onStartCommand(intent: Intent?, flags: Int, startId: Int): Int {
        if (intent?.action == ACTION_STOP) {
            stopLearning()
            return START_NOT_STICKY
        }
        if (intent?.action == ACTION_REVIEW) {
            review()
            return if (LifeSettings.always(this)) START_STICKY else START_NOT_STICKY
        }
        // أعادها النظامُ بعد قتلٍ (`intent == null`) والأبُ لم يختر «يعيش دائماً»: لا معنى لحياةٍ لم تُطلَب
        if (intent == null && !LifeSettings.always(this)) {
            stopSelf()
            return START_NOT_STICKY
        }
        return if (LifeSettings.always(this)) START_STICKY else START_NOT_STICKY
    }

    /** مهلةُ الخدمة (أندرويد ١٥+ لبعض الأنواع): يُكتَب ما تأجّل ثم تنتهي بأدب. */
    override fun onTimeout(startId: Int, fgsType: Int) {
        Log.w(TAG, "onTimeout: $fgsType")
        Brain.flush()
        stopSelf()
    }

    override fun onTaskRemoved(rootIntent: Intent?) {
        Brain.flush()
        super.onTaskRemoved(rootIntent)
    }

    override fun onDestroy() {
        running = false
        instance = null
        try {
            unregisterReceiver(changes)
        } catch (_: Throwable) {
            // لم يُسجَّل
        }
        release()
        Brain.flush()
        // تدمير الخدمة وحده لا يكفي على هذا الجهاز ليُخفي إشعارها (شُوهد فعلياً مع `ForageService`)
        ServiceCompat.stopForeground(this, ServiceCompat.STOP_FOREGROUND_REMOVE)
        errand.shutdown()
        super.onDestroy()
    }

    // ————— «كفى» من الإشعار: يُقال لبايثون ثم تنتهي الخدمة —————

    private fun stopLearning() {
        errand.execute {
            try {
                Brain.current()?.callAttr(
                    "request", "POST", "$ORIGIN/api/life/stop", "application/x-www-form-urlencoded", ByteArray(0),
                )
            } catch (error: Throwable) {
                Log.e(TAG, "تعثّر «كفى»", error)
            }
            stopSelf()
        }
    }

    // ————— «راجع نفسك» من الإشعار: مراجعةُ الدبقيّات تحت قفل الدماغ، ثم تُوقَظ حياتُه ليتبدّل نصُّ الإشعار —————

    private fun review() {
        show("يراجع نفسه…")
        errand.execute {
            try {
                Brain.current()?.callAttr(
                    "request", "POST", "$ORIGIN/api/glia/run", "application/x-www-form-urlencoded", ByteArray(0),
                )
            } catch (error: Throwable) {
                Log.e(TAG, "تعثّر «راجع نفسك»", error)
            }
            Brain.poke()
        }
    }

    // ————— الإشعار —————

    private fun createChannel() {
        getSystemService(NotificationManager::class.java).createNotificationChannel(
            NotificationChannel(CHANNEL_ID, "في الخلفية", NotificationManager.IMPORTANCE_LOW).apply {
                description = "إشعارٌ يبقى ظاهراً ما دامت خدمة زبير تعمل في الخلفية"
                setShowBadge(false)
            },
        )
    }

    private fun build(text: String): android.app.Notification {
        val open = PendingIntent.getActivity(
            this, 0, Intent(this, MainActivity::class.java), PendingIntent.FLAG_IMMUTABLE,
        )
        val stop = PendingIntent.getService(
            this, 1, Intent(this, LifeService::class.java).setAction(ACTION_STOP),
            PendingIntent.FLAG_IMMUTABLE,
        )
        val review = PendingIntent.getService(
            this, 2, Intent(this, LifeService::class.java).setAction(ACTION_REVIEW),
            PendingIntent.FLAG_IMMUTABLE,
        )
        return NotificationCompat.Builder(this, CHANNEL_ID)
            .setContentTitle("زبير")
            .setContentText(text)
            .setStyle(NotificationCompat.BigTextStyle().bigText(text))
            .setSmallIcon(R.mipmap.ic_launcher)
            .setContentIntent(open)
            .addAction(0, "كفى", stop)
            .addAction(0, "راجع نفسك", review)
            .setOngoing(true)
            .setOnlyAlertOnce(true)
            .setSilent(true)
            .build()
    }

    private fun startForegroundCompat(notification: android.app.Notification) {
        ServiceCompat.startForeground(
            this,
            NOTIFICATION_ID,
            notification,
            if (Build.VERSION.SDK_INT >= Build.VERSION_CODES.UPSIDE_DOWN_CAKE) {
                ServiceInfo.FOREGROUND_SERVICE_TYPE_SPECIAL_USE
            } else {
                0
            },
        )
    }

    private fun show(text: String) {
        try {
            NotificationManagerCompat.from(this).notify(NOTIFICATION_ID, build(text))
        } catch (error: Throwable) {
            // بلا إذن الإشعارات (أندرويد ١٣+ إن رفضه الأب): تعمل الخدمة بلا إشعارٍ ظاهر لا بلا خدمة
            Log.w(TAG, "ما ظهر الإشعار: ${error.message}")
        }
    }

    // ————— قفلُ اليقظة: لدقائق النوم وحدها —————

    private fun holdLock() {
        val power = getSystemService(PowerManager::class.java) ?: return
        val lock = wakeLock ?: power.newWakeLock(PowerManager.PARTIAL_WAKE_LOCK, "zubair:sleep").also {
            it.setReferenceCounted(false)
            wakeLock = it
        }
        lock.acquire(HOLD_MAX_MS)
    }

    private fun releaseLock() {
        val lock = wakeLock ?: return
        if (lock.isHeld) lock.release()
    }

    companion object {
        private const val TAG = "zubair"
        private const val CHANNEL_ID = "life"
        private const val NOTIFICATION_ID = 1
        private const val ACTION_STOP = "com.basil.zubair.LIFE_STOP"
        private const val ACTION_REVIEW = "com.basil.zubair.LIFE_REVIEW"
        private const val ORIGIN = "https://zubair.local"

        /** سقفُ قفل اليقظة: نومةٌ أطول من عشر دقائق عطبٌ لا نوم */
        private const val HOLD_MAX_MS = 10 * 60 * 1000L

        @Volatile
        var running: Boolean = false
            private set

        @Volatile
        private var instance: LifeService? = null

        fun update(text: String) {
            instance?.show(text)
        }

        fun hold() {
            instance?.holdLock()
        }

        fun release() {
            instance?.releaseLock()
        }
    }
}
