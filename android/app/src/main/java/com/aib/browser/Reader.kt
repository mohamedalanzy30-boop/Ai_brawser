package com.aib.browser

import android.net.Uri
import android.text.TextUtils
import android.webkit.WebResourceResponse
import org.json.JSONArray
import org.json.JSONObject
import org.json.JSONTokener
import java.security.MessageDigest
import java.security.SecureRandom

/**
 * Reading mode (✨ menu > «وضع القراءة», plan phase 4 B). [openReader] runs assets/reader_extract.js in the page on screen, which
 * hands back the article as JSON text; [parse] reads that text as untrusted data (sizes capped, only http/https picture
 * addresses, no control or direction-override characters) and [html] builds a page of the app's own from it, kept in memory
 * under a random id and served at https://appassets.min.local/reader/<id> to the tab's main frame only ([response]). The tab
 * loads it like any page, so Back returns to the page it came from.
 *
 * Nothing from the page's markup survives: only text, picture addresses, table cells and list items, each escaped. The page
 * has one inline script (font size and theme buttons) and one style element, both named in its Content-Security-Policy by
 * SHA-256, so anything else the article's words might have turned into would not run or style anything; pictures load from
 * their own sites with no referrer, through the same blocking as any page's pictures.
 */
internal object Reader {
    const val PATH = "reader"
    private const val MAX_JSON = 3_000_000
    private const val MAX_BLOCKS = 2500
    private const val MAX_CHARS = 400_000
    private const val MAX_IMAGES = 60
    private val ID = Regex("[0-9a-f]{16}")
    private val LANG = Regex("[A-Za-z]{2,3}(-[A-Za-z0-9]{1,8}){0,3}")

    sealed class Block {
        /** [kind]: "p" paragraph, "q" quote, "c" picture caption, "pre" preformatted text */
        class Text(val kind: String, val text: String) : Block()
        class Heading(val level: Int, val text: String) : Block()
        class Items(val ordered: Boolean, val items: List<String>) : Block()
        class Image(val src: String, val alt: String) : Block()
        class Table(val rows: List<List<String>>) : Block()
    }
    class Article(val title: String, val lang: String, val origin: String, val blocks: List<Block>)

    /* ---------------- what the app keeps: the last few articles, in memory only ---------------- */
    private val privateIds = HashSet<String>() // the articles read in a private tab: they go with the last private tab
    private val store = object : LinkedHashMap<String, Article>(8, 0.75f, true) {
        override fun removeEldestEntry(eldest: MutableMap.MutableEntry<String, Article>?): Boolean {
            val drop = size > 6
            if (drop && eldest != null) privateIds.remove(eldest.key)
            return drop
        }
    }
    private val random = SecureRandom()
    @Synchronized fun put(a: Article, private: Boolean = false): String {
        val id = ByteArray(8).also { random.nextBytes(it) }.joinToString("") { "%02x".format(it) }
        store[id] = a
        if (private) privateIds.add(id)
        return id
    }
    @Synchronized fun get(id: String): Article? = store[id]
    /** the last private tab closed: what was read in private tabs is forgotten */
    @Synchronized fun clearPrivate() { for (id in privateIds) store.remove(id); privateIds.clear() }
    /** every tab closed: nothing is left that could show an article */
    @Synchronized fun clear() { store.clear(); privateIds.clear() }

    fun url(id: String) = "https://$ASSET_HOST/$PATH/$id"
    /** the id in an address of the reading page, or null */
    fun idOf(url: String?): String? {
        val u = Uri.parse(url ?: return null)
        if (u.scheme != "https" || u.host != ASSET_HOST) return null
        return Regex("/$PATH/([0-9a-f]{16})").matchEntire(u.path.orEmpty())?.groupValues?.get(1)
    }
    fun isReader(url: String?) = idOf(url) != null
    /** the site the article came from, for the address bar */
    fun siteOf(url: String?): String? = idOf(url)?.let { get(it) }?.let { Uri.parse(it.origin).host?.removePrefix("www.") }

    /* ---------------- reading what the extractor returned ---------------- */
    /** [raw] is evaluateJavascript's answer: a JSON string literal holding the extractor's JSON text, or the word null */
    fun fromCallback(raw: String?, origin: String): Article? {
        if (raw == null || raw == "null" || raw.length > MAX_JSON + 100_000) return null
        val inner = try { JSONTokener(raw).nextValue() } catch (e: Exception) { return null }
        return (inner as? String)?.let { parse(it, origin) }
    }

