package com.aib.browser

import android.app.Activity
import android.content.Context
import android.content.Intent
import android.graphics.Color
import android.graphics.drawable.GradientDrawable
import android.media.AudioManager
import android.net.Uri
import android.os.Build
import android.os.Bundle
import android.os.Handler
import android.os.Looper
import android.view.Gravity
import android.view.KeyEvent
import android.view.MotionEvent
import android.view.SurfaceHolder
import android.view.SurfaceView
import android.view.View
import android.view.WindowManager
import android.widget.FrameLayout
import android.widget.LinearLayout
import android.widget.SeekBar
import android.widget.TextView
import androidx.media3.common.C
import androidx.media3.common.Format
import androidx.media3.common.MediaItem
import androidx.media3.common.MimeTypes
import androidx.media3.common.PlaybackException
import androidx.media3.common.Player
import androidx.media3.common.Timeline
import androidx.media3.common.VideoSize
import androidx.media3.datasource.DefaultHttpDataSource
import androidx.media3.datasource.HttpDataSource
import androidx.media3.exoplayer.DefaultRenderersFactory
import androidx.media3.exoplayer.ExoPlayer
import androidx.media3.exoplayer.ForwardingRenderer
import androidx.media3.exoplayer.Renderer
import androidx.media3.exoplayer.RendererConfiguration
import androidx.media3.exoplayer.source.DefaultMediaSourceFactory
import androidx.media3.exoplayer.source.MediaSource
import androidx.media3.exoplayer.source.SampleStream
import androidx.media3.exoplayer.text.TextOutput
import androidx.media3.exoplayer.text.TextRenderer
import com.aib.media.SelfTestStats
import com.aib.media.SrPipeline

/**
 * Native movie player: hardware video decoding (MediaCodec via ExoPlayer) + neural 4x super-resolution
 * (Real-ESRGAN general x4v3) on the Snapdragon NPU through ONNX Runtime's QNN execution provider.
 * Frames that the NPU cannot finish in time are simply replaced by newer ones, so audio is never disturbed.
 */
// Media3's HTTP source / media source factory options used here are marked unstable (they may change between releases)
@androidx.annotation.OptIn(markerClass = [androidx.media3.common.util.UnstableApi::class])
class PlayerActivity : Activity() {
    companion object {
        val log = ArrayDeque<String>()
        const val EXTRA_SELFTEST = "selftest"
        const val EXTRA_DATA_SAVER = "dataSaver"
        /** false: enhancement is switched off for the film's site (or for all sites) in the browser; the AI button still turns it on */
        const val EXTRA_ENHANCE = "enhance"
        /** a film from a private tab: no «أكمل المشاهدة» entry, its address not in the exit report (PrivateTabs) */
        const val EXTRA_PRIVATE = "private"
        /** which launch this player is ([OpenPlayers.launch]); its result carries it back */
        const val EXTRA_LAUNCH = "launch"
        /** when the player finished (elapsedRealtime), in its result: see MainActivity.pausedAt */
        const val EXTRA_FINISHED_AT = "finishedAt"
        const val SELFTEST_CLIP = "asset:///selftest/clip360.mp4"
        const val SELFTEST_TAG = "AIBSelfTest"
        /** CI (debug builds, from MainActivity's aib_playtest): play [url] a few seconds, every log line also in logcat [PLAYTEST_TAG] */
        const val EXTRA_PLAYTEST = "playtest"
        /** with [EXTRA_PLAYTEST]: switch to the audio track in this language (as the «مسار الصوت» button does) */
        const val EXTRA_PLAYTEST_AUDIO = "playtestAudio"
        /** with [EXTRA_PLAYTEST] and a subtitle file in "subs": the subtitle timing in ms (as CC > «التوقيت» sets it), play to the end */
        const val EXTRA_PLAYTEST_SUBSHIFT = "playtestSubShift"
        const val PLAYTEST_TAG = "AIBPlayTest"
        /** CC > «التوقيت» goes at most this far either way */
        const val SUB_SHIFT_MAX_MS = 30_000
        @Volatile private var mirror: ((String) -> Unit)? = null
        fun addLog(s: String) { synchronized(log) { log.addLast(s); while (log.size > 60) log.removeFirst() }; ExitReport.note(s); problemOf(s); mirror?.invoke(s) }
        private val srSlowTest = Regex("SR (\\d+x\\d+) test run on (\\S+)(?: \\(\\S+\\))?: (\\d+)ms") // (NpuEnhancer names the model file in brackets)
        /** The player's own diagnostics that are real problems also go to the problems log (AI fallbacks, playback errors). */
        private fun problemOf(s: String) {
            val k = ActionLog.Kind.FALLBACK; val sr = "رفع الدقة بالمعالج العصبي"
            when {
                s.contains("SR init error") -> ActionLog.problem(k, sr, "تعذّر تشغيل المعالج العصبي، يعمل التحسين على كرت الشاشة\n$s")
                s.endsWith(" stopped: the app crashed in native code while it ran") -> ActionLog.problem(k, sr, MediaGlue.STOPPED_WHY + "\n$s")
                s.contains("NPU error while playing") -> ActionLog.problem(k, sr, "تعطّل المعالج العصبي أثناء الفيلم، أكمل التحسين على كرت الشاشة\n$s")
                s.contains(" did not finish in ") -> ActionLog.problem(k, sr, "المعالج العصبي لم يُنهِ اختبار السرعة، يعمل التحسين على كرت الشاشة\n$s")
                s.contains("too slow") -> ActionLog.problem(k, sr, "المعالج العصبي أبطأ من الفيلم، انتقل لحجم أصغر أو كرت الشاشة\n$s")
                s.startsWith("[player] SR ") && s.contains(" failed: ") -> ActionLog.problem(k, sr, "النموذج رُفض على هذا المسار، جُرّب البديل\n$s")
                s.contains("render error") -> ActionLog.problem(ActionLog.Kind.ERROR, "عرض الفيديو", s)
                s.startsWith("[player] error ") -> ActionLog.problem(ActionLog.Kind.FAIL, "تشغيل الفيديو", s)
                s.contains("sound mode failed") -> ActionLog.problem(ActionLog.Kind.FAIL, "وضع الصوت", s)
                else -> srSlowTest.find(s)?.let { m -> if (m.groupValues[3].toLong() > 55) ActionLog.problem(k, sr, "حجم ${m.groupValues[1]} أبطأ من 55ms للإطار على ${m.groupValues[2]}، لم يُستخدم\n$s") }
            }
        }
    }

    private lateinit var player: ExoPlayer
    private lateinit var surfaceView: SurfaceView
    private lateinit var status: TextView
    private lateinit var title: TextView
    private lateinit var seek: SeekBar
    private lateinit var time: TextView
    private lateinit var playBtn: TextView
    private lateinit var speedBtn: TextView
    private lateinit var aiBtn: TextView
    /** «فلاتر»: the picture filters without AI ([VideoFx]) */
    private lateinit var fxBtn: TextView
    private lateinit var controls: View
    private lateinit var toast: TextView
    /** the film stopped by an error: why, and the way on ([stopped]) */
    private lateinit var notice: LinearLayout
    private lateinit var noticeText: TextView
    /** the screen lock: while it is on, a touch only brings up «فتح القفل» ([lock]) */
    private lateinit var shield: FrameLayout
    private lateinit var unlockBtn: TextView
    private var locked = false
    private val ui = Handler(Looper.getMainLooper())
    private var renderer: SrPipeline? = null
    /** The film's own frame rate for the AI frame budget (every pipeline of this player shares it): fed from the decoder's frames on the playback thread. */
    private val filmRate = com.aib.media.SrPolicy.FilmRate()
    /** «أكمل المشاهدة» is also saved while the film plays ([Resume.Autosave]), not only on onPause/onDestroy, which a crash skips. */
    private val autosave = Resume.Autosave()
    /** Starts as the browser's «neural upscaling» setting; the AI button in the player still switches it per film. */
    @Volatile private var aiWanted = true
    private var page = ""
    private val startedAt = System.currentTimeMillis()
    private var retries = 0
    private var dragging = false
    private var everPlayed = false
    private var livePlaced = false
    private var failed = false
    private var autoQuality = true
    /** Data saver (✨ > توفير الباقة): the browser sets it only when DeviceProfile says 360p is enhanced in real time on this phone. */
    private val dataSaver by lazy { intent.getBooleanExtra(EXTRA_DATA_SAVER, false) }
    private val enhance by lazy { intent.getBooleanExtra(EXTRA_ENHANCE, true) }
    private val privateFilm by lazy { intent.getBooleanExtra(EXTRA_PRIVATE, false) }
    private lateinit var spinner: android.widget.ProgressBar
    private lateinit var directView: SurfaceView
    private var hdrDirect = false
    private lateinit var eqBtn: TextView
    private lateinit var qualityBtn: TextView
    private lateinit var ccBtn: TextView
    /** «مسار الصوت»: shown only when the film has two audio tracks or more (languages, or stereo and 5.1) */
    private lateinit var audioBtn: TextView
    private var playTest = false
    private var playTestAudio: String? = null
    /** CI: the subtitle timing test (no loop, every subtitle change in the log, until the film ends) */
    private var playTestSub = false
    private var playTestCue: String? = null
    private lateinit var subView: TextView
    private lateinit var subPictures: CuePictures
    /** CC > «التوقيت»: + shows the subtitles earlier, - later; this film only */
    private var subShiftMs = 0
    private val shiftedText = ArrayList<ShiftedText>()
    private var eq: android.media.audiofx.Equalizer? = null
    private var loud: android.media.audiofx.LoudnessEnhancer? = null

