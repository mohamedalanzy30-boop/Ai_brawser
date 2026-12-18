#!/usr/bin/env bash
# In-app AI self-test on the CI emulator (job selftest-emulator in android.yml).
# Installs the x86_64 debug APK, starts the self-test, waits for "SELFTEST DONE" (tag AIBSelfTest),
# prints the report and fails unless the player used its GPU path (no NPU on an x86_64 emulator).
# Then the WebView test (plan 1.5, debug builds): a real page whose frames of every kind must carry both guards (WebRTC and
# click-hijack), whose ad request must be blocked, and which must notice when the guards are left out.
# Usage: emulator-selftest.sh <apk> <output dir>
set -u
APK="$1"; OUT="$2"; PKG=com.aib.browser; TIMEOUT=180
mkdir -p "$OUT"
adb wait-for-device
adb install -r -g "$APK" || { echo "::error::install failed"; exit 1; }
adb logcat -c || true
adb shell am start -W -n "$PKG/.MainActivity" --ez aib_selftest true

done=0
for ((t = 0; t < TIMEOUT; t += 5)); do
  if adb logcat -d -v raw -s AIBSelfTest:V | grep -q 'SELFTEST DONE'; then done=1; break; fi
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

# ---------------- WebView test (plan 1.5) ----------------
# The page (assets/webtest.html, debug builds only) reports one line per frame kind: "<frame> tap=yes|no rtc=yes|no
# policy=relay|all". tap / rtc = the click-hijack / WebRTC guard ran in that frame, policy = what WebRTC would do there (the
# test makes the WebRTC guard act as with a proxy). One real tap on its button opens the pop-up (pop-ups need a gesture).
webtest() { # <label> [more am arguments]
  local label=$1; shift
  local lines="$OUT/webtest-$label.txt" size w h
  adb shell am force-stop "$PKG"; adb logcat -c || true
  adb shell am start -W -n "$PKG/.MainActivity" --ez aib_webtest true "$@" > /dev/null
  said() { adb logcat -d -v raw -s AIBWebTest:V | grep -q "webtest $1"; }
  for ((t = 0; t < 60; t++)); do said "ready" && break; sleep 1; done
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
for f in page blank-now blank-later srcdoc blob; do
  grep -qx "$f tap=yes rtc=yes policy=relay" "$G" || wfail "$f did not get both guards: $(grep "^$f " "$G" || echo 'no line')"
done
# the app keeps a pop-up as a hidden window with the WebRTC guard only (PageChrome.onCreateWindow): no page is shown in it to tap
for f in popup-now popup-later; do
  grep -q "^$f .*rtc=yes policy=relay" "$G" || wfail "$f without the WebRTC guard: $(grep "^$f " "$G" || echo 'no line')"
done
grep -qx "ad blocked" "$G" || wfail "the ad request was not blocked: $(grep '^ad ' "$G" || echo 'no line')"
# with the guards left out the same page must see them missing, or the lines above prove nothing
grep -qx "page tap=no rtc=no policy=all" "$N" || wfail "with the guards left out the page did not notice: $(grep '^page ' "$N" || echo 'no line')"
[ "$status" = 0 ] && echo "WebView test passed"
exit "$status"
