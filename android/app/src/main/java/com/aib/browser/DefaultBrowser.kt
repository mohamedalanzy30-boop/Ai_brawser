package com.aib.browser

import android.app.role.RoleManager
import android.content.Intent
import android.content.pm.PackageManager
import android.net.Uri
import android.os.Build
import android.provider.Settings

/*
 * «المتصفح الافتراضي» (plan 4): web links tapped in other apps open here. Android 10+ asks with its own dialog (the person
 * decides; Android stops showing it after it was refused twice); otherwise, or after a refusal, the system's default apps
 * screen, where the browser is picked by hand. Asked only when the person taps: in Settings > عام and on the welcome sheet.
 */

internal const val ROLE_REQ = 47

/** Links from other apps open in this browser without asking. */
internal fun MainActivity.isDefaultBrowser(): Boolean {
    if (Build.VERSION.SDK_INT >= 29) {
        val rm = getSystemService(RoleManager::class.java)
        if (rm != null && rm.isRoleAvailable(RoleManager.ROLE_BROWSER)) return rm.isRoleHeld(RoleManager.ROLE_BROWSER)
    }
    val r = packageManager.resolveActivity(Intent(Intent.ACTION_VIEW, Uri.parse("https://example.com/")), PackageManager.MATCH_DEFAULT_ONLY)
    return r?.activityInfo?.packageName == packageName
}

internal fun MainActivity.askDefaultBrowser() {
    if (isDefaultBrowser()) { snack("AI Browser هو المتصفح الافتراضي"); return }
    if (Build.VERSION.SDK_INT >= 29) {
        val rm = getSystemService(RoleManager::class.java)
        if (rm != null && rm.isRoleAvailable(RoleManager.ROLE_BROWSER)) {
            try { startActivityForResult(rm.createRequestRoleIntent(RoleManager.ROLE_BROWSER), ROLE_REQ); return }
            catch (e: Exception) { addLog("[AIB] default browser request failed: $e") }
        }
    }
    openDefaultApps()
}

/** From onActivityResult: Android's answer to the request. */
internal fun MainActivity.onDefaultBrowserResult() {
    if (isDefaultBrowser()) { addLog("[AIB] now the default browser"); snack("صار AI Browser المتصفح الافتراضي"); return }
    snack("الروابط ما زالت تفتح في متصفح آخر", "الإعدادات") { openDefaultApps() }
}

/** The system's default apps screen (where the browser is picked by hand), or the app's own page if a phone has none. */
private fun MainActivity.openDefaultApps() {
    val tries = listOf(Intent(Settings.ACTION_MANAGE_DEFAULT_APPS_SETTINGS),
        Intent(Settings.ACTION_APPLICATION_DETAILS_SETTINGS, Uri.fromParts("package", packageName, null)))
    for (i in tries) try { startActivity(i); snack("اختر AI Browser في «تطبيق المتصفح»"); return } catch (e: Exception) { }
    snack("لم أجد إعدادات التطبيقات الافتراضية في هذا الجوال")
}