    fun parse(json: String, origin: String): Article? {
        if (json.length > MAX_JSON || !safePage(origin)) return null
        val o = try { JSONObject(json) } catch (e: Exception) { return null }
        if (o.optInt("v", 0) != 1) return null
        val arr = o.optJSONArray("b") ?: return null
        val blocks = ArrayList<Block>()
        var chars = 0; var images = 0
        fun room(n: Int) = blocks.size < MAX_BLOCKS && chars + n <= MAX_CHARS
        for (i in 0 until minOf(arr.length(), MAX_BLOCKS)) {
            val b = arr.optJSONObject(i) ?: continue
            when (b.optString("k")) {
                "p", "q", "c", "pre" -> {
                    val kind = b.optString("k")
                    val t = clean(b.optString("x"), 20_000, keepLines = kind == "pre")
                    if (t.isNotEmpty() && room(t.length)) { blocks.add(Block.Text(kind, t)); chars += t.length }
                }
                "h" -> {
                    val t = clean(b.optString("x"), 500)
                    if (t.isNotEmpty() && room(t.length)) { blocks.add(Block.Heading(b.optInt("l", 2).coerceIn(2, 4), t)); chars += t.length }
                }
                "ul", "ol" -> {
                    val src = b.optJSONArray("i") ?: continue
                    val items = ArrayList<String>()
                    for (j in 0 until minOf(src.length(), 400)) clean(src.optString(j), 2_000).takeIf { it.isNotEmpty() }?.let { items.add(it) }
                    val n = items.sumOf { it.length }
                    if (items.isNotEmpty() && room(n)) { blocks.add(Block.Items(b.optString("k") == "ol", items)); chars += n }
                }
                "img" -> {
                    val s = safeImage(b.optString("s")) ?: continue
                    if (images < MAX_IMAGES && room(40)) { blocks.add(Block.Image(s, clean(b.optString("x"), 300))); chars += 40; images++ }
                }
                "t" -> {
                    val src = b.optJSONArray("r") ?: continue
                    val rows = ArrayList<List<String>>()
                    for (j in 0 until minOf(src.length(), 60)) {
                        val r = src.optJSONArray(j) ?: continue
                        rows.add((0 until minOf(r.length(), 10)).map { clean(r.optString(it), 400) })
                    }
                    val n = rows.sumOf { r -> r.sumOf { it.length } }
                    if (rows.size >= 2 && room(n)) { blocks.add(Block.Table(rows)); chars += n }
                }
            }
        }
        if (chars < 200 || blocks.none { it is Block.Text || it is Block.Items || it is Block.Table }) return null
        val host = Uri.parse(origin).host?.removePrefix("www.") ?: ""
        val lang = o.optString("lang").takeIf { LANG.matches(it) } ?: ""
        return Article(clean(o.optString("title"), 300).ifEmpty { host }, lang, origin, blocks)
    }

    /** text as a page may say it: no control characters (line breaks and tabs only where [keepLines]), no direction overrides, cut at [max] */
    internal fun clean(s: String, max: Int, keepLines: Boolean = false): String {
        val sb = StringBuilder(minOf(s.length, max))
        for (ch in s) {
            if (sb.length >= max) break
            when {
                ch == '\n' || ch == '\t' -> sb.append(if (keepLines) ch else ' ')
                ch.code < 0x20 || ch.code in 0x7F..0x9F -> {}
                ch.code in 0x202A..0x202E || ch.code in 0x2066..0x2069 || ch.code == 0xFEFF || ch.code == 0x2028 || ch.code == 0x2029 -> {} // embedding, override, isolate marks and line separators
                else -> sb.append(ch)
            }
        }
        return (if (keepLines) sb.toString().trimEnd() else sb.toString().trim())
    }

    /** a web address the reading page may link to or show a picture from: http or https, a host that is not the app's own, no user:password@ */
    private fun safeUrl(s: String, max: Int): String? {
        if (s.isEmpty() || s.length > max || s.any { it.code <= 0x20 || it.code == 0x7F }) return null // every other character is escaped where it is written
        val u = Uri.parse(s)
        if ((u.scheme != "https" && u.scheme != "http") || u.host.isNullOrEmpty() || u.host == ASSET_HOST || u.userInfo != null) return null
        return s
    }
    private fun safeImage(s: String) = safeUrl(s, 2_000)
    private fun safePage(s: String) = safeUrl(s, 4_000) != null

