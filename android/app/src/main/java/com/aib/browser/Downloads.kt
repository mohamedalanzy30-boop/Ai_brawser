package com.aib.browser

import android.content.Context
import android.content.Intent
import android.net.Uri
import android.webkit.CookieManager
import android.webkit.WebView
import android.widget.Toast
import org.json.JSONObject

/* Downloads (DownloadManager, and files a page makes itself: blob: / data:, see Saver), uploads' answers and the
 * downloads list. */

internal fun MainActivity.download(url: String, ua: String, disposition: String?, mime: String?) = download(url, ua, disposition, mime, isPrivate(web))

/** [private]: from a private tab: its own cookies go with the request (none if it has none), never the browser's. */
internal fun MainActivity.download(url: String, ua: String, disposition: String?, mime: String?, private: Boolean) = download(url, ua, disposition, mime, private, web)

/** [from]: the page that started it, not always the one on screen (a tab left while its countdown ran): the file it made is
 *  read there, and it is the one named as Referer. */
internal fun MainActivity.download(url: String, ua: String, disposition: String?, mime: String?, private: Boolean, from: WebView) {
    if (url.startsWith("data:")) { saveDataUrl(url, disposition); return }
    if (url.startsWith("blob:")) { saveBlob(url, disposition, mime, from); return }
    if (!url.startsWith("http")) { ActionLog.problem(ActionLog.Kind.NOOP, "تحميل", "رابط لا يمكن تحميله: ${url.substringBefore(':')}:"); snack("لا يمكن تحميل هذا الملف"); return }
    // Android's DownloadManager fetches in a system process that cannot use the person's proxy: it would show the real address,
    // so with a proxy wanted it is not used (the page's own blob: / data: files above are written locally and still work)
    if (proxy.wanted) { addLog("[AIB] download not started: a proxy is wanted"); snack("التحميل متوقف أثناء تشغيل الوسيط: مدير التنزيلات في أندرويد لا يمرّ عبره", "الوسيط") { showProxy() }; return }
    // Android 8-9: DownloadManager writes into the public Downloads folder only with the storage permission (every download
    // failed there); it is asked once and the download goes on when it is granted
    if (android.os.Build.VERSION.SDK_INT < 29 && checkSelfPermission(android.Manifest.permission.WRITE_EXTERNAL_STORAGE) != android.content.pm.PackageManager.PERMISSION_GRANTED) {
        pendingDownload = { download(url, ua, disposition, mime, private, from) }
        requestPermissions(arrayOf(android.Manifest.permission.WRITE_EXTERNAL_STORAGE), STORAGE_REQ); return
    }
    try {
        val name = android.webkit.URLUtil.guessFileName(url, disposition, mime)
        val r = android.app.DownloadManager.Request(Uri.parse(url))
            .addRequestHeader("User-Agent", ua).addRequestHeader("Cookie", (if (private) privateTabs.cookies() else CookieManager.getInstance())?.getCookie(url) ?: "")
            .addRequestHeader("Referer", originOf(from.url) ?: "") // the page's origin, not its full address
            .setMimeType(mime).setTitle(name)
            .setNotificationVisibility(android.app.DownloadManager.Request.VISIBILITY_VISIBLE_NOTIFY_COMPLETED)
            .setDestinationInExternalPublicDir(android.os.Environment.DIRECTORY_DOWNLOADS, name)
        ourDownloads.add((getSystemService(Context.DOWNLOAD_SERVICE) as android.app.DownloadManager).enqueue(r))
        listenDownloads()
        snack("بدأ التحميل: $name", "التحميلات") { showDownloads() }
    } catch (e: Exception) { addLog("[AIB] download failed: $e"); ActionLog.problem(ActionLog.Kind.FAIL, "تحميل", ActionLog.describe(e)); snack("فشل التحميل", "السبب") { showProblems() } }
}

internal fun MainActivity.onStorageResult(grantResults: IntArray) {
    if (grantResults.isEmpty()) return // interrupted (another request while the dialog was open): its answer comes later
    val d = pendingDownload ?: return; pendingDownload = null
    if (grantResults[0] == android.content.pm.PackageManager.PERMISSION_GRANTED) d()
    else { ActionLog.problem(ActionLog.Kind.FAIL, "تحميل", "رُفض إذن التخزين (Android 9 وما قبله)"); snack("لا يمكن التحميل بدون إذن التخزين") }
}

/* ---- files the page made itself (blob: / data:), see Saver ---- */
internal fun MainActivity.saved(t: Saver.Target, uri: Uri?) {
    addLog("[AIB] saved ${t.name} (${t.mime})")
    if (uri != null) snack("حُفظ في التحميلات: ${t.name}", "فتح") { openFile(uri, t.mime, t.name) }
    else snack("حُفظ: ${t.file?.path ?: t.name}")
}

