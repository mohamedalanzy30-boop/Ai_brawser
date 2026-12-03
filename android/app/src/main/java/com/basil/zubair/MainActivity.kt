package com.basil.zubair

import android.Manifest
import android.annotation.SuppressLint
import android.app.Activity
import android.content.ContentValues
import android.content.Intent
import android.content.pm.ApplicationInfo
import android.net.Uri
import android.os.Build
import android.os.Bundle
import android.os.Handler
import android.os.Looper
import android.os.PowerManager
import android.provider.MediaStore
import android.provider.Settings
import android.util.Base64
import android.util.Log
import android.view.ViewGroup
import android.webkit.JavascriptInterface
import android.webkit.ValueCallback
import android.webkit.WebChromeClient
import android.webkit.WebResourceRequest
import android.webkit.WebResourceResponse
import android.webkit.WebView
import android.webkit.WebViewClient
import android.widget.FrameLayout
import android.widget.Toast
import androidx.activity.ComponentActivity
import androidx.activity.result.contract.ActivityResultContracts
import androidx.core.view.ViewCompat
import androidx.core.view.WindowInsetsCompat
import com.chaquo.python.PyObject
import com.chaquo.python.Python
import com.zubair.voice.LocalSpeaker
import java.io.ByteArrayInputStream
import java.util.concurrent.Executors

/**
 * ————— زبير على الجهاز —————
 *
 * لا شيء من دماغ زبير هنا. هذا النشاط يفعل أربعة أشياء لا خامس:
 *
 *   ١) يُقلع مفسّر بايثون (Chaquopy) إن لم يكن مُقلَعاً.
 *   ٢) يستدعي `zubair.android_boot.start()` فيستيقظ الدماغ في خيطٍ خلفي.
 *   ٣) يعترض كلَّ طلبٍ من WebView ويمرّره إلى بايثون **في العملية نفسها**.
 *   ٤) يحفظ نسخة الدماغ إلى «التنزيلات» حين يطلبها الأب.
 *
 * والمنطق كلُّه — الدماغ والواجهة — في بايثون. وهذا مقصود: منطقٌ يُكتب في
 * موضعين يفترق الموضعان مع الوقت.
 *
 * ————— ولا خادمَ ولا منفذ —————
 *
 * كان هنا خادم uvicorn على `127.0.0.1`، فسقط التطبيق على الجوال:
 * أندرويد يمنع إنشاء **المقبس نفسه** من تطبيقٍ بلا إذن إنترنت، ولا يفرّق بين
 * المضيف المحلّي وغيره. فسقط الخادم وبقي التطبيق — والعلّة مشروحة في
 * `zubair/android_boot.py`. وأثرُه هنا: لا شيء يستمع، ولا استطلاعَ منفذ، ولا
 * تطبيقٌ آخر على الجهاز يستطيع أن يبلغ دماغ زبير.
 */
class MainActivity : ComponentActivity() {

    private lateinit var web: WebView
    private lateinit var brain: PyObject

    /** خيطٌ واحد لنداءات الصفحة: الحلقةُ في بايثون واحدة أصلاً، فلا يُكسَب بالتوازي شيء. */
    private val errand = Executors.newSingleThreadExecutor()

    /** لا يُهمّنا جوابها: إن رُفض الإذن تعمل الخدمةُ الأمامية بلا إشعارٍ ظاهر
        لا بلا خدمة — انظر LifeService.kt. */
    private val notificationPermission =
        registerForActivityResult(ActivityResultContracts.RequestPermission()) { }

    /** أذنُ الميكروفون: لا يُطلَب عند الإقلاع بل حين يضغط الأبُ «يسمع» — انظر `Senses.kt`. */
    private lateinit var senses: Senses

    private val microphonePermission =
        registerForActivityResult(ActivityResultContracts.RequestPermission()) { granted ->
            if (granted) senses.set("ear", true) else senses.microphoneRefused()
            pushSenses()
        }

