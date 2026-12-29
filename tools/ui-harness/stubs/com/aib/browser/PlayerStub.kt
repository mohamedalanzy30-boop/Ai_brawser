package com.aib.browser
/** Test stand-in for the native player (needs ONNX Runtime + Media3, not available here). */
class PlayerActivity : android.app.Activity() { companion object { val log = ArrayDeque<String>(); const val EXTRA_SELFTEST = "selftest"; const val EXTRA_DATA_SAVER = "dataSaver"; const val EXTRA_ENHANCE = "enhance"; const val EXTRA_PRIVATE = "private"
    const val EXTRA_PLAYTEST = "playtest"; const val EXTRA_PLAYTEST_AUDIO = "playtestAudio"; const val EXTRA_PLAYTEST_SUBSHIFT = "playtestSubShift"; const val EXTRA_LAUNCH = "launch"; const val EXTRA_FINISHED_AT = "finishedAt" } }
