package com.zubair.voice

import android.app.DownloadManager
import android.content.Context
import android.net.ConnectivityManager
import android.net.NetworkCapabilities
import android.net.Uri
import com.google.ai.edge.litertlm.Backend
import com.google.ai.edge.litertlm.Contents
import com.google.ai.edge.litertlm.ConversationConfig
import com.google.ai.edge.litertlm.Engine
import com.google.ai.edge.litertlm.EngineConfig
import com.google.ai.edge.litertlm.Message
import com.google.ai.edge.litertlm.SamplerConfig
import com.google.ai.edge.litertlm.ThinkingConfig
import org.json.JSONArray
import org.json.JSONObject
import java.io.File
import java.io.RandomAccessFile
import java.net.HttpURLConnection
import java.net.URL
import java.security.MessageDigest
import java.util.concurrent.Executors
import java.util.concurrent.ScheduledFuture
import java.util.concurrent.TimeUnit
import java.util.concurrent.atomic.AtomicBoolean
import kotlin.concurrent.thread

/**
 * ————— لسانُ زبير: نموذجٌ لغويٌّ على الجوال يصوغ ما قرّره دماغُه —————
 *
 * طلبُ الأب (2026-09-30): أن يتكلّم زبير بنموذجٍ لغويٍّ كامل لا بقواعد مكتوبة باليد، **على الجوال بلا إنترنت**،
 * و**لسانُه فقط**: دماغُه يقرّر المعنى (بروكا وجدول الملكية)، والنموذجُ يصوغه، وبايثون يفحص الصياغةَ قبل أن
 * تُقال ويرجع إلى كلام بروكا إن زاد النموذجُ أو نقص (`zubair/brain/core/voice.py`). فهذا الملفُّ لا يعرف شيئاً
 * عن زبير: يولّد نصّاً من تعليماتٍ وأمثلةٍ ورسالة، لا أكثر.
 *
 * والنموذج **Gemma 4 E2B** (رخصة Apache-2.0، غير مقيّد) بصيغة LiteRT-LM، ويُشغَّل بمحرّك Google نفسه
 * (`litertlm-android`). اختير بالقياس لا بالظنّ على ٧٠ جواباً حقيقياً من زبير (أداة القياس في `voice.py`): ٦٤ صياغةً
 * مرّت بفحص المعنى، مقابل ٣٢ من ٣٨ لـQwen3-1.7B الذي كان يكرّر المسودّة أو يختلق. وGemma3-1B مقيّدٌ بتسجيل دخول.
 *
 * **الملفُّ ٢٫٦ غيغابايت فلا يدخل الـAPK** (ولا يتّسع له إصدارٌ على GitHub: حدُّه ٢ غيغابايت)، فيُنزَّل مرّةً واحدة
 * من Hugging Face **بضغطة الأب** إلى مجلّد التطبيق — كـ`corpus.db` سواءً، ويمكن وضعُه هناك بـ`adb push` بدل
 * التنزيل. والمراجعةُ مُثبَتة (`MODEL_REVISION`) والحجمُ مُتحقَّق منه (`MODEL_BYTES`) قبل أيّ استعمال.
 */
object LocalSpeaker {

    private const val TAG = "zubair-voice"

    /** اسمُ الملف في مجلّد التطبيق: `Android/data/com.basil.zubair/files/voice/` */
    const val MODEL_NAME = "gemma-4-E2B-it.litertlm"
    private const val MODEL_DIR = "voice"

    /** المراجعةُ المُثبَتة على Hugging Face — لا «main» المتحرّكة: ما قِيس هو ما يُنزَّل بعينه */
    private const val MODEL_REVISION = "b3ca0d2f076785a8f4b2219ddbd2bdb99954eae1"
    private const val MODEL_URL =
        "https://huggingface.co/litert-community/gemma-4-E2B-it-litert-lm/resolve/$MODEL_REVISION/$MODEL_NAME"

    /** حجمُه بالبايت كما في تلك المراجعة. ملفٌّ بغير هذا الحجم ناقصٌ أو غيرُه، فلا يُحمَّل. */
    const val MODEL_BYTES = 2_588_147_712L

    /** أقصى الرموز في المحادثة الواحدة: تعليماتٌ وأمثلةٌ ورسالةٌ وجوابٌ قصير */
    private const val MAX_TOKENS = 1024

    private var appContext: Context? = null

    /**
     * المحرّكُ بعد أن يستيقظ. و`available()` تقرؤه **بلا قفل**: تُسأل قبل كلّ جواب، ولو انتظرت قفلَ `generate`
     * لحُبس الجوابُ التالي خلف صياغةٍ سابقةٍ تأخّرت — وهي التي تركها بايثون ومضى (`TIMEOUT_S`).
     */
    @Volatile
    private var engine: Engine? = null

    @Volatile
    private var backend: String = "لم يُهيَّأ بعد"

    @Volatile
    private var failure: String = ""

    private val warming = AtomicBoolean(false)

