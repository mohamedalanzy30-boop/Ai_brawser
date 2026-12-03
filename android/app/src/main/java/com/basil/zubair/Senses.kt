package com.basil.zubair

import android.Manifest
import android.annotation.SuppressLint
import android.content.Context
import android.content.pm.PackageManager
import android.hardware.Sensor
import android.hardware.SensorEvent
import android.hardware.SensorEventListener
import android.hardware.SensorManager
import android.media.AudioFormat
import android.media.AudioRecord
import android.media.MediaRecorder
import android.os.Handler
import android.os.HandlerThread
import android.os.SystemClock
import android.util.Base64
import android.util.Log
import android.view.MotionEvent
import android.view.View
import androidx.core.content.ContextCompat
import com.chaquo.python.PyObject
import kotlin.math.max
import kotlin.math.sqrt

/**
 * ————— حواسّ زبير: أذنُه وجلدُه —————
 *
 * `Zubair.listen` و`Zubair.feel` في بايثون سليمتان (`tests/test_senses_live.py`) ولم يكن
 * لهما في التطبيق من يناديهما. هذا الصنف هو ذلك المنادي: يلتقط من الجهاز ويسلّم
 * لـ`zubair.android_boot.sense_audio` و`sense_body`، **ولا يفهم شيئاً** — الفهمُ للقشرتين
 * في بايثون، كما لا يفهم العصبُ ما ينقله.
 *
 * ————— قيودٌ لا تُنقَض —————
 *
 * • **مطفأتان حتى يفتحهما الأب** (افتراضهما `false`)، وإذنُ الميكروفون يُطلَب عند أول
 *   تشغيلٍ لا عند الإقلاع.
 * • **والتطبيقُ مفتوحٌ أمامه فقط**: `pause()` تُطفئ الميكروفون ومقياسَ التسارع كليهما،
 *   ولا خدمةَ أماميةً لهما ولا `FOREGROUND_SERVICE_MICROPHONE`. فلا يُصغي زبير وأنت لا
 *   تراه.
 * • **الصوتُ لا يُكتَب ولا يخرج**: `ShortArray` يُملأ ويُسلَّم لبايثون ويُعاد ملؤه؛ لا ملفَّ
 *   ولا شبكةَ ولا نسخةً تبقى. وما يبقى بعدها في دماغه أرقامُ قوقعته لا الصوت.
 * • **يُرمى ما يشغل الدماغَ عنه**: بايثون يردّ `false` إن كان مشغولاً (نومةٌ أو بحث)،
 *   وهنا لا يُصفّ شيء — الأذنُ لا تسمع الأمس.
 *
 * ————— وما لم يُقَس على جهاز بعدُ —————
 *
 * كلُّ رقمٍ في هذا الملف (العتبة الميتة للتسارع، وإيقاع الإرسال، ومصدر الميكروفون)
 * اختيارٌ بالمعقول، وقياسُ بايثون خلفه على إدخالٍ مولَّد لا على حواسِّ S25 الفعلية.
 * انظر `android/README.md`.
 */
class Senses(private val context: Context, private val brain: PyObject) {

    private val prefs = context.getSharedPreferences("senses", Context.MODE_PRIVATE)

    /** ما أراده الأب: يبقى بين الجلسات، وافتراضُه «لا». */
    @Volatile
    private var wantsEar = prefs.getBoolean(EAR, false)

    @Volatile
    private var wantsBody = prefs.getBoolean(BODY, false)

    /** رفض الأبُ الإذنَ في هذه الجلسة — تُقال له الحالُ ولا يُلحَّ عليه. */
    private var earDenied = false

    private var resumed = false

    // ————— الأذن —————

    @Volatile
    private var earRunning = false
    private var earThread: Thread? = null

    // ————— الجلد —————

    private var bodyThread: HandlerThread? = null

    @Volatile
    private var bodyHandler: Handler? = null
    private var sensors: SensorManager? = null

    // آخرُ ما لمسه الإصبع: تكتبها خيطُ الواجهة وتقرؤها خيطُ الحسّ.
    @Volatile
    private var fingerDown = false

    @Volatile
    private var touchX = 0f

    @Volatile
    private var touchY = 0f

    @Volatile
    private var touchForce = 0f

    @Volatile
    private var touchStartedAt = 0L

