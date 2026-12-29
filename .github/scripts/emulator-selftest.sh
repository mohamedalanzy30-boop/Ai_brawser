#!/usr/bin/env bash
# In-app AI self-test on the CI emulator (job selftest-emulator in android.yml).
# Installs the x86_64 debug APK, starts the self-test, waits for "SELFTEST DONE" (tag AIBSelfTest),
# prints the report and fails unless the player used its GPU path (no NPU on an x86_64 emulator).
# Then the WebView test (plan 1.5, debug builds): a real page whose frames of every kind must carry both guards (WebRTC and
# click-hijack), whose ad request must be blocked, and which must notice when the guards are left out.
# Then the player test (plan 4, debug builds), when a DASH film is given: DASH playback, the audio track switch, the HTTP status
# of a missing address in the player's log, and the subtitle timing.
# Usage: emulator-selftest.sh <apk> <output dir> [DASH film dir: clip.mpd and its pieces]
set -u
APK="$1"; OUT="$2"; DASH="${3:-}"; PKG=com.aib.browser; TIMEOUT=180
mkdir -p "$OUT"
adb wait-for-device
# Google Play services restarts its own modules a few minutes after the boot ("Module config changed, forcing restart") and
# Android then kills every app that holds one of its providers; WebView's font lookup holds its FontsProvider, so the app died in
# the middle of the WebRTC leak test (2026-12-19, "Killing ...: depends on provider com.google.android.gms/.fonts.provider
# .FontsProvider in dying proc"). Nothing in these tests uses Play services, so it is switched off before the app starts.
for p in com.google.android.gms com.google.android.gsf com.android.vending; do
  echo "pm disable-user $p: $(adb shell pm disable-user --user 0 "$p" 2>&1 | tr -d '\r' | head -n 1)"
done
echo "disabled packages: $(adb shell pm list packages -d | tr -d '\r' | tr '\n' ' ')"
# No window of another app in front of these tests, as in the tour (app-tour.py, prepare()): one that stops answering is ended at
# once instead of behind «... isn't responding», which takes the keys and taps meant for our app; and the «Enable Google Play
# services» cards that follow from the lines above stay in the shade. Our own app's ANR is still in Android's dropbox (below).
adb shell "settings put global hide_error_dialogs 1; settings put global heads_up_notifications_enabled 0"
adb install -r -g "$APK" || { echo "::error::install failed"; exit 1; }
adb logcat -c || true
# plan 2.6: each film's line in files/films.txt carries the battery at its start and end (read from the sticky battery broadcast).
# The emulator's battery is set to a known state for the self-test's film and the line is read back after it (reset below)
echo "battery for the self-test: $(adb shell dumpsys battery unplug 2>&1 | tr -d '\r')$(adb shell dumpsys battery set level 77 2>&1 | tr -d '\r') $(adb shell dumpsys battery | tr -d '\r' | grep -E '^ *(AC powered|USB powered|level):' | tr -s ' ' | tr '\n' ' ')"
start_selftest() { adb shell am start -W -n "$PKG/.ShellStart" --ez aib_selftest true; }
start_selftest

done=0; again=""
for ((t = 0; t < TIMEOUT; t += 5)); do
  if adb logcat -d -v raw -s AIBSelfTest:V | grep -q 'SELFTEST DONE'; then done=1; break; fi
  # Android could not start WebView's own process, seconds after the boot, and ended every app that had WebView open with it, ours
  # among them («Killing ...: stop com.google.android.webview due to start failure», run 250). Nothing of the app is at fault or
  # tested by that: the self-test is started again, once, and the run says so. A crash or an ANR of the app has another reason
  # there, and is not started again.
  if [ -z "$again" ]; then
    again=$(adb logcat -d -v time -s ActivityManager:I | tr -d '\r' | grep -m 1 -E "Killing [0-9]+:$PKG/.*: stop com\.google\.android\.webview due to start failure" || true)
    if [ -n "$again" ]; then
      echo "::warning::Android failed to start WebView's process and ended the app with it; the self-test starts again, once: $again"
      adb logcat -d -v time -s ActivityManager:E | tr -d '\r' | grep -A 12 'Failure starting process' | head -n 40
      start_selftest
    fi
  fi
  sleep 5