    /** قفلُ التوليد وحده: محادثةٌ واحدة في المحرّك كلَّ مرّة، وحذفُه لا يقع في وسط صياغة */
    private val generating = Any()

    // ————— ينام لسانُه حين تغيب الشاشة، ويستيقظ حين تعود (2026-10-18) —————
    //
    // قِيس على جوال الأب (2026-10-18): والمحرّكُ قائمٌ ذاكرةُ التطبيق ٢٫٠٧–٢٫٣٣ غيغابايت (منها رسومياتٌ ١٫٣٧) من ١١٫٤،
    // وسجلُّ الخروج فيه ٧ قتلٍ LOW_MEMORY في ٤٤ ساعة وMARS KILL (خدمةٌ أمامية، RSS ١٫٤ غيغابايت) — وكلُّ قتلٍ يمحو
    // الحوار المعروض. واللسانُ لا يصوغ إلا ما يُعرَض على الشاشة (المبادراتُ لا تمرّ به)، فلا عملَ له والشاشةُ غائبة،
    // و`LifeService` تُبقي العمليةَ حيّةً وتُقلعها بلا نشاطٍ أصلاً (`Brain.boot`) — فكان النموذجُ يُحمَّل كاملاً والشاشةُ
    // مطفأة. فصار: **لا يُهيَّأ إلا والشاشةُ أمام الأب** (`shown`)، و**يُطفأ إن غابت `RELEASE_AFTER_MS`** (`hidden`)
    // أو فور أن يقول النظامُ إن العمليةَ صارت في الخلفية (`trimmed`). وثمنُه إيقاظٌ عند العودة: ٣٫٩ ثانيةً قِيست
    // عند الإقلاع وخبّاءُ برامج الرسومي في `cacheDir` قائم — وبايثون ينتظره في أوّل جوابٍ بعدها (`voice.speaker_awake`).

    /**
     * كم تبقى الشاشةُ غائبةً قبل أن يُطفأ المحرّك. ليس صفراً: نظرةٌ إلى رسالةٍ في تطبيقٍ آخر ثم عودةٌ لا تستحقّ
     * إيقاظاً من جديد. وليس دقائق: قتلُ الذاكرة يأتي حين يُفتَح تطبيقٌ ثقيلٌ بعده، والمحرّكُ قائمٌ إلى أن يُطفأ.
     */
    const val RELEASE_AFTER_MS = 30_000L

    /** الشاشةُ غائبة؟ يولد «نعم»: العمليةُ قد تُقلعها الخدمةُ بلا نشاط، والنشاطُ يقول «حاضرة» في `onStart`. */
    @Volatile
    private var hidden = true

    /** قفلُ ما بين الإيقاظ والإطفاء: من يقرّر نشرَ المحرّك أو إطفاءه يقرأ `hidden` وهو ممسوك */
    private val lifecycle = Any()

    /** إطفاءٌ مؤجَّل ينتظر أن تمضي `RELEASE_AFTER_MS` — يُلغى إن عادت الشاشة قبلها */
    private var pendingRelease: ScheduledFuture<*>? = null

    /** خيطُ الإطفاء: لا يقع على خيط الواجهة، فإطفاءٌ ينتظر صياغةً جارية (`generating`) لا يحبس الشاشة */
    private val sleeper = Executors.newSingleThreadScheduledExecutor { task ->
        Thread(task, "zubair-voice-sleep").apply { isDaemon = true }
    }

    /** كم أخذ آخرُ إيقاظ بالمللي ثانية (0 قبل أوّل إيقاظ)، وكم مرّةً نام في هذه العملية — للقياس، يُعرَضان في حاله */
    @Volatile
    private var lastWakeMs = 0L

    @Volatile
    private var sleeps = 0

    /**
     * معرّفُ تنزيلٍ جارٍ في مدير التنزيلات، أو -1. **يُحفَظ لا يُمسَك في الذاكرة وحدها**: التنزيلُ يعيش بعد إغلاق
     * التطبيق، ولو نُسي معرّفُه لظنّ الإقلاعُ التالي الملفَّ الناقصَ عطباً فحذفه وبدأ من جديد تحت يد المدير.
     */
    private const val PREFS = "zubair-voice"
    private const val PREF_DOWNLOAD = "download-id"
    private var downloadId: Long
        get() = appContext?.getSharedPreferences(PREFS, Context.MODE_PRIVATE)?.getLong(PREF_DOWNLOAD, -1L) ?: -1L
        set(value) {
            appContext?.getSharedPreferences(PREFS, Context.MODE_PRIVATE)?.edit()?.putLong(PREF_DOWNLOAD, value)?.apply()
        }

    /**
     * أيجوز للتنزيل الجاري أن يمرّ على باقة الجوال؟ مدير التنزيلات لا يُسأل عن هذا بعد الطلب، فيُحفَظ معه.
     * وتنزيلٌ بدأ قبل أن يُحفَظ هذا (نسخةٌ قديمة كانت على Wi-Fi افتراضاً) يُعدّ على Wi-Fi وحده.
     */
    private const val PREF_METERED = "download-metered"
    private var downloadMetered: Boolean
        get() = appContext?.getSharedPreferences(PREFS, Context.MODE_PRIVATE)?.getBoolean(PREF_METERED, false) ?: false
        set(value) {
            appContext?.getSharedPreferences(PREFS, Context.MODE_PRIVATE)?.edit()?.putBoolean(PREF_METERED, value)?.apply()
        }

