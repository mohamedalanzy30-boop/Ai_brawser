package com.zubair.npu

import ai.onnxruntime.OnnxTensor
import ai.onnxruntime.OrtEnvironment
import ai.onnxruntime.OrtSession
import java.nio.ByteBuffer
import java.nio.ByteOrder
import java.nio.FloatBuffer

/**
 * ————— جسرُ المعالج العصبي —————
 *
 * دماغ زبير كلُّه بايثون، وبايثون لا يرى Hexagon من نفسه: لا عجلة onnxruntime
 * لأندرويد، ومزوّد QNN لا يُستدعى إلا من هذه الطبقة. فهذا الملف هو **كلُّ** ما
 * يفصل الدماغ عن معالج الجوال العصبي، ولا منطق فيه غير ذلك.
 *
 * ولا يمرّ من هنا إلا البحث في الذاكرة: معنى واحد يُقارَن بآلاف الذكريات في
 * عملية واحدة. وما عداه — مصفوفات ٦٤×٦٤ — كلفةُ عبوره أكبر من كلفة حسابه،
 * فيبقى في بايثون. الزعم بغير ذلك زعم باطل.
 *
 * والصدق شرط: إن لم يُصرَّف الرسم على HTP فلا يُقال إنه صُرِّف. `available()`
 * تُجرّب فعلاً ولا تكتفي بوجود المكتبة، و`details()` تقول أين نُفِّذ.
 */
object HexagonRecall {

    /** مكتبة HTP في حزمة onnxruntime-android-qnn — وهي محرّك الـNPU في سناپدراجون. */
    private const val HTP_BACKEND = "libQnnHtp.so"

    private var environment: OrtEnvironment? = null
    private var session: OrtSession? = null
    private var rows: Int = 0
    private var dim: Int = 0
    private var lastBackend: String = "لم يُصرَّف بعد"

    /** حاجزٌ يُعاد استعماله: تخصيصُ عشرات الآلاف من الفاصلات في كل نبضة يُتلف الكومة. */
    private var keysBuffer: FloatBuffer? = null
    private var queryBuffer: FloatBuffer? = null

    private fun env(): OrtEnvironment {
        var current = environment
        if (current == null) {
            current = OrtEnvironment.getEnvironment()
            environment = current
        }
        return current
    }

    /**
     * صورُ إعداد HTP التي تُجرَّب بالترتيب. **قِيس على S25 Ultra (SM8750) أن الصورة الأولى القديمة**
     * (`htp_performance_mode=high_performance` وحدها) **تفشل في بناء الجهاز**:
     * `QNN SetupBackend failed … QNN_DEVICE_ERROR_INVALID_CONFIG` — ومع ذلك **تنجح `createSession`**
     * لأن ONNX Runtime تُسقط الرسمَ كلَّه إلى المعالج بصمت، فكان `available()` يقول «متاح» ثم يقول
     * `details()` «QNN/HTP» والحسابُ على المعالج. فتُجرَّب صورٌ، ويُقبَل أوّلُها **الذي يثبت** أن الرسم نُفِّذ
     * على مزوّد QNN (انظر `ranOnQnn`)، وإلا فغيرُ متاح.
     */
    private fun candidates(): List<Pair<String, Map<String, String>>> {
        val base = mapOf("backend_path" to HTP_BACKEND, "profiling_level" to "off")
        return listOf(
            "افتراضي" to base,
            "متوازن" to base + ("htp_performance_mode" to "balanced"),
            // SM8750 = soc_model 69، وبنية HTP رقم 79 (وحزمةُ QNN تحمل `libQnnHtpV79Skel.so`)
            "SM8750/v79" to base + mapOf("soc_model" to "69", "htp_arch" to "79"),
            "أداء عالٍ (الصورة القديمة)" to base + ("htp_performance_mode" to "high_performance"),
        )
    }

    private fun qnnOptions(config: Map<String, String>): OrtSession.SessionOptions {
        val options = OrtSession.SessionOptions()
        options.addQnn(config)
        return options
    }

    /** الصورةُ المقبولة بعد الفحص، وتُستعمَل في `prepare` */
    private var chosen: Map<String, String>? = null
    private var chosenName: String = ""
    private var probed: Boolean? = null

