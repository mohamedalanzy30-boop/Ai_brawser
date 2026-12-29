package com.aib.browser

import android.app.Activity
import android.content.Context
import android.os.Handler
import android.os.Looper
import android.widget.CheckBox
import android.widget.LinearLayout
import android.widget.Toast
import com.aib.media.DeviceProfiles
import com.aib.media.ModelGuard
import com.aib.media.PackCatalog
import com.aib.media.PackInstaller
import com.aib.media.Packs

/**
 * The browser's side of media-engine's device profile, heat governor modes and NPU packs: start-up, one settings
 * section, and the WebGPU report from the page engine. Kept out of MainActivity (and out of the UI harness, which
 * has no ONNX Runtime: stand-in in tools/ui-harness/stubs).
 */
object MediaGlue {
    /** Player mode (prefs "enhance"): 0 أفضل جودة (default), 1 متوازن, 2 توفير = com.aib.media.Governor.Mode. */
    const val PREF_MODE = "srMode"
    /**
     * Player output (prefs "enhance"): true = 10-bit window surface + deband/dither shaders where the phone supports it, else the 8-bit output of before; read at every
     * surfaceCreated. OFF by default until it has run on a phone (nobody has seen it work yet, and a driver crash is not something code can catch).
     */
    const val PREF_OUT10 = "out10"
    const val OUT10_DEFAULT = false
    /** Set while a 10-bit attempt runs, cleared when it ended well: still set at the next start = the process died in it (OutputFormat.guard). */
    const val PREF_OUT10_TRY = "out10Try"
    /** The 10-bit output was switched off after such an attempt; the setting's switch turns it on again. */
    const val PREF_OUT10_OFF = "out10Off"
    /** A model's 8-bit output turned into pixels by the GPU (plan 2.1; on by default, checked at every film start), false = by the CPU as before. */
    const val PREF_OUT_GPU = "outGpu"
    private val modeLabels = arrayOf("أفضل جودة", "متوازن", "توفير")
    @Volatile private var started = false
    private val ui = Handler(Looper.getMainLooper())

    /** App start: this build's NPU pack list, old packs removed, device profile measured if the app or system changed. */
    fun init(ctx: Context) {
        if (started) return
        started = true
        Packs.configure(BuildConfig.NPU_PACKS, BuildConfig.NPU_PACK_URL)
        val app = ctx.applicationContext
        Thread {
            // a model that killed the app is stopped now, so Settings say so before the next film (which asks again: ModelGuard)
            try { for (f in ModelGuard.check(app)) ActionLog.problem(ActionLog.Kind.FALLBACK, "رفع الدقة بالمعالج العصبي", "$STOPPED_WHY\n$f") }
            catch (e: Throwable) { android.util.Log.w("AIB", "[player] stopped models: $e") }
            try { Packs.cleanStale(app); DeviceProfiles.current(app) } catch (e: Throwable) { android.util.Log.w("AIB", "[player] device profile: $e") }
        }.start()
    }
    const val STOPPED_WHY = "أُغلق التطبيق بعطل في كود أصلي والنموذج العصبي يعمل. أُوقف هذا النموذج حتى التحديث القادم، والفيلم يعمل بتحسين كرت الشاشة (الإعدادات > المعالج العصبي لإعادته)"

    /** The page engine asked WebView for a WebGPU adapter. */
    private val webGpuSent = java.util.concurrent.atomic.AtomicBoolean()
    /** Once per process: every frame of every page can call this through the bridge, so one answer is kept and the rest dropped. */
    fun webGpu(ctx: Context, ok: Boolean) { if (!webGpuSent.compareAndSet(false, true)) return; val app = ctx.applicationContext; Thread { try { DeviceProfiles.setWebGpu(app, ok) } catch (e: Throwable) { android.util.Log.w("AIB", "[AIB] WebGPU answer not kept: $e") } }.start() }

    /** Data saver: the saved device profile measured 360p neural SR within the 24 fps budget (DeviceProfile.realtime). */
    fun realtime360(ctx: Context): Boolean = try { DeviceProfiles.current(ctx).realtime(640, 360) } catch (e: Throwable) { false }

    /** The device profile as saved (chip, NPU version, measured model times), for the phone report. */
    fun profileText(ctx: Context): String = try { DeviceProfiles.current(ctx).encode().trimEnd() + ModelGuard.stopped(ctx).joinToString("") { "\nstopped after a crash: $it" } } catch (e: Throwable) { "device profile: $e" }

    /** The player's filters without AI as the person set them ([VideoFx]). */
    fun filters(p: android.content.SharedPreferences): com.aib.media.Filters {
        fun on(i: Int) = VideoFx.has(p, i)
        return com.aib.media.Filters(chroma = on(0), deband = on(1), deinterlace = on(2), deflicker = on(3), local = on(4), dehaze = on(5), grain = on(6), fusion = on(7), smooth = on(8), steady = on(9))
    }