    private fun dp(v: Int) = (v * resources.displayMetrics.density).toInt()
    /** writing on a pane of glass; the pane is a still one (Ui.glass): nothing over a running film is drawn again for its look */
    private fun btn(t: String, view: TextView = TextView(this), f: () -> Unit) = view.apply {
        text = t; textSize = 15f; setTextColor(Ui.LABEL); gravity = Gravity.CENTER; typeface = Ui.MEDIUM
        minWidth = dp(48); minHeight = dp(48); setPadding(dp(11), 0, dp(11), 0)
        setOnClickListener { ActionLog.run("المشغّل: $text") { f() }; showControls() }; Ui.liquidPress(this)
    }
    /** ⏸ ▶ ⧉ 🔒 drawn as shapes, white like the rest (Android's own are orange tiles); the text stays what TalkBack and the tests read */
    private class ShapeButton(c: Context) : TextView(c) {
        private val ink = android.graphics.Paint(android.graphics.Paint.ANTI_ALIAS_FLAG).apply { color = Ui.LABEL; style = android.graphics.Paint.Style.FILL_AND_STROKE; strokeJoin = android.graphics.Paint.Join.ROUND }
        private val shape = android.graphics.Path()
        override fun onDraw(c: android.graphics.Canvas) {
            val u = resources.displayMetrics.density; val x = width / 2f; val y = height / 2f
            ink.strokeWidth = 2 * u; shape.rewind()
            fun box(l: Float, t: Float, r: Float, b: Float) = shape.addRect(x + l * u, y + t * u, x + r * u, y + b * u, android.graphics.Path.Direction.CW)
            when (text.toString()) {
                "▶" -> { shape.moveTo(x - 6 * u, y - 9 * u); shape.lineTo(x + 9 * u, y); shape.lineTo(x - 6 * u, y + 9 * u); shape.close() }
                "⧉" -> { box(1.5f, 0.5f, 6.5f, 4f); outline(c) { it.addRoundRect(x - 10 * u, y - 7.5f * u, x + 10 * u, y + 7.5f * u, 2.5f * u, 2.5f * u, android.graphics.Path.Direction.CW) } }
                "🔒" -> { box(-6f, -1f, 6f, 7f); outline(c) { it.moveTo(x - 4 * u, y - 2 * u); it.lineTo(x - 4 * u, y - 5 * u); it.arcTo(x - 4 * u, y - 9 * u, x + 4 * u, y - 1 * u, 180f, 180f, false); it.lineTo(x + 4 * u, y - 2 * u) } }
                else -> { box(-7f, -8f, -4f, 8f); box(4f, -8f, 7f, 8f) }
            }
            c.drawPath(shape, ink)
        }
        private fun outline(c: android.graphics.Canvas, draw: (android.graphics.Path) -> Unit) {
            val p = android.graphics.Path().also(draw); ink.style = android.graphics.Paint.Style.STROKE; c.drawPath(p, ink); ink.style = android.graphics.Paint.Style.FILL_AND_STROKE
        }
    }
    /** the status line's latest words; written on the view only while the buttons are up (the pipeline says them twice a second) */
    private var said = ""
    /** why a film is silent: its own line, or the pipeline's next words would replace it half a second later */
    private var soundNote = ""
    private fun say(s: String) { said = s; if (controls.visibility == View.VISIBLE) showStatus() }
    private fun showStatus() {
        val line = listOf(soundNote, said).filter { it.isNotEmpty() }.joinToString("\n")
        setIfNew(status, line); status.visibility = if (line.isEmpty()) View.GONE else View.VISIBLE; glow(com.aib.media.SrPolicy.neural(said))
    }
    /** the AI button in the logo's colours only while a model draws the film */
    private fun glow(on: Boolean) {
        if (on == (aiBtn.background != null)) return
        aiBtn.background = if (on) android.graphics.drawable.InsetDrawable(GradientDrawable(GradientDrawable.Orientation.LEFT_RIGHT, Ui.BRAND_LIGHT).apply { cornerRadius = dp(18).toFloat() }, dp(2), dp(6), dp(2), dp(6)) else null
        aiBtn.setPadding(dp(11), 0, dp(11), 0); aiBtn.setTextColor(if (on) Ui.INK else Ui.LABEL)
    }
    /** the picture's width over its height (the track's own size until a frame is out), 0 when unknown */
    private fun filmAspect(): Float {
        val v = player.videoSize; if (v.height > 0) return v.width * v.pixelWidthHeightRatio / v.height
        val f = player.videoFormat?.takeIf { it.width > 0 && it.height > 0 } ?: return 0f
        return f.width * f.pixelWidthHeightRatio / f.height
    }
    /** the buttons up or down; the subtitles make room for them */
    private fun bars(on: Boolean) { controls.visibility = if (on) View.VISIBLE else View.GONE; subView.translationY = if (on) -dp(60).toFloat() else 0f; subPictures.lift = if (on) dp(70) else 0; if (on) { showStatus(); showTimes() } }
    private fun stopped(why: String) { noticeText.text = why; showNotice() }
    private fun showNotice() { notice.visibility = if (player.playerError != null && !isInPictureInPictureMode) View.VISIBLE else View.GONE }
    /** a menu over the film: without the blur of other dialogs, which the phone would compute again for every frame of it */
    private fun android.app.AlertDialog.Builder.overFilm() { show().window?.clearFlags(WindowManager.LayoutParams.FLAG_BLUR_BEHIND) }

