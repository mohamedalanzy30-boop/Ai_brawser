package com.zubair.embed

import ai.onnxruntime.OnnxTensor
import ai.onnxruntime.OrtEnvironment
import ai.onnxruntime.OrtSession
import android.content.Context
import java.io.BufferedReader
import java.io.InputStreamReader
import java.nio.ByteBuffer
import java.nio.ByteOrder
import kotlin.math.sqrt
import kotlin.text.Charsets.UTF_8

/**
 * ————— جسرُ التضمين الدلاليّ —————
 *
 * فهمُ زبير للسؤال كان مطابقةً حرفيةً بحتة: «الذكاء الاصطناعي» و«ذكاء اصطناعي»
 * لفظان مختلفان عنده رغم أنهما مفهومٌ واحد. هذا الجسر يُخرج **متجه معنى** حقيقياً
 * (تضمينَ جملة، ٧٦٨ بُعداً) من نموذجٍ صغيرٍ مدرَّب مسبقاً — لا لاستبدال دماغه
 * المكتوب بيدنا، بل ليقارَن به بعد أن يفشل مطابقُه الدقيق وتعميمُه الإملائي،
 * تماماً كما تُقارَن ذكرياتُ الحُصين عبر NPU في `HexagonRecall`. انظر
 * `zubair/brain/core/embed.py`.
 *
 * والنموذج (`assets/embed/model.onnx`، مكمَّمٌ int8) يُنفَّذ عبر
 * `onnxruntime-android-qnn` — نفسُ المكتبة التي يستعملها `HexagonRecall`، لا
 * تبعيةٌ جديدة. وخلافاً لبحث الذاكرة، هذه شبكةٌ محوِّلة كاملة (Transformer) لا
 * ضربَ مصفوفاتٍ واحد. **وتُنفَّذ على المعالج العادي بخيطين** (`USE_HTP = false`): رسمُها
 * مكمَّمٌ ديناميكياً بأشكالٍ ديناميكية، وهذا لا يصرّفه HTP — انظر تعليق `USE_HTP`. و`details()`
 * يقول أين نُفِّذ بلا تجميل: ما ليس NPU لا يُسمَّى NPU.
 *
 * والمجزّئ (WordPiece) مكتوبٌ هنا يدوياً من `vocab.txt` — بلا مكتبة Tokenizers
 * أصلاً، فلا تبعيةٌ أصليةٌ ثانية. طابَقَ هذا التنفيذُ مُجزّئ HuggingFace حرفاً
 * بحرف على عيّنةٍ عربية حقيقية قبل نقله إلى هنا (`scripts/wordpiece_ref.py`
 * على الحاسوب) — خوارزميةٌ واحدة موصوفة، لا اختراع.
 */
object TextEmbedder {

    private const val ASSET_MODEL = "embed/model.onnx"
    private const val ASSET_VOCAB = "embed/vocab.txt"
    private const val HTP_BACKEND = "libQnnHtp.so"

    /** أقصى عدد رموزٍ يدخل النموذج، بما فيها [CLS] و[SEP]. أسئلةُ الأب قصيرة. */
    private const val MAX_SEQ_LEN = 64
    private const val EMBED_DIM = 768

    private const val CLS = "[CLS]"
    private const val SEP = "[SEP]"
    private const val UNK = "[UNK]"
    private const val MAX_CHARS_PER_WORD = 100

    private var appContext: Context? = null
    private var environment: OrtEnvironment? = null
    private var session: OrtSession? = null
    private var vocab: Map<String, Int>? = null
    private var backend: String = "لم يُهيَّأ بعد"

    /** يُستدعى من `Brain.boot` عند الإقلاع (النشاطُ أو `LifeService`) — بنفس نمط `LifeNotice.init`. */
    @JvmStatic
    fun init(context: Context) {
        appContext = context.applicationContext
    }

    private fun env(): OrtEnvironment {
        var current = environment
        if (current == null) {
            current = OrtEnvironment.getEnvironment()
            environment = current
        }
        return current
    }