    /** Settings: player mode + «المعالج العصبي» (device profile, NPU pack in builds made with -Ppacks=true). */
    fun settings(a: Activity, col: LinearLayout) {
        val prefs = a.getSharedPreferences("enhance", Context.MODE_PRIVATE)
        Ui.Group(a, col, "وضع المعالج العصبي في المشغّل",
            "أفضل جودة: العصبي دائماً، وينتقل لتحسين GPU فقط إذا سخن الجوال كثيراً. متوازن: ينتقل لتحسين GPU عند أول سخونة أو مع توفير الطاقة. توفير: تحسين GPU فقط.")
            .segmented(modeLabels, prefs.getInt(PREF_MODE, 0).coerceIn(0, 2)) { i -> prefs.edit().putInt(PREF_MODE, i).apply() }
        Ui.Group(a, col, "ألوان المشغّل",
            "تجريبي، مطفأ افتراضياً: يُخرج الفيديو بدقة 10bit ويُنعّم التدرّجات اللونية (سماء مظلمة، تلاشي) بدل الأشرطة، في مسار GPU ومسار المعالج العصبي. لا يضيف تفاصيل ولا حدّة. يعود تلقائياً إلى 8bit إن لم يدعمه الجوال، ويطفئ نفسه إن أغلق التطبيق أثناء تشغيله. يسري من الفيلم القادم.")
            .toggle("ألوان 10bit بلا أشرطة", prefs.getBoolean(PREF_OUT10, OUT10_DEFAULT) && !prefs.getBoolean(PREF_OUT10_OFF, false)) { prefs.edit().putBoolean(PREF_OUT10, it).putBoolean(PREF_OUT10_OFF, false).putBoolean(PREF_OUT10_TRY, false).apply() }
        Ui.Group(a, col, "تحويل ناتج المعالج العصبي",
            "كرت الشاشة يحوّل ناتج النموذج إلى صورة بدل المعالج، فلا يحوّل المعالج 11 مليون رقم في كل إطار. الصورة نفسها: يُفحص التحويل عند فتح كل فيلم، ويعود للمعالج وحده إن لم يطابق. أطفئه للمقارنة فقط. يسري من الفيلم القادم.")
            .toggle("التحويل على كرت الشاشة", prefs.getBoolean(PREF_OUT_GPU, true)) { prefs.edit().putBoolean(PREF_OUT_GPU, it).apply() }
        val prof = DeviceProfiles.current(a)
        Ui.Group(a, col, "المعالج العصبي").apply {
            link("قدرات الجهاز", if (prof.npu) "NPU V${prof.htp}" else "بدون NPU") { showProfile(a) }
            if (ModelGuard.stopped(a).isNotEmpty()) link("نموذج موقوف بعد عطل", "إعادته") { showStopped(a) }
            // only phones with a known NPU are ever offered a pack; everything works without it (GPU path)
            if (Packs.enabled && prof.npu) Packs.forHtp(prof.htp)?.let { p -> link(packName(p), packStatus(a, p)) { showPack(a, p) } }
        }
    }

    private fun mb(b: Long) = "%.0f MB".format(java.util.Locale.US, b / 1048576.0)

    private fun showProfile(a: Activity) {
        Ui.Alert(a).setTitle("قدرات الجهاز").setMessage(DeviceProfiles.current(a).summary())
            .setNegativeButton("إعادة قياس العصبي") { _, _ -> DeviceProfiles.resetNeural(a); Toast.makeText(a, "سيُقاس كل حجم من جديد عند تشغيل فيلم", Toast.LENGTH_SHORT).show() }
            .setPositiveButton("تم", null).show()
    }

    /** The models [ModelGuard] stopped, and the way to try them again. */
    private fun showStopped(a: Activity) {
        Ui.Alert(a).setTitle("نموذج موقوف بعد عطل").setMessage("أُغلق التطبيق بعطل في كود أصلي وهذا النموذج يعمل، فأُوقف حتى التحديث القادم للتطبيق، والأفلام تعمل بتحسين كرت الشاشة:\n" +
                ModelGuard.stopped(a).joinToString("\n") + "\n\nإن أعدته وتكرر العطل فسيُوقف من جديد.")
            .setNegativeButton("إعادته") { _, _ -> ModelGuard.allow(a); Toast.makeText(a, "سيعمل النموذج من الفيلم القادم", Toast.LENGTH_SHORT).show() }
            .setPositiveButton("تم", null).show()
    }

    /* ---------------- NPU pack download (asks first, Wi-Fi only unless allowed, resumable, SHA-256 checked) ---------------- */
    @Volatile private var job: Thread? = null
    @Volatile private var done = 0L
    @Volatile private var cancel = false
    @Volatile private var lastError: String? = null

    private fun packStatus(a: Activity, p: PackCatalog.Pack) = when {
        Packs.installed(a, p.htp) != null -> "مثبتة"
        job != null -> "${done * 100 / p.size}٪"
        else -> mb(p.size)
    }

    /** The lean build's pack (libraries + models) or the normal build's model pack (the video model at bigger sizes, plan 3.6). */
    private fun packName(p: PackCatalog.Pack) = if (p.modelsOnly) "نماذج إضافية للمعالج العصبي" else "حزمة المعالج العصبي"