    override fun onCreate(savedInstanceState: Bundle?) {
        super.onCreate(savedInstanceState)
        OpenPlayers.opened() // (one film at a time, for every browser screen: countOut)
        ExitReport.note("[player] opened ${Build.MODEL} ${if (privateFilm) "(علامة خاصة)" else intent.getStringExtra("url")?.take(100) ?: ""}")
        MediaGlue.init(this) // NPU pack list of this build (the player may start without MainActivity)
        window.addFlags(WindowManager.LayoutParams.FLAG_KEEP_SCREEN_ON)
        // a private tab's film: no picture of it in Recents (the system's task snapshot) or in screenshots
        if (privateFilm) window.addFlags(WindowManager.LayoutParams.FLAG_SECURE)
        WebViewCookies.forFilm(privateFilm) // (before any request)
        Ui.immersive(window, true, layoutBehind = true)
        if (android.os.Build.VERSION.SDK_INT >= 28) window.attributes = window.attributes.also { it.layoutInDisplayCutoutMode = WindowManager.LayoutParams.LAYOUT_IN_DISPLAY_CUTOUT_MODE_SHORT_EDGES }
        requestedOrientation = android.content.pm.ActivityInfo.SCREEN_ORIENTATION_SENSOR_LANDSCAPE
        // Settings > المشغّل > «سطوع أعلى في ملء الشاشة», as for the site's own player (PageChrome); the swipe on the left changes it
        if (getSharedPreferences("enhance", Context.MODE_PRIVATE).getBoolean("brightness", false)) window.attributes = window.attributes.also { it.screenBrightness = 1f }

        selfTest = intent.getBooleanExtra(EXTRA_SELFTEST, false)
        playTest = BuildConfig.DEBUG && intent.getBooleanExtra(EXTRA_PLAYTEST, false)
        if (playTest) {
            playTestAudio = intent.getStringExtra(EXTRA_PLAYTEST_AUDIO); mirror = { android.util.Log.i(PLAYTEST_TAG, it) }
            playTestSub = intent.hasExtra(EXTRA_PLAYTEST_SUBSHIFT); subShiftMs = intent.getIntExtra(EXTRA_PLAYTEST_SUBSHIFT, 0).coerceIn(-SUB_SHIFT_MAX_MS, SUB_SHIFT_MAX_MS)
        }
        val url = (if (selfTest) SELFTEST_CLIP else intent.getStringExtra("url")) ?: run { finish(); return }
        val ua = intent.getStringExtra("ua") ?: ""
        val headers = HashMap<String, String>()
        // the page's ORIGIN only (as a browser sends to another site), and no cookie here: every request, redirect hop and
        // subtitle host gets its own cookies from java.net's cookie jar (WebViewCookies), not the stream host's for all
        originOf(intent.getStringExtra("referer"))?.let { headers["Referer"] = it; headers["Origin"] = it.trimEnd('/') }

        page = intent.getStringExtra("page") ?: ""
        val root = FrameLayout(this).apply { setBackgroundColor(Color.BLACK) }
        // the HDR surface has a fixed pixel size: picture-in-picture and multi-window resize the window without a new activity,
        // so it is fitted again to the new size (it stayed full-screen size and was cropped to its middle in the small window)
        root.addOnLayoutChangeListener { _, l, t, r, b, oldL, oldT, oldR, oldB ->
            if (hdrDirect && (r - l != oldR - oldL || b - t != oldB - oldT)) root.post { if (hdrDirect) fitDirect() }
        }
        surfaceView = SurfaceView(this)
        root.addView(surfaceView, FrameLayout.LayoutParams(-1, -1))
        // HDR videos go straight from the decoder to the screen (keeps real HDR); shown only when such a video plays
        directView = SurfaceView(this).apply { visibility = View.GONE }
        root.addView(directView, FrameLayout.LayoutParams(-1, -1, Gravity.CENTER))

        status = TextView(this).apply { textSize = 12f; setTextColor(Ui.LABEL); setPadding(dp(12), dp(5), dp(12), dp(5)); background = Ui.glass(this@PlayerActivity, 14); visibility = View.GONE }
        title = TextView(this).apply {
            textSize = 15f; setTextColor(Ui.LABEL); typeface = Ui.MEDIUM; setSingleLine(); ellipsize = android.text.TextUtils.TruncateAt.END
            gravity = Gravity.CENTER_VERTICAL; setPadding(dp(16), 0, dp(16), 0); background = Ui.glass(this@PlayerActivity, 24)
            text = if (selfTest) "اختبار الذكاء الاصطناعي" else intent.getStringExtra("title") ?: Uri.parse(url).host
        }
        playBtn = btn("⏸", ShapeButton(this)) { play(toggled()) }
        val SPEEDS = floatArrayOf(1f, 1.25f, 1.5f, 2f, 0.75f)
        speedBtn = btn("1×") { val i = (SPEEDS.indexOfFirst { it == player.playbackParameters.speed } + 1) % SPEEDS.size; player.setPlaybackSpeed(SPEEDS[i]); speedBtn.text = "${SPEEDS[i]}×" }.apply { textDirection = View.TEXT_DIRECTION_LTR }
        qualityBtn = btn("تلقائي") { pickQuality() }
        ccBtn = btn("CC") { pickSubtitles() }
        audioBtn = btn("الصوت") { pickAudio() }.apply { visibility = View.GONE; contentDescription = "مسار الصوت" }
        eqBtn = btn(SOUND_LABELS[0]) { setSound((soundMode + 1) % SOUND_LABELS.size) }
        aiWanted = selfTest || enhance && getSharedPreferences("enhance", Context.MODE_PRIVATE).getBoolean("neural", true)
        aiBtn = btn(if (aiWanted) "AI ✓" else "AI ✗") { aiWanted = !aiWanted; renderer?.aiWanted = aiWanted; aiBtn.text = if (aiWanted) "AI ✓" else "AI ✗" }
        fxBtn = btn("فلاتر") { pickFilters() }
        seek = SeekBar(this).apply {
            max = 1000; contentDescription = "موضع الفيلم"
            progressTintList = android.content.res.ColorStateList.valueOf(Ui.LINK); thumbTintList = android.content.res.ColorStateList.valueOf(Ui.LABEL)
            secondaryProgressTintList = android.content.res.ColorStateList.valueOf(0xB3FFFFFF.toInt()); progressBackgroundTintList = android.content.res.ColorStateList.valueOf(0x8CFFFFFF.toInt())
            setOnSeekBarChangeListener(object : SeekBar.OnSeekBarChangeListener {
                // while dragging only the time label follows the finger; one seek when the finger lifts (no stutter on slow networks)
                override fun onProgressChanged(s: SeekBar, p: Int, fromUser: Boolean) { if (fromUser && player.duration > 0) time.text = "${fmt(player.duration * p / 1000)} / ${fmt(player.duration)}" }
                override fun onStartTrackingTouch(s: SeekBar) { dragging = true; ui.removeCallbacks(hideControls) }
                override fun onStopTrackingTouch(s: SeekBar) { dragging = false; if (player.duration > 0) player.seekTo(player.duration * s.progress / 1000); showControls() }
            })
        }
        time = TextView(this).apply { textSize = 13f; setTextColor(Ui.LABEL); textDirection = View.TEXT_DIRECTION_LTR; fontFeatureSettings = "tnum" }

        // the film's buttons together on one pane; on a narrow window (split screen) it goes under the title and scrolls
        val group = LinearLayout(this).apply { gravity = Gravity.CENTER_VERTICAL; setPadding(dp(4), 0, dp(4), 0) }
        val pipBtn = btn("⧉", ShapeButton(this)) { if (!smallWindow()) flash("النافذة المصغّرة غير متاحة") }.apply { contentDescription = "نافذة مصغّرة" }
        if (!packageManager.hasSystemFeature(android.content.pm.PackageManager.FEATURE_PICTURE_IN_PICTURE)) pipBtn.visibility = View.GONE
        val lockBtn = btn("🔒", ShapeButton(this)) { lock(true) }.apply { contentDescription = "قفل الشاشة" }
        for (b in listOf(ccBtn, audioBtn, qualityBtn, eqBtn, aiBtn, fxBtn, speedBtn, pipBtn, lockBtn)) group.addView(b, LinearLayout.LayoutParams(-2, dp(48)))
        val tools = android.widget.HorizontalScrollView(this).apply { isHorizontalScrollBarEnabled = false; isHorizontalFadingEdgeEnabled = true; setFadingEdgeLength(dp(24)); background = Ui.glass(this@PlayerActivity, 24); clipToOutline = true; addView(group) }
        // in Arabic the row starts at its right end: a button that comes later (a second sound track) must not push CC out of sight
        group.addOnLayoutChangeListener { v, l, _, r, _, oldL, _, oldR, _ -> if (oldR > oldL && v.layoutDirection == View.LAYOUT_DIRECTION_RTL) tools.scrollBy((r - l) - (oldR - oldL), 0) }
        val head = LinearLayout(this).apply { isBaselineAligned = false }
        head.addView(btn("‹") { finish() }.apply { textSize = 24f; contentDescription = "رجوع للصفحة"; background = Ui.glass(this@PlayerActivity, 24); setPadding(0, 0, 0, dp(3)) }, LinearLayout.LayoutParams(dp(48), dp(48)))
        head.addView(title, LinearLayout.LayoutParams(-2, dp(48)).apply { marginStart = dp(8) })
        val row = LinearLayout(this).apply { isBaselineAligned = false; addView(head); addView(tools) }
        val top = LinearLayout(this).apply { orientation = LinearLayout.VERTICAL; setPadding(dp(16), dp(12), dp(16), 0); addView(row, LinearLayout.LayoutParams(-1, -2)) }
        top.addView(status, LinearLayout.LayoutParams(-2, -2).apply { topMargin = dp(8) })
        fun arrange(width: Int) {
            val wide = width >= dp(600); row.orientation = if (wide) LinearLayout.HORIZONTAL else LinearLayout.VERTICAL
            head.layoutParams = LinearLayout.LayoutParams(if (wide) 0 else -1, -2, if (wide) 1f else 0f)
            tools.layoutParams = LinearLayout.LayoutParams(-2, dp(48)).apply { if (wide) marginStart = dp(12) else topMargin = dp(8) }
        }
        arrange(resources.displayMetrics.widthPixels)
        root.addOnLayoutChangeListener { _, l, _, r, _, oldL, _, oldR, _ -> if (r - l != oldR - oldL) root.post { arrange(r - l) } }
        // time runs from left to right in every language, as the double tap does
        val bottom = LinearLayout(this).apply { gravity = Gravity.CENTER_VERTICAL; layoutDirection = View.LAYOUT_DIRECTION_LTR; setPadding(dp(4), 0, dp(6), 0); background = Ui.glass(this@PlayerActivity, 28) }
        bottom.addView(playBtn, LinearLayout.LayoutParams(dp(56), dp(56)))
        bottom.addView(time, LinearLayout.LayoutParams(-2, -2))
        bottom.addView(seek, LinearLayout.LayoutParams(0, dp(48), 1f))
        val overlay = FrameLayout(this)
        overlay.addView(top, FrameLayout.LayoutParams(-1, -2, Gravity.TOP))
        overlay.addView(bottom, FrameLayout.LayoutParams(-1, dp(56), Gravity.BOTTOM).apply { setMargins(dp(16), 0, dp(16), dp(14)) })
        controls = overlay
        root.addView(overlay, FrameLayout.LayoutParams(-1, -1))
        spinner = android.widget.ProgressBar(this).apply { isIndeterminate = true; indeterminateTintList = android.content.res.ColorStateList.valueOf(Color.WHITE); background = Ui.glass(this@PlayerActivity, 32); setPadding(dp(12), dp(12), dp(12), dp(12)); visibility = View.GONE }
        root.addView(spinner, FrameLayout.LayoutParams(dp(64), dp(64), Gravity.CENTER))
        toast = TextView(this).apply { textSize = 20f; setTextColor(Color.WHITE); background = Ui.glass(this@PlayerActivity, 26); setPadding(dp(22), dp(11), dp(22), dp(11)); visibility = View.GONE }
        root.addView(toast, FrameLayout.LayoutParams(-2, -2, Gravity.CENTER))
        noticeText = TextView(this).apply { textSize = 15f; setTextColor(Ui.LABEL); gravity = Gravity.CENTER; maxWidth = dp(340); setPadding(dp(8), 0, dp(8), dp(12)) }
        notice = LinearLayout(this).apply { orientation = LinearLayout.VERTICAL; gravity = Gravity.CENTER_HORIZONTAL; setPadding(dp(16), dp(18), dp(16), dp(12)); background = Ui.glass(this@PlayerActivity, 28, Ui.PANE); isClickable = true; visibility = View.GONE }
        notice.addView(noticeText)
        notice.addView(LinearLayout(this).apply {
            gravity = Gravity.CENTER
            addView(btn("إعادة المحاولة") { play(true) }.apply { setTextColor(Ui.INK); setPadding(dp(20), 0, dp(20), 0); background = GradientDrawable(GradientDrawable.Orientation.LEFT_RIGHT, Ui.BRAND_LIGHT).apply { cornerRadius = dp(24).toFloat() } })
            addView(btn("رجوع للصفحة") { finish() }, LinearLayout.LayoutParams(-2, -2).apply { marginStart = dp(8) })
        })
        root.addView(notice, FrameLayout.LayoutParams(-2, -2, Gravity.CENTER).apply { setMargins(dp(16), 0, dp(16), 0) })
        subPictures = CuePictures(this, ::filmAspect)
        root.addView(subPictures, FrameLayout.LayoutParams(-1, -1))
        subView = TextView(this).apply {
            setTextColor(Color.WHITE); gravity = Gravity.CENTER; setShadowLayer(6f, 0f, 2f, Color.BLACK)
            setPadding(dp(10), dp(3), dp(10), dp(3)); visibility = View.GONE
        }
        styleSubtitles()
        root.addView(subView, FrameLayout.LayoutParams(-2, -2, Gravity.BOTTOM or Gravity.CENTER_HORIZONTAL).apply { bottomMargin = dp(28); marginStart = dp(40); marginEnd = dp(40) })
        unlockBtn = btn("فتح القفل") { lock(false) }.apply { background = Ui.glass(this@PlayerActivity, 24); setPadding(dp(22), 0, dp(22), 0) }
        shield = FrameLayout(this).apply { contentDescription = "الشاشة مقفلة"; visibility = View.GONE; setOnClickListener { offerUnlock() } }
        shield.addView(unlockBtn, FrameLayout.LayoutParams(-2, dp(48), Gravity.BOTTOM or Gravity.CENTER_HORIZONTAL).apply { bottomMargin = dp(48) })
        root.addView(shield, FrameLayout.LayoutParams(-1, -1))
        setContentView(root)

        val http = DefaultHttpDataSource.Factory().setUserAgent(ua).setDefaultRequestProperties(headers).setAllowCrossProtocolRedirects(true)
            .setConnectTimeoutMs(15000).setReadTimeoutMs(20000)
        filmBuffer = FilmBuffer(); lookAtMemory()
        // DefaultDataSource: http(s) still goes through the same HTTP factory; asset:// is only used by the built-in self-test clip
        // decoder fallback: when the first decoder of a format cannot start (Dolby Vision, a vendor HEVC/AC-3 decoder), the next one is tried
        // instead of the film failing or playing without sound
        val renderers = object : DefaultRenderersFactory(this) {
            // CC > «التوقيت»: the subtitles run ahead of or behind the film (ShiftedText)
            override fun buildTextRenderers(context: Context, output: TextOutput, outputLooper: Looper, extensionRendererMode: Int, out: ArrayList<Renderer>) {
                val from = out.size
                super.buildTextRenderers(context, output, outputLooper, extensionRendererMode, out)
                for (i in from until out.size) out[i] = ShiftedText(out[i], subShiftMs * 1000L).also { shiftedText.add(it) }
            }
        }.setEnableDecoderFallback(true)
        player = ExoPlayer.Builder(this, renderers).setLoadControl(filmBuffer).setMediaSourceFactory(DefaultMediaSourceFactory(this).setDataSourceFactory(androidx.media3.datasource.DefaultDataSource.Factory(this, http))).build()
        if ((selfTest || playTest) && !playTestSub) player.repeatMode = Player.REPEAT_MODE_ONE // loop until enough frames are measured (the CI test's 8 s film too)
        // behave like a real media app: pause for calls / other audio, pause when headphones are unplugged
        player.setAudioAttributes(androidx.media3.common.AudioAttributes.Builder().setUsage(C.USAGE_MEDIA).setContentType(C.AUDIO_CONTENT_TYPE_MOVIE).build(), true)
        player.setHandleAudioBecomingNoisy(true)
        setupSound()
        // subtitle files found on the page; Arabic is preferred, then whatever the site marked
        val subUrls = intent.getStringArrayListExtra("subs") ?: arrayListOf()
        val isAr = { u: String -> Regex("(?i)(^|[^a-z])(ar|ara|arabic|عربي)([^a-z]|$)").containsMatchIn(Uri.decode(u).substringBefore("?").substringAfterLast("/")) }
        val firstPick = subUrls.firstOrNull(isAr) ?: subUrls.firstOrNull()
        val subConfigs = subUrls.map { u ->
            val name = Uri.decode(Uri.parse(u).lastPathSegment ?: "subtitle")
            MediaItem.SubtitleConfiguration.Builder(Uri.parse(u))
                .setMimeType(if (u.substringBefore('?').endsWith(".srt", true)) MimeTypes.APPLICATION_SUBRIP else MimeTypes.TEXT_VTT)
                .setLanguage(if (isAr(u)) "ar" else null).setLabel(name.substringBeforeLast('.'))
                .setSelectionFlags(if (u == firstPick) C.SELECTION_FLAG_DEFAULT else 0).build()
        }
        if (subUrls.isNotEmpty()) addLog("[player] subtitles from page: ${subUrls.size}")
        val item = MediaItem.Builder().setUri(url).setSubtitleConfigurations(subConfigs)
            .apply {
                if (url.contains(".m3u8", true) || intent.getBooleanExtra("hls", false)) setMimeType(MimeTypes.APPLICATION_M3U8)
                else if (intent.getBooleanExtra("dash", false) || isDashUrl(url)) setMimeType(MimeTypes.APPLICATION_MPD) // DASH without DRM: protected films stay on the page
            }.build()
        player.trackSelectionParameters = player.trackSelectionParameters.buildUpon()
            .setPreferredTextLanguage("ar").setSelectUndeterminedTextLanguage(true)
            .apply { if (dataSaver) setMaxVideoSize(640, 360) }.build() // data saver: at most 360p (a fixed quality picked by hand still wins)
        if (dataSaver) addLog("[player] data saver: max 640x360")
        // recreated by Android after it closed the app in the background: continue from the last saved spot, not the start position
        val startPos = if (savedInstanceState != null) Math.max(Resume.position(this, page), intent.getLongExtra("pos", 0L)) else intent.getLongExtra("pos", 0L)
        player.setMediaItem(item, startPos.coerceAtLeast(0L))
        player.prepare(); player.playWhenReady = true
        // CI player test: when a film stalls, what the player waited for (each state with its position, load errors it retries)
        if (playTest) player.addAnalyticsListener(object : androidx.media3.exoplayer.analytics.AnalyticsListener {
            override fun onPlaybackStateChanged(eventTime: androidx.media3.exoplayer.analytics.AnalyticsListener.EventTime, state: Int) =
                addLog("[playtest] state ${stateName(state)} at ${eventTime.eventPlaybackPositionMs}ms")
            override fun onLoadError(eventTime: androidx.media3.exoplayer.analytics.AnalyticsListener.EventTime, loadEventInfo: androidx.media3.exoplayer.source.LoadEventInfo,
                                     mediaLoadData: androidx.media3.exoplayer.source.MediaLoadData, error: java.io.IOException, wasCanceled: Boolean) =
                addLog("[playtest] load error ${error.javaClass.simpleName}: ${error.message?.take(120)} (${loadEventInfo.uri.lastPathSegment}) at ${eventTime.eventPlaybackPositionMs}ms")
        })
        // CI player test: a subtitle line that comes late is the main thread's (or the machine's) doing, not the subtitles': say when the
        // main thread was held up and where the film was then
        if (playTest) {
            var beat = android.os.SystemClock.uptimeMillis()
            ui.post(object : Runnable {
                override fun run() {
                    val now = android.os.SystemClock.uptimeMillis()
                    if (now - beat > 250) addLog("[playtest] main thread was held up for ${now - beat - 50}ms, film at ${player.currentPosition}ms")
                    beat = now
                    if (!isFinishing) ui.postDelayed(this, 50)
                }
            })
        }
        // every frame the decoder releases, at its presentation time (the frames the AI path never draws included) and with the
        // stream's declared frame rate: the budget follows the film, not how fast the pipeline draws
        player.setVideoFrameMetadataListener { presentationTimeUs, _, format, _ -> filmRate.declared(format.frameRate); filmRate.mediaFrame(presentationTimeUs) }
        player.addListener(object : Player.Listener {
            override fun onPlaybackParametersChanged(playbackParameters: androidx.media3.common.PlaybackParameters) { filmRate.speed = playbackParameters.speed }
            override fun onPlayWhenReadyChanged(playWhenReady: Boolean, reason: Int) {
                if (playWhenReady && controls.visibility == View.VISIBLE) { ui.removeCallbacks(hideControls); ui.postDelayed(hideControls, 3500) } // paused buttons waited; playing again, they go down
            }
            override fun onIsPlayingChanged(isPlaying: Boolean) { playBtn.text = if (isPlaying) "⏸" else "▶"; if (isPlaying) { retries = 0; everPlayed = true } }
            override fun onCues(cueGroup: androidx.media3.common.text.CueGroup) {
                subPictures.cues = cueGroup.cues.filter { it.bitmap != null }
                val t = cueGroup.cues.mapNotNull { it.text?.toString()?.trim() }.filter { it.isNotEmpty() }.joinToString("\n")
                subView.text = t; subView.visibility = if (t.isEmpty()) View.GONE else View.VISIBLE
                if (playTestSub && t != playTestCue) { playTestCue = t; addLog("[playtest] cue \"${t.replace('\n', ' ')}\" at ${player.currentPosition}ms") }
            }
            override fun onRenderedFirstFrame() {
                everPlayed = true; checkHdr(player.videoFormat) /* HLS: the colours are known from the decoder only now */
                if (playTest && !playTestStarted) {
                    playTestStarted = true; addLog("[playtest] first frame")
                    playTestAudio?.let { lang -> ui.postDelayed({ audioChoices().firstOrNull { it.language == lang }?.let { selectAudio(it) } ?: addLog("[playtest] no audio track in $lang") }, 1500) }
                    if (playTestSub) {
                        addLog("[playtest] subtitle timing ${subShiftMs}ms")
                        ui.postDelayed({ if (!isFinishing) {
                            addLog("[playtest] not ended at ${player.currentPosition}ms (${stateName(player.playbackState)}, buffered to ${player.bufferedPosition}ms, loading ${player.isLoading}, playing ${player.isPlaying})")
                            android.util.Log.i(PLAYTEST_TAG, "PLAYTEST DONE"); finish()
                        } }, 30_000)
                    } else ui.postDelayed({ addLog("[playtest] playing ${player.isPlaying} at ${player.currentPosition / 1000}s"); android.util.Log.i(PLAYTEST_TAG, "PLAYTEST DONE"); finish() }, 6000)
                }
            }
            override fun onPlaybackStateChanged(state: Int) {
                val buffering = state == Player.STATE_BUFFERING
                spinner.visibility = if (buffering) View.VISIBLE else View.GONE
                playBtn.visibility = if (buffering) View.INVISIBLE else View.VISIBLE
                showNotice()
                if (state == Player.STATE_ENDED) {
                    if (playTest && !isFinishing) { addLog("[playtest] ended at ${player.currentPosition}ms"); android.util.Log.i(PLAYTEST_TAG, "PLAYTEST DONE") }
                    if (!privateFilm) Resume.remove(this@PlayerActivity, page); finish()
                }
            }
            override fun onPlayerError(error: PlaybackException) {
                // the server's answer (403 expired link, 404, 451, 5xx...) and its host: what the problems log and a report need
                val http = generateSequence<Throwable>(error.cause) { it.cause }.take(8).filterIsInstance<HttpDataSource.InvalidResponseCodeException>().firstOrNull()
                val code = http?.let { " HTTP ${it.responseCode}" + if (privateFilm) "" else " from ${it.dataSpec.uri.host ?: "?"}" } ?: ""
                addLog("[player] error ${error.errorCodeName}$code ${error.message}")
                // network dropped or the server hiccuped: try again from the same second, waiting a bit longer each time
                // only errors that a retry can fix: a dead link (404/403, file missing) is reported at once
                val c = error.errorCode
                // an expired link answers 403 / 404 / 410 and was retried twice too (6 s before the message): only a 5xx is a server hiccup
                val http5xx = http != null && http.responseCode in 500..599
                val transient = c == PlaybackException.ERROR_CODE_IO_UNSPECIFIED || c == PlaybackException.ERROR_CODE_IO_NETWORK_CONNECTION_FAILED ||
                    c == PlaybackException.ERROR_CODE_IO_NETWORK_CONNECTION_TIMEOUT || c == PlaybackException.ERROR_CODE_BEHIND_LIVE_WINDOW ||
                    (c == PlaybackException.ERROR_CODE_IO_BAD_HTTP_STATUS && http5xx && retries < 2) // 5xx server hiccup: try twice
                if (transient && retries < 8) {
                    val wait = 2000L * (1 shl Math.min(retries, 4)); retries++
                    stopped("انقطع الاتصال، إعادة المحاولة خلال ${wait / 1000} ث…")
                    ui.removeCallbacks(again); ui.postDelayed(again, wait)
                } else if (!everPlayed) giveUp("${error.errorCodeName}${http?.let { " HTTP ${it.responseCode}" } ?: ""}")
                else {
                    val msg = (if (c == PlaybackException.ERROR_CODE_IO_BAD_HTTP_STATUS || c == PlaybackException.ERROR_CODE_IO_FILE_NOT_FOUND) "انتهت صلاحية رابط الفيديو، ارجع للصفحة وشغّله من جديد" else "خطأ في التشغيل: ${error.errorCodeName}") +
                        (http?.let { " (HTTP ${it.responseCode})" } ?: "")
                    if (locked) lock(false) // the way on must be in reach
                    stopped(msg)
                }
            }
            override fun onTracksChanged(tracks: androidx.media3.common.Tracks) {
                val f = tracks.groups.firstOrNull { it.type == C.TRACK_TYPE_VIDEO && it.isSelected }?.let { g -> (0 until g.length).firstOrNull { g.isTrackSelected(it) }?.let { g.getTrackFormat(it) } }
                f?.let { addLog("[player] video ${it.sampleMimeType} ${it.codecs ?: ""} ${it.width}x${it.height} transfer=${it.colorInfo?.colorTransfer}") }
                checkHdr(f)
                // sound: the film's audio tracks and whether this phone can decode any of them (AC-3, E-AC-3 / Atmos, TrueHD, DTS differ by phone)
                val audio = tracks.groups.filter { it.type == C.TRACK_TYPE_AUDIO }
                audio.forEach { g -> for (i in 0 until g.length) { val a = g.getTrackFormat(i)
                    addLog("[player] audio ${a.sampleMimeType} ${a.channelCount}ch ${a.language ?: ""} ${if (g.isTrackSupported(i)) "supported" else "NOT supported"}${if (g.isTrackSelected(i)) " (playing)" else ""}") } }
                val choices = audioChoices()
                audioBtn.visibility = if (choices.size >= 2) View.VISIBLE else View.GONE
                choices.firstOrNull { it.playing }?.let { audioBtn.text = it.short; audioBtn.contentDescription = "مسار الصوت: ${it.name}" }
                if (choices.size >= 2) addLog("[player] audio choices ${choices.size}: ${choices.joinToString { (it.language ?: "?") + if (it.playing) "*" else "" }}")
                val mime = if (audio.isNotEmpty() && audio.none { g -> (0 until g.length).any { g.isTrackSupported(it) } }) audio.first().getTrackFormat(0).sampleMimeType?.substringAfter('/') ?: "?" else null
                val note = mime?.let { "صوت هذا الفيلم ($it) غير مدعوم في هذا الهاتف: يعمل بلا صوت" } ?: ""
                if (note != soundNote) {
                    soundNote = note; if (controls.visibility == View.VISIBLE) showStatus()
                    if (mime != null) ActionLog.problem(ActionLog.Kind.FAIL, "صوت", "لا يوجد مفكّك صوت لـ $mime في هذا الهاتف")
                }
            }
            // the page's time in a live stream means nothing here: past this player's window it waited for that second until it gave up
            override fun onTimelineChanged(timeline: Timeline, reason: Int) { if (!livePlaced && player.isCurrentMediaItemLive) { livePlaced = true; if (startPos > 0) player.seekToDefaultPosition() } }
            override fun onVideoSizeChanged(size: VideoSize) { renderer?.setVideoSize(size.width, size.height, size.pixelWidthHeightRatio); if (hdrDirect) fitDirect(); subPictures.invalidate() }
        })

        surfaceView.holder.addCallback(object : SurfaceHolder.Callback {
            override fun surfaceCreated(h: SurfaceHolder) {
                if (hdrDirect) return
                val mode = com.aib.media.Governor.Mode.of(getSharedPreferences("enhance", Context.MODE_PRIVATE).getInt(MediaGlue.PREF_MODE, 0))
                val prefs = getSharedPreferences("enhance", Context.MODE_PRIVATE)
                // a 10-bit surface is a driver path nobody has seen run on a phone: the mark is written (commit: before any native code can kill us) and removed
                // when the attempt ended well; found still set, the last attempt died, and the 10-bit output goes off by itself
                val out10 = when (com.aib.media.OutputFormat.guard(prefs.getBoolean(MediaGlue.PREF_OUT10, MediaGlue.OUT10_DEFAULT), prefs.getBoolean(MediaGlue.PREF_OUT10_TRY, false), prefs.getBoolean(MediaGlue.PREF_OUT10_OFF, false))) {
                    com.aib.media.OutputFormat.Guard.TRY -> { prefs.edit().putBoolean(MediaGlue.PREF_OUT10_TRY, true).commit(); true }
                    com.aib.media.OutputFormat.Guard.DISABLE_AFTER_CRASH -> {
                        prefs.edit().putBoolean(MediaGlue.PREF_OUT10_OFF, true).putBoolean(MediaGlue.PREF_OUT10_TRY, false).commit()
                        addLog("[player] 10-bit output switched off: the app closed during the last 10-bit start")
                        ActionLog.problem(ActionLog.Kind.FALLBACK, "10bit", "أُطفئ إخراج 10bit تلقائياً: أُغلق التطبيق أثناء آخر تشغيل به (الإعدادات > ألوان المشغّل لإعادة تشغيله)")
                        false
                    }
                    com.aib.media.OutputFormat.Guard.OFF -> false
                }
                renderer = SrPipeline(this@PlayerActivity, h.surface, ::addLog, mode, out10, gpuPlanes = prefs.getBoolean(MediaGlue.PREF_OUT_GPU, true), rate = filmRate) { s -> ui.post { say(s) } }.also { r ->
                    if (out10) r.onSettled = { prefs.edit().putBoolean(MediaGlue.PREF_OUT10_TRY, false).apply() }
                    // one line per run for the phone report (files/films.txt, last 50), written on the render thread as it stops
                    val films = java.io.File(filesDir, "films.txt"); val tag = if (selfTest) "selftest " else ""
                    r.onRunEnd = { line -> try { com.aib.media.FilmStats.append(films, tag + line) } catch (e: Exception) { addLog("[player] run not kept for the report: $e") } }
                    // the browser's settings: denoise and per-scene tone, which the page used to apply to videos itself
                    if (enhance) r.finish = com.aib.media.Finish(prefs.getFloat("denoise", 0.35f).coerceIn(0f, 0.6f), prefs.getBoolean("tone", true))
                    if ((enhance || fxPicked) && !selfTest) r.filters = MediaGlue.filters(prefs)
                    r.aiWanted = aiWanted; r.pip = isInPictureInPictureMode && !selfTest
                    if (selfTest) startSelfTest(r)
                    // only while this pipeline is still the current one: a surface destroyed meanwhile released the decoder's surface
                    r.start(onFail = { ui.post { if (renderer === r) useDirect("تعذّر التحسين، تشغيل مباشر", hdr = false) } }) { videoSurface -> ui.post { if (renderer === r) player.setVideoSurface(videoSurface) } }
                    val vs = player.videoSize; if (vs.width > 0) r.setVideoSize(vs.width, vs.height, vs.pixelWidthHeightRatio)
                }
            }
            override fun surfaceChanged(h: SurfaceHolder, f: Int, w: Int, hh: Int) { renderer?.setViewSize(w, hh) }
            override fun surfaceDestroyed(h: SurfaceHolder) { if (!hdrDirect) player.clearVideoSurface(); renderer?.stop(); renderer = null }
        })
        setupGestures(root)
        tickUi(); showControls()
    }

