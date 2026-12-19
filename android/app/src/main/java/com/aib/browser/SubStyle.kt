package com.aib.browser

import android.content.SharedPreferences

/** The look of the player's subtitles (CC > «حجم الخط» and «الخلفية»): kept in the settings and carried by the backup file. */
internal object SubStyle {
    /** text size in sp */
    val SIZES = listOf(16, 20, 26, 32)
    val SIZE_NAMES = listOf("صغير", "متوسط", "كبير", "كبير جداً")
    /** behind the text: none (the text keeps its shadow), half dark, dark */
    val BACKS = listOf(0x00000000, 0x66000000, 0xCC000000.toInt())
    val BACK_NAMES = listOf("بلا خلفية", "نصف شفافة", "داكنة")
    fun size(p: SharedPreferences) = p.getInt("subSize", 20).takeIf { it in SIZES } ?: 20
    fun back(p: SharedPreferences) = p.getInt("subBg", 1).takeIf { it in BACKS.indices } ?: 1
    fun setSize(p: SharedPreferences, sp: Int) = p.edit().putInt("subSize", sp).apply()
    fun setBack(p: SharedPreferences, i: Int) = p.edit().putInt("subBg", i).apply()
}