internal fun MainActivity.saveDataUrl(url: String, disposition: String?) = Thread {
    try {
        val (mime, bytes) = Saver.decodeDataUrl(url)
        val name = Saver.nameFor(android.webkit.URLUtil.guessFileName(null, disposition, mime).substringBeforeLast('.').ifBlank { "download" }, mime)
        val tg = Saver.create(this, name, mime)
        try { tg.out.write(bytes) } catch (e: Exception) { Saver.finish(this, tg, false); throw e }
        val uri = Saver.finish(this, tg, true)
        ui.post { saved(tg, uri) }
    } catch (e: Exception) { ui.post { downloadFailed(e) } }
}.start()

/** blob: lives only inside the page: the page reads it and hands it over in pieces through the bridge, tied to a one-time key. */
internal class BlobJob(val name: String, val mime: String) { var target: Saver.Target? = null; var bytes = 0L }

internal fun MainActivity.saveBlob(url: String, disposition: String?, mime: String?, from: WebView) {
    val key = java.util.UUID.randomUUID().toString()
    blobJobs[key] = BlobJob(android.webkit.URLUtil.guessFileName(url, disposition, mime), mime ?: "")
    val js = "(async function(){var N=window.AIBNative,K=${JSONObject.quote(key)};try{var b=await (await fetch(${JSONObject.quote(url)})).blob();" +
        "N.blobStart(K,b.size,b.type||'');for(var o=0;o<b.size;o+=1572864){var d=await new Promise(function(ok,no){var f=new FileReader();" +
        "f.onload=function(){ok(f.result)};f.onerror=no;f.readAsDataURL(b.slice(o,o+1572864))});N.blobChunk(K,d.substring(d.indexOf(',')+1))}N.blobEnd(K,true)}" +
        "catch(e){N.blobEnd(K,false)}})()"
    from.evaluateJavascript(js, null)
    ui.postDelayed({ blobJobs.remove(key)?.let { j -> j.target?.let { Saver.finish(this, it, false) }; downloadFailed(null) } }, 10 * 60_000L) // (said too when a part had come: it is deleted)
}

internal fun MainActivity.downloadFailed(e: Exception?) {
    addLog("[AIB] page file not saved: $e"); ActionLog.problem(ActionLog.Kind.FAIL, "تحميل", "ملف من الصفحة لم يُحفظ" + (e?.let { "\n" + ActionLog.describe(it) } ?: ""))
    snack("تعذّر حفظ الملف")
}

internal fun MainActivity.openFile(uri: Uri, mime: String?, name: String) {
    try { startActivity(Intent(Intent.ACTION_VIEW).setDataAndType(uri, mime?.takeIf { it.isNotBlank() } ?: contentResolver.getType(uri)).addFlags(Intent.FLAG_GRANT_READ_URI_PERMISSION)) }
    catch (e: Exception) { ActionLog.problem(ActionLog.Kind.FAIL, name, "لا يوجد تطبيق يفتح هذا الملف ($mime)"); snack("لا يوجد تطبيق يفتح هذا الملف") }
}

internal fun MainActivity.listenDownloads() {
    if (downloadsReceiver != null) return
    val r = object : android.content.BroadcastReceiver() {
        override fun onReceive(c: Context, i: Intent) {
            val id = i.getLongExtra(android.app.DownloadManager.EXTRA_DOWNLOAD_ID, -1)
            if (!ourDownloads.remove(id)) return
            val dm = getSystemService(Context.DOWNLOAD_SERVICE) as android.app.DownloadManager
            try {
                dm.query(android.app.DownloadManager.Query().setFilterById(id)).use { cur ->
                    if (!cur.moveToFirst()) return
                    val name = cur.getString(cur.getColumnIndexOrThrow(android.app.DownloadManager.COLUMN_TITLE)) ?: ""
                    if (cur.getInt(cur.getColumnIndexOrThrow(android.app.DownloadManager.COLUMN_STATUS)) == android.app.DownloadManager.STATUS_SUCCESSFUL) {
                        val uri = dm.getUriForDownloadedFile(id)
                        if (uri != null) snack("اكتمل التحميل: $name", "فتح") { openFile(uri, dm.getMimeTypeForDownloadedFile(id), name) }
                    } else { ActionLog.problem(ActionLog.Kind.FAIL, "تحميل", "التحميل لم يكتمل: $name"); snack("فشل تحميل $name", "التحميلات") { showDownloads() } }
                }
            } catch (e: Exception) { addLog("[AIB] download result: $e") }
        }
    }
    val f = android.content.IntentFilter(android.app.DownloadManager.ACTION_DOWNLOAD_COMPLETE)
    if (android.os.Build.VERSION.SDK_INT >= 33) registerReceiver(r, f, Context.RECEIVER_EXPORTED) else @Suppress("UnspecifiedRegisterReceiverFlag") registerReceiver(r, f)
    downloadsReceiver = r
}