    @JvmStatic
    fun init(context: Context) {
        appContext = context.applicationContext
        // إن كان النموذجُ موضوعاً أصلاً يُهيَّأ في الخلفية من الإقلاع: تهيئتُه ثوانٍ، ولا يجوز أن ينتظرها أوّلُ جوابٍ.
        // **والشاشةُ أمام الأب وحدها** — إقلاعُ `LifeService` بلا نشاطٍ لا يوقظه (`hidden` يولد «نعم»)، و`shown` يوقظه.
        if (!hidden && modelReady()) warmUp()
    }

    /**
     * الشاشةُ أمام الأب (`MainActivity.onStart`): يُلغى إطفاءٌ مؤجَّل، ويستيقظ لسانُه إن كان نائماً ونموذجُه موضوعاً.
     * والإيقاظُ في خيطٍ جانبي فلا ينتظره شيء — وأوّلُ جوابٍ بعده ينتظره بايثون مدّةً محدودة.
     */
    @JvmStatic
    fun shown() {
        synchronized(lifecycle) {
            hidden = false
            pendingRelease?.cancel(false)
            pendingRelease = null
        }
        if (modelReady()) warmUp()
    }

    /** غابت الشاشة (`MainActivity.onStop`): يُطفأ المحرّك بعد `afterMs` إن لم تعد قبلها. */
    @JvmStatic
    fun hidden(afterMs: Long) {
        synchronized(lifecycle) {
            hidden = true
            pendingRelease?.cancel(false)
            pendingRelease = sleeper.schedule({ sleepIfHidden("غابت الشاشةُ ${afterMs / 1000} ثانية") }, afterMs, TimeUnit.MILLISECONDS)
        }
    }

    /**
     * يقول النظامُ إن العمليةَ صارت في الخلفية (`onTrimMemory`، `TRIM_MEMORY_BACKGROUND` فما فوق): ما يُعاد بناؤه
     * يُطلَق الآن لا بعد المهلة. لا أثرَ له والشاشةُ حاضرة — النظامُ لا يقوله إلا وهي غائبة، وإن قاله فلا يُطفأ لسانٌ يُعرَض.
     */
    @JvmStatic
    fun trimmed() {
        synchronized(lifecycle) {
            if (!hidden) return
            pendingRelease?.cancel(false)
            pendingRelease = sleeper.schedule({ sleepIfHidden("طلب النظامُ ذاكرةً والتطبيقُ في الخلفية") }, 0, TimeUnit.MILLISECONDS)
        }
    }

    /** يُطفئ المحرّك إن بقيت الشاشةُ غائبة — على خيط `sleeper` وحده. صياغةٌ جارية تُتمّ أوّلاً (`generating`). */
    private fun sleepIfHidden(why: String) {
        // قفلُ التوليد أوّلاً ثم قفلُ الإيقاظ لحظةً: انتظارُ صياغةٍ جارية لا يُمسك `lifecycle`، فعودةُ الشاشة في أثنائه
        // (`shown` على خيط الواجهة) لا تنتظرها. ولا أحدَ يأخذ القفلين بالترتيب المعاكس.
        val slept = synchronized(generating) {
            synchronized(lifecycle) {
                // حان الإطفاءُ فلا إطفاءَ ينتظر بعده — وإيقاظٌ يتمّ بعد هذا وهي غائبة يعرف بهذا أنه يُطفأ فوراً
                pendingRelease = null
                if (!hidden) return
                val was = engine ?: return
                engine = null
                was
            }
        }
        // الإغلاقُ خارج القفلين: يأخذ وقتاً (يُطلق ذاكرة الرسومي)، ولا أحدَ يصل المحرّكَ بعد أن صار `null`
        try {
            slept.close()
        } catch (error: Throwable) {
            android.util.Log.w(TAG, "تعثّر إطفاءُ لسانه: ${error.message}")
        }
        sleeps += 1
        android.util.Log.i(TAG, "نام لسانُه: $why (المرّة $sleeps في هذه العملية)")
    }

    /** أيستيقظ الآن (محرّكٌ يُهيَّأ والشاشةُ حاضرة)؟ — بايثون ينتظره ما دام «نعم»، وإلا قال ما كتبه بروكا. */
    @JvmStatic
    fun waking(): Boolean = warming.get() && !hidden

    private fun modelFile(): File? {
        val context = appContext ?: return null
        val dir = context.getExternalFilesDir(MODEL_DIR) ?: return null
        return File(dir, MODEL_NAME)
    }

    private fun modelReady(): Boolean {
        val file = modelFile() ?: return false
        return file.isFile && file.length() == MODEL_BYTES && !downloading() && !resuming()
    }

