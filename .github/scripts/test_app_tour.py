#!/usr/bin/env python3
"""
Tests of the parts of app-tour.py that need no emulator: the page server and the proxy it starts (ranges, the cookie page,
files that are not in the media folder), and how the tour reads the tab button.
Run before the emulator starts (job app-tour in android.yml), so a mistake in the tour's own helpers shows in seconds, not
after a half-hour emulator run. Usage: python3 .github/scripts/test_app_tour.py
"""
import importlib.util
import json
import os
import shlex
import socket
import socketserver
import sys
import tempfile
import threading
import time
import urllib.error
import urllib.request

HERE = os.path.dirname(os.path.abspath(__file__))
spec = importlib.util.spec_from_file_location("tour", os.path.join(HERE, "app-tour.py"))
t = importlib.util.module_from_spec(spec)
spec.loader.exec_module(t)

ok = True


def expect(cond, what):
    global ok
    print(("ok   " if cond else "FAIL ") + what, flush=True)
    ok = ok and bool(cond)


media = tempfile.mkdtemp(prefix="tour-media-")
with open(os.path.join(media, "long.mp4"), "wb") as f:
    f.write(bytes(range(256)) * 40)
with open(os.path.join(media, "tour.vtt"), "w") as f:
    f.write("WEBVTT\n\n00:00.500 --> 00:04.000\nx\n")
t.MEDIA = media
t.start_servers()
direct = urllib.request.build_opener(urllib.request.ProxyHandler({}))
B = f"http://localhost:{t.PORT}"


def get(url, headers=None):
    r = direct.open(urllib.request.Request(url, headers=headers or {}), timeout=20)
    return r.status, dict(r.headers), r.read()


def status_of(url, headers=None):
    try:
        return get(url, headers)[0]
    except urllib.error.HTTPError as e:
        return e.code


s, h, b = get(B + "/p/home")
expect(s == 200 and b"Next page" in b and h["Cache-Control"] == "no-store", "a page is served, never cached")
for name, kind in (("film.m3u8", "application/vnd.apple.mpegurl"), ("hls-000.ts", "video/mp2t"), ("film.mpd", "application/dash+xml"), ("init-stream0.m4s", "video/iso.segment")):
    with open(os.path.join(media, name), "wb") as f:
        f.write(b"x")
    expect(get(f"{B}/media/{name}")[1]["Content-Type"] == kind, f"{name} is served as {kind}")
s, h, b = get(B + "/p/article")
expect(s == 200 and b"The tour bridge opens" in b and b"/img/article.svg" in b and b"SIDEBAR-TEXT" in b, "the article page for reading mode is served")
s, h, b = get(B + "/img/article.svg", {"Referer": B + "/p/article"})
expect(s == 200 and h["Content-Type"] == "image/svg+xml" and h["Cache-Control"] == "no-store" and b.startswith(b"<svg"), "the article's picture is an SVG, never cached")
expect(t.seen("/img/article.svg")[-1]["referer"] == B + "/p/article", "the Referer of a picture request is recorded (the reading page's request has none)")
s, h, b = get(B + "/r/js/on?t=1")
expect(s == 200 and t.got("js") == ["on"], "a page's report is recorded")
s, h, b = get(B + "/media/long.mp4", {"Range": "bytes=0-99"})
expect(s == 206 and len(b) == 100 and h["Content-Range"].startswith("bytes 0-99/"), "a byte range")
s, h, b = get(B + "/media/long.mp4", {"Range": "bytes=-10"})
expect(s == 206 and len(b) == 10, "the last bytes")
expect(status_of(B + "/media/long.mp4", {"Range": "bytes=999999-"}) == 416, "a range past the end is refused")
s, h, b = get(B + "/media/tour.vtt")
expect(s == 200 and h["Content-Type"].startswith("text/vtt"), "the subtitles come as text/vtt")
# a name from the address picks a file that is in the folder; it never builds a path (CodeQL: path expression, 2026-12-19)
for bad in ("../app-tour.py", "..%2fapp-tour.py", "%2e%2e%2fapp-tour.py", "..", "", "long.mp4%00", "/etc/passwd", "sub/../long.mp4x"):
    expect(status_of(B + "/media/" + bad) == 404, f"not served: /media/{bad}")
with open(os.path.join(media, "late.mp4"), "wb") as f:
    f.write(b"x" * 10)
expect(status_of(B + "/media/late.mp4") == 200, "a file added after the server started is served")
# the cookie page sets only the values in its table (CodeQL: HTTP response splitting, 2026-12-19)
s, h, b = get(B + "/cookie/set/normal")
expect(h.get("Set-Cookie", "").startswith("tour=normal;"), "cookie set: normal")
s, h, b = get(B + "/cookie/set/private")
expect(h.get("Set-Cookie", "").startswith("tour=private;"), "cookie set: private")
for bad in ("x", "normal%0d%0aX-Evil:%201", "normal%0aSet-Cookie:%20a=b", "NORMAL", "normalx", ""):
    try:
        get(B + "/cookie/set/" + bad)
        expect(False, f"cookie page refused /cookie/set/{bad}")
    except urllib.error.HTTPError as e:
        expect(e.code == 404 and "Set-Cookie" not in e.headers and "X-Evil" not in e.headers, f"cookie page refused /cookie/set/{bad}")
get(B + "/cookie/show", {"Cookie": "tour=normal"})
expect(t.seen("/cookie/show")[-1]["cookie"] == "tour=normal", "the cookie a page sends is recorded")
s, h, b = get(B + "/download/tour.txt")
expect("attachment" in h.get("Content-Disposition", ""), "the download header")


def via_proxy(path):
    c = socket.create_connection(("127.0.0.1", t.PROXY_PORT))
    c.sendall(f"GET {B}{path} HTTP/1.1\r\nHost: localhost:{t.PORT}\r\nProxy-Connection: close\r\n\r\n".encode())
    data = b""
    while True:
        d = c.recv(65536)
        if not d:
            break
        data += d
    return data