/* ======================= downloads list ======================= */
internal fun MainActivity.showDownloads() {
    val dm = getSystemService(Context.DOWNLOAD_SERVICE) as android.app.DownloadManager
    var sheet: Ui.Sheet? = null
    val tick = Runnable { if (sheet?.dialog?.isShowing == true) sheet?.refresh() }
    sheet = Ui.sheet(this, "التحميلات") { col, dlg ->
        data class D(val id: Long, val name: String, val status: Int, val done: Long, val total: Long)
        val items = ArrayList<D>()
        try {
            dm.query(android.app.DownloadManager.Query()).use { c ->
                val iId = c.getColumnIndexOrThrow(android.app.DownloadManager.COLUMN_ID); val iT = c.getColumnIndexOrThrow(android.app.DownloadManager.COLUMN_TITLE)
                val iS = c.getColumnIndexOrThrow(android.app.DownloadManager.COLUMN_STATUS); val iD = c.getColumnIndexOrThrow(android.app.DownloadManager.COLUMN_BYTES_DOWNLOADED_SO_FAR)
                val iZ = c.getColumnIndexOrThrow(android.app.DownloadManager.COLUMN_TOTAL_SIZE_BYTES)
                while (c.moveToNext()) items.add(D(c.getLong(iId), c.getString(iT) ?: "", c.getInt(iS), c.getLong(iD), c.getLong(iZ)))
            }
        } catch (e: Exception) { addLog("[AIB] downloads query failed: $e"); ActionLog.problem(ActionLog.Kind.FAIL, "التحميلات", "تعذّرت قراءة قائمة التحميلات\n" + ActionLog.describe(e)) }
        items.sortByDescending { it.id }
        if (items.isEmpty()) { Ui.empty(this, col, "ما تحمّله من المواقع يظهر هنا."); return@sheet }
        val g = Ui.Group(this, col, null, "اضغط لفتح الملف، ومطولاً لإلغائه أو حذفه من القائمة.")
        for (d in items) {
            val mb = { b: Long -> String.format(java.util.Locale.US, "%.1f MB", b / 1048576.0) }
            val state = when (d.status) {
                android.app.DownloadManager.STATUS_SUCCESSFUL -> mb(d.total)
                android.app.DownloadManager.STATUS_FAILED -> "فشل"
                android.app.DownloadManager.STATUS_PAUSED -> "متوقف مؤقتاً"
                else -> if (d.total > 0) "${d.done * 100 / d.total}%" else mb(d.done)
            }
            g.link(d.name, state) {
                if (d.status != android.app.DownloadManager.STATUS_SUCCESSFUL) return@link
                val uri = dm.getUriForDownloadedFile(d.id) ?: run { ActionLog.problem(ActionLog.Kind.FAIL, d.name, "الملف المحمّل لم يعد موجوداً"); Toast.makeText(this, "الملف غير موجود", Toast.LENGTH_SHORT).show(); return@link }
                try { startActivity(Intent(Intent.ACTION_VIEW).setDataAndType(uri, dm.getMimeTypeForDownloadedFile(d.id)).addFlags(Intent.FLAG_GRANT_READ_URI_PERMISSION)) }
                catch (e: Exception) { ActionLog.problem(ActionLog.Kind.FAIL, d.name, "لا يوجد تطبيق يفتح هذا الملف (${dm.getMimeTypeForDownloadedFile(d.id)})"); Toast.makeText(this, "لا يوجد تطبيق يفتح هذا الملف", Toast.LENGTH_SHORT).show() }
            }.setOnLongClickListener { ActionLog.run("${d.name} (ضغط مطوّل)") { dm.remove(d.id); sheet?.refresh() }; true }
        }
        // live progress while the sheet is open: the rows are redrawn in place (no close/reopen flicker)
        ui.removeCallbacks(tick)
        if (items.any { it.status == android.app.DownloadManager.STATUS_RUNNING || it.status == android.app.DownloadManager.STATUS_PENDING }) ui.postDelayed(tick, 2000)
    }
    sheet.dialog.setOnDismissListener { ui.removeCallbacks(tick) }
    sheet.show()
}
