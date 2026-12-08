package com.aib.browser.shield

/*
 * The proxy the person owns (two slots: «الوسيط 1», «الوسيط 2»): what may be typed, how it is stored, and the exact rule
 * WebView gets. Pure JVM, unit-tested (ProxyConfigTest). The app has no proxy of its own and none is ever suggested,
 * fetched or defaulted: a proxy exists only when its host was typed here.
 */

enum class ProxyType(val tag: String, val scheme: String, val label: String) {
    HTTP("http", "http", "HTTP"),
    SOCKS5("socks5", "socks5", "SOCKS5");

    companion object { fun of(tag: String?): ProxyType? = entries.firstOrNull { it.tag == tag } }
}

/** What goes into androidx.webkit ProxyConfig.Builder (ProxyControl.kt applies it): one rule for every scheme, no bypass of any kind. */
class ProxyPlan(
    /** addProxyRule(url, MATCH_ALL_SCHEMES): http, https, ws, wss, ftp all go through the proxy */
    val rules: List<String>,
    /** addBypassRule(...): always empty. The only host that never reaches the network, appassets.min.local, is answered by
     *  shouldInterceptRequest before any request is made, so it needs no rule. */
    val bypass: List<String>,
    /** removeImplicitRules(): WebView would otherwise send localhost, 127.0.0.0/8 and link-local addresses around the proxy */
    val removeImplicitRules: Boolean,
)

/**
 * One proxy slot. [password] lives in memory only while it is needed (the stored copy is encrypted: ProxyStore).
 * [toString] never prints it (nor the user name), so a log line or a crash report cannot leak it.
 */
data class ProxyConfig(val slot: Int, val type: ProxyType, val host: String, val port: Int, val user: String = "", val password: String = "") {
    val hasAuth get() = user.isNotEmpty()

    override fun toString() = "ProxyConfig(slot=$slot, ${type.tag}, port=$port, user=${if (user.isEmpty()) "-" else "set"}, password=${if (password.isEmpty()) "-" else "***"})"

    /** the host as it is written inside a URL: IPv6 literals in brackets */
    fun urlHost() = if (host.contains(':')) "[$host]" else host

    /** "http://host:port" / "socks5://host:port": Chromium's proxy-rule syntax (socks5 = the proxy resolves the names) */
    fun rule() = "${type.scheme}://${urlHost()}:$port"

    fun plan() = ProxyPlan(rules = listOf(rule()), bypass = emptyList(), removeImplicitRules = true)

    /** a proxy or authentication challenge from [requestingHost] / [requestingAddress]:[requestingPort] is this proxy's */
    fun isEndpoint(requestingHost: String?, requestingAddress: String?, requestingPort: Int): Boolean {
        if (requestingPort != port) return false
        val h = host.lowercase()
        fun norm(s: String?) = s?.trim()?.removePrefix("[")?.removeSuffix("]")?.lowercase()
        return norm(requestingHost) == h || norm(requestingAddress) == h
    }

    /** WebView names the host that asks for a password (maybe with ":port", IPv6 in brackets): is it this proxy's? */
    fun isHost(raw: String?): Boolean {
        var x = raw?.trim()?.lowercase() ?: return false
        if (x.startsWith("[")) {
            val e = x.indexOf(']'); if (e < 0) return false
            val rest = x.substring(e + 1); if (rest.isNotEmpty() && rest != ":$port") return false
            x = x.substring(1, e)
        } else if (x.count { it == ':' } == 1) { if (x.substringAfter(':') != "$port") return false; x = x.substringBefore(':') }
        return x == host
    }

    /** everything except the password and the user name's meaning: "1;http;proxy.example.com;8080;<user>" (percent-encoded fields) */
    fun encodePublic() = listOf("1", type.tag, pct(host), "$port", pct(user)).joinToString(";")