data = via_proxy("/p/proxied")
expect(b"Through the proxy" in data and t.seen("/p/proxied")[-1]["proxied"] and t.proxied(f"localhost:{t.PORT}", 0), "the proxy forwards http")
c = socket.create_connection(("127.0.0.1", t.PROXY_PORT))
c.sendall(f"CONNECT localhost:{t.PORT} HTTP/1.1\r\nHost: localhost:{t.PORT}\r\n\r\n".encode())
expect(c.recv(100).startswith(b"HTTP/1.1 200"), "CONNECT is accepted")
c.sendall(f"GET /p/two HTTP/1.1\r\nHost: localhost:{t.PORT}\r\nConnection: close\r\n\r\n".encode())
data = b""
while True:
    d = c.recv(65536)
    if not d:
        break
    data += d
expect(b"Second page" in data, "the tunnel carries a page")
c2 = socket.create_connection(("127.0.0.1", t.PROXY_PORT))
c2.sendall(f"CONNECT localhost:{t.PORT} HTTP/1.1\r\n\r\n".encode())
c2.recv(100)
t.kill_proxy()
time.sleep(0.5)
try:
    socket.create_connection(("127.0.0.1", t.PROXY_PORT), timeout=2)
    expect(False, "a stopped proxy refuses connections")
except OSError:
    expect(True, "a stopped proxy refuses connections")
try:
    c2.sendall(b"GET /p/home HTTP/1.1\r\nHost: x\r\n\r\n")
    expect(c2.recv(100) == b"", "a tunnel that was open is cut")
except OSError:
    expect(True, "a tunnel that was open is cut")
t.start_proxy()
expect(b"Tour home" in via_proxy("/p/home"), "the proxy can be started again")


# ------------------------------------------------------------------------------------------------ the tab button
def node(**kw):
    e = {"text": kw.get("text", ""), "content-desc": kw.get("desc", ""), "class": kw.get("cls", "android.widget.FrameLayout"),
         "clickable": "true" if kw.get("clickable") else "false", "scrollable": kw.get("scrollable", "false"), "bounds": kw.get("bounds", "[0,0][10,10]")}
    return t.Node(e, None)


def count(*nodes):
    return t.tab_count(list(nodes))


expect(count(node(desc="علامات التبويب: 1", clickable=True)) == 1, "tab count from «علامات التبويب: 1»")
expect(count(node(desc="علامات التبويب: 12، أنت في علامة خاصة", clickable=True)) == 12, "tab count with the private note")
expect(count(node(desc="علامات التبويب", clickable=True, bounds="[100,100][200,200]"),
             node(text="3", cls="android.widget.TextView", bounds="[140,140][160,160]")) == 3, "tab count from the number inside the box")
expect(count(node(desc="علامات التبويب", clickable=True, bounds="[100,100][200,200]"),
             node(text="3", cls="android.widget.TextView", bounds="[500,500][520,520]")) is None, "a number outside the box is not the count")
expect(count(node(text="علامات التبويب")) is None, "the tab sheet's title is not the button")
expect(t.tabs_button([node(desc="إغلاق كل علامات التبويب", clickable=True)]) is None, "another button that mentions tabs is not the button")
b = t.tabs_button([node(text="علامات التبويب"), node(desc="علامات التبويب: 2", clickable=True, bounds="[10,20][30,60]")])
expect(b is not None and (b.cx, b.cy) == (20, 40), "the button is found among other nodes, with its centre")


# ------------------------------------------------------------------------------------------------ a search that scrolls
class FakeClock:
    """the CI emulator's pace without waiting for it: reading a screen takes seconds, a swipe about a second and a half"""
    now = 1000.0

    @classmethod
    def time(cls):
        return cls.now

    @classmethod
    def sleep(cls, s):
        cls.now += s


def scroll_search(row_at, dump_cost, timeout=10.0, list_ends=10 ** 6, alt_needed=False):
    """a sheet whose «the row» shows after [row_at] swipes; the list stops moving after [list_ends] swipes. [alt_needed]: a swipe
    from the sheet's own place moves nothing (it starts on a keyboard); only one from another place (alt > 1) does"""
    state = {"swipes": 0, "moved": 0, "taps": [], "alts": []}

    def fake_dump(tries=3):
        FakeClock.now += dump_cost
        n = min(state["moved"], list_ends)
        rows = [node(text=f"label {n}-{i}") for i in range(6)]
        if state["moved"] >= row_at:
            rows.append(node(text="the row", bounds="[0,0][100,100]"))
        return rows

    def fake_scroll(nodes, down=True, alt=0):
        state["swipes"] += 1
        state["alts"].append(alt)
        if alt > 1 or not alt_needed:
            state["moved"] += 1
        FakeClock.now += 1.4

    real = (t.time, t.dump, t.scroll, t.tap_xy)
    t.time, t.dump, t.scroll, t.tap_xy = FakeClock, fake_dump, fake_scroll, lambda x, y: state["taps"].append((x, y))
    msg = ""
    try:
        t.tap("the row", timeout, scroll_to=True, exact=True)
    except t.Fail as e:
        msg = str(e)
    finally:
        t.time, t.dump, t.scroll, t.tap_xy = real
    return state, msg


st, msg = scroll_search(row_at=9, dump_cost=6.0)
expect(st["taps"] and not msg, "a row nine swipes down is found although every screen read takes 6 s (the first tour gave up after two)")
st, msg = scroll_search(row_at=30, dump_cost=1.0)
expect(not st["taps"] and "not on screen" in msg and st["swipes"] == t.SCROLL_LIMIT, "a row that never comes stops at the swipe limit and says so")
st, msg = scroll_search(row_at=99, dump_cost=1.0, list_ends=4)
expect(not st["taps"] and "not on screen" in msg and 4 <= st["swipes"] <= 8, "at the end of the list (the screen stops changing) the search ends, it does not swipe on")
expect(st["alts"][-3:] == [1, 2, 3], "before it gives up on a screen that stopped changing, it swipes slowly, then from two other places of the screen")
st, msg = scroll_search(row_at=2, dump_cost=1.0, alt_needed=True)
expect(st["taps"] and not msg and 2 in st["alts"], "a swipe that begins on a keyboard moves nothing: the search swipes again from another place and finds the row")


