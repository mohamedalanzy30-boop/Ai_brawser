package com.aib.browser

import android.content.SharedPreferences

/**
 * The player's picture filters without AI (its «فلاتر» button): one number, a bit per filter, kept in the settings and carried by the
 * backup file. A film that a model draws does not get them. MediaGlue.filters turns the number into what the player runs.
 */
internal object VideoFx {
    /** the place in the list is the filter's bit: new ones go at the end */
    val NAMES = listOf(
        "ألوان بدقة الصورة كاملة",
        "تدرّجات بلا أشرطة",
        "فك التداخل (بث التلفاز، تلقائي)",
        "إزالة وميض الإضاءة (تلقائي)",
        "تباين محلي (تفاصيل الظل والضوء)",
        "إزالة الضباب",
        "حبيبات الفيلم",
        "تنقية بدمج الإطارات (بدل إزالة الضوضاء)",
        "حركة أنعم (إطار بين كل إطارين)",
        "تثبيت اهتزاز التصوير",
    )
    /** the four that repair the picture and leave its look alone; the others are a matter of taste, or cost more */
    const val DEFAULT = 0b1111
    fun mask(p: SharedPreferences) = p.getInt("videoFx", DEFAULT)
    fun has(p: SharedPreferences, i: Int) = mask(p) shr i and 1 == 1
    fun set(p: SharedPreferences, i: Int, on: Boolean) = p.edit().putInt("videoFx", if (on) mask(p) or (1 shl i) else mask(p) and (1 shl i).inv()).apply()
}