    companion object {
        const val SLOTS = 2

        /** The stored form back; null when it is not a valid proxy (a tampered or damaged preference is no proxy at all). */
        fun decodePublic(slot: Int, s: String?, password: String = ""): ProxyConfig? {
            val p = s?.split(";") ?: return null
            if (p.size != 5 || p[0] != "1") return null
            val type = ProxyType.of(p[1]) ?: return null
            val host = unpct(p[2]) ?: return null
            val user = unpct(p[4]) ?: return null
            return (validate(slot, type, host, p[3], user, password) as? ProxyCheck.Ok)?.config
        }

        /** Validates what was typed. Host: DNS name or IPv4/IPv6 literal only (no scheme, path, space, user@); port 1..65535. */
        fun validate(slot: Int, type: ProxyType, hostText: String, portText: String, user: String, password: String): ProxyCheck {
            if (slot !in 1..SLOTS) return ProxyCheck.Bad("slot", "رقم الوسيط غير صالح")
            val h = ProxyHost.parse(hostText)
            if (h.error != null) return ProxyCheck.Bad("host", h.error)
            val pt = portText.trim()
            val port = if (pt.length in 1..5 && pt.all { it in '0'..'9' }) pt.toInt() else -1
            if (port !in 1..65535) return ProxyCheck.Bad("port", "المنفذ رقم بين 1 و65535")
            if (user.length > 128 || user.any { it.isISOControl() } || user.contains(':'))
                return ProxyCheck.Bad("user", "اسم المستخدم لا يحتوي نقطتين (:) ولا رموز تحكم")
            if (password.length > 256 || password.any { it.isISOControl() }) return ProxyCheck.Bad("password", "كلمة المرور غير صالحة")
            if (user.isEmpty() && password.isNotEmpty()) return ProxyCheck.Bad("user", "كلمة المرور تحتاج اسم مستخدم")
            // Chromium's SOCKS5 client offers only "no authentication" (RFC 1928 method 0), so WebView could never log in
            if (type == ProxyType.SOCKS5 && user.isNotEmpty())
                return ProxyCheck.Bad("user", "SOCKS5 مع اسم مستخدم غير مدعوم في المتصفح، استعمل وسيط HTTP أو نفقاً محلياً بلا كلمة مرور")
            return ProxyCheck.Ok(ProxyConfig(slot, type, h.host!!, port, user, password))
        }

        private const val SAFE = "ABCDEFGHIJKLMNOPQRSTUVWXYZabcdefghijklmnopqrstuvwxyz0123456789._~-"
        internal fun pct(s: String): String {
            val sb = StringBuilder()
            for (b in s.toByteArray(Charsets.UTF_8)) {
                val c = (b.toInt() and 0xFF)
                if (c < 128 && SAFE.indexOf(c.toChar()) >= 0) sb.append(c.toChar()) else sb.append('%').append("0123456789ABCDEF"[c shr 4]).append("0123456789ABCDEF"[c and 15])
            }
            return sb.toString()
        }
        internal fun unpct(s: String): String? {
            val out = java.io.ByteArrayOutputStream(); var i = 0
            while (i < s.length) {
                val c = s[i]
                if (c == '%') {
                    val hi = if (i + 2 < s.length) Character.digit(s[i + 1], 16) else -1
                    val lo = if (i + 2 < s.length) Character.digit(s[i + 2], 16) else -1
                    if (hi < 0 || lo < 0) return null
                    out.write(hi * 16 + lo); i += 3
                } else if (c.code < 128) { out.write(c.code); i++ } else return null
            }
            return String(out.toByteArray(), Charsets.UTF_8)
        }
    }
}

sealed class ProxyCheck {
    class Ok(val config: ProxyConfig) : ProxyCheck()
    /** [field] is host / port / user / password / slot; [message] is Arabic, shown under the editor */
    class Bad(val field: String, val message: String) : ProxyCheck()
}

/**
 * The address of the proxy. A DNS name or an IPv4 / IPv6 literal, nothing else. Loopback is allowed only as `localhost`,
 * 127.0.0.1 and ::1 (people run local tunnels: Tor, SSH -D, Shadowsocks); private LAN addresses are allowed (a proxy at home);
 * link-local, multicast, "this network" and unspecified addresses are not (never a proxy). No DNS lookup happens here.
 */
object ProxyHost {
    class Parsed(val host: String?, val error: String?)
    private fun bad(m: String) = Parsed(null, m)

    fun parse(raw: String): Parsed {
        var h = raw.trim()
        if (h.isEmpty()) return bad("اكتب عنوان الوسيط (مثل proxy.example.com أو 192.168.1.5)")
        if (h.startsWith("[") && h.endsWith("]")) h = h.substring(1, h.length - 1)
        if (h.contains("://") || h.any { it.isWhitespace() || it in "/\\@?#%" })
            return bad("اكتب العنوان فقط، بدون http:// ولا مسار ولا مستخدم@ (المنفذ في خانته)")
        if (h.any { it.code !in 33..126 }) return bad("العنوان بأحرف لاتينية وأرقام فقط")
        if (h.contains(':')) return ipv6(h.lowercase())
        if (h.all { it in '0'..'9' || it == '.' }) return ipv4(h)
        return dnsName(h.lowercase())
    }