done

adb exec-out screencap -p > "$OUT/selftest.png" || true
adb logcat -d -v time -s AIBSelfTest:V > "$OUT/selftest-logcat.txt" || true
adb logcat -d -v time > "$OUT/logcat-full.txt" || true
# the report file in the app's files dir (debug build => run-as works); falls back to the log lines
adb shell run-as "$PKG" cat files/selftest.txt 2>/dev/null | tr -d '\r' > "$OUT/selftest.txt" || true
if [ -s "$OUT/selftest.txt" ]; then REPORT="$OUT/selftest.txt"
else adb logcat -d -v raw -s AIBSelfTest:V | tr -d '\r' > "$OUT/selftest-raw.txt"; REPORT="$OUT/selftest-raw.txt"; fi

echo "----- self-test report ($REPORT) -----"; cat "$REPORT"; echo "-----"
{
  echo "## In-app AI self-test (x86_64 emulator)"
  if [ "$done" = 1 ]; then echo "Finished (SELFTEST DONE)."; else echo "**Timed out after ${TIMEOUT} s** (no SELFTEST DONE)."; fi
  echo '```'; cat "$REPORT"; echo '```'
} >> "${GITHUB_STEP_SUMMARY:-/dev/null}"

status=0
if [ "$done" != 1 ]; then
  echo "::error::self-test did not finish within ${TIMEOUT} s"
  echo "----- last app log lines -----"; grep -E "$PKG|AndroidRuntime|AIB" "$OUT/logcat-full.txt" | tail -n 80
  status=1
# expected outcome on the emulator: the NPU is unavailable, the player runs its GPU path
elif ! grep -qE '(^|[[:space:]])path: GPU([[:space:]]|$)' "$REPORT"; then
  echo "::error::self-test report does not contain 'path: GPU'"
  status=1
else echo "self-test passed (path: GPU)"; fi
# plan 2.1: the 8-bit planes shader passed its start-up check on this GPU (GlPresenter.checkPlanes: 1536 values against the CPU's
# conversion). The emulator has no NPU, so only the check runs here; a failed check means the phone would convert on the CPU as before
if [ "$done" = 1 ]; then
  if grep -qE '^8-bit model output: GPU \(check: 1536 values, max diff [01]\)$' "$REPORT"; then echo "8-bit planes check passed: $(grep '^8-bit model output' "$REPORT")"
  else echo "::error::the 8-bit planes check did not pass on the emulator's GPU: $(grep '^8-bit model output' "$REPORT" || echo 'no line in the report')"; status=1; fi
fi
# the filters without AI (FilterStage): the self-test runs each one on this GPU; a refused shader, texture or framebuffer says "off (...)"
if [ "$done" = 1 ]; then
  if grep -qE '^filters at 1920x1080, ms per frame: none [0-9.]+ chroma [0-9.]+ .*steady [0-9.]+ all [0-9.]+$' "$REPORT"; then echo "filters check passed: $(grep '^filters at' "$REPORT")"
  else echo "::error::the filters without AI did not all run on the emulator's GPU: $(grep '^filters at' "$REPORT" || echo 'no line in the report')"; status=1; fi
