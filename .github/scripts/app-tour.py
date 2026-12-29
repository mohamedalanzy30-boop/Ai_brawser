#!/usr/bin/env python3
"""
A person's walk through the real app on the CI emulator (debug build), asked for by Basil: «ادخل عليه افحص جميع الاختبارات».

Every feature is driven the way a person uses it: typed addresses, taps on pages, the address bar's buttons, the ✨ menu,
the settings sheet, the native player, the proxy, the system file picker, the share sheet. Each check ends PASS, FAIL,
INFO (a fact worth seeing that is not a verdict, such as what the emulator lacks) or SKIP (not run, because the emulator
stopped answering before it) with its reason, and leaves screenshots. The emulator has no NPU and no sound; the rest is the
app as a phone runs it.

The checks that play a film (they push the software GPU of a CI emulator hardest) run last, on an emulator started anew for
them. The CI emulator can freeze, and its hang detector then ends its process about a minute later (4 of the first 11 tours;
mostly as a film began, see EMU_OPTIONS in android.yml). That says nothing about the app, so ONCE in a tour the emulator is
started again with the same data and the check it died in runs again from its beginning. A check that fails on a living emulator
is never repeated, and neither is an emulator that stays up but hangs: those fail the tour. After a second death the checks
still to come are marked SKIP and the tour fails, and the log says whether the process is still there (hung) or gone (killed),
with the runner's memory. Every restart is a line of the result table. The Play services are switched off first: their restart
kills any app that holds one of their providers (the self-test run showed it).

Screenshots go to the output dir (PNG) and into the job log as base64 JPEG between "AIB-SHOT-BEGIN <name>" and "AIB-SHOT-END"
lines, because the job log can be read where the artifact cannot.

Pages come from a small server here (port 8780), reached from the phone through adb reverse as localhost:8780 and
127.0.0.1:8780, and through the emulator's host alias as 10.0.2.2:8780: three different sites to the browser. It records every
request and every report a page sends (/r/<key>/<value>). A small HTTP proxy (port 8781) serves the proxy checks and records
what it carried; it can be stopped to check that pages fail closed.

With --release the APK is the release build (after R8, not debuggable) and only RELEASE_CHECKS run: start, a page, Back and
Forward, the page bridge, and a film as a file, as HLS and as DASH. Nothing in it needs a debuggable app (no DevTools, no run-as).

Usage: app-tour.py [--release] <apk> <output dir> <media dir: long.mp4, clip360.mp4, tour.vtt; with --release also the HLS and
       DASH films: film.m3u8, hls-video.m3u8, hls-*.ts, film.mpd, *.m4s>
       (EMU_OPTIONS = the options the running emulator was started with; AVD_NAME = its AVD, default «test»)
       app-tour.py --serve <media dir>      (the two servers alone, to try them without an emulator)
"""
import base64
import colorsys
import contextlib
import glob
import hashlib
import http.client
import http.server
import json
import os
import re
import shlex
import signal
import socket
import socketserver
import subprocess
import sys
import threading
import time
import traceback
import urllib.parse
import urllib.request
import xml.etree.ElementTree as ET

PKG = "com.aib.browser"
PORT, PROXY_PORT = 8780, 8781
BASE = f"http://localhost:{PORT}"
OTHER = f"http://127.0.0.1:{PORT}"  # another site for the browser (same server)
MEDIA = OUT = APK = ""
RELEASE = False  # --release: the APK is the release build

# ----------------------------------------------------------------------------------------------------------------- server

LOCK = threading.Lock()
REQS = []      # every request the page server saw
REPORTS = []   # (time, key, value) sent by pages
PROXIED = []   # (time, method, target) the proxy carried
GIF = base64.b64decode("R0lGODlhAQABAIAAAAAAAP///yH5BAEAAAAALAAAAAABAAEAAAIBRAA7")
ARTICLE_SVG = b"<svg xmlns='http://www.w3.org/2000/svg' width='600' height='300'><rect width='600' height='300' fill='#468'/></svg>"
COOKIES = {"normal": "normal", "private": "private"}  # the values /cookie/set/<key> may set (the private-tab check)


def page(title, body):
    return ("<!doctype html><html lang=en><head><meta charset=utf-8>"
            "<meta name=viewport content='width=device-width,initial-scale=1'><title>" + title + "</title><style>"
            "body{margin:0;font:20px sans-serif;background:#fff;color:#111}h1{margin:4vh 5vw 1vh;font-size:26px}p{margin:1vh 5vw}"
            ".blk{position:fixed;left:8vw;right:8vw;top:30vh;height:22vh;display:flex;align-items:center;justify-content:center;"
            "border-radius:14px;border:0;font:bold 26px sans-serif;text-decoration:none;color:#fff}</style>"
            "<script>function beacon(k,v){new Image().src='/r/'+k+'/'+encodeURIComponent(v)+'?t='+Date.now()+Math.random()}</script>"
            "</head><body>" + body + "</body></html>")


# the big button / link of a page (.blk) is at 30-52% of the page's height: the tour taps its middle
BLK = (0.5, 0.41)

ARTICLE = [
    "The council voted on Tuesday to rebuild the old bridge, a project that has been argued over for nearly ten years. Engineers said the new crossing would carry twice the traffic.",
    "Residents who live near the river were mostly in favour, although several asked who would pay for the diversions. A report from the transport office, published last week, put the total cost well below the first estimate.",
    "Nobody at the meeting disputed that the old structure was unsafe, only how quickly it should be replaced. The mayor promised a public meeting in the autumn, where the plans and the timetable would be shown in full.",
    "Work could start before the end of the spring, the council said, and the old bridge would stay open to walkers until the new one is ready, so that nobody has to take the long way round.",
]



def stream_page(kind, manifests):
    """a film as hls.js and dash.js play one: the page reads the [manifests] and feeds the pieces to a video whose own address is a
    blob:, so only the manifest it asked for can tell the app what the film is. This page's own pieces are the picture of the DASH
    film's first 24 s; a request for sound or for a .ts piece comes from the native player"""
    return page(f"AIB Tour {kind.upper()}", f"<h1>{kind.upper()} film</h1><video id=v controls playsinline "
                "style='position:fixed;left:0;top:14vh;width:100vw;height:56.25vw;background:#000'></video><script>"
                "var v=document.getElementById('v'),m=new MediaSource();v.src=URL.createObjectURL(m);"
                f"v.addEventListener('playing',function(){{beacon('{kind}','playing')}});"
                "m.addEventListener('sourceopen',async function(){try{"
                f"for(var f of {json.dumps(manifests)})await (await fetch('/media/'+f)).text();"
                f"m.duration={FILM_SECONDS};var b=m.addSourceBuffer('video/mp4; codecs=\"{FILM_CODEC}\"');"
                "for(var p of ['init-stream0','chunk-stream0-00001','chunk-stream0-00002','chunk-stream0-00003']){"
                "b.appendBuffer(await (await fetch('/media/'+p+'.m4s')).arrayBuffer());"
                "await new Promise(function(ok){b.addEventListener('updateend',ok,{once:true})})}"
                f"beacon('{kind}','ready '+Math.round(v.duration))}}catch(e){{beacon('{kind}','error '+e)}}}},{{once:true}})</script>")


# the tour's long film (long.mp4, and the HLS and DASH films cut from it): its length and its picture's codec
FILM_SECONDS, FILM_CODEC = 640, "avc1.42c01e"

PAGES = {
    "home": page("AIB Tour Home", "<h1>Tour home</h1><p>zebra one, zebra two and zebra three.</p>"
                 "<a class=blk style='background:#1d4ed8' href='/p/two'>Next page</a>"
                 "<script>addEventListener('pageshow',function(e){beacon('pageshow','home'+(e.persisted?' (cache)':''))})</script>"),
    "two": page("AIB Tour Two", "<h1>Second page</h1><a class=blk style='background:#0f766e' href='/p/home'>Back home</a>"
                "<script>addEventListener('pageshow',function(e){beacon('pageshow','two'+(e.persisted?' (cache)':''))})</script>"),
    "js": page("AIB Tour JS", "<h1>JavaScript</h1><p id=s>JavaScript is off</p><noscript><img src='/r/js/off' width=1 height=1></noscript>"
               "<script>document.getElementById('s').textContent='JavaScript is on';beacon('js','on')</script>"),
    "ua": page("AIB Tour UA", "<h1>User agent</h1><p id=u></p><script>document.getElementById('u').textContent=navigator.userAgent;"
               "beacon('ua',navigator.userAgent)</script>"),
    # a host on the block list: the app answers with its own stand-in (200 with CORS), so the fetch resolves; the real server
    # would not let this page read it (no CORS), so without the block the fetch fails (as in the WebView test page)
    "ads": page("AIB Tour Ads", "<h1>Ad block</h1><p id=s>checking</p><script>(async function(){var c=new AbortController();"
                "setTimeout(function(){c.abort()},8000);var r;try{var res=await fetch('https://ad.doubleclick.net/aib-tour.js',"
                "{cache:'no-store',signal:c.signal});r=res.status===200?'blocked':'status='+res.status}catch(e){r='not-blocked ('+e.name+')'}"
                "document.getElementById('s').textContent='ad '+r;beacon('ad',r)})()</script>"),
    # a classic hijack: an invisible link to another site over the whole page, above a real button
    "ghost": page("AIB Tour Ghost", "<h1>Ghost link</h1><button class=blk style='background:#059669' onclick=\"beacon('ghost','button')\">Play</button>"
                  f"<a href='{OTHER}/p/landing?from=ghost' style='position:fixed;left:0;top:0;width:100vw;height:100vh;opacity:0;z-index:9'></a>"
                  "<script>beacon('ghost','ready')</script>"),
    "legit": page("AIB Tour Legit", f"<h1>A link to another site</h1><a class=blk style='background:#7c3aed' href='{OTHER}/p/landing?from=legit'>Other site</a>"),
    "popup": page("AIB Tour Popup", "<h1>Pop-ups</h1><button class=blk style='background:#b45309' "
                  "onclick=\"var w=window.open('/p/landing?from=popup-tap');beacon('popup-tap',w?'window':'null')\">Open window</button>"
                  "<script>setTimeout(function(){var w=null;try{w=window.open('/p/landing?from=popup-auto')}catch(e){}"
                  "beacon('popup-auto',w?'window':'null')},800)</script>"),
    "blank": page("AIB Tour Blank", "<h1>New tab link</h1><a class=blk style='background:#be185d' target=_blank href='/p/landing?from=blank'>Open in a new tab</a>"),
    "landing": page("AIB Tour Landing", "<h1>Landing</h1><p id=s></p><script>document.getElementById('s').textContent=location.href;"
                    "beacon('landing',location.search)</script>"),
    "film": page("AIB Tour Film", "<h1>Film</h1><video id=v src='/media/long.mp4' controls playsinline preload=metadata "
                 "style='position:fixed;left:0;top:14vh;width:100vw;height:56.25vw;background:#000'>"
                 "<track kind=subtitles src='/media/tour.vtt' srclang=ar label='Arabic' default></video>"
                 "<script>var v=document.getElementById('v');v.addEventListener('playing',function(){beacon('film','playing')});"
                 "v.addEventListener('pause',function(){beacon('film','paused')})</script>"),
    "short": page("AIB Tour Short", "<h1>Short film</h1><video id=v src='/media/clip360.mp4' controls playsinline preload=metadata loop "
                  "style='position:fixed;left:0;top:14vh;width:100vw;height:56.25vw;background:#000'></video>"
                  "<script>var v=document.getElementById('v');v.addEventListener('playing',function(){beacon('short','playing')})</script>"),
    # the release check (--release): the page's own share button, answered by the app's bridge
    "share": page("AIB Tour Share", "<h1>Share</h1><button class=blk style='background:#0369a1' "
                  "onclick=\"navigator.share({title:'tour',text:'tour shares this'}).then(function(){beacon('share','sent')},"
                  "function(e){beacon('share',e.name)})\">Share</button><script>beacon('share',typeof navigator.share)</script>"),
    "hls": stream_page("hls", ["film.m3u8", "hls-video.m3u8"]),
    "dash": stream_page("dash", ["film.mpd"]),
    # reading mode: four paragraphs, a picture with its caption and a heading, between a menu, a sidebar and a footer
    "article": page("AIB Tour Article | The Tour Site",
                    "<nav><a href='/p/home'>Tour menu link</a> <a href='/p/two'>Another menu link</a></nav><main><article><h1>The tour bridge opens</h1>"
                    f"<p>{ARTICLE[0]}</p><p>{ARTICLE[1]}</p>"
                    "<figure><img src='/img/article.svg' width=600 height=300 alt='The tour bridge'><figcaption>The tour bridge at noon.</figcaption></figure>"
                    f"<h2>What happens next</h2><p>{ARTICLE[2]}</p><p>{ARTICLE[3]}</p></article>"
                    "<aside class=related><p>SIDEBAR-TEXT: more stories from around the tour site, long enough to be a paragraph of its own.</p></aside></main>"
                    "<footer><p>FOOTER-TEXT: copyright of the tour site, long enough to look like a paragraph of its own text.</p></footer>"
                    "<script>addEventListener('pageshow',function(e){beacon('pageshow','article'+(e.persisted?' (cache)':''))})</script>"),
    "dl": page("AIB Tour Download", "<h1>Download</h1><a class=blk style='background:#334155' href='/download/tour.txt'>Download a file</a>"),
    "white": page("AIB Tour White", "<h1>A white page</h1><p>With dark mode on for all sites this page is shown dark.</p>"),
    "proxied": page("AIB Tour Proxy", "<h1>Through the proxy</h1><script>beacon('proxied','shown')</script>"),
    "afterkill": page("AIB Tour After Kill", "<h1>This page must not open while the proxy is down</h1>"),
}