    /**
     * ————— «استعِد نسخة» و«اقرأ PDF»: يحتاجان مُنتقي ملفٍّ حقيقياً —————
     *
     * `<input type="file">` في الصفحة (`app.ts:wire`) ينادي `.click()` فيثير
     * حدثاً تستقبله WebView وحدها — لا يفتح شيئاً بذاته. المتصفّح العادي يملك
     * مُنتقياً مبنياً فيه؛ WebView المضمَّنة تحتاج `WebChromeClient
     * .onShowFileChooser` صراحةً وإلا كان النقر على الزرّ **بلا أثرٍ ولا
     * خطأ** — لا شيء يظهر في السجلّ، ولا في الشاشة. وهذا بعينه ما وقع: كان
     * غائباً كلّياً، فالزرّ يعمل في جافاسكربت ولا يصل المستخدم أبداً.
     */
    private var filePathCallback: ValueCallback<Array<Uri>>? = null

    private val fileChooser =
        registerForActivityResult(ActivityResultContracts.StartActivityForResult()) { result ->
            val callback = filePathCallback
            filePathCallback = null
            val data = result.data
            val uris = when {
                result.resultCode != Activity.RESULT_OK -> null
                data?.clipData != null -> Array(data.clipData!!.itemCount) { i ->
                    data.clipData!!.getItemAt(i).uri
                }
                data?.data != null -> arrayOf(data.data!!)
                else -> null
            }
            callback?.onReceiveValue(uris)
        }

