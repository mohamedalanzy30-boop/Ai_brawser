package com.aib.browser.shield

/**
 * Whether the person's proxy is in force. FAIL CLOSED: from the moment a proxy is wanted, WebView pages may load only once
 * the override is confirmed ([Phase.READY]); while it is being set ([Phase.APPLYING]) or when it could not be set
 * ([Phase.FAILED]) every page request is answered with the explanation page instead of going to the network, so a person who
 * asked for a proxy never browses with the real address by accident. Only [Phase.OFF] (the person's own choice) loads directly.
 * Thread-safe: read by WebView's network thread (shouldInterceptRequest), written on the main thread.
 */
class ProxyGate {
    enum class Phase { OFF, APPLYING, READY, FAILED }
    /** why [Phase.FAILED] (the page and the sheet explain each one in Arabic) */
    enum class Reason {
        NONE,
        /** the installed WebView has no proxy override (WebViewFeature.PROXY_OVERRIDE) */
        UNSUPPORTED,
        /** WebView refused the rule (for example a SOCKS5 rule on a WebView that does not know it) */
        REJECTED,
        /** the override was not confirmed within the time limit */
        TIMEOUT,
        /** assets/webrtc_guard.js is missing or empty: without it a page could learn the real address through WebRTC */
        NO_GUARD,
        /** the WebView cannot run scripts at document start, so the WebRTC guard could not be installed */
        NO_SCRIPTS,
        /** the stored proxy cannot be read (damaged or tampered preference) */
        BAD_CONFIG,
        /** the proxy needs a password that is no longer available (the Keystore key was lost) */
        NO_PASSWORD,
        /** the WebRTC guard could not be registered in ONE web view (a tab or a pop-up): that view loads nothing while a proxy is wanted */
        GUARD,
    }

    @Volatile var phase = Phase.OFF; private set
    @Volatile var reason = Reason.NONE; private set
    /** the proxy in force (or being set); null when off or when the stored one is unreadable */
    @Volatile var config: ProxyConfig? = null; private set
    @Volatile var generation = 0; private set

    /** a proxy is wanted (whatever state it is in) */
    val wanted get() = phase != Phase.OFF
    /** WebView requests must not reach the network now */
    val blocksWeb get() = phase == Phase.APPLYING || phase == Phase.FAILED
    /**
     * the app's own java.net connections (list updates, playlist probes, the native player, NPU packs) must not go out at all:
     * the proxy's settings are unusable, or it is SOCKS5. Android's bundled HTTP client looks up the target's name on this phone
     * before it talks SOCKS (only an HTTP proxy gets the name to resolve), which would show every site name to the local
     * network; WebView does not do that, so pages still work through SOCKS5.
     */
    val blocksApp get() = wanted && config.let { it == null || it.type == ProxyType.SOCKS5 }
    /** the value of `__AIB_RELAY_ONLY` that the WebRTC guard script gets: true whenever a proxy is wanted */
    val relayOnly get() = wanted

    /** A proxy is wanted: pages wait until [applied]. Returns the generation that [applied] / [failed] must quote. */
    @Synchronized fun want(c: ProxyConfig): Int { config = c; phase = Phase.APPLYING; reason = Reason.NONE; return ++generation }
    @Synchronized fun applied(gen: Int): Boolean { if (gen != generation || phase != Phase.APPLYING) return false; phase = Phase.READY; return true }
    @Synchronized fun failed(gen: Int, why: Reason): Boolean { if (gen != generation || phase != Phase.APPLYING) return false; phase = Phase.FAILED; reason = why; return true }
    /** A proxy is wanted but its configuration cannot be used: nothing connects until the person turns it off or fixes it. */
    @Synchronized fun broken(why: Reason) { config = null; phase = Phase.FAILED; reason = why; generation++ }
    @Synchronized fun off() { config = null; phase = Phase.OFF; reason = Reason.NONE; generation++ }
}

/**
 * Answers to a proxy's password challenge, at most [max] per key within [windowMs]: a wrong password is asked again by the
 * network stack and would otherwise be sent in a loop (and locks the account at some providers).
 */
class AuthTries(private val max: Int = 2, private val windowMs: Long = 30_000, private val clock: () -> Long = System::currentTimeMillis) {
    private val seen = HashMap<String, ArrayList<Long>>()
    @Synchronized fun allow(key: String): Boolean {
        val t = clock()
        if (seen.size > 256) seen.clear()
        val l = seen.getOrPut(key) { ArrayList() }
        l.removeAll { t - it > windowMs }
        if (l.size >= max) return false
        l.add(t); return true
    }
    @Synchronized fun reset() = seen.clear()
}
