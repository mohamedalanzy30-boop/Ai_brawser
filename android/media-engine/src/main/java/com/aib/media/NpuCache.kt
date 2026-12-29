package com.aib.media

import java.security.MessageDigest

/**
 * Names of the compiled NPU copies (ONNX Runtime EP context models) the player keeps in filesDir: one per model, backend and chip.
 * Pure JVM (unit-tested); [NpuEnhancer] does the file work.
 */
object NpuCache {
    const val PREFIX = "sr_ctx_"

    /**
     * Start of every file name of one model: backend (Npu.Backend.tag), the model family when it is not x4v3 (SrPolicy.ModelFile.cacheFamily:
     * a ladder student and x4v3 of the same size and backend must not delete each other's copy as [stale] and compile again every film),
     * input size and chip (a compiled graph only runs on the chip it was compiled for).
     */
    fun tag(backend: String, w: Int, h: Int, soc: String, family: String = "") =
        "$PREFIX$backend${if (family.isEmpty()) "" else "-$family"}_${w}x${h}_${soc}_"

    /**
     * First 16 hex digits of the model's SHA-256. The name used to carry the byte size: a re-calibrated or re-trained quantized
     * model has exactly the same size, so an update kept loading the graph compiled from the old weights.
     */
    fun key(model: ByteArray): String = MessageDigest.getInstance("SHA-256").digest(model).take(8).joinToString("") { "%02x".format(it.toInt() and 255) }

    /** Free space a compiled copy is written with. On a full phone ONNX Runtime cannot write it and then refuses the model itself, so the
     *  neural path was gone until something was deleted; opened without a copy it only compiles again for the next film. */
    const val ROOM = 64L shl 20

    /** The compiled copy of [model] under [tag], made by [runtime]. */
    fun fileName(tag: String, model: ByteArray, runtime: String = Npu.RUNTIME) = "$tag${key(model)}_$runtime.onnx"

    /** A file of the same model, backend and chip other than [keep]: the compiled copy of an older model or runtime, or a .bin an older app version wrote. */
    fun stale(name: String, tag: String, keep: String) = name.startsWith(tag) && name != keep

    /**
     * Left by older app versions or another phone, removed when the player starts: copies compiled for another chip (restored from a
     * backup) or before the chip was in the name, those another ONNX Runtime or QNN made (every size, not only the one that plays), and the
     * separate .bin files ONNX Runtime wrote before the graph was embedded in the copy.
     */
    fun foreign(name: String, soc: String) = name.startsWith(PREFIX) && (!name.contains("_${soc}_") || !name.endsWith("_${Npu.RUNTIME}.onnx"))
}