    /** أيولّد الآن؟ لا يُقال «نعم» إلا ومحرّكُه مهيّأٌ فعلاً — والتهيئةُ تبدأ هنا إن لم تكن بدأت. */
    @JvmStatic
    fun available(): Boolean {
        if (engine != null) return true
        if (modelReady()) warmUp()
        return false
    }

    /** أموضوعٌ ملفُّه (ولو لم يُهيَّأ بعد)؟ — يفرّق به بايثون بين «لا لسان» و«يستيقظ لسانه» */
    @JvmStatic
    fun present(): Boolean = modelReady()

    private fun warmUp() {
        // وتهيئةٌ تعذّرت لا تُعاد في كلّ سؤالٍ عن حاله (كلَّ خمس ثوانٍ من البطاقة): تُعاد بعد تنزيلٍ أو حذفٍ فقط
        if (engine != null || failure.isNotEmpty()) return
        // ولا يُهيَّأ والشاشةُ غائبة: لا يصوغ إلا ما يُعرَض، والمحرّكُ أكثرُ من ٢ غيغابايت (انظر `RELEASE_AFTER_MS`)
        if (hidden) return
        val path = modelFile()?.absolutePath ?: return
        val cache = appContext?.cacheDir?.absolutePath
        if (!warming.compareAndSet(false, true)) return
        thread(name = "zubair-voice-init", isDaemon = true) {
            val started = android.os.SystemClock.elapsedRealtime()
            try {
                // الرسوميُّ أوّلاً (Adreno): قاسته Google على S26 Ultra ٠٫٣ ثانية لأوّل رمز و٥٢ رمزاً في الثانية،
                // والمعالجُ العادي ١٫٨ و٤٧ بذاكرةٍ أكبر — ويُجرَّب إن رفض الرسوميّ.
                val ready = try {
                    Engine(EngineConfig(modelPath = path, backend = Backend.GPU(), maxNumTokens = MAX_TOKENS, cacheDir = cache))
                        .also {
                            it.initialize()
                            backend = "الرسومي (GPU)"
                        }
                } catch (error: Throwable) {
                    android.util.Log.w(TAG, "رفض الرسوميُّ النموذج: ${error.message} — يُجرَّب المعالج العادي")
                    Engine(EngineConfig(modelPath = path, backend = Backend.CPU(), maxNumTokens = MAX_TOKENS, cacheDir = cache))
                        .also {
                            it.initialize()
                            backend = "المعالج العادي (GPU رفض)"
                        }
                }
                lastWakeMs = android.os.SystemClock.elapsedRealtime() - started
                synchronized(lifecycle) {
                    engine = ready
                    // غابت الشاشةُ وهو يستيقظ، ومهلةُ إطفائه حانت قبل أن يتمّ: لم يكن ما يُطفأ حينها، فيُطفأ الآن.
                    // (ومهلةٌ لم تحِن بعدُ تُطفئه هي حين تحين.)
                    if (hidden && pendingRelease == null) {
                        pendingRelease = sleeper.schedule({ sleepIfHidden("غابت الشاشةُ وهو يستيقظ") }, 0, TimeUnit.MILLISECONDS)
                    }
                }
                failure = ""
                android.util.Log.i(TAG, "تهيّأ لسانُه على $backend في $lastWakeMs مث")
            } catch (error: Throwable) {
                failure = error.message ?: error.toString()
                backend = "تعذّرت التهيئة"
                android.util.Log.e(TAG, "تعذّرت تهيئة لسانه", error)
            } finally {
                warming.set(false)
            }
        }
    }

    /**
     * يولّد جواباً واحداً: التعليماتُ رسالةُ نظام، والأمثلةُ أزواجُ (رسالة ← جواب) بصيغة JSON `[[q, a], …]`،
     * ثم الرسالةُ الحالية. **حتميٌّ** (topK=1): الصياغةُ نفسُها للمسودّة نفسِها، فيُقاس ما يُشحَن.
     */
    @JvmStatic
    fun generate(system: String, examplesJson: String, prompt: String, maxTokens: Int): String = synchronized(generating) {
        val ready = engine ?: throw IllegalStateException("لسانُه لم يستيقظ بعد")
        val initial = ArrayList<Message>()
        val shots = JSONArray(examplesJson)
        for (i in 0 until shots.length()) {
            val pair = shots.getJSONArray(i)
            initial.add(Message.user(pair.getString(0)))
            initial.add(Message.model(pair.getString(1)))
        }
        val config = ConversationConfig(
            systemInstruction = Contents.of(system),
            initialMessages = initial,
            samplerConfig = SamplerConfig(topK = 1, topP = 1.0, temperature = 0.0, seed = 0),
            maxOutputToken = maxTokens,
            thinkingConfig = ThinkingConfig(enableThinking = false),
        )
        ready.createConversation(config).use { conversation ->
            val reply = conversation.sendMessage(prompt)
            reply.contents.contents.joinToString("") { part ->
                if (part is com.google.ai.edge.litertlm.Content.Text) part.text else ""
            }
        }
    }

