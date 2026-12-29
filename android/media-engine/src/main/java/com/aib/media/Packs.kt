package com.aib.media

import android.content.Context
import java.io.File

/**
 * Downloaded NPU packs on this phone: filesDir/packs/V<htp>/{lib,model}/. The app hands over its built-in list with
 * [configure] at start (empty in the normal build: then nothing here is ever used and everything comes from the APK).
 */
object Packs {
    @Volatile var catalog: List<PackCatalog.Pack> = emptyList(); private set
    @Volatile var baseUrl: String = ""; private set

    /** @param list the build's pack list (BuildConfig.NPU_PACKS), @param url release folder the packs are downloaded from */
    fun configure(list: String, url: String) { catalog = PackCatalog.parse(list); baseUrl = url }

    /** This build downloads its NPU libraries and models instead of carrying them. */
    val enabled get() = catalog.isNotEmpty()

    fun forHtp(htp: Int) = catalog.firstOrNull { it.htp == htp }
    fun dir(ctx: Context, htp: Int) = File(ctx.filesDir, "packs/V$htp")
    fun libDir(ctx: Context, htp: Int) = File(dir(ctx, htp), "lib")
    fun partFile(ctx: Context, p: PackCatalog.Pack) = File(ctx.filesDir, "packs/${p.file}.part")

    /** The pack for [htp] when it is downloaded, verified and unpacked for THIS build's list; null otherwise. */
    fun installed(ctx: Context, htp: Int): PackCatalog.Pack? = forHtp(htp)?.takeIf { PackInstaller.installed(dir(ctx, htp), it.sha256) }

    /** Pack for this phone (its HTP version from [DeviceProfiles]), or null. */
    fun active(ctx: Context): PackCatalog.Pack? = if (!enabled) null else installed(ctx, DeviceProfiles.htp())

    /** Packs left from an older build (another list) take ~100 MB each: removed. */
    fun cleanStale(ctx: Context) {
        File(ctx.filesDir, "packs").listFiles()?.forEach { f ->
            val htp = f.name.removePrefix("V").toIntOrNull()
            val keep = when {
                f.isDirectory && htp != null -> installed(ctx, htp) != null
                f.name.endsWith(".part") -> catalog.any { "${it.file}.part" == f.name }
                else -> false
            }
            if (!keep) f.deleteRecursively()
        }
    }

    fun remove(ctx: Context, htp: Int) { dir(ctx, htp).deleteRecursively(); forHtp(htp)?.let { partFile(ctx, it).delete() } }

    /** A video model by file name: from the installed pack when there is one, else from the APK's assets (as before). */
    fun modelBytes(ctx: Context, name: String): ByteArray? {
        // an unreadable pack file must not take the player down: the model inside the APK (if any) is the next choice
        try { active(ctx)?.let { p -> File(dir(ctx, p.htp), "model/$name").takeIf { it.isFile }?.let { return it.readBytes() } } } catch (x: Exception) { android.util.Log.w("AIB", "[player] pack model $name not read: $x") }
        return try { ctx.assets.open("model/$name").use { it.readBytes() } } catch (x: Exception) { null }
    }
}