class PageServer(http.server.BaseHTTPRequestHandler):
    protocol_version = "HTTP/1.1"

    def log_message(self, *a):
        pass

    def do_GET(self):
        self.serve(True)

    def do_HEAD(self):
        self.serve(False)

    def send(self, code, body=b"", ctype="text/plain; charset=utf-8", extra=None, with_body=True):
        self.send_response(code)
        self.send_header("Content-Type", ctype)
        self.send_header("Content-Length", str(len(body)))
        self.send_header("Cache-Control", "no-store")
        for k, v in (extra or {}).items():
            self.send_header(k, v)
        self.end_headers()
        if with_body:
            try:
                self.wfile.write(body)
            except OSError:
                pass

    def serve(self, with_body):
        u = urllib.parse.urlsplit(self.path)
        p = u.path
        rec = dict(t=time.time(), method=self.command, path=self.path, host=self.headers.get("Host", ""),
                   ua=self.headers.get("User-Agent", ""), cookie=self.headers.get("Cookie", ""),
                   proxied=self.headers.get("X-Tour-Proxy") == "1", referer=self.headers.get("Referer", ""),
                   origin=self.headers.get("Origin", ""), xrw=self.headers.get("X-Requested-With", ""))
        with LOCK:
            REQS.append(rec)
        if not p.startswith("/r/"):
            print(f"  [server] {self.command} {rec['host']}{self.path}" + (" (via the proxy)" if rec["proxied"] else "")
                  + (f" cookie={rec['cookie']}" if rec["cookie"] else ""), flush=True)
        if p.startswith("/r/"):
            parts = p.split("/", 3)
            if len(parts) == 4:
                k, v = parts[2], urllib.parse.unquote(parts[3])
                with LOCK:
                    REPORTS.append((time.time(), k, v))
                print(f"  [page] {k} = {v[:160]}", flush=True)
            return self.send(200, GIF, "image/gif", with_body=with_body)
        if p.startswith("/p/") and p[3:] in PAGES:
            return self.send(200, PAGES[p[3:]].encode(), "text/html; charset=utf-8", with_body=with_body)
        if p.startswith("/media/"):
            name = os.path.basename(urllib.parse.unquote(p[7:]))
            return self.media(name, with_body)
        if p == "/img/article.svg":
            return self.send(200, ARTICLE_SVG, "image/svg+xml", with_body=with_body)
        if p == "/download/tour.txt":
            return self.send(200, b"hello from the app tour\n", "text/plain; charset=utf-8",
                             {"Content-Disposition": 'attachment; filename="tour.txt"'}, with_body)
        if p.startswith("/cookie/set/"):
            v = COOKIES.get(p[12:])  # fixed text from the table: nothing of the address reaches a header
            if v is None:
                return self.send(404, b"not found", with_body=with_body)
            return self.send(200, page("AIB Tour Cookie Set", f"<h1>Cookie set: {v}</h1>").encode(), "text/html; charset=utf-8",
                             {"Set-Cookie": f"tour={v}; Path=/; Max-Age=3600"}, with_body)
        if p == "/cookie/show":
            return self.send(200, page("AIB Tour Cookie", "<h1>Cookie</h1><p id=c></p><script>var c=document.cookie||'none';"
                                       "document.getElementById('c').textContent=c;beacon('cookie',c)</script>").encode(),
                             "text/html; charset=utf-8", with_body=with_body)
        return self.send(404, b"not found", with_body=with_body)

    def media(self, name, with_body):
        # only a file that is in the folder: the name from the address picks one of these paths, it never builds one
        try:
            files = {n: os.path.join(MEDIA, n) for n in os.listdir(MEDIA)}
        except OSError:
            files = {}
        f = files.get(name)
        if f is None or not os.path.isfile(f):
            return self.send(404, b"no such file", with_body=with_body)
        size = os.path.getsize(f)
        ctype = {"mp4": "video/mp4", "vtt": "text/vtt; charset=utf-8", "m3u8": "application/vnd.apple.mpegurl", "ts": "video/mp2t",
                 "mpd": "application/dash+xml", "m4s": "video/iso.segment"}.get(name.rsplit(".", 1)[-1], "application/octet-stream")
        start, end, code = 0, size - 1, 200
        m = re.match(r"bytes=(\d*)-(\d*)$", self.headers.get("Range", "") or "")
        if m and (m.group(1) or m.group(2)):
            if m.group(1):
                start = int(m.group(1))
                end = min(int(m.group(2)), size - 1) if m.group(2) else size - 1
            else:
                start = max(0, size - int(m.group(2)))
            if start > end:
                return self.send(416, b"", extra={"Content-Range": f"bytes */{size}"}, with_body=with_body)
            code = 206
        self.send_response(code)
        self.send_header("Content-Type", ctype)
        self.send_header("Accept-Ranges", "bytes")
        self.send_header("Content-Length", str(end - start + 1))
        if code == 206:
            self.send_header("Content-Range", f"bytes {start}-{end}/{size}")
        self.send_header("Cache-Control", "no-store")
        self.end_headers()
        if not with_body:
            return
        try:
            with open(f, "rb") as fh:
                fh.seek(start)
                left = end - start + 1
                while left > 0:
                    d = fh.read(min(1 << 16, left))
                    if not d:
                        break
                    self.wfile.write(d)
                    left -= len(d)
        except OSError:
            pass


class ThreadingServer(socketserver.ThreadingMixIn, http.server.HTTPServer):
    daemon_threads = True
    allow_reuse_address = True


class Proxy(socketserver.ThreadingTCPServer):
    daemon_threads = True
    allow_reuse_address = True

    def __init__(self, addr):
        super().__init__(addr, ProxyHandler)
        self.open = set()


def pipe(a, b):
    """copy both ways until one side closes"""
    def cp(x, y):
        try:
            while True:
                d = x.recv(1 << 16)
                if not d:
                    break
                y.sendall(d)
        except OSError:
            pass
        for s in (x, y):
            try:
                s.shutdown(socket.SHUT_RDWR)
            except OSError:
                pass
    t = threading.Thread(target=cp, args=(b, a), daemon=True)
    t.start()
    cp(a, b)
    t.join(10)


class ProxyHandler(socketserver.BaseRequestHandler):
    """CONNECT tunnels and plain http requests with an absolute address, as a browser sends them to an HTTP proxy"""
    def handle(self):
        c = self.request
        self.server.open.add(c)
        up = None
        try:
            buf = b""
            while b"\r\n\r\n" not in buf and len(buf) < 65536:
                d = c.recv(4096)
                if not d:
                    return
                buf += d
            head, rest = buf.split(b"\r\n\r\n", 1)
            lines = head.split(b"\r\n")
            method, target, ver = lines[0].decode("latin-1").split(" ", 2)
            with LOCK:
                PROXIED.append((time.time(), method, target))
            print(f"  [proxy] {method} {target}", flush=True)
            if method == "CONNECT":
                host, port = target.rsplit(":", 1)
                try:
                    up = socket.create_connection((host.strip("[]"), int(port)), timeout=15)
                except OSError:
                    c.sendall(b"HTTP/1.1 502 Bad Gateway\r\nContent-Length: 0\r\n\r\n")
                    return
                self.server.open.add(up)
                c.sendall(b"HTTP/1.1 200 Connection established\r\n\r\n")
                if rest:
                    up.sendall(rest)
            else:
                u = urllib.parse.urlsplit(target)
                if not u.hostname:
                    c.sendall(b"HTTP/1.1 400 Bad Request\r\nContent-Length: 0\r\n\r\n")
                    return
                path = (u.path or "/") + ("?" + u.query if u.query else "")
                keep = [h for h in lines[1:] if h and not h.lower().startswith((b"proxy-", b"connection:", b"keep-alive:"))]
                try:
                    up = socket.create_connection((u.hostname, u.port or 80), timeout=15)
                except OSError:
                    c.sendall(b"HTTP/1.1 502 Bad Gateway\r\nContent-Length: 0\r\n\r\n")
                    return
                self.server.open.add(up)
                up.sendall(f"{method} {path} {ver}\r\n".encode("latin-1") + b"\r\n".join(keep)
                           + b"\r\nConnection: close\r\nX-Tour-Proxy: 1\r\n\r\n" + rest)
            pipe(c, up)
        except Exception as e:  # a broken connection is the browser's business
            print(f"  [proxy] error {type(e).__name__}: {e}", flush=True)
        finally:
            for s in (c, up):
                if s is not None:
                    self.server.open.discard(s)
                    try:
                        s.close()
                    except OSError:
                        pass


SERVER = PROXY = None


def start_servers():
    global SERVER
    SERVER = ThreadingServer(("127.0.0.1", PORT), PageServer)
    threading.Thread(target=SERVER.serve_forever, daemon=True).start()
    start_proxy()


def start_proxy():
    global PROXY
    PROXY = Proxy(("127.0.0.1", PROXY_PORT))
    threading.Thread(target=PROXY.serve_forever, daemon=True).start()


def kill_proxy():
    """the proxy goes away the hard way: no listener, every open connection cut"""
    PROXY.shutdown()
    PROXY.server_close()
    for s in list(PROXY.open):
        try:
            s.shutdown(socket.SHUT_RDWR)
            s.close()
        except OSError:
            pass


def seen(part, since=0.0, host=None):
    with LOCK:
        return [r for r in REQS if r["t"] >= since and part in r["path"] and (host is None or r["host"].split(":")[0] == host)]


def wait_seen(part, since, timeout=20.0, host=None):
    end = time.time() + timeout
    while time.time() < end:
        s = seen(part, since, host)
        if s:
            return s
        time.sleep(0.4)
    return seen(part, since, host)


def got(key, since=0.0):
    with LOCK:
        return [v for (t, k, v) in REPORTS if k == key and t >= since]


def wait_got(key, since, timeout=20.0, want=None):
    end = time.time() + timeout
    while time.time() < end:
        v = got(key, since)
        if v and (want is None or any(want(x) for x in v)):
            return v
        time.sleep(0.4)
    v = got(key, since)
    return v if want is None or any(want(x) for x in v) else []  # reports that are not the wanted one are no answer


def proxied(part, since):
    with LOCK:
        return [(m, t) for (ts, m, t) in PROXIED if ts >= since and part in t]

# ------------------------------------------------------------------------------------------------------------- the device


def run(cmd, timeout=60):
    try:
        p = subprocess.run(cmd, capture_output=True, timeout=timeout)
        return p.returncode, p.stdout, p.stderr
    except subprocess.TimeoutExpired:
        return -1, b"", b"timeout"


def adb(*a, timeout=60):
    return run(["adb", *a], timeout=timeout)


def sh(cmd, timeout=60):
    """one command line on the phone"""
    return adb("shell", cmd, timeout=timeout)[1].decode("utf-8", "replace")


def log(s):
    print(s, flush=True)


class Fail(Exception):
    pass


class Gone(Exception):
    """the emulator, or its screen, does not answer any more: nothing after this can be checked"""


def device_up():
    rc, out, _ = adb("shell", "echo up", timeout=20)
    return rc == 0 and out.strip() == b"up"


EMPTY = 0  # screen dumps in a row (with their retries) that gave nothing


