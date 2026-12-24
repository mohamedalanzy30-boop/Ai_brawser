package com.aib.browser

import android.content.Context
import android.net.Uri

/**
 * The look the app's own pages share (the start page, the error and proxy pages): the logo's two glass ribbons on navy, and clear
 * drops over them, lit from the top left. All of it is inline and still: only a finger, or the start page opening, moves anything.
 */
internal object PageLook {
    /** [data-tone=private] (a private tab): the same page in violet. --spring: damping .62, one overshoot, then rest. */
    const val CSS = """:root{--bg:#0F1525;--ink:#fff;--soft:#C3CCE0;--on:#7FDCFF;--onink:#0B1426;--a1:#0D5FAE;--a2:#2FA4F2;--a3:#7FDCFF;--b1:#3A2A9A;--b2:#7A4DF0;--b3:#C49BFF;--rim:127,220,255;--spring:cubic-bezier(.2,.9,.3,1.25)}
:root[data-tone=private]{--on:#D3B8FF;--a1:#41228F;--a2:#8A58F2;--a3:#D3B8FF;--b1:#2B1D6E;--b2:#6B3FD8;--b3:#A27BF5;--rim:211,184,255}
@supports (transition-timing-function:linear(0,1)){:root{--spring:linear(0,0.081,0.265,0.48,0.682,0.846,0.963,1.036,1.073,1.084,1.077,1.062,1.044,1.027,1.013,1.003,1)}}
*{box-sizing:border-box;-webkit-tap-highlight-color:transparent}
html{background:var(--bg)}body{margin:0;color:var(--ink);font:16px/1.6 system-ui,sans-serif}
:focus-visible{outline:3px solid var(--on);outline-offset:3px}
.ground{position:fixed;inset:0;z-index:-1;overflow:hidden;background:linear-gradient(#0F1525,#13204A 14%,#0F1525 58%,#101A36)}
[data-tone=private] .ground{background:linear-gradient(#0F1525,#241A4E 14%,#0F1525 58%,#1A1638)}
.ground svg{display:block;width:100%;height:950px;min-height:100%}
.g{position:relative;border-radius:28px;background:linear-gradient(150deg,rgba(255,255,255,.1),rgba(255,255,255,.02) 38%,rgba(255,255,255,.05)),rgba(12,18,36,.7);
 box-shadow:0 18px 36px -16px rgba(0,0,0,.6),inset 0 0 18px rgba(var(--rim),.07),inset 3px 2px 4px -3px rgba(127,220,255,.6),inset -3px -2px 5px -3px rgba(162,123,245,.75)}
.g::before,.rim::after{content:"";position:absolute;inset:0;padding:1.2px;border-radius:inherit;pointer-events:none;
 background:linear-gradient(140deg,rgba(255,255,255,.8),rgba(255,255,255,.16) 26%,rgba(255,255,255,.07) 62%,rgba(255,255,255,.42));
 -webkit-mask:linear-gradient(#000 0 0) content-box,linear-gradient(#000 0 0);-webkit-mask-composite:xor;mask-composite:exclude}
.press{transition:transform .5s var(--spring)}.press:active{transform:scale(var(--swell,1.05));transition:transform .09s ease-out}
.ic{flex:none;width:24px;height:24px;fill:none;stroke:currentColor;stroke-width:1.9;stroke-linecap:round;stroke-linejoin:round}
@media (prefers-reduced-motion:reduce){*,*::before,*::after{animation:none!important;transition:none!important}}
"""
    /** what the glass bends: drawn once behind the page, it stays while the drops pass over it. A wide screen stretches the ribbons, not their thickness. */
    const val GROUND = """<div class="ground" aria-hidden="true"><svg viewBox="0 0 390 900" preserveAspectRatio="none"><defs>
<linearGradient id="ga" x2="1" y2="0"><stop style="stop-color:var(--a1)"/><stop offset=".5" style="stop-color:var(--a2)"/><stop offset="1" style="stop-color:var(--a3)"/></linearGradient>
<linearGradient id="gb" x2="1" y2="0"><stop style="stop-color:var(--b1)"/><stop offset=".5" style="stop-color:var(--b2)"/><stop offset="1" style="stop-color:var(--b3)"/></linearGradient></defs>
<path opacity=".6" fill="url(#ga)" d="M-91.8 316.2c6.7-8.8 23.5-33.4 40.1-53.2 16.7-19.8 39.9-47.7 59.8-65.6 20-17.8 41.4-36.1 59.9-41.4 18.4-5.3 33.8 2.3 50.8 9.8 17 7.4 32.8 26.3 51.2 34.8 18.4 8.5 36 18.5 59.2 16.1 23.3-2.5 52.2-17.2 80.2-30.8 28-13.6 62.5-36.9 87.7-50.8 25.3-14 53.2-27.4 63.9-32.9L479 153.8c-9.1 9.8-32.3 36.9-54.6 59.1-22.4 22.1-54.1 53.5-79.7 73.9-25.6 20.4-52.4 41.3-73.9 48.5-21.6 7.2-37.9 .9-55.6-5.4-17.6-6.3-33.1-24.3-50.3-32.3-17.2-8-33.3-17.6-52.9-15.6-19.5 2-42.7 15.6-64.6 27.7-21.9 12.2-47.6 33.1-66.8 45.5-19.3 12.3-40.7 23.8-48.8 28.6z"/>
<path opacity=".2" fill="none" stroke="#fff" d="M-91.8 316.2c6.7-8.8 23.5-33.4 40.1-53.2 16.7-19.8 39.9-47.7 59.8-65.6 20-17.8 41.4-36.1 59.9-41.4 18.4-5.3 33.8 2.3 50.8 9.8 17 7.4 32.8 26.3 51.2 34.8 18.4 8.5 36 18.5 59.2 16.1 23.3-2.5 52.2-17.2 80.2-30.8 28-13.6 62.5-36.9 87.7-50.8 25.3-14 53.2-27.4 63.9-32.9M-88.5 325.7c6.9-8.3 24.3-31.1 41.3-49.8 17.1-18.8 40.6-45.7 60.8-62.7 20.2-17.1 41.9-34.7 60.5-39.6 18.6-4.8 34.1 3.1 51.1 10.6 17.1 7.5 32.8 26.3 51.1 34.5 18.3 8.2 35.7 17.7 58.8 14.6 23-3.1 51.6-18.7 79.2-33.3 27.7-14.5 61.8-38.9 86.6-54 24.9-15.1 52.2-30.5 62.6-36.6M-85.2 335.1c7.1-7.7 25.2-28.6 42.5-46.3 17.4-17.7 41.3-43.7 61.8-59.9 20.5-16.3 42.4-33.2 61.2-37.6 18.8-4.4 34.3 3.8 51.4 11.4 17.1 7.5 32.7 26.2 50.9 34.1 18.2 7.8 35.5 16.9 58.3 13.1 22.7-3.8 51.1-20.2 78.4-35.7 27.3-15.5 61-41.1 85.5-57.3 24.4-16.3 51-33.5 61.2-40.2M-81.9 344.6c7.3-7.2 26-26.2 43.8-42.9 17.7-16.7 42-41.6 62.7-57.1 20.8-15.5 43-31.8 61.9-35.7 18.9-3.9 34.6 4.6 51.7 12.2 17 7.7 32.7 26.2 50.8 33.8 18.1 7.5 35.1 16 57.7 11.6 22.5-4.4 50.5-21.7 77.5-38.2 27-16.5 60.3-43.2 84.4-60.6 24-17.4 50-36.5 60-43.8M-78.6 354.1c7.5-6.6 26.9-23.9 45-39.5 18.1-15.6 42.7-39.6 63.7-54.3 21.1-14.6 43.5-30.3 62.5-33.7 19.1-3.5 34.9 5.2 52 13 17.1 7.7 32.7 26.1 50.7 33.4 18 7.2 34.9 15.2 57.2 10.1 22.3-5.1 50-23.3 76.7-40.7 26.6-17.4 59.5-45.2 83.2-63.8 23.6-18.5 48.9-39.6 58.7-47.5M-75.3 363.5c7.7-6 27.7-21.4 46.2-36 18.5-14.6 43.4-37.6 64.7-51.4 21.4-13.9 44-28.9 63.2-31.9 19.3-3 35.1 6 52.3 13.8 17.1 7.8 32.7 26.1 50.5 33.1 17.9 6.9 34.6 14.4 56.7 8.6 22.1-5.7 49.5-24.8 75.8-43.2 26.3-18.3 58.8-47.3 82.1-67 23.2-19.7 47.8-42.6 57.4-51.2M-72 373c7.9-5.5 28.6-19.1 47.4-32.6 18.9-13.5 44.1-35.5 65.7-48.6 21.6-13.1 44.5-27.4 63.9-30 19.4-2.5 35.4 6.8 52.5 14.7 17.2 7.9 32.7 26 50.5 32.7 17.7 6.6 34.3 13.6 56.1 7.1 21.9-6.4 49-26.3 74.9-45.6 26-19.3 58.1-49.4 81-70.3 22.8-20.8 46.8-45.7 56.1-54.9M-68.2 383.8c8.1-4.8 29.5-16.3 48.8-28.6 19.2-12.4 44.9-33.3 66.8-45.5 21.9-12.1 45.1-25.7 64.6-27.7 19.6-2 35.7 7.6 52.9 15.6 17.2 8 32.7 26 50.3 32.3 17.7 6.3 34 12.6 55.6 5.4 21.5-7.2 48.3-28.1 73.9-48.5 25.6-20.4 57.3-51.8 79.7-73.9 22.3-22.2 45.5-49.3 54.6-59.1"/>
<path opacity=".58" fill="url(#gb)" d="M-102.5 524.2c8.7 5.1 30.9 17.6 52.4 30.6 21.5 13 52.2 36.1 76.7 47.5 24.4 11.4 50.4 24.3 70 20.9 19.7-3.4 32.9-23.2 47.8-41.3 14.9-18 26-51 41.6-66.8 15.6-15.8 30.2-31.6 52-28 21.8 3.5 50.9 26.7 78.8 49.4 28 22.7 63.2 60.7 88.8 86.7 25.6 26 54 57.9 64.8 69.4L489.6 747.4c-9.2-7-32.6-24.4-55.2-41.7-22.5-17.3-54.7-46.7-80.1-62.2-25.4-15.5-52.2-32-72.3-30.6-20 1.5-33.2 21.2-48 39.4-14.8 18.1-25.5 52-40.6 69.5-15.1 17.4-29.2 35.1-50 35-20.9-.1-48.6-18-75.1-35.4-26.6-17.4-59.9-47.9-84.2-68.8-24.2-20.9-51.3-47.3-61.6-56.8z"/>
<path opacity=".18" fill="none" stroke="#fff" d="M-102.5 524.2c8.7 5.1 30.9 17.6 52.4 30.6 21.5 13 52.2 36.1 76.7 47.5 24.4 11.4 50.4 24.3 70 20.9 19.7-3.4 32.9-23.2 47.8-41.3 14.9-18 26-51 41.6-66.8 15.6-15.8 30.2-31.6 52-28 21.8 3.5 50.9 26.7 78.8 49.4 28 22.7 63.2 60.7 88.8 86.7 25.6 26 54 57.9 64.8 69.4M-99 534.2c8.9 5.7 31.8 20.2 53.7 34.3 21.9 14.1 53 38.2 77.7 50.5 24.7 12.2 51 25.8 70.8 22.9 19.8-2.9 33.1-22.5 48.1-40.4 14.9-17.9 25.9-51 41.4-67.2 15.5-16.1 29.9-32.5 51.4-29.6 21.6 2.9 50.4 25.1 78 46.8 27.5 21.7 62.3 58.4 87.5 83.2 25.2 24.8 52.9 54.7 63.5 65.6M-95.5 544.2c9.2 6.4 32.7 22.8 55 38 22.3 15.2 53.7 40.4 78.7 53.4 25.1 13.1 51.5 27.4 71.5 25 20-2.4 33.5-21.7 48.4-39.5 15-17.9 26-51.1 41.3-67.6 15.4-16.4 29.6-33.3 50.9-31.2 21.3 2.2 49.8 23.5 77 44.2 27.2 20.6 61.6 56.2 86.3 79.8 24.8 23.6 51.8 51.4 62.2 61.7M-92 554.3c9.4 6.9 33.6 25.2 56.3 41.6 22.7 16.3 54.4 42.5 79.8 56.4 25.3 13.9 52 29 72.2 27 20.1-1.9 33.7-20.9 48.7-38.6 15-17.8 25.9-51.2 41.2-68 15.2-16.8 29.2-34.2 50.3-32.8 21 1.5 49.2 21.9 76.1 41.5 26.8 19.7 60.8 54.1 85.1 76.4 24.3 22.4 50.6 48.2 60.8 57.8M-88.5 564.3c9.6 7.5 34.5 27.8 57.6 45.3 23.1 17.4 55.2 44.7 80.8 59.4 25.6 14.7 52.6 30.5 72.9 29 20.3-1.4 34-20.1 49-37.8 15-17.6 25.9-51.2 41.1-68.3 15.1-17.1 28.9-35.1 49.7-34.3 20.9 .7 48.7 20.2 75.2 38.8 26.5 18.7 60 51.9 83.9 73 23.9 21.1 49.5 44.9 59.4 53.9M-85 574.3c9.8 8.2 35.4 30.4 58.9 49 23.4 18.5 55.9 46.8 81.8 62.4 26 15.6 53.2 32 73.7 31 20.4-1 34.2-19.3 49.3-36.9 15-17.6 25.9-51.2 40.9-68.7 15-17.4 28.6-36 49.2-35.9 20.6 0 48.1 18.6 74.2 36.2 26.2 17.6 59.3 49.6 82.8 69.5 23.4 20 48.4 41.7 58 50M-81.5 584.4c10 8.7 36.3 32.9 60.2 52.5 23.8 19.7 56.7 49 82.9 65.5 26.2 16.4 53.6 33.5 74.3 33 20.7-.5 34.6-18.5 49.6-36 15.1-17.5 25.9-51.3 40.8-69.1 14.9-17.7 28.3-36.9 48.7-37.5 20.3-.7 47.5 17 73.3 33.6 25.8 16.6 58.5 47.4 81.5 66.1 23.1 18.7 47.3 38.4 56.7 46.1M-77.5 595.8c10.3 9.5 37.4 35.9 61.6 56.8 24.3 20.9 57.6 51.4 84.2 68.8 26.5 17.4 54.2 35.3 75.1 35.4 20.8 .1 34.9-17.6 50-35 15.1-17.5 25.8-51.4 40.6-69.5 14.8-18.2 28-37.9 48-39.4 20.1-1.4 46.9 15.1 72.3 30.6 25.4 15.5 57.6 44.9 80.1 62.2 22.6 17.3 46 34.7 55.2 41.7"/></svg></div>"""
    /** the outline icons (24 x 24), most of them the ones in res/drawable */
    private val ICONS = mapOf(
        "search" to "M10.5 4a6.5 6.5 0 1 1-.01 0ZM15.3 15.3 20 20",
        "sparkle" to "M10 2.5c.6 4.9 3.6 7.9 8.5 8.5-4.9.6-7.9 3.6-8.5 8.5-.6-4.9-3.6-7.9-8.5-8.5 4.9-.6 7.9-3.6 8.5-8.5ZM18.5 14.5c.3 1.9 1.3 2.9 3.2 3.2-1.9.3-2.9 1.3-3.2 3.2-.3-1.9-1.3-2.9-3.2-3.2 1.9-.3 2.9-1.3 3.2-3.2Z",
        "shield" to "M12 3l7 3v5.5c0 4.3-2.9 7.9-7 9.5-4.1-1.6-7-5.2-7-9.5V6ZM9 12l2.2 2.2 4-4.2",
        "film" to "M4 6.5A1.5 1.5 0 0 1 5.5 5h13A1.5 1.5 0 0 1 20 6.5v11a1.5 1.5 0 0 1-1.5 1.5h-13A1.5 1.5 0 0 1 4 17.5ZM10 9v6l5-3Z",
        "lock" to "M8.5 10.5V8a3.5 3.5 0 0 1 7 0v2.5M7.5 10.5h9a2 2 0 0 1 2 2v6a2 2 0 0 1-2 2h-9a2 2 0 0 1-2-2v-6a2 2 0 0 1 2-2ZM12 14.5v2",
        "eye" to "M2.5 12S6 5.5 12 5.5 21.5 12 21.5 12 18 18.5 12 18.5 2.5 12 2.5 12ZM12 9a3 3 0 1 1-.01 0Z",
        // a globe with a cross where its lower right would be: the page did not come
        "offline" to "M20.4 11A8.5 8.5 0 1 0 11 20.4M12 3.5C7 8.5 7 15.4 11 20.4M12 3.5c2.2 2.2 3.4 4.8 3.7 7.5M4 9h16M4 15h7M15.5 15.5l5 5M20.5 15.5l-5 5",
    )
    fun icon(name: String) = "<svg class=\"ic\" viewBox=\"0 0 24 24\" aria-hidden=\"true\"><path d=\"${ICONS.getValue(name)}\"/></svg>"
}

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
        return "<a class='tile press' href='${esc(url)}'><div class='pic rim' style='--c:$color'><b>$letter</b>${picture(thumb)}</div><span>${esc(title.ifBlank { host })}</span></a>"
    }
    private fun picture(thumb: String?) = if (thumb != null) "<img src='/thumb/$thumb' alt='' loading='lazy' onerror='this.remove()'>" else ""

    private const val STYLE = """
body{min-height:100vh;padding:max(28px,env(safe-area-inset-top)) 18px 140px}
main{max-width:720px;margin:0 auto;display:grid;grid-template-columns:minmax(0,1fr);gap:14px}
main>*{animation:rise .42s backwards var(--spring);animation-delay:calc(var(--i)*30ms)}
.still main>*{animation:none}
@keyframes rise{from{opacity:0;transform:translateY(26px) scale(.95)}}
header{text-align:center;margin:3vh 0 8px}
header img{width:108px;height:108px;filter:drop-shadow(0 14px 22px rgba(4,8,22,.6))}
h1{margin:8px 0 0;font-size:25px;line-height:1.4;font-weight:700;text-shadow:0 1px 10px rgba(10,16,34,.7)}
.search{--swell:1.025;display:flex;align-items:center;gap:12px;height:58px;margin-bottom:6px;padding:0 20px;border-radius:29px;font-size:clamp(14.5px,4vw,16px);text-decoration:none;color:var(--ink);
 background:linear-gradient(180deg,rgba(255,255,255,.14),rgba(255,255,255,0) 46%),rgba(15,21,37,.5);-webkit-backdrop-filter:blur(5px) saturate(1.35);backdrop-filter:blur(5px) saturate(1.35)}
.search span{white-space:nowrap;overflow:hidden;text-overflow:ellipsis}
.card{padding:14px 14px 16px}
h2{margin:0 4px 10px;font-size:15px;line-height:1.6;font-weight:600}
.grid{display:grid;grid-template-columns:repeat(4,minmax(0,1fr));gap:14px 12px}
.tile{display:flex;flex-direction:column;align-items:center;gap:6px;text-decoration:none;color:var(--ink)}
.pic{position:relative;width:100%;aspect-ratio:1;border-radius:22px;overflow:hidden;display:flex;align-items:center;justify-content:center;
 background:linear-gradient(150deg,rgba(255,255,255,.2),rgba(8,12,28,.14) 42%),var(--c);box-shadow:inset 0 0 12px rgba(255,255,255,.14)}
.pic b{font-size:26px;font-weight:600}
.pic img,.row i img{position:absolute;inset:0;width:100%;height:100%;object-fit:cover;object-position:top}
.tile span{font-size:12.5px;line-height:1.5;max-width:100%;white-space:nowrap;overflow:hidden;text-overflow:ellipsis}
.list{margin:0 -6px -8px}
.row{display:flex;align-items:center;gap:14px;padding:9px 8px;border-radius:20px;text-decoration:none;color:var(--ink);min-height:64px;transition:background-color .35s}
.row:active{background:rgba(255,255,255,.14);transition-duration:.05s}
.row i{position:relative;flex:none;width:76px;height:48px;border-radius:14px;overflow:hidden;display:flex;align-items:center;justify-content:center;background:linear-gradient(135deg,var(--a1),var(--b2))}
.row i .ic{position:relative;width:28px;height:28px;padding:6px 5px 6px 7px;border-radius:50%;background:rgba(11,20,38,.72);fill:currentColor}
.row div{min-width:0;flex:1}.row b{display:block;font-weight:500;line-height:1.5;white-space:nowrap;overflow:hidden;text-overflow:ellipsis}
.row small{display:block;font-size:13px;line-height:1.5;color:var(--soft);white-space:nowrap;overflow:hidden;text-overflow:ellipsis}
.bar{height:4px;border-radius:2px;background:rgba(255,255,255,.2);margin-top:5px;overflow:hidden}.bar u{display:block;height:100%;border-radius:2px;background:var(--on)}
.hello div{display:flex;gap:14px;align-items:center;padding:10px 6px;font-size:15px;line-height:1.75}.hello .ic{width:28px;height:28px;color:var(--on)}
.shield{display:flex;align-items:center;justify-content:center;gap:10px;min-height:56px;padding:12px 18px;font-size:14.5px}.shield .ic{color:var(--on)}
@media (min-width:640px){.grid{grid-template-columns:repeat(8,minmax(0,1fr))}.card{padding:18px 20px 20px}}
@media (max-height:480px){header{display:flex;align-items:center;justify-content:center;gap:14px;margin:0}header img{width:64px;height:64px}h1{margin:0}}
"""

    /**
     * The search drop bends what is behind its edge, like thick glass: Chromium takes an SVG filter as a backdrop. The map says for each
     * point how far inward to look (24 px at the rim, nothing 22 px in), so it is drawn for the drop's own width; red is bent a little more
     * than blue. A WebView that refuses it keeps the blurred glass of the style sheet. Coming back to the page skips its entrance.
     */
    private const val LENS = """<svg width="0" height="0" style="position:absolute" aria-hidden="true"><filter id="lens" x="0" y="0" width="100%" height="100%" color-interpolation-filters="sRGB">
<feImage id="map" x="0" y="0" preserveAspectRatio="none" result="m"/><feGaussianBlur in="SourceGraphic" stdDeviation="1.8" result="s"/>
<feDisplacementMap in="s" in2="m" scale="53" xChannelSelector="R" yChannelSelector="G"/><feColorMatrix values="1 0 0 0 0 0 0 0 0 0 0 0 0 0 0 0 0 0 1 0" result="r"/>
<feDisplacementMap in="s" in2="m" scale="48" xChannelSelector="R" yChannelSelector="G"/><feColorMatrix values="0 0 0 0 0 0 1 0 0 0 0 0 0 0 0 0 0 0 1 0" result="g"/>
<feDisplacementMap in="s" in2="m" scale="43" xChannelSelector="R" yChannelSelector="G"/><feColorMatrix values="0 0 0 0 0 0 0 0 0 0 0 0 1 0 0 0 0 0 1 0" result="b"/>
<feBlend in="r" in2="g" mode="screen"/><feBlend in2="b" mode="screen"/><feColorMatrix type="saturate" values="1.3"/></filter></svg>
<script>(function(){
var el=document.querySelector('.search'),map=document.getElementById('map'),was=0;
if(!CSS.supports('backdrop-filter','url(#lens)'))return;
function fit(){
 var w=el.offsetWidth,h=el.offsetHeight,r=h/2;if(!w||w===was)return;was=w;
 var c=document.createElement('canvas');c.width=w;c.height=h;var x=c.getContext('2d'),p=x.createImageData(w,h),d=p.data;
 for(var j=0,k=0;j<h;j++)for(var i=0;i<w;i++,k+=4){
  var dx=i+.5-Math.min(Math.max(i+.5,r),w-r),dy=j+.5-r,l=Math.hypot(dx,dy)||1,b=127*Math.pow(1-Math.min(Math.max(r-l,0)/22,1),2.4)/l;
  d[k]=128-dx*b;d[k+1]=128-dy*b;d[k+2]=128;d[k+3]=255}
 x.putImageData(p,0,0);var u=c.toDataURL(),im=new Image();
 im.onload=function(){map.setAttribute('width',w);map.setAttribute('height',h);map.setAttribute('href',u);el.style.backdropFilter='url(#lens)'};im.src=u}
fit();new ResizeObserver(fit).observe(el)})()</script>"""

    /** [private]: a private tab's start page: no visited sites, films or page pictures, and what a private tab keeps (PrivateTabs) */
    fun html(c: Context, hist: History, blockedTotal: Long, engine: String, private: Boolean = false): String {
        val top = if (private) emptyList() else hist.topSites(8)
        val books = Bookmarks.load(c).items.take(8)
        val films = if (private) emptyList() else Resume.list(c).take(3)
        val sb = StringBuilder()
        var at = 1 // the cards rise one after another, from the header down
        fun card(kind: String) = "<section class=\"card g $kind\" style=\"--i:${++at}\">"
        sb.append("""<!doctype html><html lang="ar" dir="rtl"${if (private) " data-tone=\"private\"" else ""}><head><meta charset="utf-8">
<meta name="viewport" content="width=device-width,initial-scale=1,viewport-fit=cover"><meta name="color-scheme" content="dark">
<title>${if (private) "علامة خاصة" else "صفحة جديدة"}</title><style>${PageLook.CSS}$STYLE</style>
<script>try{if(performance.getEntriesByType('navigation')[0].type==='back_forward')document.documentElement.className='still'}catch(e){}</script>
</head><body>${PageLook.GROUND}<main>
<header style="--i:0"><img src="/brand/logo.webp" alt=""><h1>AI Browser</h1></header>
<a class="search g press" style="--i:1" href="$EDIT" role="search" aria-label="ابحث أو اكتب عنواناً">${PageLook.icon("search")}<span>ابحث في ${esc(engine)} أو اكتب عنواناً</span></a>
""")
        // honest: what a private tab keeps and what it does not hide
        if (private) sb.append("""${card("hello private")}
<div>${PageLook.icon("lock")}<span>علامة خاصة: لا يحفظ المتصفح سجل صفحاتها ولا صورها ولا أماكن الأفلام فيها، وتُمحى ملفات تعريف الارتباط وما حفظته المواقع عند إغلاق آخر علامة خاصة.</span></div>
<div>${PageLook.icon("eye")}<span>ليست إخفاءً: المواقع ومزوّد الإنترنت يرون زيارتك كالعادة، والتنزيلات والإشارات المرجعية التي تحفظها تبقى.</span></div></section>""")
        if (top.isNotEmpty()) {
            sb.append("${card("")}<h2>الأكثر زيارة</h2><div class='grid'>")
            for (p in top) sb.append(tile(p.url, p.title, p.host, hist.thumbFile(p.url).takeIf { it.exists() }?.name))
            sb.append("</div></section>")
        }
        if (films.isNotEmpty()) {
            sb.append("${card("")}<h2>أكمل المشاهدة</h2><div class='list'>")
            for (f in films) {
                val host = Uri.parse(f.page).host?.removePrefix("www.") ?: ""
                val left = ((f.durMs - f.posMs) / 60000).coerceAtLeast(1)
                val pct = if (f.durMs > 0) (f.posMs * 100 / f.durMs).coerceIn(2, 98) else 0
                sb.append("<a class='row' href='${esc(f.page)}'><i class='rim'>${picture(hist.thumbFile(f.page).takeIf { it.exists() }?.name)}$PLAY</i><div><b>${esc(f.title.ifBlank { host })}</b><small>${esc(host)} · باقي $left د</small>" +
                    "<div class='bar'><u style='width:$pct%'></u></div></div></a>")
            }
            sb.append("</div></section>")
        }
        if (books.isNotEmpty()) {
            sb.append("${card("")}<h2>الإشارات المرجعية</h2><div class='grid'>")
            for (b in books) { val h = Uri.parse(b.url).host?.removePrefix("www.") ?: ""; sb.append(tile(b.url, b.title, h, hist.thumbFile(b.url).takeIf { !private && it.exists() }?.name)) }
            sb.append("</div></section>")
        }
        if (!private && top.isEmpty() && books.isEmpty() && films.isEmpty()) sb.append("""${card("hello")}
<div>${PageLook.icon("sparkle")}<span>يرفع دقة الفيديو والصور بالذكاء الاصطناعي على جوالك، بدون إنترنت إضافي.</span></div>
<div>${PageLook.icon("shield")}<span>يحظر الإعلانات والمتتبعات والنوافذ المنبثقة، والتطبيق نفسه لا يرسل عنك شيئاً.</span></div>
<div>${PageLook.icon("film")}<span>الأفلام تفتح في المشغّل الأصلي وتكمل من حيث توقفت.</span></div></section>""")
        if (blockedTotal > 0) sb.append("${card("shield")}${PageLook.icon("shield")}<span>حُظر ${String.format(java.util.Locale.US, "%,d", blockedTotal)} إعلان ومتتبع حتى الآن</span></section>")
        sb.append("</main>$LENS</body></html>")
        return sb.toString()
    }
    private const val PLAY = "<svg class='ic' viewBox='0 0 24 24' aria-hidden='true'><path d='M6 3.5v17L20 12Z'/></svg>"
}
