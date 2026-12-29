package com.aib.media

import android.content.BroadcastReceiver
import android.content.Context
import android.content.Intent
import android.content.IntentFilter
import android.os.BatteryManager
import android.os.Build
import android.os.Handler
import android.os.PowerManager

/**
 * Feeds [Governor]: PowerManager thermal status (API 29+, listener), battery saver (broadcast) and the thermal headroom
 * forecast (API 30+, polled every 10 s: the system answers NaN when asked more than once a second).
 * Phones older than Android 10 report no heat (status stays 0): only battery saver and the Saver mode apply there.
 * Also notes a charger connected while it watches ([charged]), for the film's battery line ([FilmStats.battery]).
 */
class ThermalWatch(private val ctx: Context, private val handler: Handler) {
    @Volatile var status = 0; private set
    @Volatile var powerSave = false; private set
    @Volatile var headroom = Float.NaN; private set
    private val pm = ctx.getSystemService(Context.POWER_SERVICE) as PowerManager
    private var listener: Any? = null
    /** Power was connected at some moment between [start] and [stop] (plugged and unplugged again in between included). */
    @Volatile var charged = false; private set
    private val receiver = object : BroadcastReceiver() {
        override fun onReceive(c: Context, i: Intent) { if (i.action == Intent.ACTION_POWER_CONNECTED) charged = true else powerSave = pm.isPowerSaveMode }
    }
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
        // system broadcasts: delivered to a not-exported receiver too
        val f = IntentFilter(PowerManager.ACTION_POWER_SAVE_MODE_CHANGED).apply { addAction(Intent.ACTION_POWER_CONNECTED) }
        try { if (Build.VERSION.SDK_INT >= 33) ctx.registerReceiver(receiver, f, Context.RECEIVER_NOT_EXPORTED) else ctx.registerReceiver(receiver, f) } catch (e: Exception) { android.util.Log.w("AIB", "[player] power saving not watched: $e") }
        handler.post(poll)
    }

    fun stop() {
        if (Build.VERSION.SDK_INT >= 29) (listener as? PowerManager.OnThermalStatusChangedListener)?.let { try { pm.removeThermalStatusListener(it) } catch (e: Exception) { } }
        try { ctx.unregisterReceiver(receiver) } catch (e: Exception) { }
        handler.removeCallbacks(poll)
    }

    companion object {
        /** The battery now, from the sticky battery broadcast (no receiver, no permission); [FilmStats.Battery.UNKNOWN] when it cannot be read. */
        fun battery(ctx: Context): FilmStats.Battery = try {
            val f = IntentFilter(Intent.ACTION_BATTERY_CHANGED)
            val i = if (Build.VERSION.SDK_INT >= 33) ctx.registerReceiver(null, f, Context.RECEIVER_NOT_EXPORTED) else ctx.registerReceiver(null, f)
            if (i == null) FilmStats.Battery.UNKNOWN
            else FilmStats.Battery.of(i.getIntExtra(BatteryManager.EXTRA_LEVEL, -1), i.getIntExtra(BatteryManager.EXTRA_SCALE, -1), i.getIntExtra(BatteryManager.EXTRA_PLUGGED, -1))
        } catch (e: Throwable) { FilmStats.Battery.UNKNOWN }
        /** Current thermal status without a listener (0 before Android 10). */
        fun now(ctx: Context): Int = if (Build.VERSION.SDK_INT >= 29) try { (ctx.getSystemService(Context.POWER_SERVICE) as PowerManager).currentThermalStatus } catch (e: Exception) { 0 } else 0
    }
}
