package com.aib.browser
/**
 * Test stand-in for AibApp: nothing starts. The freeze watchdog would see Robolectric's paused main looper as a frozen screen,
 * and ActionLog keeps the first test's folder for the whole sandbox (tests that need it call ActionLog.init themselves).
 */
class AibApp : android.app.Application()