    /** The native player could not start this video (protected stream, wrong address...): go back, the page keeps playing it. */
    private fun giveUp(why: String) {
        if (failed || isFinishing) return
        failed = true; addLog("[player] gave up before the first frame: $why")
        if (playTest) android.util.Log.i(PLAYTEST_TAG, "PLAYTEST DONE")
        if (selfTest) { finishSelfTest("the clip did not play: $why"); return }
        finish()
    }
    override fun finish() {
        if (::player.isInitialized) {
            setResult(RESULT_OK, Intent().putExtra("pos", if (player.isCurrentMediaItemLive) intent.getLongExtra("pos", 0L) else player.currentPosition /* (live: counted from another start than the page's) */).putExtra("failed", failed).putExtra(EXTRA_LAUNCH, intent.getLongExtra(EXTRA_LAUNCH, 0L)).putExtra(EXTRA_FINISHED_AT, android.os.SystemClock.elapsedRealtime()))
            // no more requests from here: the browser takes its own cookies back before onDestroy, and a private film still
            // loading would go out with them (the place is read above; stop() keeps it for onPause's save)
            saveResume(); player.stop()
        }
        super.finish(); countOut()
    }
    /** out of OpenPlayers once, at finish() (onDestroy may come seconds after the browser is back) or at onDestroy (Android
     *  closing it by itself: its task removed) */
    private var countedOut = false
    private fun countOut() { if (!countedOut) { countedOut = true; OpenPlayers.closed() } }