    /**
     * أنُفِّذ الرسمُ فعلاً على مزوّد QNN؟ تُقرأ **ملفّاتُ تحليل ONNX Runtime**: كل عقدةٍ تُسجَّل باسم المزوّد الذي
     * نفّذها، فإن لم يظهر `QNNExecutionProvider` فالحسابُ كلُّه جرى على المعالج مهما نجحت الجلسةُ وصحّ الناتج.
     * وصحّةُ الناتج **لا تدلّ على العتاد** (المعالجُ يُعطي الجوابَ نفسه) — وهذا ما كان الفحصُ القديم يكتفي به.
     */
    private fun ranOnQnn(profileFile: String): Boolean {
        val file = java.io.File(profileFile)
        return try {
            file.readText().contains("QNNExecutionProvider")
        } catch (_: Throwable) {
            false
        } finally {
            file.delete()
        }
    }

    private fun probeWith(name: String, config: Map<String, String>): Boolean {
        return try {
            val options = qnnOptions(config)
            val prefix = (System.getProperty("java.io.tmpdir") ?: ".") + "/qnn-probe"
            options.enableProfiling(prefix)
            val probe = env().createSession(probeModel(), options)
            val keys = FloatArray(PROBE_ROWS * PROBE_DIM)
            keys[0] = 1.0f
            val query = FloatArray(PROBE_DIM)
            query[0] = 1.0f
            val keysTensor = OnnxTensor.createTensor(
                env(), FloatBuffer.wrap(keys), longArrayOf(PROBE_ROWS.toLong(), PROBE_DIM.toLong())
            )
            val queryTensor = OnnxTensor.createTensor(
                env(), FloatBuffer.wrap(query), longArrayOf(PROBE_DIM.toLong(), 1L)
            )
            val out = probe.run(mapOf("keys" to keysTensor, "query" to queryTensor))
            val scores = (out[0].value as Array<*>)[0] as FloatArray
            val numericOk = kotlin.math.abs(scores[0] - 1.0f) < 1e-4f
            out.close()
            keysTensor.close()
            queryTensor.close()
            val onQnn = ranOnQnn(probe.endProfiling())
            probe.close()
            android.util.Log.i("zubair-npu", "صورة «$name»: الناتج ${if (numericOk) "صحيح" else "خطأ"}، على QNN: $onQnn")
            numericOk && onQnn
        } catch (error: Throwable) {
            android.util.Log.w("zubair-npu", "صورة «$name» رُفضت: ${error.message}")
            false
        }
    }

    /**
     * أمتاحٌ Hexagon على هذا الجهاز فعلاً؟
     *
     * ولا يكفي وجودُ المكتبة ولا صحّةُ الناتج: يجب أن يثبت أن **الرسم نُفِّذ على QNN** (`ranOnQnn`).
     * جهازٌ يحمل المكتبة ويُنجح الجلسة ثم يُسقط الحسابَ إلى المعالج يُعَدّ غيرَ متاح — لأن الأب يُقال له
     * «يفكّر على معالجه العصبي»، فيجب أن يكون قد فكّر عليه فعلاً.
     */
    @JvmStatic
    @Synchronized
    fun available(): Boolean {
        probed?.let { return it }
        var ok = false
        for ((name, config) in candidates()) {
            if (probeWith(name, config)) {
                chosen = config
                chosenName = name
                lastBackend = "QNN/HTP ($name)"
                ok = true
                break
            }
        }
        probed = ok
        return ok
    }
    /** ما نُفِّذ عليه فعلاً — يُعرَض للأب في التطبيق بلا تجميل. */
    @JvmStatic
    fun details(): String = "$lastBackend — الرسم مقاسٌ على $rows ذكرى ببُعد $dim"

    /**
     * يستلم رسمَ البحث من بايثون فيُصرّفه على HTP ويحتفظ بالجلسة.
     *
     * والرسم يأتي من بايثون لا يُبنى هنا: فيبقى تعريفُ البحث في مكانٍ واحد،
     * ويكون ما يُنفَّذ على الجوال هو ما يُنفَّذ على الحاسوب بعينه.
     */
    @JvmStatic
    @Synchronized
    fun prepare(model: ByteArray, rows: Int, dim: Int) {
        release()
        this.rows = rows
        this.dim = dim
        session = env().createSession(model, qnnOptions(chosen ?: candidates().first().second))
        keysBuffer = ByteBuffer.allocateDirect(rows * dim * 4)
            .order(ByteOrder.nativeOrder()).asFloatBuffer()
        queryBuffer = ByteBuffer.allocateDirect(dim * 4)
            .order(ByteOrder.nativeOrder()).asFloatBuffer()
        lastBackend = "QNN/HTP ($chosenName)"
    }