fi
# plan 2.6: Back closes the self-test's player (its report panel is up; PlayerActivity.onDestroy stops the pipeline), which writes the
# film's line on its render thread: on battery at 77% from start to end, the line must say so
if [ "$done" = 1 ]; then
  in_front() { adb shell dumpsys window | tr -d '\r' | sed -n 's/^ *mCurrentFocus=//p' | tail -n 1; }
  for ((t = 0; t < 20; t++)); do front=$(in_front); [[ "$front" == *" $PKG/"* ]] && break; sleep 1; done
  echo "in front as Back is pressed: ${front:-nothing}"
  adb shell input keyevent 4; film=""
  for ((t = 0; t < 20; t++)); do
    film=$(adb shell run-as "$PKG" cat files/films.txt 2> /dev/null | tr -d '\r' | grep ' selftest ' | tail -n 1)
    [ -n "$film" ] && break; sleep 1
  done
  echo "the self-test's film line: ${film:-none in files/films.txt}"
  if [ -z "$film" ]; then # did Back not reach the player, or did the player not close?
    echo "in front now: $(in_front)"
    echo "----- the log since the report -----"
    adb logcat -d -v time | tr -d '\r' | sed '0,/SELFTEST DONE/d' | tee "$OUT/logcat-back.txt" | grep -E "$PKG|AIB|ActivityManager|ActivityTaskManager|InputDispatcher|WindowManager|AndroidRuntime|DEBUG" | tail -n 80
    echo "----- not responding -----"; adb shell dumpsys dropbox --print data_app_anr | tr -d '\r' | grep -A 45 -E '^Process: |^"main" ' | head -n 120
    adb exec-out screencap -p > "$OUT/after-back.png" || true
  fi
  case "$film" in
    *", battery 77->77% (on battery)"*) echo "battery in the film line passed" ;;
    *) echo "::error::the self-test's film line does not say 'battery 77->77% (on battery)': ${film:-no selftest line in files/films.txt}"; status=1 ;;
  esac
fi
adb shell dumpsys battery reset || true