def slow_app(first_touch):
    """the proxy's editor in an app that needs [first_touch] ms for a finger's first touch, with Android's own `input swipe`: its time
    starts before that touch, so a shorter swipe never moves and is a tap. Returns what was tapped that way and whether the row was found"""
    state = {"moved": 0, "tapped": [], "keyboard": False}

    def fake_dump(tries=3):
        FakeClock.now += 5
        box = node(cls="android.widget.ScrollView", scrollable="true", bounds="[0,598][1059,2253]")
        rows = [node(text=f"label {state['moved']}-{state['keyboard']}-{i}") for i in range(6)]
        return [box] + rows + ([node(text="the row", bounds="[0,2100][1000,2200]")] if state["moved"] and not state["keyboard"] else [])

    def fake_adb(*a, **k):
        x1, y1, x2, y2, ms = map(int, a[1].split()[2:7])
        if ms > first_touch:
            state["moved"] += 1
        else:
            state["tapped"].append(y1)
            state["keyboard"] |= 1101 <= y1 <= 1260  # a field of the editor
        return 0, b"", b""

    real = (t.time, t.dump, t.adb, t.tap_xy, t.screen_size)
    t.time, t.dump, t.adb, t.tap_xy, t.screen_size = FakeClock, fake_dump, fake_adb, lambda x, y: None, lambda: (1080, 2400)
    try:
        found = t.tap("the row", 6, scroll_to=True, exact=True, must=False)
    finally:
        t.time, t.dump, t.adb, t.tap_xy, t.screen_size = real
    return state, bool(found)


st, found = slow_app(first_touch=100)
expect(found and not st["tapped"], "an app that answers at once: one swipe finds the row")
st, found = slow_app(first_touch=900)
expect(found and not st["keyboard"], "an app that takes 0.9 s for a touch turns a short swipe into a tap: the next one is slow, and no field is tapped")


# ------------------------------------------------------------------------------------------------ the keyboard
def keyboard(dump_text):
    """hide_ime() with a phone whose input method service prints [dump_text]"""
    keys = []
    real = (t.sh, t.key, t.time)
    t.sh = lambda cmd, timeout=60: dump_text
    t.key = lambda k: keys.append(k)
    t.time = FakeClock
    try:
        return t.hide_ime(), keys
    finally:
        t.sh, t.key, t.time = real


was, keys = keyboard("  mShowRequested=true mInputShown=true\n")
expect(was is True and keys == [4], "a keyboard that is up is closed with Back")
was, keys = keyboard("  mShowRequested=false mInputShown=false\n")
expect(was is False and not keys, "no keyboard: Back is not sent (it would close the sheet)")
was, keys = keyboard("")
expect(was is False and not keys, "a phone that prints nothing about the keyboard: Back is not sent")


# ------------------------------------------------------------------------------------------------ typing that is read back
def field(text):
    n = node(text=text, cls="android.widget.EditText", clickable=True)
    n.focused = True
    return n


def typing(holds, tries=3):
    """a keyboard that drops characters: [holds] is what the field holds after the first, second... attempt"""
    state = {"typed": 0, "keys": []}
    real = (t.type_text, t.dump, t.adb, t.key, t.time)
    t.type_text = lambda text: state.__setitem__("typed", state["typed"] + 1)
    t.dump = lambda tries=3: [field(holds[min(state["typed"], len(holds)) - 1])] if state["typed"] and holds[min(state["typed"], len(holds)) - 1] is not None else []
    t.adb = lambda *a, timeout=60: (state["keys"].append(a), (0, b"", b""))[1]
    t.key = lambda k: state["keys"].append(("key", k))
    t.time = FakeClock
    msg = ""
    try:
        t.type_checked("http://localhost:8780/p/home", tries)
    except t.Fail as e:
        msg = str(e)
    finally:
        t.type_text, t.dump, t.adb, t.key, t.time = real
    return state, msg


URL = "http://localhost:8780/p/home"
st, msg = typing([URL])
expect(st["typed"] == 1 and not msg and not st["keys"], "text that arrived whole is typed once and nothing is deleted")
st, msg = typing([URL.upper()])
expect(st["typed"] == 1 and not msg, "a keyboard that capitalises is not a reason to type again")
st, msg = typing(["http://localhost:8780/p/ho", URL])
dels = [a for a in st["keys"] if a and a[0] == "shell" and "keyevent 67" in a[1]]
expect(st["typed"] == 2 and not msg and len(dels) == 1 and dels[0][1].count("67") == len("http://localhost:8780/p/ho") + 3,
       "a field that lost the last characters is emptied (as many deletes as it holds, and a few more) and typed again")
st, msg = typing(["http://localhost:8780/p/ho"])
expect(st["typed"] == 3 and "3 times" in msg and "/p/ho" in msg, "a field that never holds the text fails after three tries and says what it held")
st, msg = typing([""], tries=2)
expect(st["typed"] == 2 and "2 times" in msg, "an empty field (nothing arrived) is typed again too")
st, msg = typing([None])
expect(st["typed"] == 1 and not msg and not st["keys"], "a screen that cannot be read is no reason to empty a field that may be right")


def typed_on_slow_phone(text, per_key=0.55):
    """what arrives when every key press takes [per_key] s and a press older than 10 s is dropped; all presses of one command are as
    old as the command"""
    arrived, real = [], t.adb

    def slow_adb(*a, timeout=60):
        word = shlex.split(a[1])
        assert word[:2] == ["input", "text"] and len(word) == 3, a
        arrived.extend(c for i, c in enumerate(word[2]) if (i + 1) * per_key <= 10)
        return 0, b"", b""

    t.adb = slow_adb
    try:
        t.type_text(text)
    finally:
        t.adb = real
    return "".join(arrived)


expect(typed_on_slow_phone(URL) == URL and typed_on_slow_phone("http://127.0.0.1:8780/p/it's a b&c?x=$1") == "http://127.0.0.1:8780/p/it's a b&c?x=$1",
       "a long address arrives whole on a phone that takes half a second a letter")

# ------------------------------------------------------------------------------------------------ a page whose text does not come
BROWSER = [node(desc="شريط العنوان")]  # the browser's own screen, its page under the address bar


