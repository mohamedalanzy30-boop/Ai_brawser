package com.aib.media

import android.content.BroadcastReceiver
import android.content.Context
import android.content.Intent
import android.content.IntentFilter
import android.os.Build
import android.os.Handler
import android.os.PowerManager

/**
 * Feeds [Governor]: PowerManager thermal status (API 29+, listener), battery saver (broadcast) and the thermal headroom
 * forecast (API 30+, polled every 10 s: the system answers NaN when asked more than once a second).
 * Phones older than Android 10 report no heat (status stays 0): only battery saver and the Saver mode apply there.
 */
class ThermalWatch(private val ctx: Context, private val handler: Handler) {
    @Volatile var status = 0; private set
    @Volatile var powerSave = false; private set
    @Volatile var headroom = Float.NaN; private set
    private val pm = ctx.getSystemService(Context.POWER_SERVICE) as PowerManager
    private var listener: Any? = null
    private val receiver = object : BroadcastReceiver() { override fun onReceive(c: Context, i: Intent) { powerSave = pm.isPowerSaveMode } }
    private val poll = object : Runnable {
        override fun run() {
            if (Build.VERSION.SDK_INT >= 30) headroom = try { pm.getThermalHeadroom(10) } catch (e: Throwable) { Float.NaN }
            handler.postDelayed(this, 10_000)
        }
    }

    fun start() {
        powerSave = pm.isPowerSaveMode
        if (Build.VERSION.SDK_INT >= 29) {
            status = pm.currentThermalStatus
            val l = PowerManager.OnThermalStatusChangedListener { s -> status = s }
            pm.addThermalStatusListener(ctx.mainExecutor, l); listener = l
        }
        val f = IntentFilter(PowerManager.ACTION_POWER_SAVE_MODE_CHANGED) // system broadcast: delivered to a not-exported receiver too
        try { if (Build.VERSION.SDK_INT >= 33) ctx.registerReceiver(receiver, f, Context.RECEIVER_NOT_EXPORTED) else ctx.registerReceiver(receiver, f) } catch (e: Exception) { }
        handler.post(poll)
    }

    fun stop() {
        if (Build.VERSION.SDK_INT >= 29) (listener as? PowerManager.OnThermalStatusChangedListener)?.let { try { pm.removeThermalStatusListener(it) } catch (e: Exception) { } }
        try { ctx.unregisterReceiver(receiver) } catch (e: Exception) { }
        handler.removeCallbacks(poll)
    }

    companion object {
        /** Current thermal status without a listener (0 before Android 10). */
        fun now(ctx: Context): Int = if (Build.VERSION.SDK_INT >= 29) try { (ctx.getSystemService(Context.POWER_SERVICE) as PowerManager).currentThermalStatus } catch (e: Exception) { 0 } else 0
    }
}
