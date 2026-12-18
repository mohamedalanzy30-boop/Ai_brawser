package com.aib.browser

import android.content.Context
import android.net.Uri

/**
 * The new-tab page (https://appassets.min.local/start): logo, a search capsule that opens the address bar, the most
 * visited sites with their page pictures, films to continue, bookmarks and what the shield blocked. Built by the app for
 * each load (MainActivity serves it from shouldInterceptRequest), so the page needs no bridge to read the history and
 * no other site can read it.
 */
object StartPage {
    const val HOST = "appassets.min.local"
    const val URL = "https://$HOST/start"
    /** The page's search capsule navigates here; MainActivity opens the address bar instead (only from the start page). */
    const val EDIT = "aib:edit"

    fun isStart(url: String?) = url != null && url.startsWith(URL)

    private fun esc(s: String) = android.text.TextUtils.htmlEncode(s)
    private val colors = arrayOf("#5E5CE6", "#0A6CD6", "#1F7F93", "#B5651D", "#C2334D", "#2E8540", "#8E44AD", "#7D6B55") // = Ui.badge

    private fun tile(url: String, title: String, host: String, thumb: String?): String {
        val name = host.removePrefix("m.")
        val letter = esc(name.firstOrNull { it.isLetterOrDigit() }?.uppercase() ?: "•")
        val color = colors[Math.floorMod(name.hashCode(), colors.size)]
        val pic = if (thumb != null) "<img src='/thumb/$thumb' alt='' loading='lazy' onerror='this.remove()'>" else ""
        return "<a class='tile' href='${esc(url)}'><div class='pic' style='--c:$color'><b>$letter</b>$pic</div><span>${esc(title.ifBlank { host })}</span></a>"
    }

