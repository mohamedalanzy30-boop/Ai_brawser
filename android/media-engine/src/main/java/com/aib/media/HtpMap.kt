package com.aib.media

/**
 * Which Hexagon NPU (HTP) version a Snapdragon chip has. Pure (no Android), unit-tested.
 * 0 = no usable NPU / unknown chip: the player then never tries a neural model and no NPU pack is offered.
 * Only chips we are sure of are listed (Qualcomm's QNN supported-SoC table); anything else is 0 on purpose.
 */
object HtpMap {
    /** Build.SOC_MODEL (Android 12+), e.g. "SM8750" (Npu.SOC strips dashes, so "SM8750AC" style suffixes may follow). */
    private val bySoc = linkedMapOf(
        "SM8350" to 68, // Snapdragon 888 / 888+
        "SM7325" to 68, // Snapdragon 778G / 778G+
        "SM8450" to 69, // Snapdragon 8 Gen 1
        "SM8475" to 69, // Snapdragon 8+ Gen 1
        "SM7475" to 69, // Snapdragon 7+ Gen 2
        "SM8550" to 73, // Snapdragon 8 Gen 2
        "SM8635" to 73, // Snapdragon 8s Gen 3
        "SM8650" to 75, // Snapdragon 8 Gen 3
        "SM8750" to 79, // Snapdragon 8 Elite (Galaxy S25 Ultra)
    )

    /** Android 11 and older have no SOC_MODEL: the board platform code name says the same (Build.BOARD / ro.board.platform). */
    private val byPlatform = mapOf(
        "lahaina" to 68, // SM8350
        "yupik" to 68,   // SM7325
        "taro" to 69,    // SM8450
        "cape" to 69,    // SM8475
        "kalama" to 73,  // SM8550
        "pineapple" to 75, // SM8650
        "sun" to 79,     // SM8750
    )

    /**
     * @param soc chip model (Build.SOC_MODEL or Npu.SOC), any case, dashes or suffixes allowed
     * @param platform board platform code name (Build.BOARD or ro.board.platform), used only when [soc] is unknown
     */
    fun htpOf(soc: String?, platform: String? = null): Int {
        val s = soc.orEmpty().uppercase().replace(Regex("[^A-Z0-9]"), "")
        bySoc.entries.firstOrNull { s.startsWith(it.key) }?.let { return it.value }
        return byPlatform[platform.orEmpty().trim().lowercase()] ?: 0
    }

    /** HTP versions that have an NPU pack (one pack per version). */
    val PACK_VERSIONS = listOf(68, 69, 73, 75, 79)
}