    // `ClickableViewAccessibility`: مستمعُ اللمس هنا يقرأ ولا يستهلك (يعيد `false`)، فلا
    // يُعطَّل بذلك نقرٌ ولا وصول.
    @SuppressLint("SetJavaScriptEnabled", "ClickableViewAccessibility")
    override fun onCreate(savedInstanceState: Bundle?) {
        super.onCreate(savedInstanceState)

        if (Build.VERSION.SDK_INT >= Build.VERSION_CODES.TIRAMISU) {
            notificationPermission.launch(Manifest.permission.POST_NOTIFICATIONS)
        }
        // الإقلاعُ كلُّه في موضعٍ واحد يمرّ منه النشاطُ و`LifeService` كلاهما (الجسور، ومسارُ الـDSP، وبايثون،
        // و`android_boot.start()`) — فلا يُقلَع مرّتين ولا يفترق الإعداد. انظر `Brain.kt`.
        brain = Brain.boot(this)
        // قياسُ المعالج العصبيّ مقابل المعالج على هذا الجهاز — **بعلامةٍ لا افتراضاً**: يُنشأ الملف بـ
        // `adb shell run-as com.basil.zubair touch cache/bench-npu`، فيُقاس ويُكتب الناتجُ في logcat (`zubair-bench`).
        if (java.io.File(cacheDir, "bench-npu").exists()) {
            Thread {
                val text = Python.getInstance().getModule("zubair.tools.accel_bench").callAttr("run").toString()
                text.lines().forEach { android.util.Log.i("zubair-bench", it) }
            }.start()
        }
        // قياسُ عتبتَي التضمين الدلاليّ (SEMANTIC_THRESHOLD وSYNONYM_THRESHOLD) على هذا الجهاز — نفس نمط
        // `bench-npu` أعلاه بعينه: `adb shell run-as com.basil.zubair touch cache/bench-embed`، فيُقاس ويُكتب
        // الناتجُ في logcat (`zubair-embed-bench`).
        if (java.io.File(cacheDir, "bench-embed").exists()) {
            Thread {
                val text = Python.getInstance().getModule("zubair.tools.embed_bench").callAttr("run").toString()
                text.lines().forEach { android.util.Log.i("zubair-embed-bench", it) }
            }.start()
        }
        // أذنُه وجلدُه: مطفأتان حتى يفتحهما الأب، ولا تعملان إلا والتطبيق أمامه
        senses = Senses(applicationContext, brain)

        // تنقيحٌ من الحاسوب عبر `chrome://inspect` — **لبناء التنقيح وحده**.
        // وبه قِيست علّةُ الكيبورد قياساً بدل أن تُخمَّن: منفذُ التخطيط ٨٩١
        // والمرئيُّ ٤٨٥ بإزاحة ٤٠٧. والشرطُ لازم: تركُه مفتوحاً في الإصدار
        // يعني أن أيَّ من يبلغ `adb` يقرأ صفحة الأب ويكتب فيها.
        if ((applicationInfo.flags and ApplicationInfo.FLAG_DEBUGGABLE) != 0) {
            WebView.setWebContentsDebuggingEnabled(true)
        }

        web = WebView(this).apply {
            layoutParams = ViewGroup.LayoutParams(
                ViewGroup.LayoutParams.MATCH_PARENT,
                ViewGroup.LayoutParams.MATCH_PARENT,
            )
            // الواجهة تُصاغ في بايثون، وجافاسكربت جسرٌ لا منطق — لكنها لازمة:
            // كلُّ نداءٍ إلى الدماغ يمرّ بها.
            settings.javaScriptEnabled = true
            settings.domStorageEnabled = true
            // ولا وصول إلى ملفات الجهاز من الصفحة: كلُّ ما تحتاجه يأتي من الجسر.
            settings.allowFileAccess = false
            settings.allowContentAccess = false
            webViewClient = BrainClient()
            webChromeClient = object : WebChromeClient() {
                override fun onShowFileChooser(
                    view: WebView,
                    callback: ValueCallback<Array<Uri>>,
                    params: FileChooserParams,
                ): Boolean {
                    filePathCallback?.onReceiveValue(null)
                    filePathCallback = callback
                    return try {
                        fileChooser.launch(params.createIntent())
                        true
                    } catch (error: Throwable) {
                        // نحسم الـcallback بأنفسنا هنا بدل الاتّكال على "المعالجة
                        // الافتراضية" التي يعد بها `false` — بعض بنى WebView
                        // (سامسونج على هذا الجهاز تحديداً) لا تفي بهذا الوعد
                        // فيبقى إدخال الملفّ التالي معلَّقاً بصمت.
                        Log.e(TAG, "ما قدرت أفتح مُنتقي الملفّ", error)
                        filePathCallback = null
                        callback.onReceiveValue(null)
                        false
                    }
                }
            }
            addJavascriptInterface(Bridge(), "ZubairBridge")
            setDownloadListener { url, _, _, _, _ -> keep(url) }
            // يُقرأ اللمسُ ولا يُستهلَك: الصفحةُ تتلقّاه كما لو لم يكن هنا أحد
            setOnTouchListener { view, event ->
                senses.touch(event, view)
                false
            }
        }

        // ————— الكيبورد يقلّص الصفحة ولا يزيحها —————
        //
        // كانت النافذة **تُزاح** عند فتح الكيبورد لا تتقلّص، فيصعد كلُّ شيء
        // وتخرج الترويسة والحوار كلُّه من الشاشة، ولا يبقى للأب إلا شريطُ
        // الكتابة فوق فراغٍ أسود. قِيس على SM-S938B (أندرويد ١٦).
        //
        // والعلّة طرفان لا طرف: البيان كان بلا `windowSoftInputMode` (أُضيفت
        // `adjustResize`)، **وهي وحدها لا تكفي** — أندرويد ١٥ فما فوق يتجاهلها
        // للنوافذ الممتدّة من حافةٍ إلى حافة، وهدفُنا ٣٦. فنقرأ إزاحة الكيبورد
        // بأنفسنا ونحشو بها أسفلَ الغلاف، فتتقلّص WebView، فيتقلّص `100dvh` في
        // `.app`، ويعود التخطيط إلى نفسه.
        //
        // ————— والغلافُ لازمٌ لا زينة —————
        //
        // الحشو على WebView نفسها يقصّ محتواها ولا يُصغّر منفذَ العرض، فلا
        // يتغيّر `100dvh` وتبقى العلّة. فالحشو على أبٍ يحمل WebView، لأن تصغير
        // **حدود العرض** هو ما يقرؤه CSS.
        //
        // والحشو فرقٌ لا مجموع: أسفلُ الشاشة محسوبٌ أصلاً في CSS بـ
        // `env(safe-area-inset-bottom)`، فلو أضفنا ارتفاع الكيبورد كاملاً
        // لتضاعف الطرح وارتفع شريطُ الكتابة عن الكيبورد بمقدار شريط التنقّل.
        val shell = FrameLayout(this)
        shell.addView(web)
        ViewCompat.setOnApplyWindowInsetsListener(shell) { view, insets ->
            val ime = insets.getInsets(WindowInsetsCompat.Type.ime()).bottom
            val bars = insets.getInsets(WindowInsetsCompat.Type.systemBars()).bottom
            view.setPadding(0, 0, 0, (ime - bars).coerceAtLeast(0))
            insets
        }
        setContentView(shell)

        awaitBrain()
    }