    /**
     * أيُجرَّب HTP لهذا النموذج؟ **لا** — وهذا قياسٌ لا تفضيل: رسمُ النموذج الشاحن (`assets/embed/model.onnx`)
     * يحوي ٤٨ `DynamicQuantizeLinear` و٤٨ `MatMulInteger` بأشكالٍ ديناميكية (`batch_size`،
     * `sequence_length`)، وهذه لا يصرّفها HTP: مزوّد QNN يطلب رسماً **مكمَّماً ساكناً (QDQ) بأشكالٍ ثابتة**.
     * وبقي `createSession(..., qnnOptions())` **ينجح** مع ذلك (تسقط العقدُ غير المدعومة إلى المعالج بصمت)،
     * فكان `details()` يقول «QNN/HTP» والنموذجُ يجري على المعالج — وهذا الادّعاءُ الباطل بعينه الذي لا يجوز.
     * ودفعنا معه كلفةَ بناء سياق HTP (مكتبة التحضير وحدها ٨٤ ميغابايت) في كل إقلاع بلا مقابل.
     *
     * فيبقى `false` حتى يُبنى نموذجٌ ساكنُ QDQ بأشكالٍ ثابتةٍ ويُقاس على الجهاز أنه صُرِّف على HTP فعلاً
     * وأنه أدقّ من عتبة `SEMANTIC_THRESHOLD` (انظر `zubair/tools/embed_model.py`).
     */
    private const val USE_HTP = false

    /**
     * خيوطُ المعالج للتضمين. قِيس على الحاسوب لجملةٍ من ١٧ رمزاً: خيط ٢٤٫٩ms، اثنان ١٣٫٦، أربعة ١٢٫٢، ثمانية
     * ٨٫٣ — أي أن كلَّ خيطٍ بعد الثاني يشتري أقلَّ من ٢٠٪ من الزمن ويدفع طاقةَ نواةٍ كاملة (٨ خيوط = ٦٦
     * نواة-ms مقابل ٢٧ لخيطين). والتضمينُ ليس على مسار تفاعلٍ حرج (جملةٌ في نبضة)، فخيطان.
     */
    private const val CPU_THREADS = 2

    private fun cpuOptions(): OrtSession.SessionOptions {
        val options = OrtSession.SessionOptions()
        options.setIntraOpNumThreads(CPU_THREADS)
        options.setInterOpNumThreads(1)
        // بلا دورانٍ في الانتظار: خيوط ORT تدور افتراضياً بين العمليات فتُبقي النواة مشغولةً بلا عمل
        options.addConfigEntry("session.intra_op.allow_spinning", "0")
        return options
    }

    private fun qnnOptions(): OrtSession.SessionOptions {
        val options = OrtSession.SessionOptions()
        options.addQnn(
            mapOf(
                "backend_path" to HTP_BACKEND,
                // متوازنٌ لا أداءٌ عالٍ: تضمينٌ يجري عند موضوعٍ مجهول لا في كل نبضة
                "htp_performance_mode" to "balanced",
                "profiling_level" to "off",
            )
        )
        return options
    }

    /**
     * نسخةُ النموذج على القرص، تُنسَخ من الأصول **مرّةً لكل تثبيت** وبتدفّقٍ (لا تُحمَّل في الذاكرة).
     * وفي `noBackupFilesDir` لا `filesDir`: ١٣٥ ميغابايت لا يجوز أن تدخل النسخَ السحابي للتطبيق. وعلامةُ
     * التثبيت (`lastUpdateTime`) تُعيد النسخَ إن تغيّر الأصلُ بتحديثٍ للتطبيق.
     */
    private fun modelFile(context: Context): java.io.File {
        val dir = java.io.File(context.noBackupFilesDir, "embed").apply { mkdirs() }
        val target = java.io.File(dir, "model.onnx")
        val stamp = java.io.File(dir, "model.stamp")
        val installed = context.packageManager.getPackageInfo(context.packageName, 0).lastUpdateTime.toString()
        if (target.isFile && target.length() > 0 && stamp.isFile && stamp.readText() == installed) return target

        val temp = java.io.File(dir, "model.onnx.tmp")
        context.assets.open(ASSET_MODEL).use { input ->
            temp.outputStream().use { output -> input.copyTo(output, 1 shl 16) }
        }
        check(temp.length() > 0) { "نسخةٌ فارغةٌ من النموذج" }
        target.delete()
        check(temp.renameTo(target)) { "تعذّر تسمية نسخة النموذج" }
        stamp.writeText(installed)
        android.util.Log.i("zubair-embed", "نُسخ النموذج إلى ${target.absolutePath} (${target.length()} بايتاً)")
        return target
    }
    private fun loadVocab(context: Context): Map<String, Int> {
        val out = LinkedHashMap<String, Int>()
        context.assets.open(ASSET_VOCAB).use { stream ->
            BufferedReader(InputStreamReader(stream, UTF_8)).use { reader ->
                var line = reader.readLine()
                var i = 0
                while (line != null) {
                    out[line] = i
                    i += 1
                    line = reader.readLine()
                }
            }
        }
        return out
    }