    /**
     * ينفّذ بحثاً واحداً.
     *
     * المدخل والخرج بايتات float32 بترتيب المضيف — لا مصفوفات كائنات: هذا
     * الشكل الوحيد الذي يعبر بين بايثون وjava بلا نسخٍ عنصراً عنصراً، والفرق
     * محسوس حين تكون الذكريات آلافاً.
     */
    @JvmStatic
    @Synchronized
    fun run(keysBytes: ByteArray, queryBytes: ByteArray): ByteArray {
        val current = session ?: throw IllegalStateException("لم يُصرَّف رسم البحث بعد")
        val keys = keysBuffer ?: throw IllegalStateException("لا حاجز مفاتيح")
        val query = queryBuffer ?: throw IllegalStateException("لا حاجز استفهام")

        keys.clear()
        keys.put(ByteBuffer.wrap(keysBytes).order(ByteOrder.LITTLE_ENDIAN).asFloatBuffer())
        keys.rewind()
        query.clear()
        query.put(ByteBuffer.wrap(queryBytes).order(ByteOrder.LITTLE_ENDIAN).asFloatBuffer())
        query.rewind()

        val keysTensor = OnnxTensor.createTensor(env(), keys, longArrayOf(rows.toLong(), dim.toLong()))
        val queryTensor = OnnxTensor.createTensor(env(), query, longArrayOf(dim.toLong(), 1L))
        try {
            current.run(mapOf("keys" to keysTensor, "query" to queryTensor)).use { result ->
                val tensor = result[0] as OnnxTensor
                val out = ByteBuffer.allocate(rows * 4).order(ByteOrder.LITTLE_ENDIAN)
                out.asFloatBuffer().put(tensor.floatBuffer)
                return out.array()
            }
        } finally {
            keysTensor.close()
            queryTensor.close()
        }
    }

    @JvmStatic
    @Synchronized
    fun release() {
        try {
            session?.close()
        } catch (_: Throwable) {
            // جلسةٌ ميتة أصلاً: لا شيء يُحرَّر
        }
        session = null
        keysBuffer = null
        queryBuffer = null
    }

    /* ————— رسمُ التجربة —————
     * نسخةٌ مصغّرة من رسم البحث نفسه، مكتوبةٌ بروتوبفاً كما يكتبها بايثون
     * تماماً. وهي هنا كي لا تعتمد `available()` على بايثون: الأب يجب أن يعرف
     * حال عتاده قبل أن يستيقظ الدماغ. */

    private const val PROBE_ROWS = 256
    private const val PROBE_DIM = 8

    private fun varint(value: Int): ByteArray {
        var n = value
        val out = ArrayList<Byte>()
        while (true) {
            val b = n and 0x7F
            n = n ushr 7
            out.add((b or if (n != 0) 0x80 else 0).toByte())
            if (n == 0) return out.toByteArray()
        }
    }

    private fun fieldBytes(field: Int, payload: ByteArray): ByteArray =
        varint(field shl 3 or 2) + varint(payload.size) + payload

    private fun fieldVarint(field: Int, value: Int): ByteArray =
        varint(field shl 3) + varint(value)

    private fun valueInfo(name: String, dims: IntArray): ByteArray {
        var shape = ByteArray(0)
        for (d in dims) shape += fieldBytes(1, fieldVarint(1, d))
        val tensor = fieldVarint(1, 1) + fieldBytes(2, shape)
        return fieldBytes(1, name.toByteArray()) + fieldBytes(2, fieldBytes(1, tensor))
    }

    private fun probeModel(): ByteArray {
        val node = fieldBytes(1, "keys".toByteArray()) +
            fieldBytes(1, "query".toByteArray()) +
            fieldBytes(2, "scores".toByteArray()) +
            fieldBytes(3, "recall".toByteArray()) +
            fieldBytes(4, "MatMul".toByteArray())
        val graph = fieldBytes(1, node) +
            fieldBytes(2, "zubair_recall".toByteArray()) +
            fieldBytes(11, valueInfo("keys", intArrayOf(PROBE_ROWS, PROBE_DIM))) +
            fieldBytes(11, valueInfo("query", intArrayOf(PROBE_DIM, 1))) +
            fieldBytes(12, valueInfo("scores", intArrayOf(PROBE_ROWS, 1)))
        return fieldVarint(1, 9) +
            fieldBytes(2, "zubair".toByteArray()) +
            fieldBytes(7, graph) +
            fieldBytes(8, fieldVarint(2, 17))
    }
}
