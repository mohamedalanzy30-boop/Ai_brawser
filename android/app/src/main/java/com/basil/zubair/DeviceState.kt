package com.basil.zubair

import android.content.Context
import android.net.ConnectivityManager
import android.net.NetworkCapabilities
import android.os.BatteryManager
import android.os.Build
import android.os.PowerManager
import org.json.JSONObject

/**
 * ————— عينُه على جهازه (2026-10-01) —————
 *
 * يُنادى بـ`jclass` من `zubair/brain/core/environment.py` كلَّ نبضةِ حياة: البطاريةُ والشحنُ
 * والشاشةُ والشبكةُ والحرارةُ ووضعُ السكون — أرقامٌ لا قرارات. القرارُ (أيتعلّم؟ أينام؟ بأيّ
 * وتيرة؟) في بايثون حيث تُقرأ السياسةُ في موضعٍ واحد وتُختبَر.
 *
 * وما لا يُعرَف لا يُكتَب: مفتاحٌ غائبٌ يُقرأ في بايثون على الجانب الآمن (بطاريةٌ ممتلئة، وشبكةٌ
 * مدفوعة)، فلا يحجب غيابُ رقمٍ تعلّمَه ولا يُنفق باقتَه.
 */
object DeviceState {
    private var appContext: Context? = null

    @JvmStatic
    fun init(context: Context) {
        appContext = context.applicationContext
    }

    /** JSON بالمفاتيح التي يقرؤها `Environment.parse`. ولا يرمي بحال: عطبُ خدمةٍ واحدة يُسقط مفتاحَها وحده. */
    @JvmStatic
    fun snapshot(): String {
        val context = appContext ?: return "{}"
        val out = JSONObject()
        try {
            val battery = context.getSystemService(BatteryManager::class.java)
            if (battery != null) {
                val level = battery.getIntProperty(BatteryManager.BATTERY_PROPERTY_CAPACITY)
                if (level in 0..100) out.put("battery", level)
                out.put("charging", battery.isCharging)
            }
        } catch (_: Throwable) {
            // بلا رقمٍ للبطارية: تُقرأ ممتلئةً
        }
        try {
            val power = context.getSystemService(PowerManager::class.java)
            if (power != null) {
                out.put("screen_on", power.isInteractive)
                out.put("idle", power.isDeviceIdleMode)
                if (Build.VERSION.SDK_INT >= Build.VERSION_CODES.Q) {
                    out.put("thermal", power.currentThermalStatus)
                }
            }
        } catch (_: Throwable) {
            // بلا شاشة: تُقرأ مفتوحة
        }
        try {
            val connectivity = context.getSystemService(ConnectivityManager::class.java)
            if (connectivity != null) {
                val network = connectivity.activeNetwork
                val caps = if (network != null) connectivity.getNetworkCapabilities(network) else null
                val online = caps != null &&
                    caps.hasCapability(NetworkCapabilities.NET_CAPABILITY_INTERNET) &&
                    caps.hasCapability(NetworkCapabilities.NET_CAPABILITY_VALIDATED)
                out.put("online", online)
                out.put("metered", connectivity.isActiveNetworkMetered)
            }
        } catch (_: Throwable) {
            // بلا شبكة: تُقرأ غائبةً
        }
        return out.toString()
    }
}