    /**
     * أمتاحٌ التضمين على هذا الجهاز فعلاً؟ يُهيّئ الجلسة إن لم تكن مهيَّأة —
     * QNN أولاً، والمعالج العادي إن فشلت، ولا يُقال متاحاً إلا بعد نجاح فعليّ.
     */
    @JvmStatic
    @Synchronized
    fun available(): Boolean {
        if (session != null) return true
        val context = appContext ?: return false
        return try {
            val v = vocab ?: loadVocab(context).also { vocab = it }
            check(v.containsKey(CLS) && v.containsKey(SEP) && v.containsKey(UNK)) {
                "مفرداتٌ ناقصة"
            }
            // النموذجُ **ملفٌّ لا مصفوفةُ بايتات**: كان `readBytes()` يضع ١٣٥ ميغابايت في كومة JVM (سقفها ٢٥٦ ميغابايت
            // في هذا الجهاز) بنسختين عابرتين — وقِيس على S25 أنه يُسقط التهيئة كلَّها:
            // `OutOfMemoryError: Failed to allocate a 135111032 byte allocation … growth limit 268435456`. فلا تضمينَ دلاليّ
            // كان يعمل هناك أصلاً. وبمسار ملفٍّ يقرؤه ONNX Runtime بنفسه في الذاكرة الأصلية، خارج الكومة.
            val modelPath = modelFile(context).absolutePath
            session = if (USE_HTP) {
                try {
                    env().createSession(modelPath, qnnOptions()).also {
                        backend = "QNN/HTP (النجاحُ في إنشاء الجلسة لا يعني أن كلَّ العمليات على HTP)"
                        android.util.Log.i("zubair-embed", "تهيّأ على QNN/HTP")
                    }
                } catch (error: Throwable) {
                    android.util.Log.w("zubair-embed", "رفض QNN الرسم: ${error.message} — يُجرَّب المعالج العادي")
                    env().createSession(modelPath, cpuOptions()).also {
                        backend = "المعالج العادي، $CPU_THREADS خيطين (QNN رفض هذا الرسم)"
                    }
                }
            } else {
                env().createSession(modelPath, cpuOptions()).also {
                    backend = "المعالج العادي، $CPU_THREADS خيطين (النموذج int8 ديناميكي لا يصلح لـHTP)"
                    android.util.Log.i("zubair-embed", "تهيّأ على المعالج العادي بـ$CPU_THREADS خيطين")
                }
            }
            true
        } catch (error: Throwable) {
            android.util.Log.e("zubair-embed", "تعذّرت التهيئة كلياً", error)
            false
        }
    }

    @JvmStatic
    fun details(): String = "$backend — تضمينٌ بـ$EMBED_DIM بُعداً، مجزَّأٌ يدوياً (WordPiece)"

