// The Android build generates this class (android/app/build.gradle.kts: buildConfigField); the harness compiles the sources
// without the Android plugin, so it stands in here with fixed values (a check build: channel ci, run 1234, a made-up commit).
// Add a field here when a buildConfigField that the harness's sources read is added.
package com.aib.browser;
public final class BuildConfig {
  public static final boolean DEBUG = true;
  public static final int RUN = 1234;
  public static final String CHANNEL = "ci";
  public static final String COMMIT = "0123456789abcdef0123456789abcdef01234567";
  public static final String RELEASE_REPO = "mohamedalanzy30-boop/Ai_brawser";
}