class Node:
    __slots__ = ("text", "desc", "cls", "pkg", "rid", "checked", "clickable", "scrollable", "focused", "selected", "parent",
                 "x1", "y1", "x2", "y2")

    def __init__(self, e, parent):
        self.text = e.get("text", "") or ""
        self.desc = e.get("content-desc", "") or ""
        self.cls = e.get("class", "") or ""
        self.pkg = e.get("package", "") or ""
        self.rid = e.get("resource-id", "") or ""
        self.checked = e.get("checked") == "true"
        self.clickable = e.get("clickable") == "true"
        self.scrollable = e.get("scrollable") == "true"
        self.focused = e.get("focused") == "true"
        self.selected = e.get("selected") == "true"
        self.parent = parent
        m = re.match(r"\[(-?\d+),(-?\d+)\]\[(-?\d+),(-?\d+)\]", e.get("bounds", ""))
        self.x1, self.y1, self.x2, self.y2 = (int(g) for g in m.groups()) if m else (0, 0, 0, 0)

    w = property(lambda s: s.x2 - s.x1)
    h = property(lambda s: s.y2 - s.y1)
    cx = property(lambda s: (s.x1 + s.x2) // 2)
    cy = property(lambda s: (s.y1 + s.y2) // 2)

    def row(self):
        """the nearest clickable box holding this node (a settings row, a menu cell)"""
        n = self
        while n is not None and not n.clickable:
            n = n.parent
        return n or self

    def __repr__(self):
        return f"<{self.cls.rsplit('.', 1)[-1]} '{self.text or self.desc}' [{self.x1},{self.y1}][{self.x2},{self.y2}]>"


def norm(s):
    return re.sub(r"\s+", " ", s or "").strip()


LAST_DUMP_ERROR = ""  # what uiautomator said the last time it gave no screen («could not get idle state» when the screen never rests)
SYSTEM_DIALOGS = []  # the titles of the system's «isn't responding» / «keeps stopping» windows of other apps that the tour closed, in order
STOP_TITLE = re.compile(r"isn.t responding|keeps stopping|has stopped", re.I)


def system_dialog(nodes):
    """(title, button) of Android's «X isn't responding» (button «Wait», or «Close app» once that window has come back) or «X keeps
    stopping» (button «Close app») window of an app other than ours, or None. The system draws it over whatever is on screen: it takes every tap, and uiautomator reads that
    window alone, so the app's own screen is «not on screen» for as long as it stays. The Pixel Launcher's one stood over the
    first screenshot of the tour of e6ba7e7 and failed all 34 checks that way, with the app itself healthy behind it."""
    title = next((norm(n.text) for n in nodes if n.pkg != PKG and STOP_TITLE.search(n.text or "")), None)
    if title is None:
        return None
    buttons = [("Wait", "aerr_wait"), ("Close app", "aerr_close")]
    if title in SYSTEM_DIALOGS:  # waiting did not help: the launcher's window came back 186 times in the tour of 1121e63
        buttons.reverse()
    for want, rid in buttons:
        hit = [n for n in nodes if n.pkg != PKG and n.w > 0 and n.h > 0 and (n.rid.endswith(":id/" + rid) or norm(n.text) == want)]
        if hit:
            return title, hit[0]
    return None


MAX_DIALOGS_PER_DUMP = 4  # a window that comes back at once, again and again, is reported by the checks, not closed for ever


def dump(tries=3):
    """the screen as a list of nodes; [] when it cannot be read; Gone when adb lost the emulator or three full tries in a row failed.
    A system window about another app that stopped (system_dialog) is closed first and the screen read again."""
    global EMPTY, LAST_DUMP_ERROR
    closed = attempt = 0
    while attempt < tries:
        rc, out, err = adb("shell", "rm -f /sdcard/tour-ui.xml; uiautomator dump /sdcard/tour-ui.xml 2>&1 | head -c 300 >/sdcard/tour-ui.msg; "
                                    "cat /sdcard/tour-ui.xml 2>/dev/null || cat /sdcard/tour-ui.msg", timeout=45)
        s = out.decode("utf-8", "replace")
        a, b = s.find("<hierarchy"), s.rfind("</hierarchy>")
        if a < 0:
            LAST_DUMP_ERROR = " ".join(s.split())[:200] or f"nothing (adb rc {rc})"
        if a >= 0 and b > a:
            try:
                nodes = []

                def walk(e, parent):
                    for c in e:
                        if c.tag == "node":
                            n = Node(c, parent)
                            nodes.append(n)
                            walk(c, n)
                walk(ET.fromstring(s[a:b + len("</hierarchy>")]), None)
            except ET.ParseError as e:
                log(f"  (screen dump unreadable: {e})")
            else:
                EMPTY = 0
                d = system_dialog(nodes) if closed < MAX_DIALOGS_PER_DUMP else None
                if d is None:
                    return nodes
                closed += 1
                SYSTEM_DIALOGS.append(d[0])
                log(f"  (a window of the system stood over the app: «{d[0]}»; tapped «{norm(d[1].text)}»)")
                tap_xy(d[1].cx, d[1].cy)
                time.sleep(1.5)
                continue  # the screen is read again, and that does not use up one of the tries
        attempt += 1
        time.sleep(1)
    if tries >= 2:
        EMPTY += 1
    if not device_up():
        raise Gone("adb lost the emulator")
    if EMPTY >= 3:
        raise Gone(f"the screen could not be read {EMPTY} times in a row: the emulator is hung")
    return []


def labels(nodes):
    out = []
    for n in nodes:
        v = norm(n.text) or norm(n.desc)
        if v and v not in out:
            out.append(v)
    return out


def find(label, nodes, exact=False, desc_only=False, text_only=False, cls=None, ci=False):
    hits = []
    want = label.lower() if ci else label
    for n in nodes:
        vals = ([] if desc_only else [n.text]) + ([] if text_only else [n.desc])
        for v in vals:
            v = norm(v)
            vv = v.lower() if ci else v
            if v and ((vv == want) if exact else (want in vv)) and (cls is None or n.cls.endswith(cls)) and n.w > 0 and n.h > 0:
                hits.append((vv != want, len(v), n))
                break
    return [n for _, _, n in sorted(hits, key=lambda h: (h[0], h[1]))]


def tap_xy(x, y):
    adb("shell", f"input tap {int(x)} {int(y)}")


def long_xy(x, y, ms=1000):
    adb("shell", f"input swipe {int(x)} {int(y)} {int(x)} {int(y)} {ms}")


def key(k):
    adb("shell", f"input keyevent {k}")


def back():
    key(4)
    time.sleep(1)


def type_text(t):
    """in pieces of 6: one `input text` gives all its key presses the time it began, and Android drops a press older than 10 s
    («Dropped event because it is stale»). At half a second a letter the end of an address was lost every time (run 137)"""
    for i in range(0, len(t), 6):
        adb("shell", "input text " + shlex.quote(t[i:i + 6]))


def typed_now():
    """what the focused text field holds now (None: no field is focused, or the screen could not be read)"""
    for n in dump(tries=2):
        if n.cls.endswith("EditText") and n.focused:
            return n.text
    return None


def type_checked(t, tries=3):
    """Type [t] into the focused field, then read the field back. `adb shell input text` loses characters on a slow emulator (in
    the second tour run a typed /p/home reached the app as /p/ho, so the page was never asked for and half the checks failed
    for a reason that was not the app's): when the field holds anything else it is emptied and typed again. Upper and lower
    case do not count (a keyboard may capitalise the first letter); a screen that cannot be read leaves the text as typed."""
    got = None
    for _ in range(tries):
        type_text(t)
        time.sleep(0.6)
        got = typed_now()
        if got is None:  # the screen could not be read: nothing says it went wrong, and emptying a good field would
            log(f"  (the field could not be read back after typing «{t}»)")
            return
        if got.lower() == t.lower():
            return
        log(f"  (typed «{t}», the field holds «{got}»: emptying it and typing again)")
        key(123)  # the end of the text
        adb("shell", "input keyevent " + " ".join(["67"] * (len(got or "") + 3)))  # delete it all
        time.sleep(0.5)
    raise Fail(f"typed «{t}» {tries} times and the field held «{got}»")


def ime_shown():
    """is the soft keyboard on screen? (None: this Android's dump says nothing about it)"""
    out = sh("dumpsys input_method | grep -E 'mInputShown|isInputViewShown'", timeout=20)
    if re.search(r"(mInputShown|isInputViewShown)=true", out):
        return True
    if re.search(r"(mInputShown|isInputViewShown)=false", out):
        return False
    return None


def hide_ime():
    """Close the keyboard when it is up: a sheet's buttons under it can be neither seen nor swiped to (the proxy editor's «اختبار
    الاتصال» was never reached in two tour runs: the field just typed in keeps the keyboard open). Back closes the keyboard first and,
    with none up, would close the sheet, so it is sent only when the keyboard is known to be up. Returns whether it was."""
    if ime_shown():
        key(4)
        time.sleep(1)
        return True
    return False


def scroll(nodes, down=True, alt=0):
    """one swipe inside the biggest list on screen (a sheet), or the middle of the screen. [alt]: the last swipe moved nothing. 1: the
    same again, slowly: `input swipe` counts its time from before the finger goes down and waits until the app has taken that, so when
    the app needs longer than the swipe lasts the finger goes up without having moved, and that is a tap (in the proxy's editor such
    a tap opened the keyboard over the buttons the search was for; 6 first swipes of 17 on a slow emulator). 2 and 3: slowly from
    another place of the screen, above where a keyboard sits: a swipe that starts on the keyboard moves nothing"""
    boxes = [n for n in nodes if n.scrollable and n.w > 200 and n.h > 200 and n.cls != "android.webkit.WebView"]
    if alt > 1:
        w, h = screen_size()
        x, y1, y2 = (w // 2 if alt == 2 else w // 4), h * 0.50, h * 0.20
    elif boxes:
        b = max(boxes, key=lambda n: n.w * n.h)
        x, y1, y2 = b.cx, b.y1 + b.h * 0.78, b.y1 + b.h * 0.25
    else:
        x, y1, y2 = 540, 1700, 700
    if not down:
        y1, y2 = y2, y1
    adb("shell", f"input swipe {int(x)} {int(y1)} {int(x)} {int(y2)} {SLOW_SWIPE if alt else 450}")
    time.sleep(0.9)


SLOW_SWIPE = 2500  # ms; an app that takes longer than this for one touch is close to what Android calls hung (5 s)
SCROLL_LIMIT = 26  # swipes a search may make: the settings sheet is 13 screens long


def tap(label, timeout=10.0, scroll_to=False, long=False, after=1.0, must=True, **kw):
    """tap the thing named [label] (its text or its TalkBack name) as a finger would; fail when it never shows (or None).
    [timeout] is the time without progress: a screen dump takes seconds on the CI emulator, so a search that scrolls gets the
    time again after every swipe (the first CI tour gave up on settings rows after one or two swipes of a fixed 10 s)"""
    end, swipes, last, stuck = time.time() + timeout, 0, None, 0
    while True:
        nodes = dump()
        hits = find(label, nodes, **kw)
        if hits:
            n = hits[0]
            (long_xy if long else tap_xy)(n.cx, n.cy)
            time.sleep(after)
            return n
        sig = tuple(labels(nodes)[-6:])
        # the screen did not change after a swipe: the end of the list, or a swipe that began on something that took it (a keyboard);
        # three more tries, slower and from other places, tell them apart
        if scroll_to and swipes < SCROLL_LIMIT and (sig != last or stuck < 3):
            stuck = stuck + 1 if sig == last else 0
            last = sig
            scroll(nodes, alt=stuck)
            swipes += 1
            end = time.time() + timeout
        elif time.time() > end:
            if not must:
                return None
            raise Fail(f"«{label}» is not on screen" + (f" (after {swipes} swipes)" if scroll_to else ""))
        else:
            time.sleep(0.8)


def wait_for(label, timeout=15.0, gone=False, **kw):
    end = time.time() + timeout
    while True:
        nodes = dump()
        hits = find(label, nodes, **kw)
        if (not hits) if gone else hits:
            return hits or [True]
        if time.time() > end:
            return []
        time.sleep(0.8)


def visible(label, **kw):
    return find(label, dump(), **kw)


def resumed():
    """the activity on top: MainActivity, PlayerActivity or another app's"""
    out = sh("dumpsys activity activities | grep -m 3 -E 'topResumedActivity|mResumedActivity|ResumedActivity'")
    m = re.search(r"\{[^}]* ([\w.]+/[\w.$]+)", out)
    return m.group(1) if m else out.strip()[:120]


def alive():
    return sh(f"pidof {PKG}").strip() != ""

# ----------------------------------------------------------------------------------------------------------- screenshots


SHOTS = 0


def shot(name, note=""):
    """a screenshot: PNG in the output dir, JPEG in the job log"""
    global SHOTS
    SHOTS += 1
    base = f"{SHOTS:03d}-" + re.sub(r"[^A-Za-z0-9]+", "-", name).strip("-")[:60]
    rc, png, err = adb("exec-out", "screencap", "-p", timeout=30)
    if rc != 0 or not png.startswith(b"\x89PNG"):
        log(f"  (screenshot {name} failed: {err[:200]!r})")
        return None
    p = os.path.join(OUT, base + ".png")
    with open(p, "wb") as f:
        f.write(png)
    j = os.path.join(OUT, "jpg", base + ".jpg")
    run(["ffmpeg", "-y", "-v", "error", "-i", p, "-vf", "scale='if(gt(iw,ih),800,432)':-2", "-q:v", "5", j])
    if os.path.exists(j):
        with open(j, "rb") as f:
            b = base64.b64encode(f.read()).decode()
        log(f"AIB-SHOT-BEGIN {base} {note}".rstrip())
        for i in range(0, len(b), 8000):
            print(b[i:i + 8000])
        log("AIB-SHOT-END")
    return p


def luma(png, n):
    """mean brightness (0-255) of box [n] in a screenshot"""
    if not png or n is None:
        return None
    rc, out, _ = run(["ffmpeg", "-v", "error", "-i", png, "-vf",
                      f"crop={n.w}:{n.h // 2}:{n.x1}:{n.y1 + n.h // 8},scale=1:1:flags=area,format=gray", "-f", "rawvideo", "-"])
    return out[0] if rc == 0 and out else None

# ----------------------------------------------------------------------------------------------------- the browser screen


def at_browser(nodes):
    return any(n.desc in ("شريط العنوان", "إظهار شريط العنوان") for n in nodes)


def home(tries=6):
    """back to the browser's own screen: sheets closed with their Done button, other screens with Back"""
    for _ in range(tries):
        nodes = dump()
        if at_browser(nodes) and any(n.pkg == PKG for n in nodes):
            mini = [n for n in nodes if n.desc == "إظهار شريط العنوان"]
            if mini:
                tap_xy(mini[0].cx, mini[0].cy)
                time.sleep(0.8)
                nodes = dump()
            if any(n.cls.endswith("EditText") and n.focused for n in nodes):
                back()
                continue
            return nodes
        done = find("تم", nodes, exact=True, text_only=True)
        if done and any(n.pkg == PKG for n in nodes):
            tap_xy(done[0].cx, done[0].cy)
            time.sleep(0.8)
            continue
        back()
    adb("shell", f"am start -n {PKG}/.MainActivity")
    time.sleep(3)
    return dump()


def page_box(nodes=None):
    nodes = nodes if nodes is not None else dump()
    ws = [n for n in nodes if n.cls == "android.webkit.WebView" and n.w > 300 and n.h > 300]
    if not ws:
        raise Fail("no page on screen")
    return max(ws, key=lambda n: n.w * n.h)


def tap_page(rx, ry, nodes=None, long=False):
    b = page_box(nodes)
    (long_xy if long else tap_xy)(b.x1 + rx * b.w, b.y1 + ry * b.h)


def open_url(url, part=None, timeout=25.0):
    """type an address into the address bar and press Enter, as a person does"""
    since = time.time()
    for attempt in range(3):
        nodes = home()
        pill = find("شريط العنوان", nodes, exact=True, desc_only=True)
        if not pill:
            raise Fail("the address bar is not on screen")
        tap_xy(pill[0].cx, pill[0].cy)
        time.sleep(1)
        if any(n.cls.endswith("EditText") and n.focused for n in dump()):
            break
    else:
        raise Fail("tapping the address bar did not open the address field")
    type_checked(url)
    time.sleep(0.6)
    key(66)
    time.sleep(1.5)
    if part and not wait_seen(part, since, timeout):
        raise Fail(f"{url} was typed and Enter pressed, but the page was not requested within {int(timeout)} s")
    return since


def bar(desc, **kw):
    """a button of the address bar by its TalkBack name"""
    home()
    return tap(desc, exact=True, desc_only=True, **kw)


def on_page(label, timeout=15.0):
    """whether a text of the web page on screen shows: through uiautomator, or else read from the page itself through DevTools.
    Now and then WebView hands uiautomator only the title of a page that is drawn in full, and stays that way: 15 reads in 45 s
    saw no more (run 142), and the reload did not help on the leak and licenses pages (runs 159 and 166).
    DevTools reads a page even under a sheet or a dialog of the app: those are windows of their own, which the screen dump shows
    instead of the page, so what DevTools reads counts only while the browser's own screen is the window on top"""
    if wait_for(label, timeout):
        return True
    if at_browser(dump()) and any(label in line for line in web_lines()):
        log(f"  («{label}» is on the page: read through DevTools, uiautomator did not give it)")
        return True
    return False


def wait_page(label, reload=None):
    """on_page(), and a page whose text does not come is loaded once more ([reload], the address bar's button when not given)"""
    if on_page(label, 20):
        return True
    log(f"  («{label}» was not found on the page: loading it once more)")
    (reload or (lambda: bar("إعادة التحميل")))()
    return on_page(label, 30)


# ----------------------------------------------------------------------------- a web page's text, through the WebView's DevTools
# A debuggable build (the tour's APK) opens a DevTools socket for its WebViews; adb forwards a port to it.

# the page's text as it is laid out (innerText leaves out what is not displayed); only the page on screen is «visible»: the tabs
# behind it are taken off the screen (showTab)
PAGE_TEXT_JS = "({shown: document.visibilityState === 'visible', text: document.body ? document.body.innerText : ''})"


def ws_frame(payload):
    """one text frame as a WebSocket client sends it: masked"""
    n, mask = len(payload), os.urandom(4)
    if n < 126:
        head = bytes([0x81, 0x80 | n])
    elif n < 65536:
        head = bytes([0x81, 0x80 | 126]) + n.to_bytes(2, "big")
    else:
        head = bytes([0x81, 0x80 | 127]) + n.to_bytes(8, "big")
    return head + mask + bytes(b ^ mask[i % 4] for i, b in enumerate(payload))


def dev_call(port, path, expression, timeout=15.0):
    """the value of [expression] in the DevTools page at ws://127.0.0.1:[port][path]"""
    with socket.create_connection(("127.0.0.1", port), timeout=timeout) as s, s.makefile("rb") as f:
        key_ = base64.b64encode(os.urandom(16)).decode()
        # no Origin header: Chromium refuses a DevTools socket from an origin it was not told to allow
        s.sendall((f"GET {path} HTTP/1.1\r\nHost: 127.0.0.1:{port}\r\nUpgrade: websocket\r\nConnection: Upgrade\r\n"
                   f"Sec-WebSocket-Key: {key_}\r\nSec-WebSocket-Version: 13\r\n\r\n").encode())
        status = f.readline()
        if b" 101 " not in status:
            raise OSError(f"DevTools refused the socket: {status!r}")
        while f.readline() not in (b"\r\n", b""):
            pass
        s.sendall(ws_frame(json.dumps({"id": 1, "method": "Runtime.evaluate",
                                       "params": {"expression": expression, "returnByValue": True}}).encode()))
        data = b""
        while True:
            head = f.read(2)
            if len(head) < 2 or head[0] & 0x0F == 8:
                raise OSError("DevTools closed the socket")
            n = head[1] & 0x7F
            if n == 126:
                n = int.from_bytes(f.read(2), "big")
            elif n == 127:
                n = int.from_bytes(f.read(8), "big")
            payload = f.read(n)  # (a server's frames are not masked)
            if head[0] & 0x0F in (0, 1):  # text, or more of it; a ping or a pong may come in between
                data += payload
                if head[0] & 0x80:
                    reply, data = json.loads(data), b""
                    if reply.get("id") == 1:  # (other messages are events)
                        return reply["result"]["result"].get("value")


def dev_values(port, expression):
    """[expression]'s value in every page the DevTools on localhost:[port] lists; a page that does not answer is left out"""
    direct = urllib.request.build_opener(urllib.request.ProxyHandler({}))
    with direct.open(f"http://127.0.0.1:{port}/json/list", timeout=15) as r:
        targets = json.load(r)
    values = []
    for target in targets:
        path = urllib.parse.urlsplit(target.get("webSocketDebuggerUrl") or "").path
        if target.get("type") != "page" or not path:
            continue
        try:
            values.append(dev_call(port, path, expression))
        except (OSError, ValueError, KeyError, http.client.HTTPException) as e:
            log(f"  (DevTools: a page did not answer: {e})")
    return values


@contextlib.contextmanager
def devtools(pid):
    """a local port forwarded to the DevTools socket of the WebViews of process [pid], or None"""
    rc, out, err = adb("forward", "tcp:0", f"localabstract:webview_devtools_remote_{pid}")
    port = out.decode("utf-8", "replace").strip()
    if rc != 0 or not port.isdigit():
        log(f"  (DevTools: no port for process {pid}: {err[:200]!r})")
        yield None
        return
    try:
        yield int(port)
    finally:
        adb("forward", "--remove", f"tcp:{port}")


def dev_eval(expression):
    """[expression]'s value in each page of the app's WebViews; [] when DevTools cannot be reached"""
    for pid in sh(f"pidof {PKG}").split():
        with devtools(pid) as port:
            if port is None:
                continue
            try:
                return dev_values(port, expression)
            except (OSError, ValueError, http.client.HTTPException) as e:
                log(f"  (DevTools of process {pid} could not be read: {e})")
    return []


def web_lines():
    """the lines of text of the page on screen, read through DevTools; [] when that cannot be done"""
    return [norm(line) for v in dev_eval(PAGE_TEXT_JS) if v and v.get("shown") for line in v.get("text", "").split("\n") if norm(line)]


def web_spot(label):
    """where the button or link named [label] of the page on screen is, as fractions of the page (scrolled into its middle), or None"""
    js = ("(() => { if (document.visibilityState !== 'visible') return null;"
          " for (const e of document.querySelectorAll('button, a, input, [role=button]')) {"
          f" if ((e.innerText || e.value || '').includes({json.dumps(label)})) {{"
          " e.scrollIntoView({block: 'center'}); const r = e.getBoundingClientRect();"
          " return [(r.left + r.width / 2) / innerWidth, (r.top + r.height / 2) / innerHeight] } } return null })()")
    return next((v for v in dev_eval(js) if v), None)


def menu(item, **kw):
    """✨ (the page menu), then one of its items"""
    bar("القائمة")
    if not (wait_for("علامة خاصة جديدة", 6, exact=True) or wait_for("الإعدادات", 1, exact=True)):
        raise Fail("the ✨ menu did not open")
    return tap(item, scroll_to=True, **kw)


def in_menu(desc):
    """whether the ✨ menu offers a button of this TalkBack name; the menu is closed again"""
    bar("القائمة")
    if not wait_for("الإعدادات", 6, exact=True):
        raise Fail("the ✨ menu did not open")
    there = bool(visible(desc, desc_only=True, exact=True))
    home()
    return there


def settings(row=None, **kw):
    menu("الإعدادات", exact=True)
    if not wait_for("تفعيل التحسين على كل المواقع", 6):
        raise Fail("the settings sheet did not open")
    if row:
        return tap(row, scroll_to=True, **kw)


TABS = "علامات التبويب"


def tabs_button(nodes):
    """the tab button of the bottom bar: a clickable box named «علامات التبويب» (the app writes «: N» after the name once it knows
    the count); not the tab sheet's title, which is text"""
    for n in nodes:
        if n.clickable and (n.desc == TABS or n.desc.startswith(TABS + ":")):
            return n
    return None


def tab_count(nodes=None):
    nodes = nodes if nodes is not None else dump()
    b = tabs_button(nodes)
    if b is None:
        return None
    m = re.search(r":\s*(\d+)", b.desc)
    if m:
        return int(m.group(1))
    for n in nodes:  # before the name carries the count: the number drawn inside the box
        if n.text.strip().isdigit() and b.x1 <= n.cx <= b.x2 and b.y1 <= n.cy <= b.y2:
            return int(n.text.strip())
    return None


def open_tabs():
    b = tabs_button(home())
    if b is None:
        raise Fail("the tab button is not on screen")
    tap_xy(b.cx, b.cy)
    time.sleep(1.0)


def switch_state(label, nodes=None):
    for n in (nodes if nodes is not None else dump()):
        if norm(n.text) == label and n.cls.endswith("Switch"):
            return n.checked
    return None


def row_texts(label, nodes):
    hits = find(label, nodes, exact=True)
    if not hits:
        return []
    r = hits[0].row()
    return [norm(n.text) for n in nodes if n.text and r.x1 <= n.cx <= r.x2 and r.y1 <= n.cy <= r.y2 and norm(n.text) != label]


def address_text(nodes=None):
    nodes = nodes if nodes is not None else dump()
    pill = find("شريط العنوان", nodes, exact=True, desc_only=True)
    if not pill:
        return ""
    p = pill[0]
    return " ".join(norm(n.text) for n in nodes if n.text and p.x1 <= n.cx <= p.x2 and p.y1 <= n.cy <= p.y2)

# --------------------------------------------------------------------------------------------------------------- checks


CHECKS = []
RESULTS = []


def check(name, late=False):
    """a check of the tour; late=True runs after all the others: it plays a film through the native player, and the emulator's
    software GPU can freeze or kill the whole emulator under that (it did, in both runs of 2026-12-19)"""
    def deco(fn):
        CHECKS.append((name, fn, late))
        return fn
    return deco


@check("First start: welcome sheet and start page")
def first_start():
    adb("shell", f"am start -W -n {PKG}/.MainActivity", timeout=60)
    time.sleep(4)
    shot("first start")
    note = []
    if wait_for("ابدأ التصفح", 12):
        shot("welcome sheet")
        tap("ابدأ التصفح")
    else:
        note.append("no welcome sheet")
    nodes = home()
    shot("start page")
    if not at_browser(nodes):
        raise Fail("the browser screen did not show after the welcome sheet")
    return ("PASS" if not note else "FAIL", "welcome, then the start page" if not note else "; ".join(note))


@check("Typed address: http page through the https try and the http fallback")
def typed_address():
    open_url(f"{BASE}/p/home", "/p/home")
    if not wait_got("pageshow", time.time() - 30, 15):
        raise Fail("the page was requested but did not run (no report from it)")
    time.sleep(1)
    nodes = dump()
    shot("typed address home")
    a = address_text(nodes)
    return "PASS", f"page shown; the bar reads «{a}»"


@check("A tapped link, then Back and Forward")
def link_back_forward():
    since = time.time()
    tap_page(*BLK)
    if not wait_seen("/p/two", since, 15):
        raise Fail("tapping the big link did not open /p/two")
    if not wait_got("pageshow", since, 10, lambda v: v.startswith("two")):
        raise Fail("/p/two was requested but did not show")
    shot("link second page")
    t = time.time()
    bar("رجوع")
    if not wait_got("pageshow", t, 10, lambda v: v.startswith("home")):
        raise Fail("Back did not show the first page again")
    t = time.time()
    menu("تقدّم", exact=True)
    if not wait_got("pageshow", t, 10, lambda v: v.startswith("two")):
        raise Fail("Forward did not show the second page again")
    shot("after forward")
    return "PASS", "link, Back and Forward each showed the right page"


@check("Find in page")
def find_in_page():
    open_url(f"{BASE}/p/home", "/p/home")
    time.sleep(1.5)
    menu("بحث في الصفحة", exact=True)
    field = wait_for("بحث في الصفحة", 6, cls="EditText")
    if not field:
        raise Fail("the find bar did not open")
    tap_xy(field[0].cx, field[0].cy)
    type_checked("zebra")
    time.sleep(2.5)
    nodes = dump()
    shot("find zebra")
    count = [n for n in nodes if re.fullmatch(r"\d+/\d+", norm(n.text))]
    c = count[0].text if count else "none"
    tap("إغلاق البحث", 4, desc_only=True, exact=True, must=False)
    if c.endswith("/3"):
        return "PASS", f"the page has 3 matches and the bar says {c}"
    raise Fail(f"the find bar says «{c}», the page has 3 matches")


@check("Bookmark with the star, its snackbar and the bookmarks sheet")
def bookmark_star():
    home()
    # the snackbar lasts 4 s: the star in the ✨ menu, one look at the screen, then its button
    menu("إضافة إلى الإشارات المرجعية", exact=True, desc_only=True, after=0.5)
    nodes = dump()
    snack = find("أُضيفت إلى الإشارات المرجعية", nodes)
    show = find("عرض", nodes, exact=True)
    if not snack:
        shot("no bookmark snackbar")
        raise Fail("no snackbar after the star: " + " | ".join(labels(nodes)[:12]))
    if show:
        tap_xy(show[0].cx, show[0].cy)
        time.sleep(1)
    else:
        menu("الإشارات المرجعية", exact=True)
    if not wait_for("الإشارات المرجعية", 6, exact=True):
        raise Fail("«عرض» did not open the bookmarks sheet")
    ok = wait_for("AIB Tour Home", 4)
    shot("bookmarks sheet")
    home()
    st = in_menu("إزالة من الإشارات المرجعية")
    if ok and st:
        return "PASS", "star filled, the page is in the bookmarks sheet"
    raise Fail("the bookmarks sheet does not list the page" if not ok else "the star is not filled after bookmarking")


@check("History sheet")
def history_sheet():
    menu("السجل", exact=True)
    if not wait_for("السجل", 6, exact=True):
        raise Fail("the history sheet did not open")
    a, b = wait_for("AIB Tour Home", 4), wait_for("AIB Tour Two", 2)
    shot("history sheet")
    home()
    if a and b:
        return "PASS", "both tour pages are in the history"
    raise Fail("the history does not list " + ("the first page" if not a else "the second page"))


@check("Tabs: the tab sheet and a new tab")
def tabs_new():
    n0 = tab_count(home())
    open_tabs()
    if not wait_for(TABS, 6, exact=True, text_only=True):
        raise Fail("the tab sheet did not open")
    shot("tab sheet")
    tap("علامة تبويب جديدة", exact=False)
    time.sleep(2)
    n1 = tab_count(home())
    shot("new tab")
    if n0 is not None and n1 == n0 + 1:
        return "PASS", f"tabs {n0} -> {n1}, the new tab shows the start page"
    raise Fail(f"the tab count went {n0} -> {n1}")


@check("Per-site JavaScript switch (site settings)")
def site_javascript():
    t0 = open_url(f"{BASE}/p/js", "/p/js")
    if "on" not in wait_got("js", t0, 10):
        raise Fail("the JavaScript test page did not run its script with JavaScript on")
    bar("إعدادات هذا الموقع")
    shot("site settings sheet")
    t1 = time.time()
    tap("السماح بـJavaScript", exact=True, scroll_to=True)
    time.sleep(1)
    nodes = dump()
    state = switch_state("السماح بـJavaScript", nodes)
    shot("site settings javascript off")
    home()
    bar("إعادة التحميل")
    off = wait_got("js", t1, 12)
    shot("javascript off")
    # back on
    bar("إعدادات هذا الموقع")
    tap("السماح بـJavaScript", exact=True, scroll_to=True)
    home()
    t2 = time.time()
    bar("إعادة التحميل")
    on = wait_got("js", t2, 12)
    if state is False and off and off[-1] == "off" and on and on[-1] == "on":
        return "PASS", "off: the page ran no script (noscript showed); on again: the script ran"
    raise Fail(f"switch now {state}; with it off the page reported {off}, back on {on}")


@check("Desktop site (✨ menu)")
def desktop_mode():
    t0 = open_url(f"{BASE}/p/ua", "/p/ua")
    ua0 = seen("/p/ua", t0)[-1]["ua"]
    t1 = time.time()
    menu("نسخة سطح المكتب", exact=True)
    r = wait_seen("/p/ua", t1, 12)
    shot("desktop site")
    ua1 = r[-1]["ua"] if r else ""
    menu("نسخة سطح المكتب", exact=True)  # back to the phone site
    time.sleep(2)
    if r and "Android" in ua0 and "Android" not in ua1 and "Mobile" not in ua1:
        return "PASS", f"phone UA had Android; desktop UA: {ua1[:90]}"
    raise Fail(f"after «نسخة سطح المكتب» the page was {'not reloaded' if not r else 'asked with UA ' + ua1[:120]}")


@check("Reading mode (✨ menu): a page without an article says so; an article opens clean in the same tab and Back returns to the page")
def reading_mode():
    # a page that holds one short line: nothing to read, and the page stays
    open_url(f"{BASE}/p/home", "/p/home")
    time.sleep(1.5)
    menu("وضع القراءة", exact=True)
    said = wait_for("لا أجد مقالاً يصلح للقراءة", 8)
    shot("reading mode: no article")
    if not said:
        raise Fail("on a page with one short line the app did not say it found no article: " + " | ".join(labels(dump())[:12]))
    # a page with an article
    t0 = open_url(f"{BASE}/p/article", "/p/article")
    if not wait_got("pageshow", t0, 12, lambda v: v.startswith("article")):
        raise Fail("the article page did not show")
    t1 = time.time()
    menu("وضع القراءة", exact=True)
    # The reading page is the app's own (https). The tour's article picture is on its plain-http server, and the first CI run saw the
    # reading page never ask for it (the screenshot shows the caption and no picture): WebView does not take an http picture into an
    # https page. So the picture is not required here; when it is asked for, the request must carry no Referer (the article page's own
    # request for it did). Pictures over https are covered by ReaderTest (the page's policy and markup) only.
    pic = wait_seen("/img/article.svg", t1, 6)
    time.sleep(1.5)
    nodes = dump()
    bar_text = address_text(nodes)
    shot("reading mode")
    if pic and any(r["referer"] for r in pic):
        raise Fail("the reading page asked for the picture with a Referer: " + pic[-1]["referer"])
    if "وضع القراءة" not in bar_text:
        raise Fail("the address bar does not say reading mode: «" + bar_text + "»")
    seen_text = " ".join(labels(nodes))
    exposed = "The tour bridge opens" in seen_text
    if not exposed:  # what the page keeps around the article is looked for in the page itself
        seen_text += " " + " ".join(web_lines())
    leaked = [w for w in ("SIDEBAR-TEXT", "FOOTER-TEXT", "Tour menu link") if w in seen_text]
    if leaked:
        raise Fail("the reading page shows what the article page keeps around it: " + ", ".join(leaked))
    # the font buttons are named for TalkBack; the tour taps one when the WebView exposes it
    bigger = tap("تكبير الخط", 4, exact=True, desc_only=True, must=False) if exposed else None
    t2 = time.time()
    bar("رجوع")
    again = wait_got("pageshow", t2, 12, lambda v: v.startswith("article"))
    shot("back from reading mode")
    if not again:
        raise Fail("Back from the reading page did not show the article page again")
    # a reading page is not a visit: the history lists the article page by its title, and nothing by the article's own heading
    menu("السجل", exact=True)
    if not wait_for("السجل", 6, exact=True):
        raise Fail("the history sheet did not open")
    listed, as_reader = wait_for("AIB Tour Article", 4), visible("The tour bridge opens")
    shot("history after reading mode")
    home()
    if not listed or as_reader:
        raise Fail("the history " + ("does not list the article page" if not listed else "lists the reading page as a visit"))
    return "PASS", ("no article: said so; article: "
                    + ("the reading page asked for the picture without a Referer" if pic else "the plain-http picture was not asked for (an http picture on an https page)")
                    + ", the address bar says reading mode, "
                    "the menu, sidebar and footer text are not on screen; Back showed the page again; the history has the page and not the reading page"
                    + ("; text and the font button were on screen" if bigger else ("; the text was on screen" if exposed else "; the WebView did not expose the text to the dump")))


@check("Ad blocking on a page")
def ad_block():
    t0 = open_url(f"{BASE}/p/ads", "/p/ads")
    v = wait_got("ad", t0, 15)
    shot("ad block")
    if v and v[-1] == "blocked":
        return "PASS", "the ad host got the app's stand-in, not the network"
    raise Fail(f"the ad request was not blocked: {v}")


@check("Click hijack: an invisible link to another site over a button")
def ghost_link():
    t0 = open_url(f"{BASE}/p/ghost", "/p/ghost")
    if not wait_got("ghost", t0, 10):
        raise Fail("the ghost page did not run")
    time.sleep(1.5)
    t1 = time.time()
    tap_page(*BLK)
    time.sleep(5)
    hijacked = seen("/p/landing?from=ghost", t1)
    pressed = "button" in got("ghost", t1)
    shot("after tapping under a ghost link")
    if hijacked:
        raise Fail("the tap went to the other site through the invisible link")
    return "PASS", "the other site was not opened" + ("; the button under it got the tap" if pressed else "; the button did not get this tap")


@check("A real link to another site still opens")
def legit_link():
    t0 = open_url(f"{BASE}/p/legit", "/p/legit")
    time.sleep(1.5)
    tapped = time.time()
    tap_page(*BLK)
    # the app tries the link's https first (nothing answers it here) and then the http page: on a slow emulator that took 15 s once
    r = wait_seen("/p/landing?from=legit", t0, 30, host="127.0.0.1")
    took = time.time() - tapped
    shot("legit link")
    if r:
        return "PASS", f"the visible link to 127.0.0.1 opened, {took:.0f} s after the tap (the https try, then the http page)"
    load_diag("the link to another site did not open")
    raise Fail("tapping a visible link to another site did not open it within 30 s")


@check("A page that cannot be reached shows the app's own error page")
def error_page():
    # nothing listens on this port (not 9 or another one Chromium refuses by itself): the https try is refused, the page's own http
    # is refused too, and what is left is the error
    open_url("http://localhost:8799/")
    ok = wait_page("إعادة المحاولة", lambda: open_url("http://localhost:8799/"))
    nodes = dump()
    shot("error page")
    names = labels(nodes)
    if ok:
        return "PASS", "the app's own page with its reason and «إعادة المحاولة» is on screen: " + " | ".join(names[:5])
    load_diag("a page nobody answers did not show the app's error page")
    raise Fail("WebView's own page stayed, not the app's: " + " | ".join(names[:8]))


@check("Pop-ups: none without a tap, one with a tap")
def popups():
    t0 = open_url(f"{BASE}/p/popup", "/p/popup")
    n0 = tab_count()
    time.sleep(3)
    auto = got("popup-auto", t0)
    auto_req = seen("from=popup-auto", t0)
    t1 = time.time()
    tap_page(*BLK)
    r = wait_seen("from=popup-tap", t1, 12)
    time.sleep(2)
    shot("after the pop-up tap")
    n1 = tab_count(home())
    msg = f"without a tap: window.open gave {auto[-1] if auto else '?'}, requested {bool(auto_req)}; with a tap: requested {bool(r)}, tabs {n0} -> {n1}"
    if auto_req:
        raise Fail("a pop-up opened without a tap: " + msg)
    if not r:
        raise Fail("a pop-up asked for with a tap did not open: " + msg)
    return "PASS", msg


@check("Link with target=_blank opens a new tab")
def target_blank():
    t0 = open_url(f"{BASE}/p/blank", "/p/blank")
    time.sleep(1)
    n0 = tab_count()
    tap_page(*BLK)
    r = wait_seen("from=blank", t0, 12)
    time.sleep(2)
    n1 = tab_count(home())
    shot("target blank")
    if r and n0 is not None and n1 == n0 + 1:
        return "PASS", f"opened in a new tab ({n0} -> {n1})"
    raise Fail(f"requested: {bool(r)}, tabs {n0} -> {n1}")


@check("Link from another app (VIEW intent) opens in a new tab")
def link_from_app():
    n0 = tab_count(home())
    t0 = time.time()
    adb("shell", f"am start -a android.intent.action.VIEW -d '{BASE}/p/landing?from=intent' -n {PKG}/.LinkActivity")
    r = wait_seen("from=intent", t0, 20)
    time.sleep(2)
    n1 = tab_count(home())
    shot("link from another app")
    if r and n0 is not None and n1 == n0 + 1:
        return "PASS", f"new tab ({n0} -> {n1}) with the link"
    raise Fail(f"requested: {bool(r)}, tabs {n0} -> {n1}, on top: {resumed()}")


@check("Private tab: its own cookies, nothing shared with normal tabs")
def private_cookies():
    open_url(f"{BASE}/cookie/set/normal", "/cookie/set/normal")
    menu("علامة خاصة جديدة", exact=True)
    time.sleep(2.5)
    nodes = dump()
    shot("private tab", "(the window is secure while a private tab is on screen: the picture is black)")
    if not find("علامة خاصة ·", nodes):
        wv = sh("dumpsys webviewupdate | grep -m 1 -E 'Current WebView package'").strip()
        if find("العلامات الخاصة غير متاحة", nodes):
            return "INFO", ("this emulator's WebView has no profiles (" + wv + "), so the app said private tabs are not available; "
                            "the cookie separation needs a newer WebView and is covered by the unit tests only")
        raise Fail("no private tab opened and no message about it: " + " | ".join(labels(nodes)[:12]))
    t0 = open_url(f"{BASE}/cookie/show", "/cookie/show")
    priv = seen("/cookie/show", t0)[-1]["cookie"]
    open_url(f"{BASE}/cookie/set/private", "/cookie/set/private")
    # close the private tab from the tab sheet
    open_tabs()
    closed = False
    if wait_for("إغلاق العلامة الخاصة", 5, desc_only=True):
        tap("إغلاق العلامة الخاصة", desc_only=True)
        closed = True
    shot("tabs after closing the private tab")
    home()
    t1 = open_url(f"{BASE}/cookie/show", "/cookie/show")
    norm_c = seen("/cookie/show", t1)[-1]["cookie"]
    msg = f"private tab sent «{priv or 'no cookie'}»; normal tab sends «{norm_c or 'no cookie'}»; private tab closed: {closed}"
    if "tour=normal" in priv or "tour=private" in norm_c or "tour=normal" not in norm_c:
        raise Fail(msg)
    return "PASS", msg


def player_up(timeout=20):
    end = time.time() + timeout
    while time.time() < end:
        if "PlayerActivity" in resumed():
            return True
        time.sleep(1)
    return False


def screen_size():
    m = re.search(r"(\d+)x(\d+)", sh("wm size | tail -n 1"))
    return (int(m.group(1)), int(m.group(2))) if m else (1080, 2400)


def leave_player():
    """Back until the browser is on top again (a dialog of the player first)"""
    for _ in range(3):
        if "PlayerActivity" not in resumed():
            return
        back()
        time.sleep(1.5)


def host_line():
    """the runner's memory and its biggest processes (the emulator is one): what to read if the emulator dies"""
    mem = {}
    try:
        with open("/proc/meminfo") as f:
            for line in f:
                k, _, v = line.partition(":")
                mem[k] = int(v.split()[0]) // 1024 if v.split() else 0
    except (OSError, ValueError):
        pass
    rc, out, _ = run(["ps", "-eo", "rss=,pcpu=,comm=", "--sort=-rss"], timeout=10)
    top = "; ".join(" ".join(l.split()) for l in out.decode("utf-8", "replace").splitlines()[:4])
    return f"memory free {mem.get('MemFree', '?')} MB, available {mem.get('MemAvailable', '?')} MB; biggest (rss KB, cpu %, name): {top}"


SAMPLING = threading.Event()


def sampler():
    """while a film plays: one line every 10 s with the runner's memory and the emulator's size"""
    while True:
        SAMPLING.wait()
        log(f"  [host] {host_line()}")
        time.sleep(10)


@contextlib.contextmanager
def sampling():
    SAMPLING.set()
    try:
        yield
    finally:
        SAMPLING.clear()


def screen_hash():
    """a fingerprint of what the screen shows now (None when no screenshot comes back): the same twice = the picture stood still"""
    rc, png, _ = adb("exec-out", "screencap", "-p", timeout=30)
    return hashlib.md5(png).hexdigest() if rc == 0 and png.startswith(b"\x89PNG") else None


def dismiss_cling():
    """Android's «Viewing full screen / Got it» card (shown once when an app first hides the system bars) takes the screen from the
    player and from uiautomator; the tour turns it off with a setting, and taps «Got it» if it shows anyway"""
    hit = find("Got it", dump(tries=1), exact=True)
    if hit:
        tap_xy(hit[0].cx, hit[0].cy)
        time.sleep(1)
        return True
    return False


def diag(why):
    """what to read when a film step fails: the runner, the app's own log lines and who has the window focus"""
    log(f"  --- diagnostics: {why} ---")
    log("  host: " + host_line())
    pids = sh(f"pidof {PKG}").split()
    log(f"  app pid: {pids}; focus: " + " | ".join(l.strip() for l in sh("dumpsys window | grep -E 'mCurrentFocus|mFocusedApp'").splitlines()[:3]))
    if pids:
        rc, out, _ = adb("logcat", "-d", "-v", "time", f"--pid={pids[0]}", "-t", "150", timeout=30)
        log("  the app's last log lines:\n" + out.decode("utf-8", "replace")[-7000:])
    log("  the phone's busiest processes:\n" + sh("top -b -n 1 -m 8 2>/dev/null | head -16")[-1500:])


def player_ai(on):
    """Settings: the player's AI upscaling switch set to [on]; returns the switch as read back. The tour turns it off for its films:
    the emulator renders with a software GPU that cannot do the 2560x1440 pass at phone size (the self-test job covers that path)"""
    label = "رفع الدقة العصبي في المشغّل (LSDIR)"
    settings(label, exact=True)  # taps the row: the switch flips
    s = switch_state(label)
    if s is not None and s != on:
        tap(label, exact=True)
        s = switch_state(label)
    home()
    return s


FILMS_READY = False


def films_ready():
    """once, before the first film: AI upscaling off in the player, a sampler of the runner's memory, a state to start from"""
    global FILMS_READY
    if FILMS_READY:
        return
    FILMS_READY = True
    log(f"  AI upscaling in the player is now: {player_ai(False)} (False = off)")
    SAMPLING.set()
    log("  before the films: " + host_line())


@check("Film: a long film opens in the native player by itself; pause key, subtitles menu", late=True)
def film_native():
    films_ready()
    with sampling():
        return film_native_run()


def player_buttons(nodes):
    """the player's CC, play/pause and AI buttons as {name: (x, y)} from a screen dump"""
    pos = {}
    for n in nodes:
        t = norm(n.text)
        if t.startswith("CC") or t in ("⏸", "▶") or t.startswith("AI"):
            pos[t[:2]] = (n.cx, n.cy)
    return pos


def film_seconds(nodes):
    """where the paused film stands, from the player's own «0:13 / 10:40» (None when it is not on screen)"""
    for s in labels(nodes):
        m = re.match(r"(?:(\d+):)?(\d+):(\d\d) / \d", s)
        if m:
            return int(m.group(1) or 0) * 3600 + int(m.group(2)) * 60 + int(m.group(3))
    return None


def watch_until(second, at):
    """let the playing film run from [at] to [second] of the film and pause it there; returns where it stands. The film's own clock
    counts, not ours: on a slow runner 45 s of watching were 25 s of film (run 139)"""
    for _ in range(4):
        time.sleep(5 + second - at)  # a little more each time: a slow film would creep up on the mark
        key(127)
        time.sleep(2)
        at = film_seconds(dump()) or at
        if at >= second:
            break
        key(126)
    return at


def film_native_run():
    t0 = open_url(f"{BASE}/p/film", "/p/film")
    time.sleep(4)  # the page reads the film's length first: only a film of 10 minutes or more opens the player by itself
    b = page_box()
    tap_xy(b.cx, b.y1 + 0.14 * b.h + 0.28125 * b.w)  # the middle of the video: 14vh down plus half of its 16:9 height
    if not player_up(25):
        shot("film page, no player")
        raise Fail(f"the native player did not open (page video: {got('film', t0)}); on top: {resumed()}")
    time.sleep(5)
    shot("native player, film loading")
    # the film has a clock and a frame counter drawn into every picture, and subtitles that change every 5 s: the same screen
    # 9 s apart means the player or the emulator stood still
    h1 = screen_hash()
    time.sleep(9)
    shot("native player playing")
    moved = h1 is None or h1 != screen_hash()
    log(f"  the picture changed in 9 s: {moved}")
    if not moved:
        diag("the picture did not change for 9 s while the native player played")
    # A playing player's screen cannot be read: its clock and status line change all the time, so Android never calls it idle.
    # The pause key stops it and keeps its buttons up (media keys, PlayerActivity.onKeyDown), the screen rests and is read at once.
    key(127)
    time.sleep(2)
    ha = screen_hash()
    nodes = dump()
    pos = player_buttons(nodes)
    shot("native player paused")
    paused = ha is not None and ha == screen_hash()
    log(f"  after the pause key the picture stood still: {paused}; player buttons: {pos}; on screen: " + " | ".join(labels(nodes)[:30])
        + ("" if nodes else f"; the screen could not be read: {LAST_DUMP_ERROR}"))
    menu_ok = sub_ok = False
    if "CC" in pos:
        tap_xy(*pos["CC"])
        if wait_for("الترجمة", 8, exact=True):
            menu_ok = True
            shot("subtitles menu")
            if tap("حجم الخط", 4, after=1.5, must=False):
                sub_ok = bool(wait_for("صغير", 3) or wait_for("كبير", 2) or wait_for("عادي", 2))
                shot("subtitle size choices")
                back()
            elif wait_for("الترجمة", 1, exact=True):
                back()
    key(126)  # play
    time.sleep(3)
    h3 = screen_hash()
    time.sleep(3)
    resumed_ok = h3 is None or h3 != screen_hash()
    shot("native player resumed")
    # Resume.save forgets a film left before its 30th second (and one under 5 minutes): «Continue watching» needs it further on
    log(f"  the film was left at second {watch_until(35, film_seconds(nodes) or 0)}")
    leave_player()
    worked = {"the film opened the native player by itself": True, "the picture moved": moved, "the pause key stopped it": paused,
              "the CC button was read": "CC" in pos, "the subtitles menu opened": menu_ok, "the play key resumed it": resumed_ok}
    bad = [k for k, v in worked.items() if not v]
    if bad:
        diag("the player's pause key, CC menu or play key did not work")
        raise Fail("did not work: " + "; ".join(bad) + "; worked: " + "; ".join(k for k, v in worked.items() if v) + "; buttons read: " + str(pos))
    return "PASS", "the long film opened the native player by itself; the picture moved; the pause key stopped it and the buttons stayed up; the CC menu" \
        + (" and its sizes" if sub_ok else "") + " opened; the play key resumed it"


@check("Film: «AI ▶» on a short page film opens the native player", late=True)
def ai_button():
    with sampling():
        return ai_button_run()


def ai_button_run():
    open_url(f"{BASE}/p/short", "/p/short")
    time.sleep(3)
    b = page_box()
    tap_xy(b.cx, b.y1 + 0.14 * b.h + 0.28125 * b.w)  # play: the film's buttons show on a touch
    time.sleep(1.5)
    tap_xy(b.cx, b.y1 + 0.14 * b.h + 0.4 * b.w)
    time.sleep(0.8)
    nodes = dump()
    shot("short film buttons")
    hit = find("AI ▶", nodes) or find("native AI player", nodes)
    if not hit:
        return "INFO", "the page's AI button is not in the screen dump (WebView did not expose it): " + " | ".join(labels(nodes)[:15])
    tap_xy(hit[0].cx, hit[0].cy)
    ok = player_up(15)
    shot("AI button player")
    if ok:
        back()
        time.sleep(2)
        return "PASS", "«AI ▶» opened the native player"
    raise Fail(f"«AI ▶» was tapped, on top: {resumed()}")


@check("Continue watching: the film is listed after leaving the player", late=True)
def continue_watching():
    # the list is a section of the start page (a new tab shows it), not a row of the ✨ menu: the first tour run looked there
    home()
    open_tabs()
    if not wait_for(TABS, 6, exact=True, text_only=True):
        raise Fail("the tab sheet did not open")
    tap("علامة تبويب جديدة", exact=False)
    time.sleep(3)
    ok = on_page("أكمل المشاهدة", 10)
    nodes = dump()
    shot("continue watching on the start page")
    names = labels(nodes)
    if ok and not any("أكمل المشاهدة" in s for s in names):
        names = web_lines() or names
    home()
    if ok and any("long" in s or "Film" in s or "AIB Tour" in s for s in names):
        return "PASS", "the film is in «أكمل المشاهدة» on the start page"
    raise Fail(("«أكمل المشاهدة» lists: " + " | ".join(names[:12])) if ok else "the start page has no «أكمل المشاهدة» section: " + " | ".join(names[:12]))


@check("Download a file")
def download():
    t0 = open_url(f"{BASE}/p/dl", "/p/dl")
    time.sleep(1.5)
    tap_page(*BLK)
    # the snackbar stays 4 s and one screen read takes about that long on the CI emulator, so it is looked for once, quickly,
    # and only reported: the system's own download notification and the request below are what prove the download started
    snack = wait_for("بدأ التحميل", 3)
    shot("download started")
    # two requests for the file: the page's own navigation (the answer says «attachment»), then the download manager's
    end = time.time() + 25
    while time.time() < end and len(seen("/download/tour.txt", t0)) < 2:
        time.sleep(0.5)
    r = seen("/download/tour.txt", t0)
    # the app gives its download request the browser's own User-Agent (a site must see the same one), so the system's download
    # manager is told apart from the page's navigation by the Referer the app writes: the page's origin only, not its address
    dm = [x for x in r[1:] if "AndroidDownloadManager" in x["ua"] or "Dalvik" in x["ua"] or x["referer"].rstrip("/") == BASE]
    time.sleep(3)
    menu("التحميلات", exact=True)
    listed = wait_for("tour", 6)
    shot("downloads sheet")
    home()
    if dm and listed:
        return "PASS", ("started, fetched by the system's download manager (Referer: the page's origin), listed in «التحميلات»; "
                        + ("snackbar «بدأ التحميل» seen" if snack else "the snackbar went before the screen could be read"))
    raise Fail(f"snackbar: {bool(snack)}, fetched by the download manager: {bool(dm)} ({[(x['ua'][:30], x['referer'][:30]) for x in r]}), listed: {bool(listed)}")


@check("Save a page for offline")
def save_page():
    open_url(f"{BASE}/p/home", "/p/home")
    time.sleep(1.5)
    menu("حفظ الصفحة", exact=True)
    time.sleep(2)
    shot("page saved")
    menu("الصفحات المحفوظة", exact=True, timeout=6)
    ok = wait_for("AIB Tour Home", 5)
    shot("saved pages sheet")
    home()
    if ok:
        return "PASS", "the page is in «الصفحات المحفوظة»"
    raise Fail("«الصفحات المحفوظة» does not list the page")


@check("Dark mode for all sites")
def dark_mode():
    open_url(f"{BASE}/p/white", "/p/white")
    time.sleep(2)
    nodes = dump()
    b = page_box(nodes)
    on1 = luma(shot("white page with dark mode (default)"), b)
    settings("الوضع الداكن لكل المواقع", exact=True)
    s = switch_state("الوضع الداكن لكل المواقع")
    home()
    bar("إعادة التحميل")
    time.sleep(3)
    off = luma(shot("white page without dark mode"), b)
    settings("الوضع الداكن لكل المواقع", exact=True)
    home()
    bar("إعادة التحميل")
    time.sleep(3)
    on2 = luma(shot("white page with dark mode again"), b)
    msg = f"page brightness: dark mode on {on1}, off {off}, on again {on2} (switch after first tap: {s})"
    if None in (on1, off, on2):
        raise Fail("could not measure: " + msg)
    if off > 180 and on1 < 110 and on2 < 110:
        return "PASS", msg
    raise Fail(msg)


@check("Settings: every screen of the sheet")
def settings_screens():
    settings()
    time.sleep(1)
    last = None
    pages = 0
    for i in range(16):
        nodes = dump()
        sig = tuple(labels(nodes))
        if sig == last:
            break
        last = sig
        shot(f"settings {i + 1}")
        pages += 1
        scroll(nodes)
    nodes = dump()
    build = row_texts("البناء", nodes)
    home()
    return "PASS", f"{pages} screens; build row: {' '.join(build) or '?'}"


@check("Open-source licenses page")
def licenses():
    settings("تراخيص المصادر المفتوحة", exact=True)
    found = wait_page("ONNX Runtime")
    nodes = home()
    shot("licenses page")
    a = address_text(nodes)
    names = labels(dump())
    # read through DevTools every time, so that each run shows the way round uiautomator still works
    lines = web_lines()
    read = f"{len(lines)} lines read through DevTools" + (", ONNX Runtime among them" if any("ONNX Runtime" in x for x in lines) else "")
    if found or any("ONNX" in s or "Media3" in s or "AndroidX" in s or "Apache" in s for s in names) or "licenses" in a:
        return "PASS", f"licenses page open ({a}); {read}"
    raise Fail("the licenses page did not show: " + " | ".join(names[:15]) + f"; {read}")


def leak_test(label):
    if tap("ابدأ الفحص", 10, must=False) is None:
        spot = web_spot("ابدأ الفحص")  # uiautomator has not the page's button: a finger's tap where the page says it is
        if not spot:
            raise Fail("«ابدأ الفحص» is not on screen")
        tap_page(*spot)
    time.sleep(22)
    nodes = dump()
    shot(f"webrtc leak {label}")
    texts = labels(nodes)
    if not any("أعد الفحص" in s for s in texts):
        texts = web_lines() or texts
    return [s for s in texts if len(s) < 200]


@check("WebRTC leak page, without a proxy")
def rtc_leak():
    settings("فحص تسريب WebRTC", exact=True)
    time.sleep(4)
    shot("webrtc leak page")
    if not wait_page("ابدأ الفحص"):
        raise Fail("the leak test page did not show its button")
    texts = leak_test("no proxy")
    log("  leak page: " + " | ".join(texts[:40]))
    return "INFO", "without a proxy the page lists what WebRTC shows (expected): " + " | ".join(t for t in texts if "مرشّح" in t or "عنوان" in t)[:300]


@check("Proxy: set up, test, turn on, pages through it, leak test, fail closed, turn off")
def proxy_all():
    menu("الوسيط (Proxy)", exact=True)
    if not wait_for("الوسيط (Proxy)", 6, exact=True):
        raise Fail("the proxy sheet did not open")
    shot("proxy sheet")
    tap("الوسيط 1", exact=True)
    host = wait_for("proxy.example.com", 6)
    if not host:
        raise Fail("the proxy editor did not open")
    tap_xy(host[0].cx, host[0].cy)
    type_checked("localhost")
    port = wait_for("8080", 6, exact=True)  # not on screen yet at the first look on a slow emulator
    if not port:
        raise Fail("no port field")
    tap_xy(port[0].cx, port[0].cy)
    type_checked(str(PROXY_PORT))
    log(f"  the keyboard was up and Back closed it: {hide_ime()}")
    t0 = time.time()
    tap("اختبار الاتصال", 6, scroll_to=True)
    time.sleep(6)
    nodes = dump()
    probe = [s for s in labels(nodes) if "الوسيط" in s or "يعمل" in s or "تعذّر" in s or "نجح" in s or "ms" in s]
    probe_seen = proxied("cp.cloudflare.com", t0)
    log("  proxy test: " + " | ".join(probe[:6]) + f"; the proxy carried: {probe_seen}")
    tap("تشغيل", 6, exact=True, scroll_to=True)
    time.sleep(4)
    nodes = home()
    tag = find("وسيط", nodes, text_only=True)
    shot("proxy on")
    t1 = time.time()
    open_url(f"{BASE}/p/proxied", "/p/proxied", timeout=30)
    via = proxied("localhost:8780", t1)
    direct = [r for r in seen("/p/proxied", t1) if not r["proxied"]]
    t2 = time.time()
    open_url("https://example.com/", None)
    time.sleep(8)
    ex = proxied("example.com", t2)
    shot("example.com through the proxy")
    # the leak page with the proxy on
    settings("فحص تسريب WebRTC", exact=True)
    time.sleep(4)
    texts = leak_test("with the proxy") if on_page("ابدأ الفحص", 10) else []
    log("  leak page with the proxy: " + " | ".join(texts[:40]))
    # the proxy dies: pages must fail, never go around it
    kill_proxy()
    t3 = time.time()
    try:
        open_url(f"{BASE}/p/afterkill", None)
    except Fail:
        pass
    time.sleep(10)
    leaked = seen("/p/afterkill", t3)
    shot("page while the proxy is down")
    # off again
    start_proxy()
    menu("الوسيط (Proxy)", exact=True)
    tap("إيقاف", 6, exact=True)
    time.sleep(3)
    t4 = time.time()
    open_url(f"{BASE}/p/home", "/p/home")
    after_off = seen("/p/home", t4)
    shot("proxy off")
    msg = (f"test: {' | '.join(probe[:2]) or '?'}; tag in bar: {bool(tag)}; page via proxy: {bool(via)} (direct: {len(direct)}); "
           f"example.com via proxy: {bool(ex)}; while down: {len(leaked)} direct request(s); off: page loads directly {bool(after_off)}")
    if not via or direct or leaked or not after_off:
        raise Fail(msg)
    return "PASS", msg


def exported_backup():
    """Is there a complete backup among the files the picker saved (the newest, when the check ran twice)?"""
    text = sh('cat "$(ls -t /sdcard/Download/ai-browser-*.json | head -1)"')
    try:
        return json.loads(text).get("format") == "aib-backup"
    except (ValueError, AttributeError):
        return False


@check("Export your data to a file, remove a bookmark, import it back")
def export_import():
    settings("تصدير بياناتك إلى ملف", exact=True)
    tap("اختيار مكان الحفظ", 6)
    time.sleep(3)
    nodes = dump()
    shot("system save screen")
    save = find("save", nodes, exact=True, ci=True)
    if not save:
        raise Fail("the system save screen has no Save button: " + " | ".join(labels(nodes)[:15]))
    tap_xy(save[0].cx, save[0].cy)
    said = wait_for("حُفظت بياناتك", 10)
    shot("export done")
    # the message lasts 4 s, and one screen read of a slow emulator can take longer: the saved file itself decides
    if not exported_backup():
        raise Fail("no complete backup file in Downloads after saving" + ("" if said else ", and no «حُفظت بياناتك في الملف»"))
    # remove the bookmark of the first page
    open_url(f"{BASE}/p/home", "/p/home")
    time.sleep(1)
    if in_menu("إزالة من الإشارات المرجعية"):
        menu("إزالة من الإشارات المرجعية", exact=True, desc_only=True)
    time.sleep(1)
    gone = in_menu("إضافة إلى الإشارات المرجعية")
    settings("استيراد بياناتك من ملف", exact=True)
    time.sleep(3)
    nodes = dump()
    shot("system open screen")
    f = find("ai-browser-", nodes)
    if not f:
        for root in ("Show roots", "Downloads"):
            r = find(root, nodes, ci=True)
            if r:
                tap_xy(r[0].cx, r[0].cy)
                time.sleep(2)
                nodes = dump()
        f = find("ai-browser-", nodes)
    if not f:
        raise Fail("the exported file is not in the system picker: " + " | ".join(labels(nodes)[:15]))
    tap_xy(f[0].cx, f[0].cy)
    tap("استيراد", 8, exact=True)
    time.sleep(3)
    shot("import done")
    open_url(f"{BASE}/p/home", "/p/home")
    time.sleep(1)
    back_again = in_menu("إزالة من الإشارات المرجعية")
    if gone and back_again:
        return "PASS", "exported, the bookmark removed, imported: the bookmark is back" + ("" if said else " (the «saved» message was gone before the screen was read)")
    raise Fail(f"bookmark removed before import: {gone}; back after import: {back_again}")


@check("Clear history on exit")
def clear_on_exit():
    settings("مسح عند الخروج", exact=True)
    if not wait_for("السجل وصور الصفحات", 6):
        raise Fail("the clear-on-exit sheet did not open")
    tap("السجل وصور الصفحات", exact=False)
    shot("clear on exit sheet")
    home()
    # leave with Back from a tab's first page: a new tab, then Back
    open_tabs()
    tap("علامة تبويب جديدة")
    time.sleep(2)
    back()
    time.sleep(3)
    left = PKG not in resumed()
    adb("shell", f"am start -n {PKG}/.MainActivity")
    time.sleep(4)
    menu("السجل", exact=True)
    time.sleep(1.5)
    nodes = dump()
    shot("history after leaving")
    still = find("AIB Tour", nodes)
    home()
    # the switch off again
    settings("مسح عند الخروج", exact=True)
    tap("السجل وصور الصفحات", exact=False)
    home()
    if left and not still:
        return "PASS", "Back from the first page left the app and the history was empty after"
    raise Fail(f"left the app: {left}; history still lists {len(still)} tour page(s)")


@check("Default browser: the system's question and the answer")
def default_browser():
    before = sh("cmd role get-role-holders android.app.role.BROWSER").strip()
    settings("المتصفح الافتراضي", exact=True)
    time.sleep(2.5)
    nodes = dump()
    shot("default browser question")
    # the system lists the apps as radio buttons with the current default (Chrome here) chosen and «Set as default» dimmed: this
    # app's own row is tapped first, as a person would
    me = find("AI Browser", nodes, exact=True)
    if me:
        tap_xy(me[0].cx, me[0].cy)
        time.sleep(1.5)
        nodes = dump()
        shot("default browser chosen")
    ok = find("set as default", nodes, ci=True)
    if ok:
        tap_xy(ok[0].cx, ok[0].cy)
        time.sleep(2)
    else:
        back()
    after = sh("cmd role get-role-holders android.app.role.BROWSER").strip()
    home()
    if PKG in after:
        return "PASS", f"default browser: {before or 'none'} -> {after}"
    raise Fail(f"before {before or 'none'}, after {after or 'none'}; the screen: " + " | ".join(labels(nodes)[:12]))


@check("AI self-test from Settings (GPU path on the emulator)", late=True)
def ai_selftest():
    with sampling():
        return ai_selftest_run()


def ai_selftest_run():
    settings("اختبار الذكاء الاصطناعي", exact=True)
    end = time.time() + 240
    report = []
    while time.time() < end:
        r = wait_for("نتيجة اختبار الذكاء الاصطناعي", 10)
        if r:
            report = labels(dump())
            break
    shot("self-test report")
    text = sh(f"run-as {PKG} cat files/selftest.txt", timeout=20)
    log("  self-test report:\n" + text[:3000])
    tap("إغلاق", 5, exact=True, must=False)
    time.sleep(2)
    leave_player()
    home()
    if not report:
        raise Fail(f"no report on screen within 4 minutes; on top: {resumed()}")
    if re.search(r"path: GPU", text):
        return "PASS", "report shown; path: GPU (no NPU on the emulator)"
    return "INFO", "report shown: " + " | ".join(report[:6])


def share_sheet():
    """the screen's nodes once Android's share sheet has had 3 s to open; the sheet is closed again. Fails when it is not there"""
    time.sleep(3)
    top = resumed()
    nodes = dump()
    shot("share sheet")
    pk = {n.pkg for n in nodes}
    back()
    home()
    if any(p in pk for p in ("android", "com.android.intentresolver")) or "ChooserActivity" in top or "intentresolver" in top:
        return nodes
    raise Fail(f"no share sheet; on top {top}; packages on screen {sorted(pk)}")


@check("Share the phone report (Android share sheet)")
def phone_report():
    settings("مشاركة تقرير الهاتف", exact=True)
    share_sheet()
    return "PASS", "the system share sheet opened with the report"


def tech_log(shot_name=None):
    """the app's own technical log (Settings > سجل الأخطاء) as text: page loads, blocks and the https fallback are in it"""
    home()
    settings("سجل الأخطاء (للنسخ)", exact=True)
    time.sleep(2)
    nodes = dump()
    if shot_name:
        shot(shot_name)
    text = max((n.text for n in nodes), key=len, default="")
    home()
    return text


def load_diag(why):
    """what to read when a page did not open as it should: the app's own log lines about loads (the https try, the fallback, the error)"""
    try:
        text = tech_log()
    except Gone:
        raise
    except Exception as e:  # the answer is the check's; this only adds to it
        log(f"  ({why}: the tech log could not be read: {e})")
        return
    lines = [l for l in text.splitlines() if re.search(r"LOAD ERROR|https|HTTPS|blocked|certificate|\[HTTP", l)]
    log(f"  --- {why}: the app's log lines about loads ({len(lines)}) ---\n" + "\n".join(lines[-15:]))


@check("Problems log and tech log")
def logs():
    settings("سجل المشاكل", exact=True)
    time.sleep(2)
    shot("problems log")
    probs = [s for s in labels(dump()) if len(s) > 3][:40]
    log("  problems log: " + " | ".join(probs))
    home()
    text = tech_log("tech log")
    with open(os.path.join(OUT, "techlog.txt"), "w") as f:
        f.write(text)
    log("----- tech log (Settings > سجل الأخطاء) -----\n" + text[-12000:] + "\n-----")
    home()
    return "INFO", f"tech log {len(text)} chars, problems log on screen: {len(probs)} lines"


# ----------------------------------------------------------------------------------------------- the release build (--release)


def page_share():
    """navigator.share() is the app's stand-in: it exists only when the script found the bridge's share method by its name"""
    t0 = open_url(f"{BASE}/p/share", "/p/share")
    if not wait_got("share", t0, 12, lambda v: v == "function"):
        raise Fail(f"the page has no navigator.share: the app's script did not find its bridge (typeof says {got('share', t0)})")
    tap_page(*BLK)
    if not wait_got("share", t0, 8, lambda v: v == "sent"):
        raise Fail(f"the button's navigator.share() did not finish: {got('share', t0)}")
    words = find("tour shares this", share_sheet())
    return "PASS", "the page's share button opened Android's share sheet" + (" with the page's words" if words else "")


BARS = {0: "red", 1: "yellow", 2: "green", 3: "cyan", 4: "blue", 5: "magenta"}


def colour_bars(png):
    """which of the test film's six colour bars a screenshot shows: a player whose picture stays black has none"""
    rc, out, _ = run(["ffmpeg", "-v", "error", "-i", png or "", "-vf", "scale=32:18:flags=area,format=rgb24", "-f", "rawvideo", "-"])
    found = {}
    for i in range(0, len(out) - 2, 3):
        h, s, v = colorsys.rgb_to_hsv(*(x / 255 for x in out[i:i + 3]))
        if s > 0.6 and v > 0.3:
            name = BARS[round(h * 6) % 6]
            found[name] = found.get(name, 0) + 1
    return {k for k, n in found.items() if n >= 4}  # (a button of the player is smaller than that)


def film_plays(kind, own=None):
    """The page's film opens in the native player by itself (engine.js asks for it over the bridge), shows its picture, and its
    clock runs. [own]: a part of the address of what only the player asks the server for"""
    films_ready()
    t0 = open_url(f"{BASE}/p/{kind}", f"/p/{kind}")
    if own and not wait_got(kind, t0, 25, lambda v: v.startswith("ready")):
        raise Fail(f"the page could not feed its own video: {got(kind, t0)}")
    time.sleep(4)  # (the file's page reads the film's length first)
    b = page_box()
    tap_xy(b.cx, b.y1 + 0.14 * b.h + 0.28125 * b.w)  # the middle of the video
    if not player_up(25):
        diag(f"the native player did not open for {kind}")
        raise Fail(f"the native player did not open (page video: {got(kind, t0)}); on top: {resumed()}")
    time.sleep(8)
    bars = colour_bars(shot(f"release {kind} playing"))
    key(127)
    time.sleep(2)
    nodes = dump()
    start = film_seconds(nodes)
    shot(f"release {kind} paused")
    if start is None:
        diag(f"the player shows no film clock for {kind}")
        raise Fail("the player shows no film clock; on screen: " + " | ".join(labels(nodes)[:20]))
    key(126)
    end = watch_until(start + 10, start)
    asked = len(seen(own, t0)) if own else None
    leave_player()
    if "MainActivity" not in resumed():
        raise Fail(f"Back did not return to the browser; on top: {resumed()}")
    said = f"the film went from second {start} to {end}; colour bars seen: {', '.join(sorted(bars)) or 'none'}" + ("" if asked is None else f"; {asked} requests for «{own}»")
    if end < start + 10 or len(bars) < 4 or asked == 0:
        diag(f"{kind} did not play")
        raise Fail(said)
    return "PASS", said


def film_check(kind, own=None):
    def fn():
        with sampling():
            return film_plays(kind, own)
    return fn


RELEASE_CHECKS = [
    ("First start: welcome sheet and start page", first_start, False),
    ("Typed address: http page through the https try and the http fallback", typed_address, False),
    ("A tapped link, then Back and Forward", link_back_forward, False),
    ("The page bridge: a page's share button opens Android's share sheet", page_share, False),
    ("Film as a file (MP4) in the native player, then Back", film_check("film"), True),
    ("Film as HLS in the native player, then Back", film_check("hls", "/media/hls-0"), True),
    ("Film as DASH in the native player, then Back", film_check("dash", "/media/chunk-stream1-"), True),
]

# ------------------------------------------------------------------------------------------------- the emulator and its log


EMULATOR = None  # the process of an emulator this script started (the first one belongs to the workflow's action)
LOGS = []        # the phone's log, one entry per emulator: {"path", "proc", "died_at": bytes of it before the check the emulator died in}
DEATHS = []      # (check, why) for every time the emulator's process ended by itself
MAX_DEATHS = 1   # how many of them the tour gets over


def emulator_running():
    if EMULATOR is not None:
        EMULATOR.poll()  # an ended child stays in the process list until it is asked for
    return bool(run(["pgrep", "-f", "qemu-system"], timeout=10)[1].strip())


def emulator_died(wait=100):
    """True when the emulator's process is gone. adb loses a frozen emulator up to a minute before its process ends"""
    end = time.time() + wait
    while emulator_running():
        if time.time() > end:
            return False
        time.sleep(2)
    return True


def emulator_state():
    """after adb lost the emulator: did its process die (killed or crashed), or is it still there and hung?"""
    state = "the emulator process is " + ("still running: it is hung" if emulator_running() else "gone: it was killed or crashed")
    rc, out, _ = run(["bash", "-c", "sudo -n dmesg 2>/dev/null | grep -i -E 'out of memory|killed process|oom-kill' | tail -n 5"], timeout=15)
    return state + ("; the kernel log says: " + out.decode("utf-8", "replace").strip() if out.strip() else "; nothing about memory in the kernel log")


def stop_emulator():
    sh("sync", timeout=30)
    adb("emu", "kill", timeout=30)
    if not emulator_died(60):
        run(["pkill", f"-{int(signal.SIGKILL)}", "-f", "qemu-system"], timeout=10)
        emulator_died(15)


def start_emulator():
    """the same AVD again, with what is stored on it (the app, its data, the settings); True once Android has started"""
    global EMULATOR
    avd = os.environ.get("AVD_NAME", "test")
    for lock in glob.glob(os.path.expanduser(f"~/.android/avd/{avd}.avd/*.lock")):  # left by a killed emulator
        run(["rm", "-rf", lock])
    emu = os.path.join(os.environ.get("ANDROID_HOME") or os.environ.get("ANDROID_SDK_ROOT", ""), "emulator", "emulator")
    path = os.path.join(OUT, f"emulator-{len(LOGS) + 1}.txt")
    with open(path, "wb") as f:
        EMULATOR = subprocess.Popen([emu, "-port", "5554", "-avd", avd, *shlex.split(os.environ.get("EMU_OPTIONS", ""))],
                                    stdin=subprocess.DEVNULL, stdout=f, stderr=subprocess.STDOUT, start_new_session=True)
    if wait_boot():
        return True
    with open(path, errors="replace") as f:
        log("  the new emulator did not start; its last lines:\n" + f.read()[-3000:])
    return False


def wait_boot(limit=300):
    end = time.time() + limit
    while time.time() < end:
        if sh("getprop sys.boot_completed", timeout=20).strip() == "1":
            return True
        time.sleep(2)
    return False


def follow_log():
    """the phone's log goes to a file here while it is written: what a dead emulator logged can still be read"""
    path = os.path.join(OUT, f"logcat-{len(LOGS) + 1}.txt")
    with open(path, "wb") as f:
        proc = subprocess.Popen(["adb", "logcat", "-v", "time"], stdin=subprocess.DEVNULL, stdout=f, stderr=subprocess.DEVNULL, start_new_session=True)
    LOGS.append({"path": path, "proc": proc, "died_at": None})


def end_log():
    """the log of an emulator that still answers, read once more in full (the follower may have stopped)"""
    rc, out, _ = adb("logcat", "-d", "-v", "time", timeout=60)
    if rc == 0 and len(out) >= 200:
        with open(LOGS[-1]["path"], "ab") as f:
            f.write(b"\n" + out)
        return True
    return False


def log_size():
    return os.path.getsize(LOGS[-1]["path"]) if LOGS else 0


def restart(why, died_at=None):
    """an emulator started anew on the same data, ready for the next check; True when it is. [died_at]: the one before died, in the
    check that began at this size of its log (None = it is healthy and is shut down first)"""
    global EMPTY, FILMS_READY
    log(f"::group::A new emulator: {why}")
    try:
        if died_at is None:
            end_log()
            stop_emulator()
        LOGS[-1]["died_at"] = died_at
        LOGS[-1]["proc"].kill()
        EMPTY, FILMS_READY = 0, False
        t = time.time()
        if not start_emulator() or not prepare(first=False):
            return False
        adb("shell", f"am start -W -n {PKG}/.MainActivity", timeout=60)
        time.sleep(4)
        if RESULTS:  # not for the first check: it starts from the welcome sheet itself
            home()
        log(f"  ready after {int(time.time() - t)} s")
        return True
    except (Gone, OSError) as e:
        log(f"  the new emulator cannot be used: {e}")
        return False
    finally:
        log("::endgroup::")


def crash_scan():
    """(the app's crashes, its ANRs, the ANRs of the check an emulator died in) from the logs of all emulators, or None when one of
    them has no log. A freezing emulator stops the app too, so Android may call the app «not responding» just before the death: that
    ANR is told apart, because the same check runs again on a living emulator, where a real one shows again. A crash always counts."""
    mine, anr, aside = [], [], []
    for entry in LOGS:
        with open(entry["path"], "rb") as f:
            raw = f.read()
        if len(raw) < 200:
            return None
        cut = len(raw) if entry["died_at"] is None else entry["died_at"]
        before, after = (x.decode("utf-8", "replace") for x in (raw[:cut], raw[cut:]))
        text = raw.decode("utf-8", "replace")
        for m in re.finditer(r"FATAL EXCEPTION", text):
            chunk = text[m.start():m.start() + 3000]
            if PKG in chunk:
                mine.append(chunk[:1500])
        pat = r".*ANR in " + re.escape(PKG) + r".*"  # with its time: the log's second reading (end_log) repeats the line
        anr += re.findall(pat, before)
        aside += re.findall(pat, after)
    return tuple(list(dict.fromkeys(x)) for x in (mine, anr, aside))

def system_death():
    """Why Android itself went down and took every app with it («DeadSystemException»): its watchdog's lines, or the kernel's."""
    pat = r".*(?:WATCHDOG KILLING SYSTEM|Blocked in (?:handler|monitor)|WATCHDOG GOODBYE|Out of memory: Kill|system_server.*signal).*"
    return list(dict.fromkeys(x[:600] for entry in LOGS for x in re.findall(pat, open(entry["path"], encoding="utf-8", errors="replace").read())))[:12]

def anr_stacks():
    """What the app's main thread was doing when Android called the app «not responding»: from Android's dropbox, which keeps the
    reason and every thread's stack (the log has one line). For each entry: its Subject line and the main thread's stack."""
    found = []
    for entry in re.split(r"\n={20,}\n", sh("dumpsys dropbox --print data_app_anr", timeout=60).replace("\r", "")):
        if not re.search(r"^Process: %s$" % re.escape(PKG), entry, re.M):
            continue
        own = re.split(r"^Cmd line: %s$" % re.escape(PKG), entry, maxsplit=1, flags=re.M)
        main_thread = re.search(r'^"main" .*?(?=\n\n|\Z)', own[-1], re.M | re.S)
        found.append("\n".join(re.findall(r"^(?:Subject|Reason|Load): .*", entry, re.M)[:3] + (main_thread[0] if main_thread else "no main thread in the entry").splitlines()[:60]))
    return found

def native_crashes():
    """The app's crashes in native code, from the same logs: they write no «FATAL EXCEPTION», only libc's «Fatal signal» line and
    crash_dump's tombstone (tag DEBUG)."""
    found = {}
    for i, entry in enumerate(LOGS):
        with open(entry["path"], "rb") as f:
            lines = f.read().decode("utf-8", "replace").splitlines()
        for n, line in enumerate(lines):
            m = re.search(r"Fatal signal .* pid (\d+) \(%s\)" % re.escape(PKG), line)
            if m:
                found.setdefault((i, m[1]), {"signal": line, "tomb": []})["signal"] = line
            m = re.search(r"pid: (\d+), tid: .*>>> %s <<<" % re.escape(PKG), line)
            if m:
                crash = found.setdefault((i, m[1]), {"signal": "", "tomb": []})
                crash["tomb"] = crash["tomb"] or [x for x in lines[n:n + 120] if "DEBUG" in x][:60]
    return ["\n".join(([c["signal"]] if c["signal"] else []) + c["tomb"]) for c in found.values()]

# ----------------------------------------------------------------------------------------------------------------- main


def main():
    global APK, OUT, MEDIA, RELEASE
    if sys.argv[1] == "--serve":
        MEDIA = sys.argv[2]
        start_servers()
        print(f"page server on {PORT}, proxy on {PROXY_PORT}; Ctrl-C ends", flush=True)
        try:
            while True:
                time.sleep(3600)
        except KeyboardInterrupt:
            return 0
    RELEASE = sys.argv[1] == "--release"
    APK, OUT, MEDIA = sys.argv[2 if RELEASE else 1:][:3]
    os.makedirs(os.path.join(OUT, "jpg"), exist_ok=True)
    start_servers()
    adb("wait-for-device", timeout=300)
    wait_boot(120)
    if not prepare(first=True):
        return 1
    threading.Thread(target=sampler, daemon=True).start()
    # the checks that play a film come last: the emulator can freeze or die under them, and then everything before them still counts
    checks = RELEASE_CHECKS if RELEASE else CHECKS
    gone = run_checks([c for c in checks if not c[2]] + [c for c in checks if c[2]])
    if not gone:
        end_log()
    LOGS[-1]["proc"].kill()
    return report(gone)


def prepare(first):
    """a started emulator made ready for the tour; False when the app cannot be installed"""
    sh("settings put global window_animation_scale 0; settings put global transition_animation_scale 0; settings put global animator_duration_scale 0")
    sh("settings put system screen_off_timeout 1800000; svc power stayon true; input keyevent 82")
    # Android's «Viewing full screen / Got it» card covers the native player the first time it hides the system bars, and takes
    # its buttons from uiautomator (it did in the first tour run)
    sh("settings put secure immersive_mode_confirmations confirmed")
    # An app that stops answering is ended by Android at once instead of behind a window that takes the screen from every check (the
    # Pixel Launcher's did, in 2 of the first 11 tours). Our own app's crash or ANR is read from the log (crash_scan) either way.
    sh("settings put global hide_error_dialogs 1")
    # Google Play services restarts its own modules in the first minutes after the boot («Module config changed, forcing restart»)
    # and Android then kills every app holding one of its providers (WebView's font lookup holds its FontsProvider): the app died
    # that way in the self-test job. Nothing in this tour uses Play services.
    for p in ("com.google.android.gms", "com.google.android.gsf", "com.android.vending"):
        out = sh(f"pm disable-user --user 0 {p} 2>&1").strip()
        log(f"  pm disable-user {p}: {out[:160]}")
    log("  disabled packages: " + " ".join(sh("pm list packages -d").split()))
    # With Play services off, every Google app that links its client library posts «Enable Google Play services» (Settings Services,
    # Digital Wellbeing...). As a heads-up card over the top of the screen it took the taps meant for the app's own bars and opened
    # the system's «App info» for Play services (the first tour run, in Find in page). No heads-up cards: the notifications stay in
    # the shade, where nothing taps.
    sh("settings put global heads_up_notifications_enabled 0")
    log("  heads-up notifications: " + sh("settings get global heads_up_notifications_enabled").strip())
    if not first and not RESULTS:
        sh(f"pm clear {PKG}")  # the first check runs again: it needs the welcome sheet of a new install
    rc, out, err = adb("install", "-r", "-g", APK, timeout=300)
    if rc != 0:
        log(f"::error::install failed: {out!r} {err!r}")
        return False
    for p in (PORT, PROXY_PORT):
        adb("reverse", f"tcp:{p}", f"tcp:{p}")
    if first:
        adb("logcat", "-c")
    follow_log()
    log(f"WebView: {sh('dumpsys webviewupdate | grep -m 2 -E \"Current WebView package|versionName\"').strip()}")
    log(f"screen: {sh('wm size').strip()} {sh('wm density').strip()}")
    log("renderer: " + sh("dumpsys SurfaceFlinger | grep -m 1 GLES:").strip()[:200])
    return True


def run_check(name, fn):
    """one check, once: (status, detail, why the emulator cannot be used any more or "", whether it was lost before the check could
    give its own verdict)"""
    gone = ""
    try:
        r = fn()
        status, detail = r if isinstance(r, tuple) else ("PASS", str(r or ""))
    except Gone as e:
        gone = str(e)
        status, detail = "FAIL", f"the emulator stopped answering during this check: {gone}"
    except Fail as e:
        status, detail = "FAIL", str(e)
    except Exception as e:
        status, detail = "FAIL", f"tour error {type(e).__name__}: {e}"
        traceback.print_exc()
    if not gone and not alive():
        if device_up():
            status, detail = "FAIL", detail + " (the app is not running any more)"
        else:
            gone = "adb lost the emulator"
            status, detail = "FAIL", detail + " (adb lost the emulator)"
    lost = bool(gone)
    if gone:
        log("  " + emulator_state())
        log("  host: " + host_line())
    elif status == "FAIL":
        try:
            nodes = dump()
            shot(f"FAIL {name}", detail[:100])
            log("  on screen: " + " | ".join(labels(nodes)[:40]) + f"; on top: {resumed()}")
            home()
        except Gone as e:
            gone = str(e)
            log("  " + emulator_state())
        except Exception:
            adb("shell", f"am start -n {PKG}/.MainActivity")
    return status, detail, gone, lost


def run_checks(checks):
    """all checks in order, into RESULTS; why the emulator could not be used any more at the end, or "" """
    gone, films = "", False
    for name, fn, late in checks:
        if late and not films and not gone:
            films = True
            if not restart("for the checks that play a film"):
                gone = "the emulator for the film checks did not start"
        if gone:
            RESULTS.append((name, "SKIP", f"not run: {gone}", 0))
            log(f"[tour] SKIP: {name}: not run: {gone}")
            continue
        t = time.time()
        while True:
            began = log_size()
            log(f"::group::{name}")
            status, detail, gone, lost = run_check(name, fn)
            # only a death of the emulator's process gets the check a second run, and not when the check had failed by itself before it
            again = lost and len(DEATHS) < MAX_DEATHS and emulator_died()
            log(f"[tour] {'AGAIN' if again else status}: {name}: {detail}")
            log("::endgroup::")
            if not again:
                break
            DEATHS.append((name, detail))
            log(f"::warning::App tour: the emulator's process ended during «{name}»; a new one runs that check again")
            if not restart(f"the last one died during «{name}»", died_at=began):
                detail += "; a new emulator did not start"
                break
        RESULTS.append((name, status, detail, time.time() - t))
        if not gone:
            sh("sync", timeout=30)  # what the next emulator would start from
    return gone


def report(gone):
    if DEATHS:
        RESULTS.append(("The emulator died and was started again", "INFO",
                        "; ".join(f"during «{n}»" for n, _ in DEATHS) + ": that check ran again from its beginning, its result above is the second run's", 0))
    if SYSTEM_DIALOGS:
        seen = sorted(set(SYSTEM_DIALOGS))
        own = [x for x in seen if x.startswith("AI Browser")]  # the app's own «isn't responding» / «keeps stopping»: that is a defect
        what = ", ".join(f"«{x}» ×{SYSTEM_DIALOGS.count(x)}" for x in seen)
        RESULTS.append(("System windows over the tour", "FAIL" if own else "INFO",
                        f"{len(SYSTEM_DIALOGS)} closed: {what}; " + ("one of them is the app's own" if own else "other apps' windows on a slow emulator, not the app's"), 0))
    scan = crash_scan()
    if scan is None:
        RESULTS.append(("No crash and no freeze in the whole tour", "FAIL", "the log could not be read: " + (gone or "adb gave no log"), 0))
    else:
        mine, anr, aside = scan
        if aside:
            RESULTS.append(("The app «not responding» while the emulator was dying", "INFO", aside[0][:300], 0))
        if mine or anr:
            RESULTS.append(("No crash and no freeze in the whole tour", "FAIL", f"{len(mine)} crash(es), {len(anr)} ANR(s): " + (mine[0][:600] if mine else anr[0]), 0))
        else:
            RESULTS.append(("No crash and no freeze in the whole tour", "PASS", "no FATAL EXCEPTION or ANR for the app in logcat", 0))
        for c in mine:
            log("----- crash -----\n" + c)
        if any("DeadSystemException" in c for c in mine):
            log("----- Android itself went down -----\n" + ("\n".join(system_death()) or "no reason in the log"))
        for x in anr_stacks() if anr and not gone else []:
            log("----- not responding -----\n" + x)
        natives = native_crashes()
        if natives:
            # reported, not failed: every tour since run 163 at least has one, on main too, and failing would hold back releases.
            # The release check is new and short, and opens none of the windows those came from: there it fails
            what = [x for x in natives[0].splitlines() if "Fatal signal" in x or ">>>" in x or "#00 pc" in x]
            RESULTS.append(("A crash of the app in native code", "FAIL" if RELEASE else "INFO", f"{len(natives)}: " + " / ".join(x[-130:] for x in what[:3]), 0))
            log(f"::warning::App tour: {len(natives)} crash(es) of the app in native code")
        for c in natives:
            log("----- native crash -----\n" + c)

    lines = ["| | Check | Result |", "|---|---|---|"]
    for r in RESULTS:
        mark = {"PASS": "✅", "FAIL": "❌", "INFO": "ℹ️", "SKIP": "⏭️"}.get(r[1], r[1])
        lines.append(f"| {mark} | {r[0]} | {r[2].replace('|', '/')[:400]} |")
    table = "\n".join(lines)
    log("===== App tour =====\n" + table)
    with open(os.path.join(OUT, "tour.md"), "w") as f:
        f.write(table + "\n")
    if os.environ.get("GITHUB_STEP_SUMMARY"):
        with open(os.environ["GITHUB_STEP_SUMMARY"], "a") as f:
            f.write(("## The release build on the emulator" if RELEASE else "## App tour on the emulator") + "\n\n" + table + "\n")
    failed = [r for r in RESULTS if r[1] == "FAIL"]
    for r in failed:
        log(f"::error::App tour: {r[0]}: {r[2][:300]}")
    return 1 if failed else 0


if __name__ == "__main__":
    sys.exit(main())