    // ————— حياته على جوّالك: إعفاءُ البطارية بضغطته لا بالكود —————

    /** أمُعفًى التطبيقُ من تحسين البطارية؟ بلاه تقتل سامسونج `LifeService` ولا يُعيدها إلا نبضُ القلب. */
    private fun batteryExempt(): Boolean =
        getSystemService(PowerManager::class.java)?.isIgnoringBatteryOptimizations(packageName) == true

    /** يفتح حوارَ أندرويد للإعفاء — القرارُ للأب في الحوار، لا هنا. */
    private fun requestBatteryExemption() {
        if (batteryExempt()) {
            toast("التطبيق مُعفًى من تحسين البطارية أصلاً")
            return
        }
        try {
            startActivity(
                Intent(Settings.ACTION_REQUEST_IGNORE_BATTERY_OPTIMIZATIONS, Uri.parse("package:$packageName")),
            )
        } catch (error: Throwable) {
            Log.e(TAG, "ما قدرتُ أفتح حوار الإعفاء", error)
            toast("افتح الإعدادات ← البطارية ← التطبيقات التي لا تنام أبداً ← زبير")
        }
    }

    /**
     * لا تُعرَض الصفحة قبل أن يستيقظ الدماغ: أوّلُ استيراد يجرّ numpy ويبني
     * زبير من وراثته، وذاك ثوانٍ. وصفحةٌ تُعرَض قبله تخرج بلا محتوى، فيرى
     * الأب تطبيقاً معطوباً وهو سليم.
     */
    private fun awaitBrain() {
        val handler = Handler(Looper.getMainLooper())
        val deadline = System.currentTimeMillis() + BOOT_TIMEOUT_MS
        lateinit var poll: Runnable
        poll = Runnable {
            val trouble = brain.callAttr("failure").toString()
            when {
                brain.callAttr("is_ready").toBoolean() -> web.loadUrl("$ORIGIN/")
                trouble.isNotEmpty() -> show(trouble)
                System.currentTimeMillis() < deadline -> handler.postDelayed(poll, POLL_MS)
                else -> show("ما استيقظ خلال ${BOOT_TIMEOUT_MS / 1000} ثانية.")
            }
        }
        handler.post(poll)
    }

    /** علّةٌ تُقال بالعربية بدل شاشةٍ بيضاء لا تُفسِّر نفسها. */
    private fun show(reason: String) {
        val page = """
            <html dir="rtl"><body style="background:#0d1b1e;color:#e8e6e3;
            font-family:sans-serif;padding:2rem;text-align:center">
            <h2>زبير ما قدر يستيقظ</h2>
            <p style="opacity:.75;font-size:.9rem;direction:ltr;text-align:left;
            white-space:pre-wrap">${reason.replace("<", "&lt;")}</p>
            </body></html>
        """
        web.loadDataWithBaseURL(null, page, "text/html", "utf-8", null)
    }