def paging(stuck, own=False, devtools=lambda loads: [], screen=BROWSER):
    """wait_page() over a page that gives its text only after [stuck] loads ([devtools]: the page's lines through DevTools after
    that many loads; [screen]: what the screen dump shows); returns (found, loads by the bar, loads by the check)"""
    state = {"bar": 0, "own": 0}
    real = (t.wait_for, t.bar, t.web_lines, t.dump)
    t.wait_for = lambda label, timeout=15.0, **kw: [label] if state["bar"] + state["own"] >= stuck else []
    t.bar = lambda desc, **kw: state.__setitem__("bar", state["bar"] + (desc == "إعادة التحميل"))
    t.web_lines = lambda: devtools(state["bar"] + state["own"])
    t.dump = lambda tries=3: screen
    try:
        got = t.wait_page("text", (lambda: state.__setitem__("own", state["own"] + 1)) if own else None)
        return bool(got), state["bar"], state["own"]
    finally:
        t.wait_for, t.bar, t.web_lines, t.dump = real


expect(paging(9, devtools=lambda loads: ["the text of the page"]) == (True, 0, 0),
       "a page whose text only DevTools has is found there, and is not loaded again")
expect(paging(9, devtools=lambda loads: ["text"] if loads else []) == (True, 1, 0), "and after the one more load too")
expect(paging(9, devtools=lambda loads: ["the text of the page"], screen=[node(text="علامات التبويب"), node(text="تم")]) == (False, 1, 0),
       "a sheet left open over the page: what DevTools reads under it does not count")
expect(paging(0) == (True, 0, 0), "a page that is read at once is not loaded again")
expect(paging(1) == (True, 1, 0) and paging(1, own=True) == (True, 0, 1), "a page whose text does not come is loaded once more, in the check's own way if it has one")
expect(paging(9) == (False, 1, 0), "a page that never shows the text fails after one more load")

# ------------------------------------------------------------------------------------------------ the page's text through DevTools
CALLS = []  # (path, headers, message) of each DevTools socket
LONG = "x" * 70000


class FakeDevTools(socketserver.StreamRequestHandler):
    """/json/list and one WebSocket per page, as a WebView's DevTools serves them: the page on screen, a tab behind it, a
    service worker and a page that refuses. The reply comes after an event and a ping, in two frames (one needs 8 length bytes)"""

    def frame(self, opcode, payload, final=True):
        n = len(payload)
        length = bytes([n]) if n < 126 else bytes([126]) + n.to_bytes(2, "big") if n < 65536 else bytes([127]) + n.to_bytes(8, "big")
        self.wfile.write(bytes([(0x80 if final else 0) | opcode]) + length + payload)

    def handle(self):
        path = self.rfile.readline().split()[1].decode()
        headers = {}
        while True:
            line = self.rfile.readline().decode()
            if line in ("\r\n", ""):
                break
            k, _, v = line.partition(":")
            headers[k.strip().lower()] = v.strip()
        port = self.server.server_address[1]
        if path == "/json/list":
            body = json.dumps([{"type": kind, "url": url, "webSocketDebuggerUrl": f"ws://127.0.0.1:{port}/devtools/page/{n}"}
                               for kind, url, n in (("page", "https://appassets.min.local/licenses", "shown"), ("page", "https://example.com/", "behind"),
                                                    ("service_worker", "https://example.com/sw.js", "worker"), ("page", "about:blank", "gone"))]).encode()
            self.wfile.write(b"HTTP/1.1 200 OK\r\nContent-Type: application/json\r\nContent-Length: %d\r\nConnection: close\r\n\r\n" % len(body) + body)
            return
        name = path.rsplit("/", 1)[-1]
        if name == "gone" or "origin" in headers:
            self.wfile.write(b"HTTP/1.1 403 Forbidden\r\n\r\n")
            return
        self.wfile.write(b"HTTP/1.1 101 Switching Protocols\r\nUpgrade: websocket\r\nConnection: Upgrade\r\n\r\n")
        b0, b1 = self.rfile.read(2)
        n = b1 & 0x7F
        n = int.from_bytes(self.rfile.read(2 if n == 126 else 8), "big") if n > 125 else n
        mask = self.rfile.read(4)
        message = json.loads(bytes(c ^ mask[i % 4] for i, c in enumerate(self.rfile.read(n))))
        CALLS.append((name, headers, b0, b1 & 0x80, message))
        expression = message["params"]["expression"]
        if "querySelectorAll" in expression:
            value = [0.5, 0.25] if name == "shown" else None
        elif name == "shown":
            value = {"shown": True, "text": "تراخيص المصادر المفتوحة\n  ONNX   Runtime  \n\nابدأ الفحص\n" + LONG}
        else:
            value = {"shown": False, "text": "SIDEBAR-TEXT of a tab behind"}
        reply = json.dumps({"id": message["id"], "result": {"result": {"type": "object", "value": value}}}).encode()
        self.frame(1, json.dumps({"method": "Runtime.executionContextCreated", "params": {}}).encode())
        self.frame(9, b"ping")
        cut = max(len(reply) - 200, 1)
        self.frame(1, reply[:cut], final=False)
        self.frame(0, reply[cut:])
        self.wfile.flush()
        self.rfile.read(1)  # (until the client closes)


dev = socketserver.ThreadingTCPServer(("127.0.0.1", 0), FakeDevTools)
dev.daemon_threads = True
threading.Thread(target=dev.serve_forever, daemon=True).start()
DEV_PORT = dev.server_address[1]


def with_devtools(fn, forwards=(True,), pids="4321"):
    """fn() with a phone whose app runs as [pids] and whose n-th «adb forward» works if forwards[n]; returns (value, adb calls)"""
    calls, real = [], (t.adb, t.sh)

    def fake_adb(*a, timeout=60):
        calls.append(a)
        if a[:2] == ("forward", "tcp:0"):
            works = forwards[sum(c[:2] == ("forward", "tcp:0") for c in calls) - 1]
            return (0, f"{DEV_PORT}\n".encode(), b"") if works else (1, b"", b"error: no socket")
        return 0, b"", b""

    t.adb, t.sh = fake_adb, lambda cmd, timeout=60: pids + "\n" if cmd.startswith("pidof") else ""
    try:
        return fn(), calls
    finally:
        t.adb, t.sh = real


lines, calls = with_devtools(t.web_lines)
expect(lines[:3] == ["تراخيص المصادر المفتوحة", "ONNX Runtime", "ابدأ الفحص"] and len(lines) == 4 and lines[3] == LONG,
       "the text of the page on screen is read through DevTools, line by line; the tab behind it and the worker are left out")
expect(calls == [("forward", "tcp:0", "localabstract:webview_devtools_remote_4321"), ("forward", "--remove", f"tcp:{DEV_PORT}")],
       "through the app's own socket, and the forward is removed")