    // ما جمعه الحسّ بين نبضتين: أقوى تسارعٍ (لا متوسّطُه — المتوسّط يمحو الهزّة لأنها
    // تتذبذب حول الصفر)، وآخرُ ضوء.
    private var peakX = 0f
    private var peakY = 0f
    private var peakZ = 0f
    private var peakMagnitude = 0f
    private var lux = NO_LIGHT

    // للمقياس الاحتياطي (بلا استشعار خطّي) فقط: الجاذبية مقدَّرةً بمرشّح تمريرٍ منخفض
    private var gravityX = 0f
    private var gravityY = 0f
    private var gravityZ = 0f

    // ————— ما يسأله الأب ويأمر به —————

    /** حالةُ الحاسّتين نصَّ JSON — تقرؤه الصفحة في `app.ts:bindSenses`. */
    fun stateJson(): String {
        val ear = wantsEar && hasMicrophone()
        return """{"ear":$ear,"body":$wantsBody,"earDenied":$earDenied}"""
    }

    fun hasMicrophone(): Boolean =
        ContextCompat.checkSelfPermission(context, Manifest.permission.RECORD_AUDIO) ==
            PackageManager.PERMISSION_GRANTED

    /** يُنادى من خيط الواجهة. والسمعُ يُشترط له الإذن — يتولّى الطالبُ طلبَه قبل النداء. */
    fun set(name: String, on: Boolean) {
        when (name) {
            EAR -> {
                wantsEar = on && hasMicrophone()
                earDenied = on && !wantsEar
                prefs.edit().putBoolean(EAR, wantsEar).apply()
            }
            BODY -> {
                wantsBody = on
                prefs.edit().putBoolean(BODY, on).apply()
            }
            else -> return
        }
        if (resumed) apply()
    }

    /** رُفض إذنُ الميكروفون: تبقى الأذنُ مطفأةً وتُقال العلّة. */
    fun microphoneRefused() {
        earDenied = true
        wantsEar = false
        prefs.edit().putBoolean(EAR, false).apply()
    }

    fun resume() {
        resumed = true
        apply()
    }

    /** التطبيق لم يعد أمامه: تنطفئ الحاسّتان كلتاهما. */
    fun pause() {
        resumed = false
        stopEar()
        stopBody()
    }

    private fun apply() {
        if (wantsEar && hasMicrophone()) startEar() else stopEar()
        if (wantsBody) startBody() else stopBody()
    }

    // ————— الأذن: ١٢٨ ملّي ثانية كلَّ مرّة —————

    @SuppressLint("MissingPermission") // مفحوصٌ في `hasMicrophone()` قبل أن نصل هنا
    private fun startEar() {
        if (earThread?.isAlive == true && earRunning) return
        stopEar()
        val minimum = AudioRecord.getMinBufferSize(
            RATE, AudioFormat.CHANNEL_IN_MONO, AudioFormat.ENCODING_PCM_16BIT,
        )
        if (minimum <= 0) return
        val record = try {
            AudioRecord(
                // VOICE_RECOGNITION لا MIC: بلا كسبٍ تلقائي يرفع الهمسَ ويخفض الصراخ —
                // فتُقاس العلوّية كما هي، والقشرةُ السمعية تعايرت على علوٍّ حقيقي.
                MediaRecorder.AudioSource.VOICE_RECOGNITION,
                RATE,
                AudioFormat.CHANNEL_IN_MONO,
                AudioFormat.ENCODING_PCM_16BIT,
                max(minimum, CHUNK * 2 * 4),
            )
        } catch (error: Throwable) {
            Log.e(TAG, "ما قدرت أفتح الميكروفون", error)
            return
        }
        if (record.state != AudioRecord.STATE_INITIALIZED) {
            record.release()
            return
        }
        earRunning = true
        earThread = Thread({ listenLoop(record) }, "zubair-ear").apply {
            isDaemon = true
            start()
        }
    }

    private fun listenLoop(record: AudioRecord) {
        val samples = ShortArray(CHUNK)
        val bytes = ByteArray(CHUNK * 2)
        try {
            record.startRecording()
            while (earRunning) {
                var got = 0
                while (got < CHUNK && earRunning) {
                    val n = record.read(samples, got, CHUNK - got)
                    if (n <= 0) return // عطبٌ في القراءة: تنتهي الحلقة، لا تدور على الفراغ
                    got += n
                }
                if (got < CHUNK) return
                for (i in 0 until CHUNK) {
                    val s = samples[i].toInt()
                    bytes[2 * i] = (s and 0xFF).toByte() // little-endian كما يقرؤه بايثون
                    bytes[2 * i + 1] = (s shr 8).toByte()
                }
                // نصّاً لا `byte[]`: انظر `android_boot.sense_audio` (كلفةُ عبور المصفوفة عنصراً عنصراً)
                brain.callAttr(
                    "sense_audio", RATE.toDouble(), Base64.encodeToString(bytes, Base64.NO_WRAP),
                )
            }
        } catch (error: Throwable) {
            Log.e(TAG, "تعثّر السمع", error)
        } finally {
            earRunning = false
            try {
                record.stop()
            } catch (ignored: Throwable) {
            }
            record.release()
        }
    }