    /* ---------------- the page ---------------- */
    // --glass, --hi and --lo: the bar's drop, its lit rim and its far edge; [data-t=s] is the paper and ink of the PDF app's reading sheet
    private const val STYLE = ":root{--fs:18px;--bg:#0F1525;--fg:#E8ECF4;--sec:#9AA6BF;--rim:rgba(255,255,255,.16);--link:#7CC4FF;--card:rgba(255,255,255,.07);--glass:rgba(24,33,58,.72);--hi:rgba(255,255,255,.75);--lo:rgba(255,255,255,.3)}" +
        ":root[data-t=l]{--bg:#FFFFFF;--fg:#1B1F2A;--sec:#566073;--rim:rgba(0,0,0,.16);--link:#0A5CB8;--card:rgba(0,0,0,.05);--glass:rgba(238,242,250,.76);--hi:#FFFFFF;--lo:rgba(40,60,110,.3)}" +
        ":root[data-t=s]{--bg:#F4ECDB;--fg:#2B2723;--sec:#625540;--rim:rgba(58,50,38,.22);--link:#8A4B12;--card:rgba(58,50,38,.07);--glass:rgba(251,245,232,.76);--hi:#FFFFFF;--lo:rgba(90,66,30,.36)}" +
        "*{box-sizing:border-box}html{-webkit-text-size-adjust:100%}" +
        "body{margin:0;background:var(--bg);color:var(--fg);font:var(--fs)/1.9 system-ui,'Noto Naskh Arabic',sans-serif}" +
        "body::before{content:'';position:fixed;inset:0 0 auto;height:36px;z-index:1;pointer-events:none;background:linear-gradient(var(--bg) 25%,transparent)}" + // no slivers of text above the bar
        ".bar{position:sticky;top:8px;z-index:2;max-width:40rem;margin:8px auto 0;width:calc(100% - 20px);display:flex;gap:4px;align-items:center;padding:5px;border-radius:30px;font:15px/1.2 system-ui,sans-serif;" +
        "background:var(--glass);-webkit-backdrop-filter:blur(12px) saturate(1.35);backdrop-filter:blur(12px) saturate(1.35);box-shadow:0 10px 24px -12px rgba(0,0,0,.5),inset 2px 2px 4px -3px rgba(61,165,240,.7),inset -2px -2px 4px -3px rgba(155,107,242,.8)}" +
        ".bar::before{content:'';position:absolute;inset:0;padding:1.2px;border-radius:inherit;pointer-events:none;background:linear-gradient(140deg,var(--hi),transparent 34%,transparent 64%,var(--lo));" +
        "-webkit-mask:linear-gradient(#000 0 0) content-box,linear-gradient(#000 0 0);-webkit-mask-composite:xor;mask-composite:exclude}" +
        ".bar a,.bar button{min-width:52px;min-height:48px;display:inline-flex;align-items:center;justify-content:center;padding:0 14px;border-radius:25px;border:0;" +
        "background:none;color:var(--fg);font:inherit;font-weight:600;text-decoration:none;-webkit-tap-highlight-color:transparent;transition:transform .5s cubic-bezier(.2,.9,.3,1.25),background-color .3s}" +
        ".bar a:active,.bar button:active{transform:scale(1.08);background:var(--rim);transition-duration:.08s}.bar a{margin-inline-end:auto;color:var(--link)}.bar button{direction:ltr}.bar svg{width:22px;height:22px}" +
        ":focus-visible{outline:3px solid var(--link);outline-offset:2px}@media (prefers-reduced-motion:reduce){.bar a,.bar button{transition:none}}" +
        "main{max-width:40rem;margin:0 auto;padding:12px 18px 96px}h1{font-size:1.5em;line-height:1.45;margin:.7em 0 .15em}" +
        ".site{color:var(--sec);font-size:.8em;margin-bottom:1.4em}p{margin:0 0 1em;overflow-wrap:anywhere}" +
        "h2,h3,h4{line-height:1.5;margin:1.5em 0 .5em}h2{font-size:1.3em}h3{font-size:1.15em}h4{font-size:1em}" +
        "blockquote{margin:1em 0;padding:.1em 1em;border-inline-start:3px solid var(--link);color:var(--sec)}blockquote p{margin:.5em 0}" +
        "pre{overflow-x:auto;background:var(--card);padding:14px;border-radius:16px;font:.8em/1.5 ui-monospace,monospace;text-align:left;margin:1em 0}" +
        "img{max-width:100%;height:auto;display:block;margin:1em auto;border-radius:16px}.cap{color:var(--sec);font-size:.8em;text-align:center;margin:-.4em 0 1.2em;line-height:1.6}" +
        "ul,ol{padding-inline-start:1.5em;margin:0 0 1em}li{margin:.3em 0;overflow-wrap:anywhere}.tw{overflow-x:auto;margin:1em 0}" +
        "table{border-collapse:collapse;font-size:.9em;line-height:1.6}td{border:1px solid var(--rim);padding:6px 10px;vertical-align:top}tr:first-child td{font-weight:600;background:var(--card)}" +
        ".gone{width:calc(100% - 36px);max-width:26rem;margin:12vh auto 0;padding:32px 24px;text-align:center;color:var(--fg);border-radius:28px;border:1px solid var(--rim);background:var(--card)}"