name, headers, b0, masked, message = CALLS[0]
expect(b0 == 0x81 and masked and "origin" not in headers and message["method"] == "Runtime.evaluate" and message["params"]["returnByValue"],
       "one masked text frame, without an Origin that DevTools would refuse")
lines, calls = with_devtools(t.web_lines, forwards=(False, True), pids="11 22")
expect(len(lines) == 4 and calls[1] == ("forward", "tcp:0", "localabstract:webview_devtools_remote_22"), "a process without the socket is passed over")
spot, _ = with_devtools(lambda: t.web_spot("ابدأ الفحص"))
expect(spot == [0.5, 0.25] and json.dumps("ابدأ الفحص") in CALLS[-1][4]["params"]["expression"] + CALLS[-2][4]["params"]["expression"],
       "where a button is on the page is asked by its name")
lines, calls = with_devtools(t.web_lines, forwards=(False,), pids="4321")
expect(lines == [] and len(calls) == 1, "no DevTools: nothing is read, and nothing is left forwarded")
lines, calls = with_devtools(t.web_lines, pids="")
expect(lines == [] and not calls, "the app is not running: nothing is read")


def leaking(button):
    """leak_test() on a phone where uiautomator has the page's button or not; returns (texts, taps on the page)"""
    taps, real = [], (t.tap, t.web_spot, t.tap_page, t.dump, t.shot, t.web_lines, t.time)
    t.tap = lambda label, timeout=10.0, must=True, **kw: node(text=label) if button else None
    t.web_spot = lambda label: [0.5, 0.25]
    t.tap_page = lambda rx, ry, **kw: taps.append((rx, ry))
    t.dump = lambda tries=3: [node(text="أعد الفحص"), node(text="من الشاشة")] if button else [node(text="فحص تسريب WebRTC")]
    t.shot, t.time = lambda *a: None, FakeClock
    t.web_lines = lambda: ["أعد الفحص", "من الصفحة"]
    try:
        return t.leak_test("x"), taps
    finally:
        t.tap, t.web_spot, t.tap_page, t.dump, t.shot, t.web_lines, t.time = real


expect(leaking(True) == (["أعد الفحص", "من الشاشة"], []), "the leak test reads the screen when it can")
expect(leaking(False) == (["أعد الفحص", "من الصفحة"], [(0.5, 0.25)]), "and taps and reads the page through DevTools when uiautomator has neither")

# ------------------------------------------------------------------------------------------------ the player's buttons
pos = t.player_buttons([node(text="CC", bounds="[1600,70][1640,110]"), node(text="تلقائي 360p"), node(text="⏸", bounds="[1180,520][1220,560]"),
                        node(text="AI ✗", bounds="[2140,70][2180,110]"), node(text="1×")])
expect(pos == {"CC": (1620, 90), "⏸": (1200, 540), "AI": (2160, 90)}, "the player's CC, play and AI buttons are found by their text, with their centres")
pos = t.player_buttons([node(text="▶", bounds="[0,0][100,100]"), node(text="CC (2)", bounds="[10,10][30,30]")])
expect(pos == {"▶": (50, 50), "CC": (20, 20)}, "paused shows ▶ and the CC button may carry a count")


def watching(speed, start):
    """watch_until(35) on a runner that plays [speed] seconds of film in a second; returns where it says the film stands and is"""
    state = {"at": float(start), "playing": True}
    real = (t.key, t.dump, t.time)

    class Clock:
        @staticmethod
        def sleep(s):
            state["at"] += s * speed if state["playing"] else 0

    t.time = Clock
    t.key = lambda k: state.__setitem__("playing", k == 126)
    t.dump = lambda tries=3: [node(text="CC"), node(text=f"{int(state['at']) // 60}:{int(state['at']) % 60:02d} / 10:40")]
    try:
        return t.watch_until(35, start), state
    finally:
        t.key, t.dump, t.time = real


expect(t.film_seconds([node(text="0:13 / 10:40")]) == 13 and t.film_seconds([node(text="1:02:03 / 2:00:00")]) == 3723
       and t.film_seconds([node(text="640×360 AI مطفأ")]) is None, "the film's position is read from the player's clock")
for speed in (1.0, 0.6):
    got, st = watching(speed, 13)
    expect(35 <= got < 60 and not st["playing"] and int(st["at"]) == got, f"a film that runs at {speed} of its speed is watched past its 30th second")

# ------------------------------------------------------------------------------------------------ a system window over the app
def norm_text(n):
    return t.norm(n.text)


def sysnode(text, rid="", pkg="android", bounds="[0,0][10,10]"):
    return t.Node({"text": text, "content-desc": "", "class": "android.widget.TextView", "package": pkg, "resource-id": rid,
                   "clickable": "true", "bounds": bounds}, None)


def window(title, *buttons):
    """what uiautomator reads while the system's window about an app that stopped is up: that window only"""
    y = 900
    out = [sysnode(title, "android:id/alertTitle", bounds="[100,800][900,880]")]
    for text, rid in buttons:
        out.append(sysnode(text, rid, bounds=f"[100,{y}][900,{y + 100}]"))
        y += 120
    return out


anr = window("Pixel Launcher isn't responding", ("Close app", "android:id/aerr_close"), ("Wait", "android:id/aerr_wait"))
d = t.system_dialog(anr)
expect(d is not None and d[0] == "Pixel Launcher isn't responding" and (d[1].cx, d[1].cy) == (500, 1070), "«isn't responding» of another app: its button is «Wait»")
d = t.system_dialog(window("Pixel Launcher isn\u2019t responding", ("Close app", ""), ("Wait", "")))
expect(d is not None and norm_text(d[1]) == "Wait", "the same with the curly apostrophe and with no resource ids: found by the texts")
d = t.system_dialog(window("Pixel Launcher keeps stopping", ("App info", "android:id/aerr_app_info"), ("Close app", "android:id/aerr_close")))
expect(d is not None and norm_text(d[1]) == "Close app", "«keeps stopping» has no Wait: its button is «Close app»")
expect(t.system_dialog([sysnode("Pixel Launcher isn't responding", "android:id/alertTitle")]) is None, "a title with no button to press is left alone")
app = [sysnode("Wait", pkg=t.PKG), sysnode("Close app", pkg=t.PKG), sysnode("isn't responding", pkg=t.PKG)]
expect(t.system_dialog(app) is None, "the app's own texts are never taken for the system's window")
expect(t.system_dialog([sysnode("isn't responding", pkg=t.PKG), sysnode("Wait", "android:id/aerr_wait")]) is None,
       "a title in the app's own screen is not the system's, whatever button is near it")
