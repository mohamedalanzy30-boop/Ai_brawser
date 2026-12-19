#!/usr/bin/env python3
"""
Tests of the parts of app-tour.py that need no emulator: the page server and the proxy it starts (ranges, the cookie page,
files that are not in the media folder), and how the tour reads the tab button.
Run before the emulator starts (job app-tour in android.yml), so a mistake in the tour's own helpers shows in seconds, not
after a half-hour emulator run. Usage: python3 .github/scripts/test_app_tour.py
"""
import importlib.util
import os
import socket
import sys
import tempfile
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
         "clickable": "true" if kw.get("clickable") else "false", "bounds": kw.get("bounds", "[0,0][10,10]")}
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
    from the sheet's own place moves nothing (it starts on a keyboard); only one from another place (alt > 0) does"""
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
        if alt or not alt_needed:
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
expect(st["alts"][-2:] == [1, 2], "before it gives up on a screen that stopped changing, it swipes from two other places of the screen")
st, msg = scroll_search(row_at=2, dump_cost=1.0, alt_needed=True)
expect(st["taps"] and not msg and 1 in st["alts"], "a swipe that begins on a keyboard moves nothing: the search swipes again from another place and finds the row")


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

# ------------------------------------------------------------------------------------------------ the player's buttons
pos = t.player_buttons([node(text="CC", bounds="[1600,70][1640,110]"), node(text="تلقائي 360p"), node(text="⏸", bounds="[1180,520][1220,560]"),
                        node(text="AI ✗", bounds="[2140,70][2180,110]"), node(text="1×")])
expect(pos == {"CC": (1620, 90), "⏸": (1200, 540), "AI": (2160, 90)}, "the player's CC, play and AI buttons are found by their text, with their centres")
pos = t.player_buttons([node(text="▶", bounds="[0,0][100,100]"), node(text="CC (2)", bounds="[10,10][30,30]")])
expect(pos == {"▶": (50, 50), "CC": (20, 20)}, "paused shows ▶ and the CC button may carry a count")

print("ALL OK" if ok else "SOME FAILED")
sys.exit(0 if ok else 1)