    private fun metered(a: Context) = try { (a.getSystemService(Context.CONNECTIVITY_SERVICE) as android.net.ConnectivityManager).isActiveNetworkMetered } catch (e: Exception) { true }

    private fun showPack(a: Activity, p: PackCatalog.Pack) {
        val b = Ui.Alert(a).setTitle(if (p.modelsOnly) packName(p) else "حزمة المعالج العصبي V${p.htp}")
        when {
            Packs.installed(a, p.htp) != null -> b.setMessage("مثبتة (${mb(p.size)}). " +
                    if (p.modelsOnly) "المشغّل يرفع بها دقة الفيديو الأكبر من 360p على المعالج العصبي." else "المشغّل يرفع الدقة بها على المعالج العصبي.")
                .setNegativeButton("حذف") { _, _ -> Packs.remove(a, p.htp)
                    Toast.makeText(a, if (p.modelsOnly) "حُذفت النماذج الإضافية: 360p يبقى على المعالج العصبي وما فوقه بتحسين GPU" else "حُذفت الحزمة، المشغّل يستخدم تحسين GPU", Toast.LENGTH_SHORT).show() }
                .setPositiveButton("تم", null).show()
            job != null -> {
                val d = b.setMessage("جارٍ التحميل…").setNegativeButton("إيقاف") { _, _ -> cancel = true }.setPositiveButton("إخفاء", null).show()
                val tick = object : Runnable { override fun run() { if (!d.isShowing) return; d.setMessage(if (job != null) "جارٍ التحميل ${mb(done)} من ${mb(p.size)}" else lastError ?: "اكتمل"); ui.postDelayed(this, 500) } }
                ui.post(tick)
            }
            else -> {
                val box = CheckBox(a).apply { text = "السماح ببيانات الجوال"; isChecked = false }
                val wrap = LinearLayout(a).apply { setPadding(Ui.dp(a, 20), 0, Ui.dp(a, 20), 0); addView(box) }
                val part = Packs.partFile(a, p).length()
                b.setMessage("ملف واحد ${mb(p.size)} من صفحة إصدارات المشروع على GitHub: " +
                    (if (p.modelsOnly) "نماذج رفع دقة للفيديو الأكبر من 360p (حتى 720p) على المعالج العصبي. " else "مكتبات المعالج العصبي لمعالج جوالك ونماذج رفع الدقة. ") +
                    "يُتحقق من بصمته (SHA-256) قبل الاستخدام. " +
                    (if (p.modelsOnly) "بدونه يبقى 360p على المعالج العصبي وما فوقه بتحسين GPU." else "بدونه يعمل المشغّل بتحسين GPU.") +
                    (if (part > 0) "\nيكمل من ${mb(part)}." else "") +
                    (lastError?.let { "\nآخر محاولة: $it" } ?: ""))
                    .setView(wrap)
                    .setNegativeButton("لاحقاً", null)
                    .setPositiveButton("تحميل") { _, _ ->
                        val stop = ProxyNet.appNote() // the download goes through the person's proxy (HTTP only), or not at all
                        if (stop != null) Toast.makeText(a, "التحميل متوقف: $stop", Toast.LENGTH_LONG).show()
                        else if (metered(a) && !box.isChecked) Toast.makeText(a, "اتصل بشبكة Wi-Fi أو فعّل «السماح ببيانات الجوال»", Toast.LENGTH_LONG).show()
                        else start(a.applicationContext, p, box.isChecked)
                    }.show()
            }
        }
    }

    private fun start(app: Context, p: PackCatalog.Pack, allowMobile: Boolean) {
        if (job != null) return
        cancel = false; lastError = null; done = Packs.partFile(app, p).length()
        Toast.makeText(app, if (p.modelsOnly) "بدأ تحميل النماذج الإضافية" else "بدأ تحميل حزمة المعالج العصبي", Toast.LENGTH_SHORT).show()
        job = Thread {
            val msg = try {
                val part = Packs.partFile(app, p).also { it.parentFile?.mkdirs() }
                var blocks = 0
                WebViewCookies.without { // the app's own download: no browsing cookies to github.com and its file store
                    PackInstaller.download(Packs.baseUrl + p.file, part, p, { n, _ -> done = n },
                        { cancel || (!allowMobile && ++blocks % 16 == 0 && metered(app)) }) // Wi-Fi lost: stop, the next try resumes
                }
                if (part.length() != p.size) "توقف التحميل عند ${mb(part.length())}، يكمل في المرة القادمة"
                else {
                    PackInstaller.extract(part, p.sha256, Packs.dir(app, p.htp))
                    part.delete()
                    if (p.modelsOnly) "ثُبّتت النماذج الإضافية، تعمل من الفيلم القادم" else "ثُبّتت حزمة المعالج العصبي، تعمل من الفيلم القادم"
                }
            } catch (e: Exception) { lastError = e.message?.take(120); "تعذّر تحميل الحزمة: ${e.message?.take(80)}" }
            job = null
            ui.post { Toast.makeText(app, msg, Toast.LENGTH_LONG).show() }
        }.apply { start() }
    }
}