    /** The media keys (a headset button, a keyboard, adb): play and pause, with the buttons up. Other apps got these keys from the system before; without this the headset button did nothing here. */
    override fun onKeyDown(keyCode: Int, event: KeyEvent?): Boolean {
        if (!::player.isInitialized || selfTestDone) return super.onKeyDown(keyCode, event)
        val play = when (keyCode) {
            KeyEvent.KEYCODE_MEDIA_PLAY_PAUSE, KeyEvent.KEYCODE_HEADSETHOOK -> toggled()
            KeyEvent.KEYCODE_MEDIA_PLAY -> true
            KeyEvent.KEYCODE_MEDIA_PAUSE -> false
            else -> return super.onKeyDown(keyCode, event)
        }
        if ((event?.repeatCount ?: 0) == 0) { play(play); showControls() }
        return true
    }
    /** stopped by an error (idle) the button shows ▶: it loads the film again from the same second; before, it did nothing there */
    private fun toggled() = player.playbackState == Player.STATE_IDLE || !player.playWhenReady
    private fun play(on: Boolean) { if (on && player.playbackState == Player.STATE_IDLE) { retries = 0; ui.removeCallbacks(again); again.run() }; player.playWhenReady = on }
    /** after an error: playWhenReady stays as the viewer left it, a pause (or onStop) during the wait is kept */
    private val again = Runnable {
        if (isFinishing || player.playbackState != Player.STATE_IDLE) return@Runnable
        if (player.playerError?.errorCode == PlaybackException.ERROR_CODE_BEHIND_LIVE_WINDOW) player.seekToDefaultPosition()
        player.prepare()
    }
    /** paused by the viewer (the ⏸ button, a media key): the buttons stay up, so a paused picture can be left, seeked or its menus opened without a tap to bring them back */
    private fun viewerPaused() = ::player.isInitialized && !player.playWhenReady
    /** the film goes on and touches do nothing (a child, a pocket), Back included, until «فتح القفل» */
    private fun lock(on: Boolean) {
        locked = on; shield.visibility = if (on) View.VISIBLE else View.GONE
        if (Build.VERSION.SDK_INT >= 33) onBackInvokedDispatcher.let { if (on) it.registerOnBackInvokedCallback(android.window.OnBackInvokedDispatcher.PRIORITY_DEFAULT, lockedBack) else it.unregisterOnBackInvokedCallback(lockedBack) }
        if (on) { ui.removeCallbacks(hideControls); bars(false); offerUnlock() } else showControls()
    }
    private val lockedBack by lazy { android.window.OnBackInvokedCallback { offerUnlock() } } // (made on Android 13+ only)
    @android.annotation.SuppressLint("GestureBackNavigation") // Android 12 and older; newer ones ask lockedBack
    @Deprecated("Deprecated in Java") override fun onBackPressed() { if (locked) offerUnlock() else super.onBackPressed() }
    private fun offerUnlock() { unlockBtn.visibility = View.VISIBLE; ui.removeCallbacks(hideUnlock); ui.postDelayed(hideUnlock, 3500) }
    private val hideUnlock = Runnable { unlockBtn.visibility = View.GONE }
    private val hideControls = Runnable { if (!viewerPaused()) bars(false) }
    private fun showControls() { if (selfTestDone || locked) return; bars(true); ui.removeCallbacks(hideControls); ui.postDelayed(hideControls, 3500) }
    private fun fmt(ms: Long): String { val s = ms / 1000; return if (s >= 3600) "%d:%02d:%02d".format(java.util.Locale.US, s / 3600, s / 60 % 60, s % 60) else "%d:%02d".format(java.util.Locale.US, s / 60, s % 60) } // (an Arabic phone's own digits turned «now / all» round)
    private fun setIfNew(v: TextView, t: String) { if (!android.text.TextUtils.equals(v.text, t)) v.text = t }
    /** the clock, the slider and the automatic quality's size, as they are now */
    private fun showTimes() {
        val d = player.duration
        // labels are set only when they change: every setText tells TalkBack the content changed (twice a second, paused or not)
        if (d > 0 && !dragging) {
            seek.progress = (player.currentPosition * 1000 / d).toInt(); seek.secondaryProgress = (player.bufferedPosition * 1000 / d).toInt()
            setIfNew(time, "${fmt(player.currentPosition)} / ${fmt(d)}")
        }
        if (autoQuality) { val h = player.videoSize.height; setIfNew(qualityBtn, if (dataSaver) "توفير الباقة 360p ✨" else if (h > 0) "تلقائي ${h}p" else "تلقائي") }
    }
    private fun tickUi() {
        if (isFinishing) return
        if (controls.visibility == View.VISIBLE) showTimes()
        // still nothing on screen after 30 s: this address does not work here, hand the video back to the page
        if (!everPlayed && !failed && player.playbackState == Player.STATE_BUFFERING && System.currentTimeMillis() - startedAt > 30_000) giveUp("timeout")
        if (autosave.due(android.os.SystemClock.elapsedRealtime(), player.isPlaying)) saveResume()
        if (android.os.SystemClock.elapsedRealtime() - lookedAt >= FilmBuffer.LOOK_EVERY_MS) lookAtMemory()
        ui.postDelayed({ tickUi() }, 500)
    }
    /** How much of the film is loaded ahead, and how much memory it may take ([FilmBuffer]). */
    private lateinit var filmBuffer: FilmBuffer
    private var lookedAt = 0L
    private fun lookAtMemory() { lookedAt = android.os.SystemClock.elapsedRealtime(); filmBuffer.look(getSystemService(android.app.ActivityManager::class.java))?.let(::addLog) }
    private fun flash(t: String) { toast.text = t; toast.visibility = View.VISIBLE; ui.removeCallbacks(hideToast); ui.postDelayed(hideToast, 700) }
    private val hideToast = Runnable { toast.visibility = View.GONE }