    /** [private]: a private tab's start page: no visited sites, films or page pictures, and what a private tab keeps (PrivateTabs) */
    fun html(c: Context, hist: History, blockedTotal: Long, engine: String, private: Boolean = false): String {
        val top = if (private) emptyList() else hist.topSites(8)
        val books = Bookmarks.load(c).items.take(8)
        val films = if (private) emptyList() else Resume.list(c).take(3)
        val sb = StringBuilder()
        sb.append("""<!doctype html><html lang="ar" dir="rtl"><head><meta charset="utf-8">
<meta name="viewport" content="width=device-width,initial-scale=1,viewport-fit=cover"><meta name="color-scheme" content="dark">
<title>${if (private) "علامة خاصة" else "صفحة جديدة"}</title><style>
:root{--bg:#0F1525;--card:rgba(255,255,255,.07);--rim:rgba(255,255,255,.12);--sec:#AEAEB2;--cyan:#4FC3F7;--violet:#9B6BF2}
*{box-sizing:border-box;-webkit-tap-highlight-color:transparent}
html,body{margin:0;background:var(--bg);color:#fff;font:16px/1.4 system-ui,sans-serif}
body{min-height:100vh;padding:max(28px,env(safe-area-inset-top)) 18px 140px}
.glow{position:fixed;inset:-20vh -20vw auto;height:70vh;pointer-events:none;
 background:radial-gradient(40% 45% at 30% 40%,rgba(79,195,247,.22),transparent 70%),radial-gradient(40% 45% at 70% 55%,rgba(155,107,242,.22),transparent 70%)}
header{position:relative;text-align:center;margin:6vh 0 22px}
header img{width:96px;height:96px;filter:drop-shadow(0 8px 28px rgba(91,124,240,.45));animation:float 6s ease-in-out infinite}
@keyframes float{50%{transform:translateY(-5px) rotate(4deg)}}
@media (prefers-reduced-motion:reduce){header img{animation:none}}
h1{margin:10px 0 0;font-size:22px;font-weight:600;letter-spacing:.3px;
 background:linear-gradient(90deg,var(--cyan),#5B7CF0,var(--violet));-webkit-background-clip:text;background-clip:text;color:transparent}
.search{position:relative;display:flex;align-items:center;gap:10px;height:54px;padding:0 20px;border-radius:27px;text-decoration:none;color:var(--sec);
 background:linear-gradient(180deg,rgba(255,255,255,.12),rgba(255,255,255,.05));border:1px solid var(--rim);box-shadow:0 10px 30px rgba(0,0,0,.35)}
.search svg{flex:none;opacity:.8}
h2{position:relative;font-size:13px;font-weight:500;color:var(--sec);margin:28px 4px 10px}
.grid{position:relative;display:grid;grid-template-columns:repeat(4,1fr);gap:14px 10px}
.tile{display:flex;flex-direction:column;align-items:center;gap:6px;text-decoration:none;color:#fff;min-width:0}
.tile .pic{position:relative;width:100%;aspect-ratio:1;border-radius:18px;overflow:hidden;background:var(--c);border:1px solid var(--rim);
 display:flex;align-items:center;justify-content:center;box-shadow:0 6px 18px rgba(0,0,0,.3)}
.tile .pic b{font-size:24px;font-weight:600}
.tile img{position:absolute;inset:0;width:100%;height:100%;object-fit:cover;object-position:top}
.tile span{font-size:12px;max-width:100%;white-space:nowrap;overflow:hidden;text-overflow:ellipsis}
.list{position:relative;background:var(--card);border:1px solid var(--rim);border-radius:20px;overflow:hidden}
.row{display:flex;align-items:center;gap:12px;padding:12px 16px;text-decoration:none;color:#fff;min-height:56px}
.row+.row{border-top:1px solid rgba(255,255,255,.08)}
.row i{flex:none;width:36px;height:36px;border-radius:10px;display:flex;align-items:center;justify-content:center;font-style:normal;
 background:linear-gradient(135deg,var(--cyan),var(--violet))}
.row div{min-width:0;flex:1}.row b{display:block;font-weight:500;white-space:nowrap;overflow:hidden;text-overflow:ellipsis}
.row small{color:var(--sec)}.bar{height:3px;border-radius:2px;background:rgba(255,255,255,.12);margin-top:6px;overflow:hidden}
.bar u{display:block;height:100%;background:linear-gradient(90deg,var(--cyan),var(--violet))}
.shield{position:relative;display:flex;align-items:center;justify-content:center;gap:8px;margin-top:30px;color:var(--sec);font-size:13px}
.hello{position:relative;display:grid;gap:10px;margin-top:26px}
.hello div{display:flex;gap:12px;align-items:center;padding:14px 16px;border-radius:18px;background:var(--card);border:1px solid var(--rim);font-size:14px}
.hello div span{font-size:22px}
.hello.private div{border-color:rgba(162,123,245,.55)}
</style></head><body><div class="glow"></div>
<header><img src="/brand/logo.webp" alt=""><h1>AI Browser</h1></header>
<a class="search" href="$EDIT" role="search" aria-label="ابحث أو اكتب عنواناً">
<svg width="20" height="20" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round"><circle cx="11" cy="11" r="7"/><path d="M20 20l-3.5-3.5"/></svg>
<span>ابحث في ${esc(engine)} أو اكتب عنواناً</span></a>
""")
        // honest: what a private tab keeps and what it does not hide
        if (private) sb.append("""<div class="hello private">
<div><span>🔒</span>علامة خاصة: لا يحفظ المتصفح سجل صفحاتها ولا صورها ولا أماكن الأفلام فيها، وتُمحى ملفات تعريف الارتباط وما حفظته المواقع عند إغلاق آخر علامة خاصة.</div>
<div><span>👁️</span>ليست إخفاءً: المواقع ومزوّد الإنترنت يرون زيارتك كالعادة، والتنزيلات والإشارات المرجعية التي تحفظها تبقى.</div></div>""")
        if (top.isNotEmpty()) {
            sb.append("<h2>الأكثر زيارة</h2><div class='grid'>")
            for (p in top) sb.append(tile(p.url, p.title, p.host, hist.thumbFile(p.url).takeIf { it.exists() }?.name))
            sb.append("</div>")
        }
        if (films.isNotEmpty()) {
            sb.append("<h2>أكمل المشاهدة</h2><div class='list'>")
            for (f in films) {
                val host = Uri.parse(f.page).host?.removePrefix("www.") ?: ""
                val left = ((f.durMs - f.posMs) / 60000).coerceAtLeast(1)
                val pct = if (f.durMs > 0) (f.posMs * 100 / f.durMs).coerceIn(2, 98) else 0
                sb.append("<a class='row' href='${esc(f.page)}'><i>▶</i><div><b>${esc(f.title.ifBlank { host })}</b><small>${esc(host)} · باقي $left د</small>" +
                    "<div class='bar'><u style='width:$pct%'></u></div></div></a>")
            }
            sb.append("</div>")
        }
        if (books.isNotEmpty()) {
            sb.append("<h2>الإشارات المرجعية</h2><div class='grid'>")
            for (b in books) { val h = Uri.parse(b.url).host?.removePrefix("www.") ?: ""; sb.append(tile(b.url, b.title, h, hist.thumbFile(b.url).takeIf { !private && it.exists() }?.name)) }
            sb.append("</div>")
        }
        if (!private && top.isEmpty() && books.isEmpty() && films.isEmpty()) sb.append("""<div class="hello">
<div><span>✨</span>يرفع دقة الفيديو والصور بالذكاء الاصطناعي على جوالك، بدون إنترنت إضافي.</div>
<div><span>🛡️</span>يحظر الإعلانات والمتتبعات والنوافذ المنبثقة، والتطبيق نفسه لا يرسل عنك شيئاً.</div>
<div><span>🎬</span>الأفلام تفتح في المشغّل الأصلي وتكمل من حيث توقفت.</div></div>""")
        if (blockedTotal > 0) sb.append("<div class='shield'>🛡️ حُظر ${String.format(java.util.Locale.US, "%,d", blockedTotal)} إعلان ومتتبع حتى الآن</div>")
        sb.append("</body></html>")
        return sb.toString()
    }
}