expect(t.system_dialog([sysnode("Pixel Launcher isn't responding", "android:id/alertTitle"), sysnode("Wait", pkg=t.PKG)]) is None,
       "a «Wait» in the app's own screen is not the system's button")
expect(t.system_dialog([sysnode("ابدأ التصفح", pkg=t.PKG), sysnode("Wait", "android:id/aerr_wait")]) is None, "a «Wait» button with no «isn't responding» title is not a stop window")


def xml(nodes):
    return ('<?xml version="1.0"?><hierarchy rotation="0">' + "".join(
        f'<node text="{n.text}" resource-id="{n.rid}" class="{n.cls}" package="{n.pkg}" content-desc="{n.desc}" clickable="true" '
        f'bounds="[{n.x1},{n.y1}][{n.x2},{n.y2}]" />' for n in nodes) + "</hierarchy>").encode()


def dumping(screens):
    """dump() with a phone that shows [screens] one after the other (the last one stays); returns what it gave back and the taps"""
    state = {"reads": 0, "taps": []}
    real = (t.adb, t.tap_xy, t.time)

    def fake_adb(*a, timeout=60):
        state["reads"] += 1
        return 0, xml(screens[min(state["reads"], len(screens)) - 1]), b""

    t.adb, t.tap_xy, t.time = fake_adb, lambda x, y: state["taps"].append((x, y)), FakeClock
    del t.SYSTEM_DIALOGS[:]
    try:
        return t.dump(), state
    finally:
        t.adb, t.tap_xy, t.time = real


home_screen = [sysnode("ابدأ التصفح", pkg=t.PKG, bounds="[200,2000][800,2100]")]
got, st = dumping([anr, home_screen])
expect([n.text for n in got] == ["ابدأ التصفح"] and st["taps"] == [(500, 1070)] and st["reads"] == 2,
       "dump() presses «Wait» on a window over the app and gives back the app's screen from the next read")
expect(t.SYSTEM_DIALOGS == ["Pixel Launcher isn't responding"], "and remembers the window for the table at the end")
got, st = dumping([anr, anr, home_screen])
expect([n.text for n in got] == ["ابدأ التصفح"] and len(st["taps"]) == 2, "a second window right after the first is pressed too")
got, st = dumping([anr])
expect(len(st["taps"]) == t.MAX_DIALOGS_PER_DUMP and st["reads"] == t.MAX_DIALOGS_PER_DUMP + 1 and got is not None,
       "a window that comes back every time is pressed a few times and the screen is handed back as it is (no endless loop)")
expect(st["taps"] == [(500, 1070)] + [(500, 950)] * (t.MAX_DIALOGS_PER_DUMP - 1), "and from its second time «Close app» is pressed: waiting did not help")
got, st = dumping([home_screen])
expect(not st["taps"] and st["reads"] == 1 and not t.SYSTEM_DIALOGS, "a screen without a system window is read once, and nothing is tapped")

# ------------------------------------------------------------------------------------------------ an emulator that dies
PKG_UP, ADB_UP, DEAD = "app and emulator up", "only the app gone", "emulator gone"


def tour(checks, hung=False, restarts=True):
    """run_checks() over [checks] = {name: [what each run of it does]} on a fake emulator. What a run does: "ok", "bad" (the check
    fails), "crash" (the app dies), "die" (the emulator dies in a screen read), "die late" (it dies, and the check itself sees only
    that its screen did not come), "bad then die" (it fails, and the emulator dies after that). Names with «film» play a film."""
    world = {"state": PKG_UP, "runs": [], "restarts": []}
    names = ("alive", "device_up", "dump", "shot", "home", "resumed", "sh", "adb", "emulator_state", "host_line", "emulator_died", "restart", "log_size")
    real = {n: getattr(t, n) for n in names}

    def body(name, plan):
        def fn():
            world["runs"].append(name)
            what = plan.pop(0)
            if what in ("die", "die late"):
                world["state"] = DEAD
            if what == "crash":
                world["state"] = ADB_UP
            if what == "die":
                raise t.Gone("adb lost the emulator")
            if what in ("bad", "die late", "bad then die"):
                world["later"] = DEAD if what == "bad then die" else None
                raise t.Fail("the screen did not come")
            return "PASS", "fine"
        return fn

    def fake_dump(tries=3):
        if world.get("later"):
            world["state"] = world["later"]
            raise t.Gone("adb lost the emulator")
        return []

    def fake_restart(why, died_at=None):
        world["restarts"].append(died_at)
        if restarts:
            world["state"] = PKG_UP
        return restarts

    fakes = {"alive": lambda: world["state"] == PKG_UP, "device_up": lambda: world["state"] != DEAD, "dump": fake_dump,
             "shot": lambda *a: None, "home": lambda: [], "resumed": lambda: "", "sh": lambda *a, **k: "", "adb": lambda *a, **k: (0, b"", b""),
             "emulator_state": lambda: "", "host_line": lambda: "", "emulator_died": lambda: world["state"] == DEAD and not hung,
             "restart": fake_restart, "log_size": lambda: 77}
    del t.RESULTS[:], t.DEATHS[:]
    for n, f in fakes.items():
        setattr(t, n, f)
    try:
        gone = t.run_checks([(n, body(n, list(plan)), "film" in n) for n, plan in checks.items()])
    finally:
        for n, f in real.items():
            setattr(t, n, f)
    return gone, {r[0]: r[1] for r in t.RESULTS}, world


gone, res, w = tour({"a": ["ok"], "b": ["ok"], "film 1": ["ok"], "film 2": ["ok"]})
expect(not gone and set(res.values()) == {"PASS"} and w["restarts"] == [None] and not t.DEATHS, "a tour without a death: one new emulator, before the first film")
for how in ("die", "die late"):
    gone, res, w = tour({"a": ["ok"], "film 1": [how, "ok"], "film 2": ["ok"]})
    expect(not gone and set(res.values()) == {"PASS"} and w["runs"] == ["a", "film 1", "film 1", "film 2"] and w["restarts"] == [None, 77]
           and [d[0] for d in t.DEATHS] == ["film 1"], f"the emulator dies in a check ({how}): that check runs again on a new one, and the rest follow")