    /**
     * ————— «نزّل دماغه» —————
     *
     * الرابط في القالب تنزيلٌ عادي، ولا شبكةَ خلفه — فيُجلَب الجسد من بايثون
     * ويُكتب إلى «التنزيلات» عبر MediaStore (ولا إذنَ تخزينٍ يلزم منذ أندرويد
     * ١٠). والاسم من ترويسة الاستجابة كي يبقى موضعُ تسميته في بايثون.
     */
    private fun keep(url: String) {
        errand.execute {
            try {
                val answer = ask("GET", url, "", ByteArray(0))
                val name = filename(answer.headers) ?: "zubair-brain.json"
                val values = ContentValues().apply {
                    put(MediaStore.Downloads.DISPLAY_NAME, name)
                    put(MediaStore.Downloads.MIME_TYPE, answer.mime)
                }
                val target = contentResolver.insert(
                    MediaStore.Downloads.EXTERNAL_CONTENT_URI, values,
                )
                if (target == null) {
                    toast("ما قدرت أفتح ملفاً في التنزيلات")
                    return@execute
                }
                contentResolver.openOutputStream(target)?.use { it.write(answer.body) }
                toast("انحفظ في التنزيلات: $name")
            } catch (error: Throwable) {
                Log.e(TAG, "تعثّر حفظ النسخة", error)
                toast("ما انحفظ: ${error.message}")
            }
        }
    }

    private fun toast(text: String) =
        runOnUiThread { Toast.makeText(this, text, Toast.LENGTH_LONG).show() }

    // لسانُه (نموذجٌ فوق ٢ غيغابايت) قائمٌ والشاشةُ أمام الأب وحدها: يستيقظ حين تظهر، ويُطفأ إن غابت نصفَ دقيقة أو
    // قال النظامُ إن العمليةَ صارت في الخلفية — قِيس أن بقاءه يجعل التطبيقَ أكبرَ ما على الجوال فيُقتَل (`LocalSpeaker.kt`).
    // `onStart`/`onStop` لا `onResume`/`onPause`: شريطُ الإشعارات وحوارُ إذنٍ يوقفان النشاطَ والشاشةُ ظاهرة.
    override fun onStart() {
        super.onStart()
        LocalSpeaker.shown()
    }

    override fun onStop() {
        LocalSpeaker.hidden(LocalSpeaker.RELEASE_AFTER_MS)
        super.onStop()
    }

    override fun onTrimMemory(level: Int) {
        super.onTrimMemory(level)
        if (level >= android.content.ComponentCallbacks2.TRIM_MEMORY_BACKGROUND) LocalSpeaker.trimmed()
    }

    // حاسّتاه تعملان والتطبيقُ أمام الأب فقط: تنطفئان حين يغادره أو تنطفئ الشاشة.
    override fun onResume() {
        super.onResume()
        senses.resume()
    }

    override fun onPause() {
        senses.pause()
        super.onPause()
    }

    /** يدفع حالةَ الحاسّتين إلى الصفحة: الإذنُ يجيء بعد الضغطة بحوار، فلا تُقرأ الحالُ عند الضغط. */
    private fun pushSenses() {
        val call = "window.__zubairSenses&&window.__zubairSenses(${senses.stateJson()})"
        runOnUiThread { web.evaluateJavascript(call, null) }
    }

    /** الصفحة تطلب تشغيلَ حاسّةٍ أو إطفاءها — على خيط الواجهة دائماً. */
    private fun setSense(name: String, on: Boolean) {
        if (name == "ear" && on && !senses.hasMicrophone()) {
            microphonePermission.launch(Manifest.permission.RECORD_AUDIO)
            return
        }
        senses.set(name, on)
        pushSenses()
    }

