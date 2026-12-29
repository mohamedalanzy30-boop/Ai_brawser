package com.aib.media

import android.content.Context
import android.os.Build
import java.io.File

/**
 * Measures and keeps this phone's [DeviceProfile] (filesDir/device_profile.txt).
 * - Chip, HTP version, HDR screen and screen height: measured at app start whenever the app version, the system build
 *   (Build.FINGERPRINT) or the NPU pack changed. Cheap: no model is run.
 * - Neural ms per size and backend: filled in by the player's own load test (the first time a movie needs that size)
 *   and by the in-app AI self-test; no extra NPU work in the background. A size measured too slow is skipped later.
 * - WebGPU: reported by the page engine (navigator.gpu adapter) through the browser.
 */
object DeviceProfiles {
    private const val FILE = "device_profile.txt"
    @Volatile private var cached: DeviceProfile? = null

    /** Board platform code name for Android 11 and older (no SOC_MODEL there): Qualcomm phones set Build.BOARD to it
     *  ("lahaina" = SM8350...). No hidden system-property calls. */
    private fun platform(): String = Build.BOARD ?: ""

    /** HTP version of this phone (0 = none / unknown), without reading the saved profile. */
    fun htp(): Int = HtpMap.htpOf(Npu.SOC, platform())

    /** The app's version code (0: the system does not say). */
    fun appVersion(ctx: Context): Long = try {
        val pi = ctx.packageManager.getPackageInfo(ctx.packageName, 0)
        if (Build.VERSION.SDK_INT >= 28) pi.longVersionCode else @Suppress("DEPRECATION") pi.versionCode.toLong()
    } catch (e: Exception) { 0L }

    /** App version + system build + installed pack: when this changes the profile is measured again. */
    fun measuredFor(ctx: Context): String {
        val vc = appVersion(ctx)
        val pack = if (Packs.enabled) Packs.installed(ctx, htp())?.sha256?.take(12) ?: "none" else "apk"
        return "$vc|${Build.FINGERPRINT}|$pack"
    }

    /** The saved profile, measured again first when it is stale. Safe on any thread (reads two small files). */
    @Synchronized fun current(ctx: Context): DeviceProfile {
        val want = measuredFor(ctx)
        cached?.let { if (!DeviceProfile.stale(it, want)) return it }
        val f = File(ctx.filesDir, FILE)
        val saved = try { DeviceProfile.decode(f.takeIf { it.isFile }?.readText()) } catch (e: Exception) { null }
        val p = if (!DeviceProfile.stale(saved, want)) saved!! else measureStatic(ctx, want, saved).also { save(ctx, it) }
        cached = p
        return p
    }

    private fun measureStatic(ctx: Context, want: String, old: DeviceProfile?): DeviceProfile {
        val dm = ctx.resources.displayMetrics
        var w = dm.widthPixels; var h = dm.heightPixels
        val hdr = try {
            val d = (ctx.getSystemService(Context.DISPLAY_SERVICE) as android.hardware.display.DisplayManager).getDisplay(android.view.Display.DEFAULT_DISPLAY)
            if (Build.VERSION.SDK_INT >= 30) { val m = d.mode; w = m.physicalWidth; h = m.physicalHeight } else { val pt = android.graphics.Point(); @Suppress("DEPRECATION") d.getRealSize(pt); w = pt.x; h = pt.y }
            @Suppress("DEPRECATION")
            val types = d.hdrCapabilities?.supportedHdrTypes
            types?.isNotEmpty() == true
        } catch (e: Exception) { false }
        // neural times belong to the old app / system / pack: dropped. WebGPU is kept until the page engine reports again.
        return DeviceProfile(Npu.SOC, htp(), emptyMap(), old?.webGpu == true, hdr, minOf(w, h), want, System.currentTimeMillis())
    }

    private fun save(ctx: Context, p: DeviceProfile) {
        try { val t = File(ctx.filesDir, "$FILE.tmp"); t.writeText(p.encode()); java.nio.file.Files.move(t.toPath(), File(ctx.filesDir, FILE).toPath(), java.nio.file.StandardCopyOption.REPLACE_EXISTING) }
        catch (e: Exception) { android.util.Log.w("AIB", "[player] device profile not kept: $e") } // measured again next time
    }

    @Synchronized private fun update(ctx: Context, f: (DeviceProfile) -> DeviceProfile) {
        val p = f(current(ctx)); cached = p; save(ctx, p)
    }

    /** The player's load test measured [ms] for this size on [backend] (Npu.Backend tag). */
    fun recordNeural(ctx: Context, w: Int, h: Int, backend: String, ms: Double) = update(ctx) { it.withNeural(w, h, backend, ms) }

    /** The page engine found (or did not find) a WebGPU adapter. */
    fun setWebGpu(ctx: Context, ok: Boolean) { if (current(ctx).webGpu != ok) update(ctx) { it.copy(webGpu = ok) } }

    /** Settings «إعادة القياس»: forget the neural times (each size is measured again the next time a movie needs it). */
    fun resetNeural(ctx: Context) = update(ctx) { it.copy(neuralMs = emptyMap(), measuredAt = System.currentTimeMillis()) }
}