gone, res, w = tour({"a": ["die", "bad"], "b": ["ok"], "film": ["ok"]})
expect(res == {"a": "FAIL", "b": "PASS", "film": "PASS"}, "the second run of the check is its verdict: a failure there stays a failure")
gone, res, w = tour({"a": ["die", "ok"], "b": ["ok"], "film 1": ["die", "ok"], "film 2": ["ok"]})
expect(gone and res == {"a": "PASS", "b": "PASS", "film 1": "FAIL", "film 2": "SKIP"} and w["runs"].count("film 1") == 1, "a second death in one tour fails it, as before")
gone, res, w = tour({"a": ["die", "die"], "b": ["ok"]})
expect(gone and res == {"a": "FAIL", "b": "SKIP"} and w["runs"] == ["a", "a"], "a check that kills the emulator both times fails")
gone, res, w = tour({"a": ["bad", "ok"], "b": ["crash", "ok"]})
expect(not gone and w["runs"] == ["a", "b"] and res == {"a": "FAIL", "b": "FAIL"} and not w["restarts"], "a failing check and a crash of the app are never run again")
gone, res, w = tour({"a": ["bad then die", "ok"], "b": ["ok"]})
expect(gone and res == {"a": "FAIL", "b": "SKIP"} and w["runs"] == ["a"], "a check that failed before the emulator died keeps its failure")
gone, res, w = tour({"a": ["die", "ok"], "b": ["ok"]}, hung=True)
expect(gone and res == {"a": "FAIL", "b": "SKIP"} and not w["restarts"], "an emulator that hangs but whose process lives fails the tour")
gone, res, w = tour({"a": ["die", "ok"], "b": ["ok"]}, restarts=False)
expect(gone and res == {"a": "FAIL", "b": "SKIP"} and w["runs"] == ["a"], "a new emulator that does not start fails the tour")
gone, res, w = tour({"a": ["ok"], "film": ["ok"]}, restarts=False)
expect(gone and res == {"a": "PASS", "film": "SKIP"}, "the same for the one before the films")

# ------------------------------------------------------------------------------------------------ the logs of all emulators
CRASH = f"12-20 04:00:01.000 E/AndroidRuntime(99): FATAL EXCEPTION: main\n12-20 04:00:01.000 E/AndroidRuntime(99): Process: {t.PKG}, PID: 99\n"
ANR = f"12-20 04:00:02.000 E/ActivityManager(5): ANR in {t.PKG} ({t.PKG}/.MainActivity)\n"
FILL = "12-20 04:00:00.000 I/x(1): y\n" * 20


def scan(*logs):
    """crash_scan() over (text before the last check, text in it, whether the emulator died) of each emulator"""
    del t.LOGS[:]
    for i, (before, after, died) in enumerate(logs):
        p = os.path.join(media, f"log{i}.txt")
        with open(p, "w") as f:
            f.write(before + after)
        t.LOGS.append({"path": p, "proc": None, "died_at": len(before.encode()) if died else None})
    return t.crash_scan()


expect(scan((FILL, FILL, True), (FILL, "", False)) == ([], [], []), "clean logs of two emulators: no crash, no ANR")
expect(len(scan((FILL, CRASH, True), (FILL, "", False))[0]) == 1, "a crash in the check the emulator died in still counts")
expect(len(scan((FILL + CRASH, "", True), (FILL, "", False))[0]) == 1 and len(scan((FILL, "", True), (FILL + CRASH, "", False))[0]) == 1, "so does one before it, and one on the next emulator")
s3 = scan((FILL + ANR, FILL, True), (FILL, "", False))
expect(len(s3[1]) == 1 and not s3[2], "an ANR before the check the emulator died in counts")
s3 = scan((FILL, ANR, True), (FILL, "", False))
expect(not s3[1] and len(s3[2]) == 1, "an ANR while the emulator was dying is told apart")
expect(len(scan((FILL + ANR, FILL + ANR, False))[1]) == 1, "the log read twice gives one ANR, not two")
expect(scan(("", "", True), (FILL, "", False)) is None, "an emulator without a log: «could not be read», not «no crash»")

# a crash in native code writes no «FATAL EXCEPTION»: libc's line and the tombstone of crash_dump
SIGNAL = f"12-20 04:00:03.000 F/libc    (77): Fatal signal 11 (SIGSEGV), code 1 (SEGV_MAPERR), fault addr 0x0 in tid 80 (RenderThread), pid 77 ({t.PKG})\n"
TOMB = ("12-20 04:00:03.100 F/DEBUG   (90): *** *** *** ***\n"
        f"12-20 04:00:03.100 F/DEBUG   (90): pid: 77, tid: 80, name: RenderThread  >>> {t.PKG} <<<\n"
        "12-20 04:00:03.100 F/DEBUG   (90): backtrace:\n"
        "12-20 04:00:03.100 F/DEBUG   (90):       #00 pc 0000 /system/lib64/libhwui.so (boom)\n")
scan((FILL, SIGNAL + FILL + TOMB, False))
n = t.native_crashes()
expect(len(n) == 1 and "RenderThread" in n[0] and "libhwui.so (boom)" in n[0], "a native crash of the app is found, with its thread and backtrace")
scan((FILL, SIGNAL.replace(t.PKG, "com.other.app") + TOMB.replace(t.PKG, "com.other.app"), False))
expect(t.native_crashes() == [], "another app's native crash is not ours")
scan((FILL, SIGNAL, False))
expect(len(t.native_crashes()) == 1, "without a tombstone, libc's line alone still reports it")
scan((SIGNAL + TOMB, SIGNAL + TOMB, False))
expect(len(t.native_crashes()) == 1, "the log read twice gives one native crash, not two")

WATCHDOG = "12-20 04:00:04.000 W/Watchdog(514): *** WATCHDOG KILLING SYSTEM PROCESS: Blocked in monitor com.android.server.wm.WindowManagerService on foreground thread\n"
scan((FILL + WATCHDOG + FILL, FILL + WATCHDOG, False))
expect(t.system_death() == [WATCHDOG.strip()], "when Android itself goes down, its watchdog's reason is found, once")
scan((FILL + CRASH, FILL, False))
expect(t.system_death() == [], "an app's crash is not Android's end")