    private const val SCRIPT = "(function(){var r=document.documentElement,k='aibReader',z=18,t='d',s=null;" +
        "try{s=localStorage;z=+s.getItem(k+'Size')||18;t=s.getItem(k+'Theme')||'d'}catch(e){}" +
        "function a(){if(!(z>=14&&z<=34))z=18;if(t!=='d'&&t!=='l'&&t!=='s')t='d';r.style.setProperty('--fs',z+'px');r.setAttribute('data-t',t);" +
        "try{if(s){s.setItem(k+'Size',z);s.setItem(k+'Theme',t)}}catch(e){}}a();" +
        "document.addEventListener('click',function(e){var b=e.target&&e.target.closest&&e.target.closest('[data-act]');if(!b)return;var v=b.getAttribute('data-act');" +
        "if(v==='-')z-=2;else if(v==='+')z+=2;else if(v==='t')t=t==='d'?'l':t==='l'?'s':'d';a()})})();"

    private fun sha256(s: String) = "'sha256-" + java.util.Base64.getEncoder().encodeToString(MessageDigest.getInstance("SHA-256").digest(s.toByteArray(Charsets.UTF_8))) + "'"
    /** what the page may load: its one script and one style by hash, pictures from the web, nothing else */
    internal val CSP = "default-src 'none'; img-src https: http:; style-src ${sha256(STYLE)}; script-src ${sha256(SCRIPT)}; base-uri 'none'; form-action 'none'; frame-ancestors 'none'"
    /** the same policy for the <meta> tag: a meta tag ignores frame-ancestors and logs an error for it on every page, so it carries the rest */
    internal val CSP_META = CSP.replace("; frame-ancestors 'none'", "")

    private fun esc(s: String) = TextUtils.htmlEncode(s)

