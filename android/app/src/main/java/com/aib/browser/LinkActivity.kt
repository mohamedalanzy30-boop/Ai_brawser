package com.aib.browser

import android.app.Activity
import android.content.Intent
import android.os.Bundle

/**
 * Links tapped in other apps. Started directly, MainActivity (standard launch mode, so the launcher icon never closes the
 * native player above it) would be a second browser inside the other app's task: its own copy of every tab in memory,
 * writing the same tab and session files as the real one. singleTop would not help: the link lands in the other app's task,
 * where the browser is never on top. This invisible step hands the link to the browser's own task instead (NEW_TASK);
 * CLEAR_TOP | SINGLE_TOP close what is above the browser there (the native player) and deliver it to onNewIntent, or the
 * browser starts with it.
 */
class LinkActivity : Activity() {
    override fun onCreate(savedInstanceState: Bundle?) {
        super.onCreate(savedInstanceState)
        val uri = intent?.data
        if (uri != null && (uri.scheme == "http" || uri.scheme == "https"))
            startActivity(Intent(Intent.ACTION_VIEW, uri, this, MainActivity::class.java)
                .addFlags(Intent.FLAG_ACTIVITY_NEW_TASK or Intent.FLAG_ACTIVITY_CLEAR_TOP or Intent.FLAG_ACTIVITY_SINGLE_TOP))
        finish() // Theme.NoDisplay: must finish before it would be shown
    }
}