# ---------------- WebView test (plan 1.5) ----------------
# The page (assets/webtest.html, debug builds only) reports one line per frame kind: "<frame> tap=yes|no rtc=yes|no
# policy=relay|all inj=...". tap / rtc = the click-hijack / WebRTC guard's mark on that window (injected there, or covered by the
# page's guard: WebView does not inject into an empty first document), policy = what WebRTC would do there (the test makes the
# WebRTC guard act as with a proxy), inj = which injected scripts ran in that document themselves (information). One real tap
# on its button opens the pop-up (pop-ups need a gesture).
webtest() { # <label> [more am arguments]
  local label=$1; shift
  local lines="$OUT/webtest-$label.txt" size w h
  adb shell am force-stop "$PKG"; adb logcat -c || true
  # The build has a block list of two hosts, but the app opened for the self-test above also downloads the full lists (313,000
  # hosts). Reading those at a cold start can take a busy emulator longer than the 3 s the first page waits for them
  # (awaitAdList), and then the ad request goes out: the likely cause of "ad status=404" in run 208, once in about 40 runs.
  # Whether the guard works must not hang on that: each start here reads the list of the build.
  echo "block list the app had downloaded: $(adb shell run-as "$PKG" wc -l files/adhosts.txt 2>&1 | tr -d '\r')"
  adb shell run-as "$PKG" rm -f files/adhosts.txt files/adhosts.tmp files/adhosts.txt.tmp || true
  adb shell am start -W -n "$PKG/.ShellStart" --ez aib_webtest true "$@" > /dev/null
  said() { adb logcat -d -v raw -s AIBWebTest:V | grep -q "webtest $1"; }
  for ((t = 0; t < 60; t++)); do said "ready" && break; sleep 1; done
  # which of Google Play services' content providers the app holds when the page is up: Android kills an app that holds one
  # (stable) when the process serving it dies, as happened here (FontsProvider, com.google.android.gms.persistent)
  adb shell dumpsys activity providers com.google.android.gms > "$OUT/rtcleak-$label-providers.txt" 2> /dev/null || true
  echo "providers of com.google.android.gms connected to the app at ready:"
  awk '/ContentProviderRecord\{/ { p = $0 } /com\.aib\.browser/ && p != "" { print "  " p; print "    " $0 }' "$OUT/rtcleak-$label-providers.txt" | tr -d '\r' | head -n 20
  size=$(adb shell wm size | tr -d '\r' | sed -n 's/.*: *\([0-9]*\)x\([0-9]*\).*/\1 \2/p' | tail -n 1)
  w=${size% *}; h=${size#* }
  adb shell input tap $((w / 2)) $((h / 2))
  for ((t = 0; t < 30; t++)); do said "done" && break; sleep 1; done
  adb logcat -d -v raw -s AIBWebTest:V | tr -d '\r' | sed -n 's/.*\[AIB\] webtest //p' > "$lines"
  adb exec-out screencap -p > "$OUT/webtest-$label.png" || true
  adb logcat -d -v time > "$OUT/webtest-$label-logcat.txt" || true
  echo "----- WebView test, $label -----"; cat "$lines"
  { echo "## WebView test, $label"; echo '```'; cat "$lines"; echo '```'; } >> "${GITHUB_STEP_SUMMARY:-/dev/null}"
}
webtest guards
webtest noguard --ez aib_webtest_noguard true
G="$OUT/webtest-guards.txt"; N="$OUT/webtest-noguard.txt"
wfail() { echo "::error::WebView test: $1"; status=1; }
FRAMES="page blank-now blank-index nested blank-later srcdoc blob popup-now popup-frame popup-later"
for f in $FRAMES; do
  grep -qE "^$f tap=yes rtc=yes policy=relay( |\$)" "$G" || wfail "$f did not get both guards: $(grep "^$f " "$G" || echo 'no line')"
done
grep -qE "^page .* inj=tap\+rtc\$" "$G" || wfail "the injection itself did not run in the page: $(grep '^page ' "$G" || echo 'no line')"
grep -qx "ad blocked" "$G" || wfail "the ad request was not blocked: $(grep '^ad ' "$G" || echo 'no line') ($(grep -m1 -o 'ad list late' "$OUT/webtest-guards-logcat.txt" || echo 'the list was read in time'))"
# the bar's liquid glass is drawn by a shader this Android has to accept (refused: the app paints plain glass; webtest-guards.png shows it)
grep -q 'AIBGlass.*shader ready' "$OUT/webtest-guards-logcat.txt" || wfail "the liquid glass shader: $(grep 'AIBGlass' "$OUT/webtest-guards-logcat.txt" | head -n 3 || true)"
# with the guards left out the same page must see them missing in every frame, or the lines above prove nothing
for f in $FRAMES; do
  grep -qE "^$f tap=no rtc=no policy=all( |\$)" "$N" || wfail "with the guards left out, $f did not show them missing: $(grep "^$f " "$N" || echo 'no line')"
done
# information, not a check: did WebView inject into srcdoc / blob documents whose empty first window the page's guard had already
# covered (Chromium can keep that window object for the new document)? Each guard covers these windows either way.
echo "::notice::WebView test: injection in kept windows: $(grep -E '^(srcdoc|blob) ' "$G" | sed 's/ tap=.* inj=/ inj=/' | tr '\n' ' ')"
[ "$status" = 0 ] && echo "WebView test passed"

# ---------------- WebRTC leak test page (plan 5.1) ----------------
# The page a user opens from Settings > Diagnostics (assets/rtcleak.html), opened here through the door with aib_rtcleak. Lines:
# "<place> policy=relay|all open=<candidates> real=<addresses>|-" for page, blank, srcdoc, blob and popup, then "result ...". With
# the guards as with a proxy (relay-only) every place must show no candidate and no address; with the guards left out the same page
# must see WebRTC open in every place, or the first run proves nothing. What the runner's network answers without the guard (a STUN
# reply, a host candidate) is information only: a runner may not reach the STUN server. engine-tests/rtcleak.js has the fake STUN.
rtcleak() { # <label> [more am arguments]
  local label=$1; shift
  local lines="$OUT/rtcleak-$label.txt" size w h y
  adb shell am force-stop "$PKG"; adb logcat -c || true
  adb shell am start -W -n "$PKG/.ShellStart" --ez aib_webtest true --ez aib_rtcleak true "$@" > /dev/null
  said() { adb logcat -d -v raw -s AIBWebTest:V | grep -q "rtcleak $1"; }
  for ((t = 0; t < 60; t++)); do said "ready" && break; sleep 1; done
  # which of Google Play services' content providers the app holds when the page is up: Android kills an app that holds one
  # (stable) when the process serving it dies, as happened here (FontsProvider, com.google.android.gms.persistent)
  adb shell dumpsys activity providers com.google.android.gms > "$OUT/rtcleak-$label-providers.txt" 2> /dev/null || true
  echo "providers of com.google.android.gms connected to the app at ready:"
  awk '/ContentProviderRecord\{/ { p = $0 } /com\.aib\.browser/ && p != "" { print "  " p; print "    " $0 }' "$OUT/rtcleak-$label-providers.txt" | tr -d '\r' | head -n 20
  size=$(adb shell wm size | tr -d '\r' | sed -n 's/.*: *\([0-9]*\)x\([0-9]*\).*/\1 \2/p' | tail -n 1)
  w=${size% *}; h=${size#* }
  # the button fills the middle of the page; a tap on the line above it does nothing, so a little lower until the page starts
  for y in 50 62 74; do adb shell input tap $((w / 2)) $((h * y / 100)); sleep 2; said "start" && break; done
  for ((t = 0; t < 45; t++)); do said "result" && break; sleep 1; done
  adb logcat -d -v raw -s AIBWebTest:V | tr -d '\r' | sed -n 's/.*\[AIB\] rtcleak //p' > "$lines"
  adb exec-out screencap -p > "$OUT/rtcleak-$label.png" || true
  adb logcat -d -v time > "$OUT/rtcleak-$label-logcat.txt" || true
  echo "----- WebRTC leak test page, $label -----"; cat "$lines"
  if ! grep -q '^result ' "$lines"; then # the page stopped: why, and what the app said last (the artifact has the whole log)
    local log="$OUT/rtcleak-$label-logcat.txt" pid
    pid=$(sed -n 's/.*Start proc \([0-9]*\):com\.aib\.browser\/.*/\1/p' "$log" | tail -n 1)
    echo "::group::logcat of the WebRTC leak test page, $label (no result; app pid ${pid:-?})"
    echo "--- crashes, ANRs and kills in the whole run ---"
    grep -E 'FATAL EXCEPTION|Fatal signal|Abort message|ANR in|lowmemorykiller|/DEBUG *\(|crash_dump|Killing [0-9]+:com\.aib|com\.aib\.browser.*(died|[Kk]ill)|Render process|depends on provider|has died|Start proc [0-9]+:com\.google\.android\.gms' "$log" | head -n 80
    # a process of Google Play services that died in the run: its last lines (why it went)
    for g in $(sed -n 's/.*Process com\.google\.android\.gms[^ ]* (pid \([0-9]*\)) has died.*/\1/p' "$log" | sort -u | head -n 3); do
      echo "--- the last lines of Google Play services process $g ---"
      grep -E "\( *$g\): " "$log" | tail -n 40
    done
    if [ -n "$pid" ]; then
      echo "--- the app's last lines (pid $pid) ---"
      grep -E "\( *$pid\): " "$log" | grep -v -E 'Shader|GLES|EGL|nativeloader' | tail -n 120
    fi
    echo "::endgroup::"
  fi
  { echo "## WebRTC leak test page, $label"; echo '```'; cat "$lines"; echo '```'; } >> "${GITHUB_STEP_SUMMARY:-/dev/null}"
}
before=$status
rtcleak guards
rtcleak noguard --ez aib_webtest_noguard true
RG="$OUT/rtcleak-guards.txt"; RN="$OUT/rtcleak-noguard.txt"
rfail() { echo "::error::WebRTC leak test page: $1"; status=1; }
for p in page blank srcdoc blob popup; do
  grep -qx "$p policy=relay open=0 real=-" "$RG" || rfail "$p was not protected with the guards: $(grep "^$p " "$RG" || echo 'no line')"
  grep -qE "^$p policy=all open=[0-9]+ real=\S+\$" "$RN" || rfail "with the guards left out, $p did not show WebRTC open: $(grep "^$p " "$RN" || echo 'no line')"
done
grep -qx "result proxy=off strict=true protected=5/5 leaks=0" "$RG" || rfail "the result with the guards: $(grep '^result ' "$RG" || echo 'no line')"
grep -qE "^result proxy=off strict=false protected=[0-5]/5 leaks=[0-5]\$" "$RN" || rfail "the result without the guards: $(grep '^result ' "$RN" || echo 'no line')"
echo "::notice::WebRTC leak test page without the guards (the runner's network, information): $(grep -E '^(page|result) ' "$RN" | tr '\n' ' ')"
[ "$status" = "$before" ] && echo "WebRTC leak test page passed"

# ---------------- sites without https, one after another ----------------
# An http address is tried as https first; a site that has none opens over http (PageClient.onReceivedError). WebView brings its own
# «Webpage not available» in a moment after it reports the failure, and an http load started in between was sometimes lost to it:
# the English page stayed (the app tour, 2026-12-19 and 20; 6 of the first 29 sites here). Each page here goes on to the next site by itself, every site is new
# (the app remembers which have no https), and the server's log says which pages opened.
HOPS=60; HPORT=8766; HDIR=$(mktemp -d); HLOG="$OUT/fallback-server.txt"; lost=""
cat > "$HDIR/hop.html" <<'HTML'
<!doctype html><meta name="viewport" content="width=device-width"><title>hop</title><h1 id="h"></h1><script>
const q = new URLSearchParams(location.search), n = +q.get('n'), last = +q.get('last');
document.getElementById('h').textContent = 'site ' + n;
addEventListener('load', () => {
  new Image().src = '/shown?n=' + n + '&history=' + history.length + '&t=' + Date.now();
  if (n < last) setTimeout(() => { location.href = 'http://f' + (n + 1) + '.localhost:' + location.port + '/hop.html?n=' + (n + 1) + '&last=' + last; }, 250);
});
</script>
HTML
python3 -m http.server "$HPORT" --bind 127.0.0.1 --directory "$HDIR" > "$HLOG" 2>&1 &
HSERVER=$!
adb reverse tcp:$HPORT tcp:$HPORT || echo "::warning::adb reverse failed"
adb shell am force-stop "$PKG"; adb logcat -c || true
hop() { adb shell "am start -W -n $PKG/.LinkActivity -a android.intent.action.VIEW -d 'http://f$1.localhost:$HPORT/hop.html?n=$1&last=$HOPS'" > /dev/null; }
hop 1; at=0; still=0
while [ "$at" -lt "$HOPS" ]; do
  sleep 1
  now=$(sed -nE 's/.*GET \/shown\?n=([0-9]+)&.*/\1/p' "$HLOG" | tail -n 1)
  if [ "${now:-0}" -gt "$at" ]; then at=$now; still=0; continue; fi
  still=$((still + 1)); [ "$still" -lt 15 ] && continue
  at=$((at + 1)); still=0; lost="$lost $at"
  adb exec-out screencap -p > "$OUT/fallback-lost-$at.png" || true
  [ "$(echo "$lost" | wc -w)" -ge 6 ] && break
  [ "$at" -lt "$HOPS" ] && hop $((at + 1))
done
# Back goes to the site before, not to the https try that failed in between (its page is loaded again, and says so again)
back="not tried"
if [ -z "$lost" ]; then
  size=$(adb shell wm size | tr -d '\r' | sed -n 's/.*: *\([0-9]*\)x\([0-9]*\).*/\1 \2/p' | tail -n 1)
  adb shell input tap $((${size% *} * 85 / 100)) $((${size#* } * 21 / 100)); sleep 3 # «تم» of the first start's welcome sheet
  adb exec-out screencap -p > "$OUT/fallback-before-back.png" || true
  adb shell input keyevent 4; back=no
  for ((t = 0; t < 15; t++)); do [ "$(grep -c "GET /shown?n=$((HOPS - 1))&" "$HLOG")" -ge 2 ] && { back=yes; break; }; sleep 1; done
  [ "$back" = yes ] || { adb exec-out screencap -p > "$OUT/fallback-after-back.png"; echo "::error::Back from a site without https did not go to the site before it"; status=1; }
fi
adb logcat -d -v time > "$OUT/fallback-logcat.txt" || true
kill "$HSERVER" 2> /dev/null || true
echo "sites without https: $at tried, not opened:${lost:- none}; Back to the site before: $back; history length per page: $(sed -nE 's/.*GET \/shown\?n=[0-9]+&history=([0-9]+).*/\1/p' "$HLOG" | tr '\n' ' ')"
if [ -n "$lost" ]; then echo "::error::sites without https that did not open over http:$lost (of $at)"; status=1; fi

# ---------------- player test (plan 4) ----------------
# The film (made by the workflow from the self-test clip: two audio languages, ara and eng) is served from this machine; the
# emulator reaches it at its own 127.0.0.1 through adb reverse. The player plays it a few seconds and switches to the Arabic
# track the way its «مسار الصوت» button does (the emulator's English locale picks English first). Its log lines go to logcat
# AIBPlayTest. A missing address must give up with the server's status in the log.
if [ -n "$DASH" ] && [ -f "$DASH/clip.mpd" ]; then
  PORT=8765
  python3 -m http.server "$PORT" --bind 127.0.0.1 --directory "$DASH" > "$OUT/playtest-server.txt" 2>&1 &
  SERVER=$!
  adb reverse tcp:$PORT tcp:$PORT || echo "::warning::adb reverse failed"
  playtest() { # <label> <url> [am arguments]
    local label=$1 url=$2; shift 2
    adb shell am force-stop "$PKG"; adb logcat -c || true
    adb shell am start -W -n "$PKG/.ShellStart" --es aib_playtest "$url" "$@" > /dev/null
    for ((t = 0; t < 60; t++)); do adb logcat -d -v raw -s AIBPlayTest:V | grep -q 'PLAYTEST DONE' && break; sleep 1; done
    adb logcat -d -v raw -s AIBPlayTest:V | tr -d '\r' > "$OUT/playtest-$label.txt"
    adb logcat -d -v time > "$OUT/playtest-$label-logcat.txt" || true
    echo "----- player test, $label -----"; cat "$OUT/playtest-$label.txt"
    { echo "## Player test, $label"; echo '```'; cat "$OUT/playtest-$label.txt"; echo '```'; } >> "${GITHUB_STEP_SUMMARY:-/dev/null}"
    # a film that stalled or never finished: the device's warnings and errors from the player, codecs and audio (the logcat
    # file itself is only in the artifact)
    if ! grep -q 'PLAYTEST DONE' "$OUT/playtest-$label.txt" || grep -qE '^\[playtest\] (not ended|playing false|playing true at [01]s$)' "$OUT/playtest-$label.txt"; then
      echo "----- device log, $label: player, codecs, audio (warnings and errors) -----"
      grep -iE 'exoplayer|mediacodec|codec2|ccodec|audiotrack|audiosink|audioflinger' "$OUT/playtest-$label-logcat.txt" | grep -E ' [WEF]/' | tail -n 60
      echo "----- test server, last requests -----"; tail -n 20 "$OUT/playtest-server.txt"
    fi
  }
  pfail() { echo "::error::player test: $1"; status=1; }
  playtest dash "http://127.0.0.1:$PORT/clip.mpd" --es aib_playtest_audio ar
  P="$OUT/playtest-dash.txt"
  grep -q 'PLAYTEST DONE' "$P" || pfail "the DASH film did not finish within 60 s"
  grep -qx '\[playtest\] first frame' "$P" || pfail "the DASH film showed no frame"
  grep -qE '^\[player\] audio choices 2: ' "$P" || pfail "the two audio languages were not offered"
  grep -qE '^\[player\] audio track: ar ' "$P" || pfail "the switch to Arabic was not made: $(grep -E '^\[(player|playtest)\] (audio track|no audio)' "$P" | tr '\n' ' ')"
  grep -qE '^\[player\] audio \S+ 2ch ar supported \(playing\)$' "$P" || pfail "the Arabic track is not the one playing"
  # read 6 s after the first frame: a film that stands still says «playing true» too, so it must also have moved (2 to 5 s in the runs
  # where it played, 0 s in the three where it stood still)
  grep -qE '^\[playtest\] playing true at ([2-9]|[1-9][0-9]+)s$' "$P" || pfail "the DASH film was not playing at the end: $(grep '^\[playtest\] playing' "$P")"
  playtest missing "http://127.0.0.1:$PORT/missing.mpd"
  M="$OUT/playtest-missing.txt"
  grep -qE '^\[player\] error ERROR_CODE_IO_BAD_HTTP_STATUS HTTP 404 from 127\.0\.0\.1 ' "$M" || pfail "the HTTP status is not in the error line: $(grep '^\[player\] error' "$M")"
  grep -q 'gave up before the first frame: ERROR_CODE_IO_BAD_HTTP_STATUS HTTP 404$' "$M" || pfail "the player did not give up with the status"
  # Subtitle timing (CC > «التوقيت»): lines at 3-5 s and 6.5-7.2 s, and one from 7.5 s to past the 8 s film's end. One second
  # earlier, the first shows near 2 s and the film still ends at 8 s (the last line is cut there); two seconds later, it shows
  # near 5 s, the other two never, and the film does not wait for them.
  printf 'WEBVTT\n\n00:00:03.000 --> 00:00:05.000\nAIB CUE\n\n00:00:06.500 --> 00:00:07.200\nAIB LATE\n\n00:00:07.500 --> 00:00:15.000\nAIB TAIL\n' > "$DASH/cues.vtt"
  cue_on() { sed -nE "s/^\[playtest\] cue \"$2\" at ([0-9]+)ms$/\1/p" "$1" | head -1; }
  cue_off() { awk -v t="$2" 'index($0, "[playtest] cue \"" t "\" at ") == 1 { on = 1; next } on && /^\[playtest\] cue "" at / { sub(/^.* at /, ""); sub(/ms$/, ""); print; exit }' "$1"; }
  # A line shows when the player hands it to the main thread: never before its time (a few tens of ms of rounding) but, on a loaded
  # emulator, sometimes late: 2530 ms for a line due at 2000 once in six runs (the others 2010 and 2037, and that run's other edges
  # were exact, so it was a hold-up of half a second, not the shift: the player test now logs when the main thread was held up).
  # What is tested is a shift of a whole second, so a line up to 0.9 s late is still told from an unshifted one; one early or a
  # second late is not near.
  near() { [ -n "$1" ] && [ "$1" -ge $(($2 - 150)) ] && [ "$1" -le $(($2 + 900)) ]; }
  for run in "early 1000 2000 4000" "late -2000 5000 7000"; do
    read -r name ms on_at off_at <<< "$run"
    playtest "sub$name" "http://127.0.0.1:$PORT/clip.mpd" --es aib_playtest_sub "http://127.0.0.1:$PORT/cues.vtt" --ei aib_playtest_subshift "$ms"
    T="$OUT/playtest-sub$name.txt"; on=$(cue_on "$T" "AIB CUE"); off=$(cue_off "$T" "AIB CUE")
    end=$(sed -nE 's/^\[playtest\] ended at ([0-9]+)ms$/\1/p' "$T" | head -1)
    near "$on" "$on_at" || pfail "subtitles at $ms ms: the line showed at ${on:-no time} ms, not within 0.15 s before to 0.9 s after $on_at"
    near "$off" "$off_at" || pfail "subtitles at $ms ms: the line went at ${off:-no time} ms, not within 0.15 s before to 0.9 s after $off_at"
    { [ -n "$end" ] && [ "$end" -le 8800 ]; } || pfail "subtitles at $ms ms: the film did not end at 8 s: $(grep -E '^\[playtest\] (not )?ended' "$T")"
  done
  grep -q '^\[playtest\] cue "AIB TAIL" at ' "$OUT/playtest-subearly.txt" || pfail "subtitles 1 s earlier: the line before the film's end was not shown"
  grep -qE '^\[playtest\] cue "AIB (LATE|TAIL)" at ' "$OUT/playtest-sublate.txt" && pfail "subtitles 2 s later: a line that falls after the film's end was shown"
  kill "$SERVER" 2> /dev/null || true
  grep -q 'PLAYTEST DONE' "$M" && grep -q 'PLAYTEST DONE' "$P" && [ "$status" = 0 ] && echo "player test passed"
else echo "::notice::player test skipped: no DASH film given"; fi
exit "$status"