    /**
     * يُعيد متجه معنى الجملة: ٧٦٨ عدداً عشرياً بترتيب المضيف (float32 LE)،
     * بعد تجميعٍ متوسّطٍ على الرموز وتسويةٍ إقليدية — كما فعل القياس على
     * الحاسوب حرفاً بحرف قبل اختيار هذا النموذج.
     */
    @JvmStatic
    @Synchronized
    fun embed(text: String): ByteArray {
        if (!available()) throw IllegalStateException("التضمين غير متاح على هذا الجهاز")
        val current = session ?: throw IllegalStateException("لا جلسة")
        val v = vocab ?: throw IllegalStateException("لا مفردات")

        val ids = encode(text, v)
        val idsTensor = OnnxTensor.createTensor(
            env(), java.nio.LongBuffer.wrap(ids), longArrayOf(1L, ids.size.toLong())
        )
        val mask = LongArray(ids.size) { 1L }
        val maskTensor = OnnxTensor.createTensor(
            env(), java.nio.LongBuffer.wrap(mask), longArrayOf(1L, mask.size.toLong())
        )
        try {
            current.run(mapOf("input_ids" to idsTensor, "attention_mask" to maskTensor)).use { result ->
                val tensor = result[0] as OnnxTensor
                // الشكل (١، طول، ٧٦٨) — متوسّطٌ على بُعد الطول، ثم تسويةٌ إقليدية
                @Suppress("UNCHECKED_CAST")
                val hidden = tensor.value as Array<Array<FloatArray>>
                val pooled = FloatArray(EMBED_DIM)
                for (row in hidden[0]) {
                    for (d in 0 until EMBED_DIM) pooled[d] += row[d]
                }
                val count = hidden[0].size.toFloat()
                for (d in 0 until EMBED_DIM) pooled[d] /= count
                var norm = 0f
                for (d in 0 until EMBED_DIM) norm += pooled[d] * pooled[d]
                norm = sqrt(norm).coerceAtLeast(1e-9f)
                for (d in 0 until EMBED_DIM) pooled[d] /= norm

                val out = ByteBuffer.allocate(EMBED_DIM * 4).order(ByteOrder.LITTLE_ENDIAN)
                out.asFloatBuffer().put(pooled)
                return out.array()
            }
        } finally {
            idsTensor.close()
            maskTensor.close()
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
    }

    // ————— WordPiece: منقولٌ حرفياً عن المرجع المقيس بايثون —————
    // (`BasicTokenizer` + `WordpieceTokenizer` في مُجزّئ BERT الأصلي، بلا
    // تخفيف حروفٍ ولا نزع تشكيل — النموذج "cased")

    private fun encode(text: String, v: Map<String, Int>): LongArray {
        val tokens = mutableListOf(CLS)
        tokens.addAll(tokenize(text, v).take(MAX_SEQ_LEN - 2))
        tokens.add(SEP)
        return LongArray(tokens.size) { i -> (v[tokens[i]] ?: v.getValue(UNK)).toLong() }
    }

    private fun tokenize(text: String, v: Map<String, Int>): List<String> {
        val out = mutableListOf<String>()
        for (token in basicTokenize(text)) out.addAll(wordpieceTokenize(token, v))
        return out
    }

    private fun isWhitespace(ch: Char): Boolean {
        if (ch == ' ' || ch == '\t' || ch == '\n' || ch == '\r') return true
        return Character.getType(ch) == Character.SPACE_SEPARATOR.toInt()
    }

    private fun isControl(ch: Char): Boolean {
        if (ch == '\t' || ch == '\n' || ch == '\r') return false
        val type = Character.getType(ch)
        return type == Character.CONTROL.toInt() || type == Character.FORMAT.toInt()
    }

    private fun isPunctuation(ch: Char): Boolean {
        val cp = ch.code
        if ((cp in 33..47) || (cp in 58..64) || (cp in 91..96) || (cp in 123..126)) return true
        val type = Character.getType(ch)
        return type == Character.CONNECTOR_PUNCTUATION.toInt() ||
            type == Character.DASH_PUNCTUATION.toInt() ||
            type == Character.START_PUNCTUATION.toInt() ||
            type == Character.END_PUNCTUATION.toInt() ||
            type == Character.INITIAL_QUOTE_PUNCTUATION.toInt() ||
            type == Character.FINAL_QUOTE_PUNCTUATION.toInt() ||
            type == Character.OTHER_PUNCTUATION.toInt()
    }

    private fun cleanText(text: String): String {
        val out = StringBuilder(text.length)
        for (ch in text) {
            val cp = ch.code
            if (cp == 0 || cp == 0xFFFD || isControl(ch)) continue
            out.append(if (isWhitespace(ch)) ' ' else ch)
        }
        return out.toString()
    }

    private fun splitOnPunc(token: String): List<String> {
        val out = mutableListOf<StringBuilder>()
        var startNewWord = true
        for (ch in token) {
            if (isPunctuation(ch)) {
                out.add(StringBuilder().append(ch))
                startNewWord = true
            } else {
                if (startNewWord) out.add(StringBuilder())
                startNewWord = false
                out.last().append(ch)
            }
        }
        return out.map { it.toString() }
    }

    private fun basicTokenize(text: String): List<String> {
        val cleaned = cleanText(text)
        val out = mutableListOf<String>()
        for (token in cleaned.trim().split(Regex("\\s+")).filter { it.isNotEmpty() }) {
            out.addAll(splitOnPunc(token))
        }
        return out
    }

    private fun wordpieceTokenize(token: String, v: Map<String, Int>): List<String> {
        if (token.length > MAX_CHARS_PER_WORD) return listOf(UNK)
        val out = mutableListOf<String>()
        var start = 0
        while (start < token.length) {
            var end = token.length
            var current: String? = null
            while (start < end) {
                var sub = token.substring(start, end)
                if (start > 0) sub = "##$sub"
                if (v.containsKey(sub)) {
                    current = sub
                    break
                }
                end -= 1
            }
            if (current == null) return listOf(UNK)
            out.add(current)
            start = end
        }
        return out
    }
}
