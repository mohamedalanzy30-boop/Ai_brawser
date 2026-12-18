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
# plan 2.1: the 8-bit planes shader passed its start-up check on this GPU (GlPresenter.checkPlanes: 1536 values against the CPU's
# conversion). The emulator has no NPU, so only the check runs here; a failed check means the phone would convert on the CPU as before
if [ "$done" = 1 ]; then
  if grep -qE '^8-bit model output: GPU \(check: 1536 values, max diff [01]\)$' "$REPORT"; then echo "8-bit planes check passed: $(grep '^8-bit model output' "$REPORT")"
  else echo "::error::the 8-bit planes check did not pass on the emulator's GPU: $(grep '^8-bit model output' "$REPORT" || echo 'no line in the report')"; status=1; fi
fi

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
FRAMES="page blank-now blank-index nested blank-later srcdoc blob popup-now popup-frame popup-later"
for f in $FRAMES; do
  grep -qE "^$f tap=yes rtc=yes policy=relay( |\$)" "$G" || wfail "$f did not get both guards: $(grep "^$f " "$G" || echo 'no line')"
done
grep -qE "^page .* inj=tap\+rtc\$" "$G" || wfail "the injection itself did not run in the page: $(grep '^page ' "$G" || echo 'no line')"
grep -qx "ad blocked" "$G" || wfail "the ad request was not blocked: $(grep '^ad ' "$G" || echo 'no line')"
# with the guards left out the same page must see them missing in every frame, or the lines above prove nothing
for f in $FRAMES; do
  grep -qE "^$f tap=no rtc=no policy=all( |\$)" "$N" || wfail "with the guards left out, $f did not show them missing: $(grep "^$f " "$N" || echo 'no line')"
done
# information, not a check: did WebView inject into srcdoc / blob documents whose empty first window the page's guard had already
# covered (Chromium can keep that window object for the new document)? Each guard covers these windows either way.
echo "::notice::WebView test: injection in kept windows: $(grep -E '^(srcdoc|blob) ' "$G" | sed 's/ tap=.* inj=/ inj=/' | tr '\n' ' ')"
[ "$status" = 0 ] && echo "WebView test passed"
exit "$status"