    private fun stopEar() {
        earRunning = false
        val thread = earThread ?: return
        earThread = null
        // القراءة تعود خلال ١٢٨ ملّي ثانية. ومهلةٌ قصيرة تكفي، وما بعدها تنتهي وحدها.
        try {
            thread.join(JOIN_MS)
        } catch (ignored: InterruptedException) {
        }
    }

    // ————— الجلد: لمسٌ وحركةٌ وضوء —————

    private fun startBody() {
        if (bodyThread != null) return
        val manager = context.getSystemService(Context.SENSOR_SERVICE) as? SensorManager ?: return
        val thread = HandlerThread("zubair-body").also { it.start() }
        val handler = Handler(thread.looper)
        bodyThread = thread
        bodyHandler = handler
        sensors = manager

        // الاستشعارُ الخطّي (بلا جاذبية) يدمج المقياسَ بالجيروسكوب فلا يخدعه دورانُ
        // الجهاز. فلو سُلّم المقياسُ الخام لقرأ الجوّالُ المحمولُ عمودياً هزّةً دائمة
        // (٩٫٨ في y) فيخاف زبيرُ كلَّما رفعتَ جوّالك.
        val linear = manager.getDefaultSensor(Sensor.TYPE_LINEAR_ACCELERATION)
        val motion = linear ?: manager.getDefaultSensor(Sensor.TYPE_ACCELEROMETER)
        motion?.let { manager.registerListener(listener, it, SensorManager.SENSOR_DELAY_UI, handler) }
        manager.getDefaultSensor(Sensor.TYPE_LIGHT)?.let {
            manager.registerListener(listener, it, SensorManager.SENSOR_DELAY_NORMAL, handler)
        }
        resetPeak()
        handler.postDelayed(tick, IDLE_MS)
    }

    private fun stopBody() {
        val handler = bodyHandler
        val thread = bodyThread ?: return
        bodyHandler = null
        bodyThread = null
        sensors?.unregisterListener(listener)
        sensors = null
        handler?.removeCallbacksAndMessages(null)
        thread.quitSafely()
        fingerDown = false
    }

    private val listener = object : SensorEventListener {
        override fun onSensorChanged(event: SensorEvent) {
            when (event.sensor.type) {
                Sensor.TYPE_LINEAR_ACCELERATION ->
                    keep(event.values[0], event.values[1], event.values[2])
                Sensor.TYPE_ACCELEROMETER -> {
                    // لا استشعارَ خطّياً على هذا الجهاز: تُقدَّر الجاذبيةُ وتُطرَح
                    gravityX = GRAVITY_SMOOTHING * gravityX + (1 - GRAVITY_SMOOTHING) * event.values[0]
                    gravityY = GRAVITY_SMOOTHING * gravityY + (1 - GRAVITY_SMOOTHING) * event.values[1]
                    gravityZ = GRAVITY_SMOOTHING * gravityZ + (1 - GRAVITY_SMOOTHING) * event.values[2]
                    keep(
                        event.values[0] - gravityX,
                        event.values[1] - gravityY,
                        event.values[2] - gravityZ,
                    )
                }
                Sensor.TYPE_LIGHT -> lux = event.values[0]
            }
        }

        override fun onAccuracyChanged(sensor: Sensor?, accuracy: Int) = Unit
    }

    private fun keep(x: Float, y: Float, z: Float) {
        val magnitude = sqrt(x * x + y * y + z * z)
        if (magnitude > peakMagnitude) {
            peakMagnitude = magnitude
            peakX = x
            peakY = y
            peakZ = z
        }
    }

    private fun resetPeak() {
        peakX = 0f
        peakY = 0f
        peakZ = 0f
        peakMagnitude = 0f
    }