def with_download(text, fn):
    """fn() with a phone whose Downloads folder answers [text] for the newest backup"""
    asked, real = [], t.sh
    t.sh = lambda cmd, timeout=60: asked.append(cmd) or text
    try:
        return fn(), asked
    finally:
        t.sh = real


DROPBOX = f"""Drop box contents: 2 entries
========================================
2026-12-29 10:01:00 data_app_anr (compressed text, 900 bytes)
Process: com.google.android.calendar
Subject: Input dispatching timed out (other)

----- pid 40 at 2026-12-29 10:01:00 -----
Cmd line: com.google.android.calendar
"main" prio=5 tid=1 Native
  at other.app.Main(Native method)

========================================
2026-12-29 10:02:40 data_app_anr (compressed text, 900 bytes)
Process: {t.PKG}
PID: 77
Subject: Input dispatching timed out (Waited 5004ms for FocusEvent(hasFocus=true))

----- pid 5 at 2026-12-29 10:02:39 -----
Cmd line: system_server
"main" prio=5 tid=1 Native
  at com.android.server.SystemServer.run(SystemServer.java:1)

----- pid 77 at 2026-12-29 10:02:39 -----
Cmd line: {t.PKG}
"Signal Catcher" daemon prio=10 tid=6 Runnable
  (no managed stack frames)

"main" prio=5 tid=1 Blocked
  | group="main" sCount=1
  at com.aib.browser.Slow.read(SourceFile:3)
  at android.os.Looper.loop(Looper.java:288)

"RenderThread" daemon prio=7 tid=20 Native
  (no managed stack frames)
"""
stacks, asked = with_download(DROPBOX, t.anr_stacks)
expect(len(stacks) == 1 and stacks[0].startswith("Subject: Input dispatching timed out (Waited 5004ms") and "Slow.read" in stacks[0]
       and not any(x in stacks[0] for x in ("other.app", "SystemServer", "Signal Catcher", "RenderThread")), "an ANR shows its reason and the app's main thread, no other app's")
expect(with_download("Drop box contents: 0 entries\n(No entries found.)\n", t.anr_stacks)[0] == [], "an empty dropbox shows none")

found, asked = with_download('{"format":"aib-backup","version":1}', t.exported_backup)
expect(found and "/sdcard/Download/ai-browser-*.json" in asked[0], "a complete backup in Downloads is found")
expect(not any(with_download(x, t.exported_backup)[0] for x in ("", "cat: no such file", '{"format":"aib-backup"', '{"format":"other"}', "[1]")),
       "no file, half a file or another file is not a backup")

# ------------------------------------------------------------------------------------------------ the release check (--release)
t.REPORTS.append((time.time(), "waited", "two"))
expect(t.wait_got("waited", 0, 0.5, lambda v: v == "home") == [], "another report than the wanted one is no answer")
expect(t.wait_got("waited", 0, 0.5, lambda v: v == "two") == ["two"] and t.wait_got("waited", 0, 0.5) == ["two"], "the wanted one, or any, is")

CLIP = os.path.join(HERE, "../../android/app/src/main/assets/selftest/clip360.mp4")


def picture(name, *filters):
    path = os.path.join(media, name)
    t.run(["ffmpeg", "-y", "-v", "error", *filters, "-frames:v", "1", path])
    return path


in_player = "scale=1920:1080,pad=2400:1080:240:0"  # as a phone's wide screen shows it
expect(len(t.colour_bars(picture("playing.png", "-ss", "3", "-i", CLIP, "-vf", in_player))) == 6, "the film's six colour bars are read from a playing player")
expect(len(t.colour_bars(picture("paused.png", "-ss", "3", "-i", CLIP, "-vf", in_player + ",eq=brightness=-0.15"))) >= 4, "and through the paused player's shade")
expect(not t.colour_bars(picture("black.png", "-f", "lavfi", "-i", "color=black:s=2400x1080")) and not t.colour_bars(None), "a black player, or no screenshot, shows none")


def playing(clock, asked=5, dark=False, after="com.aib.browser/.MainActivity"):
    """film_plays("hls") on a fake phone: the film's clock before and after, the pieces the player asked for, a black picture"""
    names = ("films_ready", "open_url", "wait_got", "page_box", "tap_xy", "player_up", "shot", "colour_bars", "key", "dump", "film_seconds",
             "watch_until", "seen", "leave_player", "resumed", "diag")
    real = {n: getattr(t, n) for n in names}
    fakes = {"open_url": lambda *a: 0.0, "wait_got": lambda *a: ["ready 640"], "page_box": lambda *a: node(), "player_up": lambda *a: True,
             "colour_bars": lambda p: set() if dark else set(t.BARS.values()), "dump": lambda *a, **k: [], "film_seconds": lambda n: clock[0],
             "watch_until": lambda second, at: clock[1], "seen": lambda *a: [1] * asked, "resumed": lambda: after}
    sleep = t.time.sleep
    t.time.sleep = lambda s: None
    for n in names:
        setattr(t, n, fakes.get(n, lambda *a, **k: None))
    try:
        return t.film_plays("hls", "/media/hls-0")[0]
    except t.Fail as e:
        return str(e)
    finally:
        t.time.sleep = sleep
        for n, f in real.items():
            setattr(t, n, f)


expect(playing((5, 16)) == "PASS", "a film whose clock runs, with its picture and its own requests, passes")
expect("from second 5 to 5" in playing((5, 5)), "a film that stands still fails")
expect("colour bars seen: none" in playing((5, 16), dark=True), "a black picture fails")
expect("0 requests" in playing((5, 16), asked=0), "a player that never asked for the stream's pieces fails")
expect("no film clock" in playing((None, None)), "a player without a clock fails")
expect("did not return" in playing((5, 16), after="com.aib.browser/.PlayerActivity"), "Back that stays in the player fails")
expect([c[0] for c in t.RELEASE_CHECKS if c[2]] == [c[0] for c in t.RELEASE_CHECKS][-3:], "the release check plays its three films last")


print("ALL OK" if ok else "SOME FAILED")
sys.exit(0 if ok else 1)