    @JvmStatic
    fun details(): String = "Gemma 4 E2B على $backend" + if (failure.isNotEmpty()) " — $failure" else ""

    // ————— التنزيل: بضغطة الأب وحدها —————

    /** حالُ التنزيل الجاري في مدير التنزيلات (`STATUS_*`)، أو null إن لم يكن تنزيل */
    private fun downloadStatus(): Int? {
        val context = appContext ?: return null
        if (downloadId < 0) return null
        val manager = context.getSystemService(Context.DOWNLOAD_SERVICE) as DownloadManager
        manager.query(DownloadManager.Query().setFilterById(downloadId)).use { cursor ->
            if (!cursor.moveToFirst()) return null
            return cursor.getInt(cursor.getColumnIndexOrThrow(DownloadManager.COLUMN_STATUS))
        }
    }

    private fun downloading(): Boolean = when (downloadStatus()) {
        DownloadManager.STATUS_RUNNING, DownloadManager.STATUS_PENDING, DownloadManager.STATUS_PAUSED -> true
        else -> false
    }

    /** تنزيلٌ لا يجوز له إلا Wi-Fi وهو واقف (ينتظر شبكةً) — هو ما يُنقَل إلى الباقة إن طلب الأب */
    private fun waitingForWifi(): Boolean {
        val status = downloadStatus()
        return !downloadMetered && (status == DownloadManager.STATUS_PENDING || status == DownloadManager.STATUS_PAUSED)
    }

    /** ما كتبه مديرُ التنزيلات من الملف حتى الآن — لا طولُ الملف: المديرُ يحجزه بحجمه الكامل من أوّل التنزيل */
    private fun managerBytes(): Long {
        val context = appContext ?: return 0L
        if (downloadId < 0) return 0L
        val manager = context.getSystemService(Context.DOWNLOAD_SERVICE) as DownloadManager
        manager.query(DownloadManager.Query().setFilterById(downloadId)).use { cursor ->
            if (!cursor.moveToFirst()) return 0L
            return cursor.getLong(cursor.getColumnIndexOrThrow(DownloadManager.COLUMN_BYTES_DOWNLOADED_SO_FAR))
        }
    }

    /**
     * يبدأ تنزيل النموذج بمدير تنزيلات أندرويد: يستأنف إن انقطع، ويُظهر إشعاره، ولا يحتاج التطبيقَ مفتوحاً.
     * **على Wi-Fi أو باقة الجوال** (طلبُ الأب 2026-10-08: «خلّي التحميل على البيانات الجوال») — وكان على Wi-Fi وحده،
     * والتجوالُ خارج بلده لا يُستعمَل أبداً. وتنزيلٌ قديمٌ واقفٌ ينتظر Wi-Fi **يُكمَل على الباقة من حيث وقف**
     * (`resumeOnCellular`)، ولا يُعاد من أوّله إلا إن لم يكن نزل منه شيء. ويعيد نصّاً يُقال للأب.
     */
    @JvmStatic
    @Synchronized
    fun download(allowCellular: Boolean): String {
        val context = appContext ?: return "لا سياقَ للتطبيق"
        if (modelReady()) return "لسانُه موجودٌ أصلاً"
        if (resuming()) return "التنزيلُ جارٍ"
        val manager = context.getSystemService(Context.DOWNLOAD_SERVICE) as DownloadManager
        var moved = false
        if (allowCellular && waitingForWifi()) {
            // ما نزل منه لا يُلغى أبداً قبل أن يُنسَخ: إن تعذّر الإكمالُ بقي طلبُ المدير كما هو ينتظر Wi-Fi
            if (managerBytes() > 0) return resumeOnCellular()
            manager.remove(downloadId)
            downloadId = -1
            moved = true
        }
        // إكمالٌ وقف (انقطعت الشبكة أو أُغلق التطبيق): يُكمَل من حيث حُفظ، بضغطة الأب كأوّله
        if (allowCellular && resumeFrom >= 0 && partFile()?.isFile == true) {
            startResume()
            return "يكمل التنزيلَ من ${percent(resumeFrom)}٪ — بقي ${(MODEL_BYTES - resumeFrom) / 1_000_000} ميغابايت"
        }
        if (downloading()) return "التنزيلُ جارٍ"
        val target = modelFile() ?: return "لا مجلّدَ للتطبيق على الذاكرة"
        if (target.exists()) target.delete()
        partFile()?.delete()
        resumeFrom = -1
        failure = ""
        val request = DownloadManager.Request(Uri.parse(MODEL_URL))
            .setTitle("لسانُ زبير")
            .setDescription("Gemma 4 E2B — ٢٫٦ غيغابايت، مرّةً واحدة")
            .setNotificationVisibility(DownloadManager.Request.VISIBILITY_VISIBLE)
            .setDestinationInExternalFilesDir(context, MODEL_DIR, MODEL_NAME)
            .setAllowedOverMetered(allowCellular)
            .setAllowedOverRoaming(false)
        downloadId = manager.enqueue(request)
        downloadMetered = allowCellular
        return when {
            moved -> "نقلتُ التنزيلَ إلى باقة الجوال — بدأ من أوّله"
            allowCellular -> "بدأ التنزيل — على Wi-Fi أو باقة الجوال"
            else -> "بدأ التنزيل — على Wi-Fi وحده"
        }
    }