    /**
     * نبضةُ الحسّ: تُرسَل حالةُ الجسد كلَّ ٢٥٠ ملّي ثانية ساكناً، وكلَّ ١٠٠ والإصبعُ
     * على الشاشة. ولا تُرسَل اللمسةُ عيّنةً في كلّ حدث حركة (قد تبلغ ١٢٠ في الثانية):
     * القشرةُ الجسدية تفرّق «المسحَ» من «النقرة» بمسافة ما بين لمستين متتاليتين، فإرسالٌ
     * بإيقاعٍ ثابت يجعل المسافةَ سرعةً — وهذا هو المسح.
     *
     * ورفعُ الإصبع يُرسَل فوراً (`poke`) لا ينتظر النبضةَ التالية: لمسةٌ تليها لمسةٌ
     * بلا «لا لمس» بينهما تُحسَب مسحاً، فتُعدّ كلُّ نقراتِ الشاشة في مواضع مختلفة مداعبةً.
     */
    private val tick = object : Runnable {
        override fun run() {
            val handler = bodyHandler ?: return
            val down = fingerDown
            // العتبة الميتة: ارتجافُ اليد وضربُ الإبهام على الشاشة تسارعٌ يبلغ واحداً
            // ونصفاً، وليس حركةً. والهزّةُ الحقيقية تتجاوزه بأضعاف.
            val moving = peakMagnitude >= DEAD_ZONE
            val x = if (moving) peakX else 0f
            val y = if (moving) peakY else 0f
            val z = if (moving) peakZ else 0f
            resetPeak()
            try {
                brain.callAttr(
                    "sense_body",
                    down,
                    touchX.toDouble(),
                    touchY.toDouble(),
                    touchForce.toDouble(),
                    if (down) (SystemClock.uptimeMillis() - touchStartedAt).toDouble() else 0.0,
                    x.toDouble(),
                    y.toDouble(),
                    // تحويلُ بايثون يطرح ٩٫٨١ من z: فالسكون هناك «٩٫٨١»
                    (z + GRAVITY).toDouble(),
                    lux.toDouble(),
                )
            } catch (error: Throwable) {
                Log.e(TAG, "تعثّر الحسّ الجسدي", error)
            }
            handler.postDelayed(this, if (down) TOUCH_MS else IDLE_MS)
        }
    }

    /** يُنادى من خيط الواجهة لكلّ حدث لمس على الصفحة. لا يستهلكه: الصفحةُ تتلقّاه كما هو. */
    fun touch(event: MotionEvent, view: View) {
        val handler = bodyHandler ?: return
        when (event.actionMasked) {
            MotionEvent.ACTION_DOWN -> {
                fingerDown = true
                touchStartedAt = event.downTime
                follow(event, view)
                poke(handler)
            }
            MotionEvent.ACTION_MOVE -> follow(event, view)
            MotionEvent.ACTION_UP, MotionEvent.ACTION_CANCEL -> {
                fingerDown = false
                poke(handler)
            }
        }
    }

    private fun follow(event: MotionEvent, view: View) {
        touchX = (event.x / max(1, view.width)).coerceIn(0f, 1f)
        touchY = (event.y / max(1, view.height)).coerceIn(0f, 1f)
        touchForce = event.pressure.coerceIn(0f, 1f)
    }

    /** نبضةٌ الآن لا بعد ربع ثانية — ثم تعود النبضةُ إلى إيقاعها. */
    private fun poke(handler: Handler) {
        handler.removeCallbacks(tick)
        handler.post(tick)
    }

    private companion object {
        const val TAG = "zubair"
        const val EAR = "ear"
        const val BODY = "body"

        /** ١٦ كيلوهرتز أحاديّ: ما تتوقّعه `transduce_audio` وما تحتمله الكلمةُ المنطوقة. */
        const val RATE = 16_000

        /** ٢٠٤٨ عيّنة = ١٢٨ ملّي ثانية: أكبر نافذةٍ تقرؤها `transduce_audio` (`_floor_pow2(min(n, 2048))`). */
        const val CHUNK = 2048
        const val JOIN_MS = 400L

        const val IDLE_MS = 250L
        const val TOUCH_MS = 100L

        /** م/ث² — دون هذا ارتجافُ يدٍ لا حركة. */
        const val DEAD_ZONE = 1.5f
        const val GRAVITY = 9.81f
        const val GRAVITY_SMOOTHING = 0.9f

        /** يقول لبايثون «لا مستقبلَ ضوء» (`lux < 0`). */
        const val NO_LIGHT = -1f
    }
}
