package com.aib.browser

import android.app.Activity
import android.app.Application
import android.os.Bundle
import android.os.Handler
import android.os.Looper

/**
 * Process start, before any screen: the problems log and its crash handler, the report of how the last run ended
 * (native crash / ANR / low memory, Android 11+), the crash-loop guard and the freeze watchdog. Everything stays on the phone.
 */
class AibApp : Application() {
    override fun onCreate() {
        super.onCreate()
        ProxyNet.install(this) // first: the proxy selector / authenticator of everything the app sends exist before anything connects
        java.net.CookieHandler.setDefault(WebViewCookies)
        ActionLog.init(this)
        StartGuard.onProcessStart(this)
        ExitReport.init(this); ExitReport.check(this)
        Watchdog.start()
        Handler(Looper.getMainLooper()).postDelayed({ StartGuard.markStable(this) }, StartGuard.QUICK_MS)
        registerActivityLifecycleCallbacks(object : ActivityLifecycleCallbacks {
            override fun onActivityStarted(a: Activity) = Watchdog.foreground(true)
            override fun onActivityStopped(a: Activity) = Watchdog.foreground(false)
            override fun onActivityCreated(a: Activity, b: Bundle?) {}
            override fun onActivityResumed(a: Activity) {}
            override fun onActivityPaused(a: Activity) {}
            override fun onActivitySaveInstanceState(a: Activity, b: Bundle) {}
            override fun onActivityDestroyed(a: Activity) {}
        })
    }
}