    /** double tap left/right = -/+10 s, vertical swipe left = brightness, right = volume, single tap = controls */
    private fun setupGestures(root: View) {
        var lastTap = 0L; var acc = 0; var x0 = 0f; var y0 = 0f; var swiping = 0; var startVal = 0f
        val am = getSystemService(Context.AUDIO_SERVICE) as AudioManager
        val maxVol = am.getStreamMaxVolume(AudioManager.STREAM_MUSIC)
        root.setOnTouchListener { v, e ->
            when (e.actionMasked) {
                MotionEvent.ACTION_DOWN -> { x0 = e.x; y0 = e.y; swiping = 0 }
                MotionEvent.ACTION_MOVE -> {
                    val dy = e.y - y0
                    if (swiping == 0 && Math.abs(dy) > dp(24) && Math.abs(dy) > 2 * Math.abs(e.x - x0)) {
                        swiping = if (x0 < v.width / 2) 1 else 2; y0 = e.y
                        startVal = if (swiping == 1) window.attributes.screenBrightness.let { if (it < 0) 0.5f else it } else am.getStreamVolume(AudioManager.STREAM_MUSIC).toFloat() / maxVol
                    }
                    if (swiping != 0) {
                        val nv = (startVal - (e.y - y0) / (v.height * 0.8f)).coerceIn(0.01f, 1f)
                        if (swiping == 1) { window.attributes = window.attributes.also { it.screenBrightness = nv }; flash("☀ ${(nv * 100).toInt()}%") }
                        else { am.setStreamVolume(AudioManager.STREAM_MUSIC, Math.round(nv * maxVol), 0); flash("🔊 ${(nv * 100).toInt()}%") }
                    }
                }
                MotionEvent.ACTION_UP -> if (swiping == 0) {
                    val now = System.currentTimeMillis(); val rel = e.x / v.width
                    if (now - lastTap < 320 && (rel < 0.38f || rel > 0.62f)) {
                        val d = if (rel < 0.38f) -10 else 10
                        acc = if (Math.signum(acc.toFloat()) == Math.signum(d.toFloat())) acc + d else d
                        // a stream that does not say its length: cut to 0, it started over
                        val to = Math.max(0L, player.currentPosition + d * 1000L); val end = player.duration
                        player.seekTo(if (end > 0) Math.min(to, end) else to)
                        flash((if (d < 0) "⏪ " else "⏩ ") + Math.abs(acc) + "ث"); lastTap = now
                    } else {
                        lastTap = now; acc = 0
                        ui.postDelayed({ if (System.currentTimeMillis() - lastTap >= 300) { if (controls.visibility == View.VISIBLE) bars(false) else showControls() } }, 330)
                    }
                }
            }
            true
        }
    }

    override fun onPause() { super.onPause(); pipClose.paused(); saveResume(); if (!isInPictureInPictureMode) player.pause() }
    // closing the picture-in-picture window only stops the activity, which onPause left playing for that window: the sound
    // went on with nothing on screen. Not visible = paused
    override fun onStop() {
        super.onStop(); if (::player.isInitialized) player.pause()
        if (pipClose.stopped(isInPictureInPictureMode, isChangingConfigurations)) closedSmallWindow()
    }
    override fun onStart() { super.onStart(); pipClose.started() }
    override fun onResume() { super.onResume(); pipClose.resumed() }
    /** the picture-in-picture window was closed (PipClose): the film ends, so its result goes back to the browser, which
     *  otherwise kept saying a film is open in the player */
    private val pipClose = PipClose()
    private fun closedSmallWindow() { if (isFinishing) return; addLog("[player] small window closed"); finish() }
    private fun saveResume() { if (!selfTest && !privateFilm && ::player.isInitialized && player.duration > 0 && !player.isCurrentMediaItemLive) Resume.save(this, page, title.text.toString(), player.currentPosition, player.duration) }

    /* ---------- HDR: the decoder draws straight to the screen, so HDR10/HLG/Dolby Vision stay real HDR ---------- */
    @Suppress("DEPRECATION")
    private fun displayHdr(): Boolean = try { windowManager.defaultDisplay.hdrCapabilities?.supportedHdrTypes?.isNotEmpty() == true } catch (e: Exception) { false }
    /** HDR10 / HLG / Dolby Vision (the container says PQ/HLG, or the codec is Dolby Vision, whose profile 5 has no PQ flag at all):
     *  the decoder draws straight to the screen. Through the AI path's texture such a picture has the wrong colours. */
    private fun checkHdr(f: Format?) {
        if (f == null || hdrDirect) return
        val tr = f.colorInfo?.colorTransfer
        val dolby = f.sampleMimeType == MimeTypes.VIDEO_DOLBY_VISION || f.codecs?.lowercase()?.let { it.startsWith("dvh") || it.startsWith("dvav") || it.startsWith("dva1") || it.startsWith("dav1") } == true
        if (tr == C.COLOR_TRANSFER_ST2084 || tr == C.COLOR_TRANSFER_HLG || dolby) useDirectHdr()
    }
    private fun useDirectHdr() = useDirect("HDR ✓", hdr = true)
    /** The picture goes straight to a plain surface, no AI: HDR sources (already high resolution) and a render pipeline that could not start. */
    private fun useDirect(label: String, hdr: Boolean) {
        hdrDirect = true
        aiBtn.visibility = View.GONE; fxBtn.visibility = View.GONE
        addLog(if (hdr) "[player] HDR video: direct output (AI upscaling not needed for HDR sources)" else "[player] direct output: the render pipeline could not start")
        if (hdr && displayHdr()) try { window.colorMode = android.content.pm.ActivityInfo.COLOR_MODE_HDR } catch (e: Exception) { addLog("[player] HDR screen mode refused: $e") } // an SDR screen: the system tone-maps
        directView.holder.addCallback(object : SurfaceHolder.Callback {
            override fun surfaceCreated(h: SurfaceHolder) { player.setVideoSurfaceHolder(h); renderer?.stop(); renderer = null; surfaceView.visibility = View.GONE; say(label) }
            override fun surfaceChanged(h: SurfaceHolder, f: Int, w: Int, hh: Int) {}
            override fun surfaceDestroyed(h: SurfaceHolder) {}
        })
        directView.visibility = View.VISIBLE
        fitDirect()
    }
    /** keep the real picture shape on the direct surface */
    private fun fitDirect() {
        val vs = player.videoSize; val root = directView.parent as View
        if (vs.width <= 0 || root.width <= 0) { root.post { if (player.videoSize.width > 0) fitDirect() }; return }
        val fit = com.aib.media.SrPolicy.fitRect(root.width, root.height, vs.width * vs.pixelWidthHeightRatio / vs.height)
        val w = fit[2].toInt(); val hh = fit[3].toInt()
        val lp = directView.layoutParams
        if (lp.width != w || lp.height != hh) directView.layoutParams = FrameLayout.LayoutParams(w, hh, Gravity.CENTER)
    }

    /** the filters without AI, each on and off while the film runs; kept for the next films. A choice here counts on a site where enhancement is off too */
    private var fxPicked = false
    private fun pickFilters() {
        val p = getSharedPreferences("enhance", Context.MODE_PRIVATE)
        Ui.Alert(this).setTitle(if (com.aib.media.SrPolicy.neural(said)) "فلاتر بدون AI (تعمل حين لا يرسم AI الفيلم)" else "فلاتر بدون AI")
            .setMultiChoiceItems(VideoFx.NAMES.toTypedArray(), BooleanArray(VideoFx.NAMES.size) { VideoFx.has(p, it) }) { _, i, on -> VideoFx.set(p, i, on); fxPicked = true; renderer?.filters = MediaGlue.filters(p) }
            .setPositiveButton("تم", null).overFilm()
    }