    internal fun html(a: Article): String {
        val sb = StringBuilder(8_192 + a.blocks.size * 64)
        sb.append("<!doctype html>\n<html${if (a.lang.isNotEmpty()) " lang=\"${esc(a.lang)}\"" else ""} data-t=\"d\"><head><meta charset=\"utf-8\">")
        sb.append("<meta http-equiv=\"Content-Security-Policy\" content=\"$CSP_META\"><meta name=\"referrer\" content=\"no-referrer\">")
        sb.append("<meta name=\"viewport\" content=\"width=device-width,initial-scale=1\"><title>${esc(a.title)}</title><style>$STYLE</style><script>$SCRIPT</script></head><body>")
        sb.append("<div class=\"bar\" lang=\"ar\" dir=\"rtl\"><a href=\"${esc(a.origin)}\" rel=\"noreferrer\">الصفحة الأصلية</a>")
        sb.append("<button type=\"button\" data-act=\"-\" aria-label=\"تصغير الخط\">A−</button><button type=\"button\" data-act=\"+\" aria-label=\"تكبير الخط\">A+</button>")
        sb.append("<button type=\"button\" data-act=\"t\" aria-label=\"تغيير المظهر: داكن أو فاتح أو ورقي\"><svg viewBox=\"0 0 24 24\" aria-hidden=\"true\"><circle cx=\"12\" cy=\"12\" r=\"8.5\" fill=\"none\" stroke=\"currentColor\" stroke-width=\"2\"/><path d=\"M12 3.5a8.5 8.5 0 0 1 0 17Z\" fill=\"currentColor\"/></svg></button></div><main>")
        sb.append("<h1 dir=\"auto\">${esc(a.title)}</h1><div class=\"site\" dir=\"ltr\">${esc(Uri.parse(a.origin).host?.removePrefix("www.") ?: "")}</div>")
        for (b in a.blocks) when (b) {
            is Block.Text -> when (b.kind) {
                "q" -> sb.append("<blockquote dir=\"auto\"><p>${esc(b.text)}</p></blockquote>")
                "c" -> sb.append("<p class=\"cap\" dir=\"auto\">${esc(b.text)}</p>")
                "pre" -> sb.append("<pre dir=\"ltr\">${esc(b.text)}</pre>")
                else -> sb.append("<p dir=\"auto\">${esc(b.text)}</p>")
            }
            is Block.Heading -> sb.append("<h${b.level} dir=\"auto\">${esc(b.text)}</h${b.level}>")
            is Block.Items -> {
                val tag = if (b.ordered) "ol" else "ul"
                sb.append("<$tag dir=\"auto\">"); for (it in b.items) sb.append("<li>${esc(it)}</li>"); sb.append("</$tag>")
            }
            is Block.Image -> sb.append("<img src=\"${esc(b.src)}\" alt=\"${esc(b.alt)}\" loading=\"lazy\" decoding=\"async\" referrerpolicy=\"no-referrer\">")
            is Block.Table -> {
                sb.append("<div class=\"tw\"><table dir=\"auto\">")
                for (r in b.rows) { sb.append("<tr>"); for (c in r) sb.append("<td>${esc(c)}</td>"); sb.append("</tr>") }
                sb.append("</table></div>")
            }
        }
        sb.append("</main></body></html>")
        return sb.toString()
    }

    private val HEADERS = mapOf("Cache-Control" to "no-store", "Content-Security-Policy" to CSP, "Referrer-Policy" to "no-referrer", "X-Content-Type-Options" to "nosniff")

    /** The answer for the app's [path] "reader/<id>" (main frame only; PageClient asks): the page, or a note that it is gone from memory. */
    fun response(path: String): WebResourceResponse {
        val id = path.removePrefix("$PATH/")
        if (path != "$PATH/$id" || !ID.matches(id)) return WebResourceResponse("text/plain", "utf-8", 404, "Not Found", emptyMap(), "".byteInputStream())
        val a = get(id) ?: return WebResourceResponse("text/html", "utf-8", 410, "Gone", HEADERS,
            ("<!doctype html><html lang=\"ar\" dir=\"rtl\"><head><meta charset=\"utf-8\"><meta name=\"viewport\" content=\"width=device-width,initial-scale=1\">" +
                "<title>وضع القراءة</title><style>$STYLE</style></head><body><p class=\"gone\">انتهت صلاحية هذه الصفحة: وضع القراءة يحفظ المقال في الذاكرة فقط ولا يبقى بعد إغلاق التطبيق.<br>ارجع إلى الصفحة الأصلية وافتح وضع القراءة من جديد.</p></body></html>").byteInputStream())
        return WebResourceResponse("text/html", "utf-8", 200, "OK", HEADERS, html(a).byteInputStream(Charsets.UTF_8))
    }
}

/** ✨ menu > «وضع القراءة»: the article of the page on screen, as a page of the app in the same tab (Back returns to the page). */
internal fun MainActivity.openReader() {
    val w = web; val url = w.url
    if (url == null || !isWebPage(url)) { snack("افتح صفحة أولاً"); return }
    if (!jsFor(Uri.parse(url).host)) { snack("وضع القراءة يحتاج تشغيل JavaScript لهذا الموقع"); return }
    val js = readerJs ?: run { ActionLog.problem(ActionLog.Kind.FAIL, "وضع القراءة", "ملف المستخرج مفقود"); snack("تعذّر تشغيل وضع القراءة"); return }
    w.evaluateJavascript(js) { raw ->
        if (w !== web || w.url != url) return@evaluateJavascript // the page changed while the extractor ran
        val article = Reader.fromCallback(raw, url)
        if (article == null) { snack("لا أجد مقالاً يصلح للقراءة في هذه الصفحة"); return@evaluateJavascript }
        load(Reader.url(Reader.put(article, private = isPrivate(w))), w, upgrade = false)
    }
}