    // ————— إكمالُ تنزيلٍ واقفٍ على باقة الجوال: من حيث وقف، لا من أوّله —————
    //
    // مديرُ التنزيلات لا يغيّر شبكةَ طلبٍ قائم، وإلغاؤه يحذف ما نُزّل. وقِيس على جوال الأب (2026-10-08): تنزيلٌ بلغ
    // ٨٢٫٩٪ ثم وقف ينتظر Wi-Fi — فإلغاؤه كان يرمي ٢٫١ غيغابايت ويأخذ من باقته ٢٫٦ بدل ٠٫٤٤. فيُنقَل ملفُّه جانباً
    // (`.part`) قبل الإلغاء، ويُكمَل بطلب HTTP بمدى (`Range`) من حيث بلغ المدير، ثم تُقارَن بصمةُ الملف كلِّه
    // بـ`MODEL_SHA256` قبل أن يأخذ اسمَه ويُستعمَل. والمديرُ يحجز الملفَّ بحجمه الكامل من أوّل التنزيل (قِيس:
    // ٢٥٨٨١٤٧٧١٢ بايتاً عند ٨٢٫٩٪)، فطولُ الملف ليس تقدّمَه: التقدّمُ يُحفَظ في `PREF_RESUME` بعد كلّ `sync`.
    // والإكمالُ يعيش ما عاش التطبيق: إن أُغلق وقف، وضغطةٌ أخرى تكمله من آخر ما حُفظ. ولا يبدأ وحده عند الإقلاع.

    /** بصمةُ SHA-256 للملف في تلك المراجعة (`lfs.oid` في واجهة Hugging Face) — يُقارَن بها ما أُكمل بيدنا */
    private const val MODEL_SHA256 = "181938105e0eefd105961417e8da75903eacda102c4fce9ce90f50b97139a63c"
    private const val PREF_RESUME = "resume-from"

    /** كلَّ كم بايتاً يُثبَّت ما كُتب على القرص ويُحفَظ موضعُه */
    private const val SYNC_EVERY = 16L * 1024 * 1024

    /** من أين يُكمَل: آخرُ موضعٍ ثُبّت على القرص، أو -1 إن لم يكن إكمال */
    private var resumeFrom: Long
        get() = appContext?.getSharedPreferences(PREFS, Context.MODE_PRIVATE)?.getLong(PREF_RESUME, -1L) ?: -1L
        set(value) {
            appContext?.getSharedPreferences(PREFS, Context.MODE_PRIVATE)?.edit()?.putLong(PREF_RESUME, value)?.apply()
        }

    @Volatile
    private var resumeThread: Thread? = null

    /** موضعُه الحيّ — للبطاقة وحدها */
    @Volatile
    private var resumeAt: Long = -1L

    @Volatile
    private var resumeCancel = false

    /** لماذا وقف الإكمالُ آخرَ مرّة — يُقال للأب كما هو */
    @Volatile
    private var resumeError: String = ""

    private fun partFile(): File? = modelFile()?.let { File(it.parentFile, it.name + ".part") }

    private fun resuming(): Boolean = resumeThread?.isAlive == true

    private fun percent(bytes: Long): String = String.format(java.util.Locale.ROOT, "%.1f", bytes * 100.0 / MODEL_BYTES)

    /**
     * ينقل تنزيلاً واقفاً ينتظر Wi-Fi إلى إكمالٍ على الباقة. **يُنسَخ ما نزل منه إلى `.part` أوّلاً، ولا يُلغى طلبُ
     * المدير إلا بعد أن يتمّ النسخ**: الإلغاءُ يحذف ملفَّ المدير، ونقلُه بدل نسخه لا يُؤمَن — فهرسُ الوسائط قد يتبع
     * الملفَّ المنقول فيحذفه الإلغاءُ في مكانه الجديد. فإن تعذّر شيءٌ قبل الإلغاء بقي الطلبُ كما كان ينتظر Wi-Fi.
     */
    private fun resumeOnCellular(): String {
        val done = managerBytes()
        val target = modelFile() ?: return "لا مجلّدَ للتطبيق على الذاكرة"
        val part = partFile() ?: return "لا مجلّدَ للتطبيق على الذاكرة"
        if (done >= MODEL_BYTES || !target.isFile) return "التنزيلُ جارٍ"
        if (part.exists() && !part.delete()) return "تعذّر حذفُ ملفٍّ ناقصٍ قديم — ما نزل منه باقٍ وينتظر Wi-Fi"
        if ((target.parentFile?.usableSpace ?: 0L) < done + 64L * 1024 * 1024) {
            return "لا مساحةَ لنسخ ما نزل منه (${done / 1_000_000} ميغابايت) — باقٍ وينتظر Wi-Fi"
        }
        resumeFrom = -1
        startResume(takeover = done)
        return "يكمل التنزيلَ على باقة الجوال من ${percent(done)}٪ — بقي ${(MODEL_BYTES - done) / 1_000_000} ميغابايت"
    }

