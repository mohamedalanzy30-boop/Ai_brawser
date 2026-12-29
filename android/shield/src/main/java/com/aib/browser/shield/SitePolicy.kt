package com.aib.browser.shield

import android.content.Context
import org.json.JSONObject

/** Camera / microphone / location for one site: ask every time (default), always allow, or always block. */
enum class Perm { ASK, ALLOW, BLOCK }

/**
 * What one site is allowed to do. A null switch follows the global setting in ✨ (so changing the global setting still
 * reaches every site that was never changed by hand); a value set here wins for this site and its subdomains.
 */
data class SitePolicy(
    val adblock: Boolean? = null,
    val enhance: Boolean? = null,
    val dark: Boolean? = null,
    /** third-party cookies (embedded players, sign-in): allowed everywhere unless a site is set to block them */
    val thirdPartyCookies: Boolean? = null,
    val popups: Boolean? = null,
    val antiFp: Boolean? = null,
    val cookieBanner: Boolean? = null,
    val camera: Perm = Perm.ASK,
    val mic: Perm = Perm.ASK,
    val location: Perm = Perm.ASK,
    /** «نسخة سطح المكتب»: the site gets a desktop browser's identity (full site instead of the mobile one) */
    val desktop: Boolean? = null,
    /** «السماح بـJavaScript»: false = no script runs on the site's pages, in any of their frames (null = on, as everywhere) */
    val javascript: Boolean? = null,
) {
    val isDefault get() = this == SitePolicy()

    /** «الموقع لا يعمل؟»: what can break a site is switched off for it (ad blocking, pop-up blocking, fingerprint masking, cookie-banner hiding). */
    fun relaxed() = copy(adblock = false, popups = false, antiFp = false, cookieBanner = false)
    val isRelaxed get() = adblock == false && popups == false && antiFp == false && cookieBanner == false
    /** Undo [relaxed]: those four follow the global settings again. */
    fun protectedAgain() = copy(adblock = null, popups = null, antiFp = null, cookieBanner = null)

    fun toJson(): JSONObject = JSONObject().apply {
        fun b(k: String, v: Boolean?) { if (v != null) put(k, v) }
        b("ab", adblock); b("en", enhance); b("dk", dark); b("tc", thirdPartyCookies); b("pp", popups); b("fp", antiFp); b("ck", cookieBanner); b("dt", desktop); b("js", javascript)
        if (camera != Perm.ASK) put("cam", camera.name)
        if (mic != Perm.ASK) put("mic", mic.name)
        if (location != Perm.ASK) put("loc", location.name)
    }

    companion object {
        fun fromJson(o: JSONObject): SitePolicy {
            fun b(k: String): Boolean? = if (o.has(k)) o.optBoolean(k) else null
            fun p(k: String): Perm = try { Perm.valueOf(o.optString(k, "ASK")) } catch (e: Exception) { Perm.ASK }
            return SitePolicy(b("ab"), b("en"), b("dk"), b("tc"), b("pp"), b("fp"), b("ck"), p("cam"), p("mic"), p("loc"), b("dt"), b("js"))
        }
    }
}

/** Immutable registry: site key (registrable domain, or an exact host) -> policy. Safe to read from any thread. */
class SitePolicies(val map: Map<String, SitePolicy> = emptyMap()) {
    /** The key a change made on [host] is stored under: the whole site (www.x.com, m.x.com and x.com share it). */
    fun keyFor(host: String?): String = HostLists.site(host)

    /** Policy for [host]: the exact host first, then each parent domain (a.b.example.com -> b.example.com -> example.com). */
    fun lookup(host: String?): SitePolicy {
        if (host.isNullOrEmpty() || map.isEmpty()) return SitePolicy()
        var h = host.lowercase().trimEnd('.')
        while (true) {
            map[h]?.let { return it }
            val i = h.indexOf('.')
            if (i < 0 || h.indexOf('.', i + 1) < 0) return SitePolicy() // never down to a bare TLD
            h = h.substring(i + 1)
        }
    }