    /* ---------- subtitles: from the page (.vtt/.srt) or inside the stream; their size, background and timing ---------- */
    private fun pickSubtitles() {
        val names = arrayListOf("بدون ترجمة"); val acts = arrayListOf<() -> Unit>({
            player.trackSelectionParameters = player.trackSelectionParameters.buildUpon().setTrackTypeDisabled(C.TRACK_TYPE_TEXT, true).build()
            ccBtn.text = "CC ✗"
        })
        for (g in player.currentTracks.groups) {
            if (g.type != C.TRACK_TYPE_TEXT) continue
            for (i in 0 until g.length) {
                val f = g.getTrackFormat(i)
                names.add(listOfNotNull(f.label, f.language?.let { java.util.Locale.forLanguageTag(it).displayLanguage }).distinct().joinToString(" · ").ifBlank { "ترجمة ${names.size}" })
                acts.add {
                    player.trackSelectionParameters = player.trackSelectionParameters.buildUpon().setTrackTypeDisabled(C.TRACK_TYPE_TEXT, false)
                        .setOverrideForType(androidx.media3.common.TrackSelectionOverride(g.mediaTrackGroup, i)).build()
                    ccBtn.text = "CC"
                }
            }
        }
        if (names.size == 1) { flash("لم أجد ترجمة لهذا الفيديو. شغّل الترجمة في مشغّل الموقع أولاً ثم افتح AI ▶"); return }
        val p = getSharedPreferences("enhance", Context.MODE_PRIVATE)
        names.add("حجم الخط: ${SubStyle.SIZE_NAMES[SubStyle.SIZES.indexOf(SubStyle.size(p))]}"); acts.add { pickSubSize() }
        names.add("الخلفية: ${SubStyle.BACK_NAMES[SubStyle.back(p)]}"); acts.add { pickSubBack() }
        names.add("التوقيت: ${subShiftName()}"); acts.add { pickSubTiming() }
        Ui.Alert(this).setTitle("الترجمة").setItems(names.toTypedArray()) { _, w -> acts[w]() }.overFilm()
    }
    private fun styleSubtitles() {
        val p = getSharedPreferences("enhance", Context.MODE_PRIVATE)
        subView.textSize = SubStyle.size(p).toFloat(); subView.setBackgroundColor(SubStyle.BACKS[SubStyle.back(p)])
    }
    private fun pickSubSize() {
        val p = getSharedPreferences("enhance", Context.MODE_PRIVATE)
        Ui.Alert(this).setTitle("حجم خط الترجمة")
            .setSingleChoiceItems(SubStyle.SIZE_NAMES.toTypedArray(), SubStyle.SIZES.indexOf(SubStyle.size(p))) { d, w -> SubStyle.setSize(p, SubStyle.SIZES[w]); styleSubtitles(); d.dismiss() }.overFilm()
    }
    private fun pickSubBack() {
        val p = getSharedPreferences("enhance", Context.MODE_PRIVATE)
        Ui.Alert(this).setTitle("خلفية الترجمة")
            .setSingleChoiceItems(SubStyle.BACK_NAMES.toTypedArray(), SubStyle.back(p)) { d, w -> SubStyle.setBack(p, w); styleSubtitles(); d.dismiss() }.overFilm()
    }
    private fun stateName(state: Int) = when (state) { Player.STATE_BUFFERING -> "buffering"; Player.STATE_READY -> "ready"; Player.STATE_ENDED -> "ended"; else -> "idle" }
    private fun subShiftName() = "%.1f".format(java.util.Locale.US, Math.abs(subShiftMs) / 1000.0).let {
        when { subShiftMs > 0 -> "مقدَّمة $it ث"; subShiftMs < 0 -> "مؤخَّرة $it ث"; else -> "كما في الملف" }
    }
    /** steps of half and a tenth of a second; the dialog opens again after each so several steps take a few taps */
    private fun pickSubTiming() {
        val steps = listOf("الكلام قبل الترجمة: قدّمها 0.5 ث" to 500, "قدّمها 0.1 ث" to 100, "أخّرها 0.1 ث" to -100, "الترجمة قبل الكلام: أخّرها 0.5 ث" to -500, "كما في الملف" to 0)
        Ui.Alert(this).setTitle("توقيت الترجمة: ${subShiftName()}")
            .setItems(steps.map { it.first }.toTypedArray()) { _, w -> val step = steps[w].second; setSubShift(if (step == 0) 0 else subShiftMs + step); if (step != 0) pickSubTiming() }.overFilm()
    }
    private fun setSubShift(ms: Int) {
        val v = ms.coerceIn(-SUB_SHIFT_MAX_MS, SUB_SHIFT_MAX_MS); if (v == subShiftMs) return
        subShiftMs = v
        // on the playback thread, just before the seek: the subtitles start again from here at the new timing
        for (r in shiftedText) player.createMessage(r).setType(ShiftedText.MSG_SHIFT).setPayload(v * 1000L).send()
        if (player.playbackState != Player.STATE_IDLE) player.seekTo(player.currentPosition)
        addLog("[player] subtitle timing ${v}ms")
    }

    /* ---------- audio track: the film's languages (DASH / HLS / mkv), or stereo and 5.1 of one language ---------- */
    /** one entry of «مسار الصوت»: the tracks of [group] with the same language, name and channels (a DASH set's bitrates stay adaptive) */
    private class AudioChoice(val group: androidx.media3.common.Tracks.Group, val tracks: List<Int>, val name: String, val short: String, val language: String?, val playing: Boolean)
    private var playTestStarted = false

    private fun audioChoices(): List<AudioChoice> {
        val out = LinkedHashMap<String, AudioChoice>()
        for (g in player.currentTracks.groups) {
            if (g.type != C.TRACK_TYPE_AUDIO) continue
            val byName = (0 until g.length).filter { g.isTrackSupported(it) }.groupBy { com.aib.media.TrackNames.audio(g.getTrackFormat(it).label, g.getTrackFormat(it).language, g.getTrackFormat(it).channelCount) }
            for ((n, idx) in byName) {
                val f = g.getTrackFormat(idx[0]); val playing = idx.any { g.isTrackSelected(it) }
                if (n !in out || playing) out[n] = AudioChoice(g, idx, n, com.aib.media.TrackNames.audioShort(f.label, f.language), f.language, playing)
            }
        }
        return out.values.toList()
    }
    private fun selectAudio(a: AudioChoice) {
        player.trackSelectionParameters = player.trackSelectionParameters.buildUpon()
            .setOverrideForType(androidx.media3.common.TrackSelectionOverride(a.group.mediaTrackGroup, a.tracks)).build()
        addLog("[player] audio track: ${a.language ?: "?"} (${a.tracks.size} of its set)")
    }
    private fun pickAudio() {
        val opts = audioChoices()
        if (opts.size < 2) { flash("لهذا الفيلم مسار صوت واحد"); return }
        Ui.Alert(this).setTitle("مسار الصوت")
            .setSingleChoiceItems(opts.map { it.name }.toTypedArray(), opts.indexOfFirst { it.playing }) { d, w -> selectAudio(opts[w]); d.dismiss() }.overFilm()
    }

    /* ---------- stream quality: automatic, or a fixed height when the site offers several ---------- */
    private fun pickQuality() {
        val opts = ArrayList<Pair<String, (() -> Unit)>>()
        opts.add("تلقائي" to {
            player.trackSelectionParameters = player.trackSelectionParameters.buildUpon().clearOverridesOfType(C.TRACK_TYPE_VIDEO).build()
            autoQuality = true
        })
        for (g in player.currentTracks.groups) {
            if (g.type != C.TRACK_TYPE_VIDEO) continue
            val idx = (0 until g.length).filter { g.isTrackSupported(it) }.sortedByDescending { g.getTrackFormat(it).height }
            for (i in idx) {
                val h = g.getTrackFormat(i).height; if (h <= 0 || opts.any { it.first == "${h}p" }) continue
                opts.add("${h}p" to {
                    player.trackSelectionParameters = player.trackSelectionParameters.buildUpon()
                        .setOverrideForType(androidx.media3.common.TrackSelectionOverride(g.mediaTrackGroup, i)).build()
                    qualityBtn.text = "${h}p"; autoQuality = false
                })
            }
        }
        if (opts.size == 1) { flash("الموقع يوفّر جودة واحدة فقط"); return }
        Ui.Alert(this).setTitle("الجودة").setItems(opts.map { it.first }.toTypedArray()) { _, w -> opts[w].second() }.overFilm()
    }

    /* ---------- sound: normal / clear dialogue / night (quiet explosions, loud voices) ---------- */
    private val SOUND_LABELS = arrayOf("🎧 عادي", "🗣 حوار", "🌙 ليلي")
    private var soundMode = 0
    private fun setupSound() {
        try {
            val id = (getSystemService(Context.AUDIO_SERVICE) as AudioManager).generateAudioSessionId()
            player.audioSessionId = id
            eq = android.media.audiofx.Equalizer(0, id)
            loud = android.media.audiofx.LoudnessEnhancer(id)
        } catch (e: Throwable) { addLog("[player] audio effects unavailable: ${e.message}") }
        setSound(getSharedPreferences("enhance", Context.MODE_PRIVATE).getInt("sound", 0))
    }
    private fun setSound(m: Int) {
        soundMode = m.coerceIn(0, SOUND_LABELS.size - 1); eqBtn.text = SOUND_LABELS[soundMode]
        getSharedPreferences("enhance", Context.MODE_PRIVATE).edit().putInt("sound", soundMode).apply()
        try {
            eq?.let { e ->
                val range = e.bandLevelRange // millibels
                for (b in 0 until e.numberOfBands) {
                    val hz = e.getCenterFreq(b.toShort()) / 1000
                    val mb = when (soundMode) {
                        1 -> when { hz < 150 -> -600; hz < 400 -> -200; hz < 1000 -> 200; hz < 5000 -> 600; else -> 200 } // voices forward
                        2 -> when { hz < 150 -> -900; hz < 400 -> -400; hz < 1000 -> 200; hz < 5000 -> 500; else -> 0 }   // night: less boom
                        else -> 0
                    }
                    e.setBandLevel(b.toShort(), mb.coerceIn(range[0].toInt(), range[1].toInt()).toShort())
                }
                e.setEnabled(soundMode != 0)
            }
            loud?.let { it.setTargetGain(when (soundMode) { 1 -> 400; 2 -> 900; else -> 0 }); it.setEnabled(soundMode != 0) }
        } catch (e: Throwable) { addLog("[player] sound mode failed: ${e.message}") }
    }
    override fun onUserLeaveHint() { super.onUserLeaveHint(); if (player.isPlaying) smallWindow() }
    /** the film goes on in Android's small window; false = this phone or its settings do not allow it */
    private fun smallWindow(): Boolean = try {
        val vs = player.videoSize
        val r = if (vs.width > 0 && vs.height > 0) (vs.width * vs.pixelWidthHeightRatio / vs.height).coerceIn(0.42f, 2.39f) else 16f / 9f
        enterPictureInPictureMode(android.app.PictureInPictureParams.Builder().setAspectRatio(android.util.Rational((r * 1000).toInt(), 1000)).build())
    } catch (e: Exception) { addLog("[player] small window refused: $e"); false }
    override fun onPictureInPictureModeChanged(inPip: Boolean, c: android.content.res.Configuration) {
        super.onPictureInPictureModeChanged(inPip, c)
        // back to full screen: the buttons come up and go down again by themselves (they stayed until a tap)
        if (inPip) { bars(false); unlockBtn.visibility = View.GONE } else if (locked) offerUnlock() else showControls()
        showNotice()
        renderer?.pip = inPip && !selfTest // GPU path in the small window; the self-test keeps measuring the paths as they are
        if (pipClose.modeChanged(inPip)) closedSmallWindow()
    }
    /* ---------- AI self-test (Settings > التشخيص > «اختبار الذكاء الاصطناعي»): the built-in 360p clip through this same player ---------- */
    private var selfTest = false
    private var selfTestDone = false
    private var stats: SelfTestStats? = null
    /** the filters' time per frame, measured when the clip's frames are ([SrPipeline.timeFilters]) */
    private var fxTimed = false
    @Volatile private var fxTimes = ""
    private val selfTestStarted = System.currentTimeMillis()

