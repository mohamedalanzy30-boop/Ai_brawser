#!/usr/bin/env bash
# In-app AI self-test on the CI emulator (job selftest-emulator in android.yml).
# Installs the x86_64 debug APK, starts the self-test, waits for "SELFTEST DONE" (tag AIBSelfTest),
# prints the report and fails unless the player used its GPU path (no NPU on an x86_64 emulator).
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

if [ "$done" != 1 ]; then
  echo "::error::self-test did not finish within ${TIMEOUT} s"
  echo "----- last app log lines -----"; grep -E "$PKG|AndroidRuntime|AIB" "$OUT/logcat-full.txt" | tail -n 80
  exit 1
fi
# expected outcome on the emulator: the NPU is unavailable, the player runs its GPU path
if ! grep -qE '(^|[[:space:]])path: GPU([[:space:]]|$)' "$REPORT"; then
  echo "::error::self-test report does not contain 'path: GPU'"
  exit 1
fi
echo "self-test passed (path: GPU)"