    private fun ipv4(h: String): Parsed {
        val parts = h.split('.')
        val bad = bad("عنوان IP غير صالح")
        if (parts.size != 4) return bad
        val o = IntArray(4)
        for ((i, p) in parts.withIndex()) {
            if (p.isEmpty() || p.length > 3 || (p.length > 1 && p[0] == '0')) return bad
            o[i] = p.toInt(); if (o[i] > 255) return bad
        }
        return classify4(o, h)
    }

    private fun classify4(o: IntArray, text: String): Parsed = when {
        o[0] == 0 || o[0] >= 224 -> bad("هذا العنوان لا يصلح وسيطاً")
        o[0] == 169 && o[1] == 254 -> bad("عناوين الربط المحلي (169.254.x.x) لا تصلح وسيطاً")
        o[0] == 127 && !(o[1] == 0 && o[2] == 0 && o[3] == 1) -> bad("للوسيط المحلي استعمل 127.0.0.1 أو localhost")
        else -> Parsed(text, null)
    }

    private fun dnsName(h0: String): Parsed {
        val h = h0.removeSuffix(".")
        if (h.isEmpty() || h.length > 253) return bad("اسم الوسيط غير صالح")
        val labels = h.split('.')
        for (l in labels) {
            if (l.isEmpty() || l.length > 63 || l.first() == '-' || l.last() == '-' || !l.all { it in 'a'..'z' || it in '0'..'9' || it == '-' })
                return bad("اسم الوسيط غير صالح: أحرف لاتينية وأرقام وشرطة ونقاط فقط")
        }
        // a last label that is all digits or 0x + hex digits makes Chromium read the whole name as an IPv4 literal (1.0x7f = 1.0.0.127): never a DNS name
        val last = labels.last()
        if (last.all { it in '0'..'9' } || (last.startsWith("0x") && last.drop(2).all { it in '0'..'9' || it in 'a'..'f' })) return bad("اسم الوسيط غير صالح")
        if (h != "localhost" && labels.last() == "localhost") return bad("للوسيط المحلي استعمل localhost أو 127.0.0.1")
        return Parsed(h, null)
    }

    /** RFC 4291 text forms (no zone ids), parsed by hand: the JDK would try DNS on a malformed literal */
    private fun ipv6(h: String): Parsed {
        val bad = bad("عنوان IPv6 غير صالح")
        if (h.any { it !in '0'..'9' && it !in 'a'..'f' && it != ':' && it != '.' }) return bad
        val dbl = h.indexOf("::")
        if (dbl >= 0 && h.indexOf("::", dbl + 1) >= 0) return bad
        fun groups(s: String): List<Int>? {
            if (s.isEmpty()) return emptyList()
            val parts = s.split(':'); val out = ArrayList<Int>()
            for ((i, p) in parts.withIndex()) {
                if (p.contains('.')) { // an embedded IPv4 closes the address
                    if (i != parts.size - 1) return null
                    val q = p.split('.'); if (q.size != 4 || q.any { it.isEmpty() || it.length > 3 || !it.all { c -> c in '0'..'9' } || it.toInt() > 255 }) return null
                    out.add(q[0].toInt() * 256 + q[1].toInt()); out.add(q[2].toInt() * 256 + q[3].toInt())
                } else {
                    if (p.isEmpty() || p.length > 4) return null
                    out.add(p.toInt(16))
                }
            }
            return out
        }
        val g: List<Int>
        if (dbl >= 0) {
            val head = groups(h.substring(0, dbl)) ?: return bad
            val tail = groups(h.substring(dbl + 2)) ?: return bad
            if (head.size + tail.size > 7) return bad
            g = head + List(8 - head.size - tail.size) { 0 } + tail
        } else g = groups(h)?.takeIf { it.size == 8 } ?: return bad
        return when {
            g.all { it == 0 } -> bad("هذا العنوان لا يصلح وسيطاً")
            g.take(7).all { it == 0 } && g[7] == 1 -> Parsed(h, null) // ::1
            g.take(5).all { it == 0 } && g[5] == 0xFFFF -> classify4(intArrayOf(g[6] shr 8, g[6] and 255, g[7] shr 8, g[7] and 255), h) // ::ffff:a.b.c.d
            (g[0] and 0xFFC0) == 0xFE80 -> bad("عناوين الربط المحلي (fe80::) لا تصلح وسيطاً")
            (g[0] and 0xFF00) == 0xFF00 -> bad("هذا العنوان لا يصلح وسيطاً")
            else -> Parsed(h, null)
        }
    }
}