    override fun onDestroy() {
        senses.pause()
        // الجسر إلى المعالج العصبي يُطلَق مع النشاط — وهو خيطٌ في Kotlin لا في
        // بايثون، فلا يُطلقه موتُ المفسّر.
        com.zubair.npu.HexagonRecall.release()
        errand.shutdown()
        super.onDestroy()
    }

    // ————— الجسر: طلبٌ واحد إلى بايثون، وجوابٌ مفكوك —————

    private class Answer(
        val status: Int,
        val headers: Map<String, String>,
        val body: ByteArray,
    ) {
        val mime: String
            get() = (headers["content-type"] ?: "application/octet-stream").substringBefore(';').trim()

        val charset: String
            get() = (headers["content-type"] ?: "")
                .substringAfter("charset=", "utf-8").substringBefore(';').trim()
    }

    /** يُنفَّذ على خيطٍ خلفي دائماً — لا على خيط الواجهة. */
    private fun ask(method: String, url: String, contentType: String, body: ByteArray): Answer {
        val out = brain.callAttr("request", method, url, contentType, body).asList()
        val headers = mutableMapOf<String, String>()
        val raw = org.json.JSONObject(out[1].toString())
        for (key in raw.keys()) headers[key.lowercase()] = raw.getString(key)
        return Answer(out[0].toInt(), headers, out[2].toJava(ByteArray::class.java))
    }

    private fun filename(headers: Map<String, String>): String? {
        val disposition = headers["content-disposition"] ?: return null
        val marked = disposition.substringAfter("filename=", "").ifEmpty { return null }
        return marked.trim('"', ' ', ';').substringBefore(';').ifEmpty { null }
    }

    /**
     * كلُّ طلبٍ يمرّ من هنا: الصفحة، والأنماط، وapp.js. ولا شيء يخرج إلى
     * الشبكة من WebView أصلاً — ما ليس `zubair.local` يُمنع منعاً، ولا يُترَك
     * لِـ`null` كي يتولّاه المتصفّح.
     */
    private inner class BrainClient : WebViewClient() {

        override fun shouldInterceptRequest(
            view: WebView,
            request: WebResourceRequest,
        ): WebResourceResponse? {
            if (request.url.host != HOST) return blocked()
            return try {
                // ولا جسدَ هنا: `WebResourceRequest` لا تحمل جسد الطلب أصلاً.
                // ولهذا تمرّ نداءات POST بـ`Bridge` أدناه لا من هنا.
                val answer = ask(request.method, request.url.toString(), "", ByteArray(0))
                WebResourceResponse(
                    answer.mime,
                    answer.charset,
                    answer.status,
                    // ————— ASCII وحده هنا —————
                    // `WebResourceResponse` ترمي على أوّل محرفٍ غير لاتيني في
                    // عبارة الحال، وترميها في خيط WebView فتُسقط التطبيق كلَّه.
                    // فالعبارةُ إنجليزية، والعربيةُ في الجسد حيث تُقرأ.
                    reason(answer.status),
                    answer.headers - HOP_BY_HOP,
                    ByteArrayInputStream(answer.body),
                )
            } catch (error: Throwable) {
                Log.e(TAG, "تعثّر ${request.method} ${request.url}", error)
                fault(error)
            }
        }

        override fun shouldOverrideUrlLoading(
            view: WebView,
            request: WebResourceRequest,
        ): Boolean {
            // ————— دماغ زبير لا يخرج من الجهاز —————
            //
            // زبير يقرأ من ويكيبيديا حين يطلب الأب، وذاك نداءٌ من بايثون
            // بموضوعٍ وحده. أمّا الصفحة فلا تُوجَّه خارجاً بحال: صفحةٌ تخرج
            // تحمل معها ما في العنوان.
            return request.url.host != HOST
        }
    }