    private fun startSelfTest(r: SrPipeline) {
        val s = stats ?: SelfTestStats().also { stats = it; addLog("[selftest] started") }
        r.measureGpu = true // wait for the GPU on every frame so the GPU and NPU paths are timed the same way
        r.governorOn = false; r.enhancer.useProfile = false // measure the paths themselves: no heat step-down, no sizes skipped from the profile
        r.onFrameTimed = { path, ms, slot, settled ->
            s.add(path, ms, settled, slot?.let { "${it.width}x${it.height}" })
            if (s.done && !fxTimed) { fxTimed = true; r.timeFilters { fxTimes = it; ui.post { finishSelfTest(null) } } }
        }
        // a first NPU compile can take minutes; give up after 10 minutes with what was measured
        ui.postDelayed({ finishSelfTest("timeout after 10 minutes") }, 10 * 60_000L)
    }

    private fun finishSelfTest(problem: String?) {
        if (selfTestDone || isDestroyed) return
        selfTestDone = true
        renderer?.onFrameTimed = null
        if (::player.isInitialized) player.pause()
        val version = try { packageManager.getPackageInfo(packageName, 0).versionName } catch (e: Exception) { "?" }
        val header = listOf(
            "AI Browser $version — AI self-test",
            "device: ${android.os.Build.MANUFACTURER} ${android.os.Build.MODEL}, chip ${com.aib.media.Npu.SOC}, Android ${android.os.Build.VERSION.RELEASE}",
            "clip: built-in 640x360 24 fps (generated test pattern), native player path",
            "time: ${(System.currentTimeMillis() - selfTestStarted) / 1000} s")
        val notes = ArrayList<String>()
        problem?.let { notes.add("problem: $it") }
        renderer?.enhancer?.buckets?.filter { it.state != com.aib.media.SrPolicy.State.IDLE }?.forEach { b ->
            notes.add("model ${b.width}x${b.height}: ${b.state}" + (if (b.testMs > 0) ", load test ${b.testMs} ms" else "") + (if (b.backend.isNotEmpty()) " (${b.backend})" else ""))
        }
        if (renderer?.enhancer?.available == false) notes.add("NPU runtime not available on this device: GPU path")
        renderer?.outputNote?.takeIf { it.isNotEmpty() }?.let { notes.add("output: $it") }
        renderer?.planesNote?.takeIf { it.isNotEmpty() }?.let { notes.add("8-bit model output: $it") }
        if (fxTimes.isNotEmpty()) notes.add(fxTimes)
        synchronized(log) { log.filter { it.startsWith("[player] SR ") }.takeLast(8) }.forEach { notes.add(it) }
        val text = (stats ?: SelfTestStats()).report(header, notes)
        try { java.io.File(filesDir, "selftest.txt").writeText(text) } catch (e: Exception) { addLog("[player] self test not kept for the report: $e") }
        text.lines().forEach { android.util.Log.i(SELFTEST_TAG, it) }
        android.util.Log.i(SELFTEST_TAG, "SELFTEST DONE")
        addLog("[selftest] done: " + text.lines().firstOrNull { it.startsWith("path:") })
        showSelfTestReport(text)
    }

    private fun showSelfTestReport(text: String) {
        val panel = LinearLayout(this).apply { orientation = LinearLayout.VERTICAL; setPadding(dp(20), dp(16), dp(20), dp(16)); background = Ui.glass(this@PlayerActivity, 28, Ui.PANE) }
        panel.addView(TextView(this).apply { this.text = "نتيجة اختبار الذكاء الاصطناعي"; textSize = 18f; setTextColor(Color.WHITE) })
        val body = TextView(this).apply { this.text = text; textSize = 13f; setTextColor(0xFFE6E6E6.toInt()); setTextIsSelectable(true); textDirection = View.TEXT_DIRECTION_LTR; setPadding(0, dp(10), 0, dp(10)) }
        panel.addView(android.widget.ScrollView(this).apply { addView(body) }, LinearLayout.LayoutParams(-1, 0, 1f))
        val row = LinearLayout(this).apply { orientation = LinearLayout.HORIZONTAL; gravity = Gravity.END }
        row.addView(btn("نسخ") {
            (getSystemService(Context.CLIPBOARD_SERVICE) as android.content.ClipboardManager).setPrimaryClip(android.content.ClipData.newPlainText("AI self-test", text))
            flash("تم النسخ")
        }, LinearLayout.LayoutParams(-2, dp(48)).apply { setMargins(0, 0, dp(10), 0) })
        row.addView(btn("إغلاق") { finish() }, LinearLayout.LayoutParams(-2, dp(48)))
        panel.addView(row)
        controls.visibility = View.GONE
        (window.decorView.findViewById<View>(android.R.id.content) as FrameLayout).addView(panel, FrameLayout.LayoutParams(-1, -1).apply { setMargins(dp(40), dp(24), dp(40), dp(24)) })
        ui.removeCallbacks(hideControls)
    }

    override fun onDestroy() {
        ui.removeCallbacksAndMessages(null)
        saveResume()
        try { eq?.release(); loud?.release() } catch (e: Throwable) { }
        if (::player.isInitialized) player.release()
        renderer?.stop(); renderer = null
        ExitReport.note("[player] closed")
        if (playTest) mirror = null
        countOut()
        super.onDestroy()
    }
}

/**
 * Subtitle timing (CC > «التوقيت»): the text renderer works [shiftUs] ahead of the film, so a positive value shows each line
 * earlier and a negative one later. ExoPlayer's TextRenderer is final, so it is wrapped, and what the player does only for an
 * object of that class (RendererHolder checks it) is done here: it is told where the film ends. With subtitles later than the
 * film, its last lines can fall after the end; it says it has read its stream once the film is there, or the film would wait
 * for them before it ends. [shiftUs] changes on the playback thread ([MSG_SHIFT]) and a seek follows.
 */
@androidx.annotation.OptIn(markerClass = [androidx.media3.common.util.UnstableApi::class])
private class ShiftedText(private val text: Renderer, private var shiftUs: Long) : ForwardingRenderer(text) {
    companion object { const val MSG_SHIFT = Renderer.MSG_CUSTOM_BASE + 1 }
    private var timeline = Timeline.EMPTY
    private var periodUid: Any? = null
    private var offsetUs = 0L
    /** the film's position at the last render or reset, in renderer time */
    private var lastUs = C.TIME_UNSET

    override fun handleMessage(messageType: Int, message: Any?) { if (messageType == MSG_SHIFT) shiftUs = message as Long else super.handleMessage(messageType, message) }
    override fun setTimeline(timeline: Timeline) { this.timeline = timeline; super.setTimeline(timeline) }
    override fun enable(configuration: RendererConfiguration, formats: Array<Format>, stream: SampleStream, positionUs: Long, joining: Boolean,
                        mayRenderStartOfStream: Boolean, startPositionUs: Long, offsetUs: Long, mediaPeriodId: MediaSource.MediaPeriodId) {
        this.offsetUs = offsetUs; periodUid = mediaPeriodId.periodUid; lastUs = startPositionUs
        super.enable(configuration, formats, stream, positionUs + shiftUs, joining, mayRenderStartOfStream, startPositionUs + shiftUs, offsetUs, mediaPeriodId)
    }
    override fun replaceStream(formats: Array<Format>, stream: SampleStream, startPositionUs: Long, offsetUs: Long, mediaPeriodId: MediaSource.MediaPeriodId) {
        this.offsetUs = offsetUs; periodUid = mediaPeriodId.periodUid
        super.replaceStream(formats, stream, startPositionUs, offsetUs, mediaPeriodId)
    }
    override fun resetPosition(positionUs: Long, sampleStreamIsResetToKeyFrame: Boolean) { lastUs = positionUs; super.resetPosition(positionUs + shiftUs, sampleStreamIsResetToKeyFrame) }
    override fun render(positionUs: Long, elapsedRealtimeUs: Long) { lastUs = positionUs; super.render(positionUs + shiftUs, elapsedRealtimeUs) }

    /** where the film's stream ends in renderer time, as the player computes it for a TextRenderer; UNSET when unknown (live) */
    private fun endUs(): Long {
        val uid = periodUid ?: return C.TIME_UNSET
        if (timeline.getIndexOfPeriod(uid) == C.INDEX_UNSET) return C.TIME_UNSET
        val d = timeline.getPeriodByUid(uid, Timeline.Period()).durationUs
        return if (d == C.TIME_UNSET) C.TIME_UNSET else offsetUs + d
    }
    override fun setCurrentStreamFinal() {
        super.setCurrentStreamFinal()
        val end = endUs()
        (text as? TextRenderer)?.setFinalStreamEndPositionUs(if (end == C.TIME_UNSET) C.TIME_UNSET else end + shiftUs)
    }
    override fun hasReadStreamToEnd(): Boolean {
        if (super.hasReadStreamToEnd()) return true
        if (shiftUs >= 0 || lastUs == C.TIME_UNSET) return false
        val end = endUs()
        return end != C.TIME_UNSET && lastUs >= end
    }
}

/**
 * The subtitles that are pictures (PGS of Blu-ray rips, DVB, VobSub): they have no text for the subtitle view. Each cue says where its
 * picture goes and how large it is, in parts of the film's width and height; [aspect] is the film's (0 = not known yet).
 */
private class CuePictures(c: Context, private val aspect: () -> Float) : View(c) {
    private val paint = android.graphics.Paint(android.graphics.Paint.FILTER_BITMAP_FLAG)
    var cues: List<androidx.media3.common.text.Cue> = emptyList()
        set(v) { if (field.isNotEmpty() || v.isNotEmpty()) invalidate(); field = v }
    /** room the buttons take at the bottom: a line that would be under them goes up */
    var lift = 0
        set(v) { if (field != v && cues.isNotEmpty()) invalidate(); field = v }
    override fun onDraw(canvas: android.graphics.Canvas) {
        if (cues.isEmpty()) return
        val film = com.aib.media.SrPolicy.fitRect(width, height, aspect().takeIf { it > 0 } ?: (width.toFloat() / height))
        val unset = androidx.media3.common.text.Cue.DIMEN_UNSET
        fun back(anchor: Int, size: Float) = when (anchor) { androidx.media3.common.text.Cue.ANCHOR_TYPE_MIDDLE -> size / 2; androidx.media3.common.text.Cue.ANCHOR_TYPE_END -> size; else -> 0f }
        for (q in cues) {
            val b = q.bitmap ?: continue
            if (q.size == unset || q.position == unset || q.line == unset) continue
            val w = film[2] * q.size
            val h = if (q.bitmapHeight != unset) film[3] * q.bitmapHeight else w * b.height / b.width
            val x = film[0] + film[2] * q.position - back(q.positionAnchor, w)
            var y = film[1] + film[3] * q.line - back(q.lineAnchor, h)
            if (y + h > height - lift) y = Math.max(0f, height - lift - h)
            canvas.drawBitmap(b, null, android.graphics.RectF(x, y, x + w, y + h), paint)
        }
    }
}