    /** `takeover` موضعُ المدير حين يُنسَخ ما نزل منه أوّلاً، أو -1 لإكمالٍ من `.part` قائم */
    private fun startResume(takeover: Long = -1L) {
        resumeCancel = false
        resumeError = ""
        failure = ""
        resumeAt = if (takeover >= 0) takeover else resumeFrom
        resumeThread = thread(name = "zubair-voice-resume", isDaemon = true) { runResume(takeover) }
    }

    /** ينسخ أوّلَ `count` بايتاً من ملفّ المدير إلى `.part` ويثبّتها، ثم يلغي طلبَ المدير */
    private fun takeOver(count: Long, part: File) {
        val source = modelFile() ?: error("لا مجلّدَ للتطبيق")
        RandomAccessFile(part, "rw").use { out ->
            source.inputStream().use { input ->
                val buffer = ByteArray(1 shl 20)
                var left = count
                while (left > 0) {
                    if (resumeCancel) error("أُلغي")
                    val n = input.read(buffer, 0, minOf(buffer.size.toLong(), left).toInt())
                    check(n > 0) { "ملفُّ المدير أقصرُ ممّا قال" }
                    out.write(buffer, 0, n)
                    left -= n
                }
            }
            out.fd.sync()
        }
        check(part.length() == count) { "لم يُنسَخ ما نزل كاملاً" }
        resumeFrom = count
        val context = appContext ?: error("لا سياقَ للتطبيق")
        (context.getSystemService(Context.DOWNLOAD_SERVICE) as DownloadManager).remove(downloadId)
        downloadId = -1
    }

    private fun runResume(takeover: Long) {
        val part = partFile() ?: return
        var connection: HttpURLConnection? = null
        try {
            if (takeover >= 0) takeOver(takeover, part)
            var pos = resumeFrom
            check(pos in 0 until MODEL_BYTES && part.length() >= pos) { "لا موضعَ يُكمَل منه" }
            notRoaming()
            val open = openRange(pos)
            connection = open
            val code = open.responseCode
            val range = open.getHeaderField("Content-Range") ?: ""
            // لا يُكتب حرفٌ إلا إن أعطى الخادمُ ما بعد الموضع بعينه من الملف نفسِه — وإلا لُصق ملفٌّ بغيره
            check(code == HttpURLConnection.HTTP_PARTIAL && range.startsWith("bytes $pos-") && range.endsWith("/$MODEL_BYTES")) {
                "لم يُعطِ الخادمُ ما بعد ${percent(pos)}٪ ($code ${range.ifEmpty { "بلا مدى" }})"
            }
            RandomAccessFile(part, "rw").use { out ->
                out.seek(pos)
                open.inputStream.use { input ->
                    val buffer = ByteArray(1 shl 20)
                    var unsynced = 0L
                    while (pos < MODEL_BYTES) {
                        if (resumeCancel) return
                        val n = input.read(buffer)
                        if (n < 0) break
                        out.write(buffer, 0, n)
                        pos += n
                        resumeAt = pos
                        unsynced += n
                        if (unsynced >= SYNC_EVERY) {
                            out.fd.sync()
                            resumeFrom = pos
                            unsynced = 0
                        }
                    }
                    out.fd.sync()
                    resumeFrom = pos
                }
            }
            check(pos == MODEL_BYTES) { "انقطع عند ${percent(pos)}٪ — اضغط ليكمل من هناك" }
            if (sha256(part) != MODEL_SHA256) {
                part.delete()
                resumeFrom = -1
                error("بصمةُ الملف لا تطابق النموذج — حُذف، فنزّله من جديد")
            }
            val target = modelFile() ?: error("لا مجلّدَ للتطبيق")
            if (target.exists()) target.delete()
            check(part.renameTo(target)) { "تعذّر نقلُ الملف إلى اسمه" }
            resumeFrom = -1
            android.util.Log.i(TAG, "اكتمل لسانُه على باقة الجوال وطابقت بصمتُه")
            warmUp()
        } catch (error: Throwable) {
            resumeError = error.message ?: error.toString()
            android.util.Log.w(TAG, "وقف إكمالُ التنزيل: $resumeError")
        } finally {
            connection?.disconnect()
        }
    }

    /** التجوالُ خارج بلده لا يُستعمَل أبداً — كما في طلب مدير التنزيلات (`setAllowedOverRoaming(false)`) */
    private fun notRoaming() {
        val manager = appContext?.getSystemService(ConnectivityManager::class.java) ?: return
        val caps = manager.getNetworkCapabilities(manager.activeNetwork) ?: error("لا شبكة الآن")
        check(caps.hasCapability(NetworkCapabilities.NET_CAPABILITY_INTERNET)) { "لا إنترنت الآن" }
        check(caps.hasCapability(NetworkCapabilities.NET_CAPABILITY_NOT_ROAMING)) { "في التجوال — لا يُنزَّل خارج بلدك" }
    }