    /** جسرُ جافاسكربت: يستقبل الطلب برقمٍ، ويوقظ الوعد حين يعود الجواب. */
    private inner class Bridge {
        /** حالةُ حاسّتيه نصَّ JSON — به تُظهر الصفحةُ بطاقةَ «حواسّه» وتضبط أزرارها. */
        @JavascriptInterface
        fun sensesState(): String = senses.stateJson()

        @JavascriptInterface
        fun setSense(name: String, on: Boolean) {
            runOnUiThread { this@MainActivity.setSense(name, on) }
        }

        /** حالُ حياته على الجوال كما يعرفها Kotlin وحده: الخدمةُ والإعفاء — والباقي في بايثون (`/api/life/state`). */
        @JavascriptInterface
        fun lifeState(): String =
            """{"service":${LifeService.running},"exempt":${batteryExempt()}}"""

        /** «أعفِه من تحسين البطارية»: حوارُ أندرويد، بضغطة الأب. */
        @JavascriptInterface
        fun lifeAction(name: String) {
            runOnUiThread {
                if (name == "battery") requestBatteryExemption()
            }
        }

        @JavascriptInterface
        fun request(
            id: Int,
            method: String,
            url: String,
            contentType: String,
            bodyB64: String,
        ) {
            errand.execute {
                var status = 500
                var headers = "{}"
                var payload = ""
                try {
                    val body =
                        if (bodyB64.isEmpty()) ByteArray(0)
                        else Base64.decode(bodyB64, Base64.NO_WRAP)
                    val out = brain.callAttr("request", method, url, contentType, body).asList()
                    status = out[0].toInt()
                    headers = out[1].toString()
                    val raw = out[2].toJava(ByteArray::class.java)
                    // جوابٌ عاطلٌ يُقال سببُه في السجلّ: بدونه يرى الأب رقماً
                    // بلا علّة، ولا يُصلَح ما لا يُرى.
                    if (status >= 400) {
                        Log.e(TAG, "الحال $status على $url: ${String(raw).take(600)}")
                    }
                    payload = Base64.encodeToString(raw, Base64.NO_WRAP)
                } catch (error: Throwable) {
                    Log.e(TAG, "تعثّر $method $url", error)
                    headers = """{"content-type":"text/plain; charset=utf-8"}"""
                    payload = Base64.encodeToString(
                        (error.message ?: "عطب").toByteArray(), Base64.NO_WRAP,
                    )
                }
                // base64 لا يحمل إلا `A-Za-z0-9+/=`، فلا إفلاتَ يلزم داخل النصّ.
                val encoded = Base64.encodeToString(headers.toByteArray(), Base64.NO_WRAP)
                val call = "window.__zubairSettle($id,$status,'$encoded','$payload')"
                runOnUiThread { web.evaluateJavascript(call, null) }
            }
        }
    }

    private companion object {
        const val TAG = "zubair"
        const val HOST = "zubair.local"
        const val ORIGIN = "https://$HOST"
        const val POLL_MS = 100L
        const val BOOT_TIMEOUT_MS = 120_000L

        /** ترويساتٌ تصف نقلاً انتهى: تمريرُها مع جسدٍ حاضرٍ كاملاً يُوقع تعارضاً. */
        val HOP_BY_HOP = setOf("content-length", "content-encoding", "transfer-encoding")

        /** إنجليزيةٌ لا عربية: انظر التعليق عند `shouldInterceptRequest`. */
        fun reason(status: Int) = if (status == 200) "OK" else "Status $status"

        fun blocked() = WebResourceResponse(
            "text/plain", "utf-8", 403, "Forbidden",
            emptyMap(), ByteArrayInputStream("لا يخرج من الجهاز".toByteArray()),
        )

        fun fault(error: Throwable) = WebResourceResponse(
            "text/plain", "utf-8", 500, "Error",
            emptyMap(),
            ByteArrayInputStream(
                "${error.javaClass.simpleName}: ${error.message ?: "عطب مجهول"}".toByteArray(),
            ),
        )
    }
}