    /** A copy with [p] stored for the site of [host]; a policy back to all defaults is removed. */
    fun with(host: String?, p: SitePolicy): SitePolicies {
        val k = keyFor(host)
        if (k.isEmpty()) return this
        val m = LinkedHashMap(map)
        if (p.isDefault) m.remove(k) else m[k] = p
        return SitePolicies(m)
    }
    fun without(host: String?): SitePolicies = SitePolicies(LinkedHashMap(map).apply { remove(keyFor(host)) })

    /**
     * «استيراد من ملف»: [file]'s rules over these. A switch the file sets wins and one it leaves to the global setting keeps
     * this phone's. A file cannot grant the camera, the microphone or the location: only its «block» comes in, and its
     * «allow» keeps what the phone has (the site asks again).
     */
    fun imported(file: Map<String, SitePolicy>): SitePolicies {
        val m = LinkedHashMap(map)
        for ((k, f) in file) {
            val cur = m[k] ?: SitePolicy()
            fun perm(v: Perm, old: Perm) = if (v == Perm.BLOCK) Perm.BLOCK else old
            val p = SitePolicy(f.adblock ?: cur.adblock, f.enhance ?: cur.enhance, f.dark ?: cur.dark, f.thirdPartyCookies ?: cur.thirdPartyCookies,
                f.popups ?: cur.popups, f.antiFp ?: cur.antiFp, f.cookieBanner ?: cur.cookieBanner,
                perm(f.camera, cur.camera), perm(f.mic, cur.mic), perm(f.location, cur.location), f.desktop ?: cur.desktop, f.javascript ?: cur.javascript)
            if (p.isDefault) m.remove(k) else m[k] = p
        }
        return SitePolicies(m)
    }

    fun toJson(): JSONObject = JSONObject().apply { for ((k, v) in map) put(k, v.toJson()) }

    /**
     * What the document-start script needs to decide per page (it runs in every frame, before the site's scripts):
     * {"site":{"ab":0|1,"fp":0|1,"ck":0|1,"en":0|1,"pp":0|1}} with only the switches set by hand. Sites without one are left out.
     */
    fun jsMap(): String {
        val o = JSONObject()
        for ((k, p) in map) {
            val e = JSONObject()
            fun b(n: String, v: Boolean?) { if (v != null) e.put(n, if (v) 1 else 0) }
            b("ab", p.adblock); b("fp", p.antiFp); b("ck", p.cookieBanner); b("en", p.enhance); b("pp", p.popups)
            if (e.length() > 0) o.put(k, e)
        }
        return o.toString()
    }

    companion object {
        /** [damaged] is told when there are rules that cannot be read. */
        fun fromJson(s: String?, damaged: () -> Unit = {}): SitePolicies {
            if (s.isNullOrBlank()) return SitePolicies()
            return try {
                val o = JSONObject(s)
                val m = LinkedHashMap<String, SitePolicy>()
                for (k in o.keys()) o.optJSONObject(k)?.let { m[k] = SitePolicy.fromJson(it) }
                SitePolicies(m)
            } catch (e: Exception) { damaged(); SitePolicies() }
        }
    }
}

/** Kept on the phone only (SharedPreferences "sites"); nothing is sent anywhere. */
object SitePolicyStore {
    @Volatile private var cache: SitePolicies? = null
    private fun prefs(c: Context) = c.getSharedPreferences("sites", Context.MODE_PRIVATE)
    fun load(c: Context): SitePolicies = cache ?: SitePolicies.fromJson(prefs(c).getString("policies", null)) { android.util.Log.w("AIB", "[AIB] site rules not read: not JSON") }.also { cache = it }
    fun save(c: Context, p: SitePolicies) { cache = p; prefs(c).edit().putString("policies", p.toJson().toString()).apply() }
}