    /** طلبٌ بمدى من الموضع، ويتبع التحويلَ بيده: Hugging Face يحوّل إلى خادم التوزيع، والمدى يُعاد في كلّ قفزة */
    private fun openRange(from: Long): HttpURLConnection {
        var url = URL(MODEL_URL)
        repeat(8) {
            val connection = url.openConnection() as HttpURLConnection
            connection.instanceFollowRedirects = false
            connection.connectTimeout = 20_000
            connection.readTimeout = 60_000
            connection.setRequestProperty("Range", "bytes=$from-")
            val code = connection.responseCode
            if (code !in 300..399) return connection
            val location = connection.getHeaderField("Location") ?: error("تحويلٌ بلا عنوان")
            connection.disconnect()
            url = URL(url, location)
        }
        error("تحويلاتٌ كثيرة")
    }

    private fun sha256(file: File): String {
        val digest = MessageDigest.getInstance("SHA-256")
        file.inputStream().use { input ->
            val buffer = ByteArray(1 shl 20)
            while (true) {
                if (resumeCancel) error("أُلغي")
                val n = input.read(buffer)
                if (n < 0) break
                digest.update(buffer, 0, n)
            }
        }
        return digest.digest().joinToString("") { "%02x".format(it) }
    }

    /** حالُ لسانه نصَّ JSON: موجودٌ؟ مهيّأ؟ يُنزَّل وكم بلغ؟ وأين يعمل — يعرضه تبويب «دماغه» بلا تجميل. */
    @JvmStatic
    fun status(): String {
        val out = JSONObject()
        val file = modelFile()
        out.put("bytes", file?.takeIf { it.isFile }?.length() ?: 0L)
        out.put("expected", MODEL_BYTES)
        out.put("ready", engine != null)
        out.put("warming", warming.get())
        out.put("present", modelReady())
        // نائمٌ لأن الشاشةَ غائبة (لا عطب) — وكم أخذ آخرُ إيقاظ، وكم مرّةً نام في هذه العملية
        out.put("hidden", hidden)
        out.put("wakeMs", lastWakeMs)
        out.put("sleeps", sleeps)
        out.put("details", details())
        out.put("path", file?.absolutePath ?: "")
        out.put("waitingWifi", waitingForWifi())
        val context = appContext
        if (context != null && downloadId >= 0) {
            val manager = context.getSystemService(Context.DOWNLOAD_SERVICE) as DownloadManager
            manager.query(DownloadManager.Query().setFilterById(downloadId)).use { cursor ->
                if (cursor.moveToFirst()) {
                    val done = cursor.getLong(cursor.getColumnIndexOrThrow(DownloadManager.COLUMN_BYTES_DOWNLOADED_SO_FAR))
                    val status = cursor.getInt(cursor.getColumnIndexOrThrow(DownloadManager.COLUMN_STATUS))
                    out.put("downloaded", done)
                    out.put(
                        "download",
                        when (status) {
                            DownloadManager.STATUS_RUNNING -> "running"
                            DownloadManager.STATUS_PENDING -> "pending"
                            DownloadManager.STATUS_PAUSED -> "paused"
                            DownloadManager.STATUS_SUCCESSFUL -> "done"
                            else -> "failed"
                        },
                    )
                }
            }
        }
        // الإكمالُ على الباقة: يجري، أو وقف ويُكمَل بضغطة (ولماذا وقف)
        if (resuming()) {
            out.put("download", "running")
            out.put("downloaded", resumeAt)
        } else if (resumeFrom >= 0 && partFile()?.isFile == true) {
            out.put("download", "paused")
            out.put("downloaded", resumeFrom)
            out.put("stalled", resumeError.ifEmpty { "وقف قبل أن يكتمل" })
        } else if (resumeError.isNotEmpty()) {
            // تعذّر قبل أن يُلغى طلبُ المدير (النسخ مثلاً): الطلبُ باقٍ ينتظر Wi-Fi، ويُقال لماذا لم يُكمَل
            out.put("lastError", resumeError)
        }
        if (engine == null && modelReady()) warmUp()
        return out.toString()
    }

    /** يحذف النموذج ويُطفئ محرّكه — لسانُه يعود بروكا وحده، والدماغُ لا يتغيّر فيه شيء. */
    @JvmStatic
    @Synchronized
    fun remove(): Boolean {
        synchronized(generating) {
            engine?.close()
            engine = null
        }
        backend = "لم يُهيَّأ بعد"
        failure = ""
        val context = appContext
        if (context != null && downloadId >= 0) {
            (context.getSystemService(Context.DOWNLOAD_SERVICE) as DownloadManager).remove(downloadId)
            downloadId = -1
        }
        // وإكمالٌ جارٍ يقف عند أوّل قطعة، وما نزل منه يُحذف
        resumeCancel = true
        resumeFrom = -1
        resumeError = ""
        val part = partFile()?.let { !it.exists() || it.delete() } ?: true
        return part && (modelFile()?.let { !it.exists() || it.delete() } ?: false)
    }
}
