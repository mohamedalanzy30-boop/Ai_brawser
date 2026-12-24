package com.aib.browser

import android.animation.ValueAnimator
import android.annotation.TargetApi
import android.app.Activity
import android.graphics.Canvas
import android.graphics.LinearGradient
import android.graphics.Paint
import android.graphics.Rect
import android.graphics.RectF
import android.graphics.RenderEffect
import android.graphics.RenderNode
import android.graphics.RuntimeShader
import android.graphics.Shader
import android.os.Build
import android.view.Choreographer
import android.view.View
import android.view.ViewGroup
import android.widget.FrameLayout
import android.widget.LinearLayout
import kotlin.math.abs
import kotlin.math.max
import kotlin.math.min

/**
 * One drop of glass: a rounded box whose place, size and light run on springs (all in dp of the layer it lives in). Drops that
 * come close melt into each other (see [GlassShader]).
 */
class Drop {
    val x = Spring(); val y = Spring(); val w = Spring(); val h = Spring(); val r = Spring()
    /** how far its edge reaches for a neighbour (dp); it starts wide when the drops part and calms down */
    val melt = Spring(REST_MELT, 34f, 1f)
    /** the light of the AI running through it */
    val glow = Spring(0f, 60f, 1f)
    /** 1: light glass for dark ink (over a white page), 0: navy glass for white ink */
    val lite = Spring(0f, 90f, 1f)
    val press = Spring(0f, 420f, 0.45f)
    /** 0: clear, 1: dense enough for a list of text */
    var dense = 0f
    /** the view that is written on this drop, and the drop's own place when it rests */
    var view: View? = null
    val home = RectF()
    /** the neighbour it comes out of and goes back into */
    var from: Drop? = null
    var gone = false
    /** the owner takes it off the screen although its view is still laid out */
    var away = false
    /** corner radius at rest (null: a capsule), and how strong its writing is (a button that is off: 0.35) */
    var radius: Float? = null
    var ink = 1f
    /** dp of the view's height above and below that stay without glass (a low drop with a full-size target for the finger) */
    var slim = 0f
    internal val all = arrayOf(x, y, w, h, r, melt, glow, lite, press)

    fun put(box: RectF, radius: Float) { x.set(box.centerX()); y.set(box.centerY()); w.set(box.width()); h.set(box.height()); r.set(radius) }
    fun to(box: RectF, radius: Float, k: Float = 230f, zeta: Float = Spring.CALM) {
        x.t = box.centerX(); y.t = box.centerY(); w.t = box.width(); h.t = box.height(); r.t = radius
        for (s in arrayOf(x, y, w, h, r)) { s.k = k; s.zeta = zeta }
    }
    /** what it looks like now: a pressed drop swells, a small one stretches along its way. Into [o]: centre x, y, half width, half height, radius */
    internal fun shape(o: FloatArray) {
        val f = 1 + press.v * 0.09f
        val small = min(w.v, h.v) < 120f
        val sx = if (small) min(abs(x.s) / 3600f, 0.22f) else 0f
        val sy = if (small) min(abs(y.s) / 3600f, 0.22f) else 0f
        val ww = max(0f, w.v * f * (1 + sx - sy * 0.6f)); val hh = max(0f, h.v * f * (1 + sy - sx * 0.6f))
        o[0] = x.v; o[1] = y.v; o[2] = ww / 2; o[3] = hh / 2; o[4] = min(r.v * f, min(ww, hh) / 2)
    }
    companion object { const val REST_MELT = 7f; const val OPEN_MELT = 40f }
}

/**
 * Liquid glass as one picture: every drop is a rounded box in a single distance field, joined by a smooth minimum, so
 * neighbours pour into each other. Inside, the edge bends the page behind it like a thick lens (with a trace of colour split),
 * the tint grows with the brightness behind each pixel (white text stays readable over a white page, a dark page shows through
 * clearly), and the rim catches a light from the top left. Without a page behind it (`live` = 0) the same shape is drawn as
 * tinted glass; as a pane (`live` = -1: sheets, cards, round buttons) it has a tint of its own and no shadow around it.
 * Android 13 and later; the same shader runs in the PDF viewer.
 */
@TargetApi(33)
internal object GlassShader {
    const val MAX = 8
    /** dp around the drops that the shadow and the light reach */
    const val REACH = 40f

    const val AGSL = """
uniform shader bg;
uniform float2 org;
uniform float u;
uniform float live;
uniform int n;
uniform float4 P[8];
uniform float4 Q[8];
uniform float D[8];
uniform float4 own;
uniform float2 L;
uniform float T;

float3 box(float2 p, float2 b, float r) {
  float2 q = abs(p) - b + r;
  float2 o = max(q, float2(0.0));
  float len = length(o);
  float2 g = len > 0.0 ? o / len : (q.x > q.y ? float2(1.0, 0.0) : float2(0.0, 1.0));
  return float3(min(max(q.x, q.y), 0.0) + len - r, g * float2(p.x < 0.0 ? -1.0 : 1.0, p.y < 0.0 ? -1.0 : 1.0));
}
float3 melt(float3 a, float3 b, float k) {
  float h = max(k - abs(a.x - b.x), 0.0) / k;
  float w = a.x < b.x ? 0.5 * h : 1.0 - 0.5 * h;
  return float3(min(a.x, b.x) - h * h * k * 0.25, mix(a.yz, b.yz, w));
}
half4 main(float2 c) {
  float2 p = (c + org) / u;
  float3 m = float3(1000.0, 0.0, 0.0);
  float3 s = float3(1000.0, 0.0, 0.0);
  float sum = 0.0; float dens = 0.0; float glow = 0.0; float lite = 0.0;
  for (int i = 0; i < 8; i++) {
    if (i < n) {
      float3 e = box(p - P[i].xy, P[i].zw, Q[i].x);
      m = melt(m, e, Q[i].y);
      s = melt(s, box(p - P[i].xy - float2(0.0, 8.0), P[i].zw, Q[i].x), Q[i].y);
      float w = exp(-clamp(e.x, -34.0, 60.0) / 7.0);
      sum += w; dens += w * D[i]; glow += w * Q[i].z; lite += w * Q[i].w;
    }
  }
  float d = m.x;
  if (d > 40.0) { return half4(0.0); }
  dens /= sum; glow /= sum; lite /= sum;
  float3 rib = mix(float3(0.31, 0.76, 0.97), float3(0.63, 0.43, 0.98), 0.5 + 0.5 * sin(p.x * 0.017 + p.y * 0.012 - T * 1.6));
  float fade = smoothstep(40.0, 22.0, d);
  float shade = (mix(0.34, 0.17, lite) * exp(-max(s.x, 0.0) / 13.0) + 0.16 * exp(-max(d, 0.0) / 1.1)) * fade * step(-0.5, live);
  float halo = glow * exp(-max(d, 0.0) / 16.0) * 0.55 * fade;
  float4 o = float4(rib * halo * (1.0 - 0.5 * lite), shade + halo * 0.5 * lite);
  if (d < 1.0) {
    float2 g = m.yz / (length(m.yz) + 0.0001);
    float q = 1.0 - clamp(-d / 22.0, 0.0, 1.0);
    float f = dot(g, L);
    float4 v;
    float3 navy = float3(0.078, 0.106, 0.18);
    float3 base = mix(navy, float3(1.0), lite);
    if (live > 0.5) {
      float bend = 30.0 * pow(q, 2.4) * u;
      half4 r1 = bg.eval(c - g * bend * 1.09);
      half4 g1 = bg.eval(c - g * bend);
      half4 b1 = bg.eval(c - g * bend * 0.91);
      float3 b = float3(r1.r, g1.g, b1.b);
      float y = dot(b, float3(0.3, 0.59, 0.11));
      b = clamp(mix(float3(y), b, 1.35), 0.0, 1.0);
      float t = mix(mix(0.44, 0.78, smoothstep(0.15, 0.85, y)), mix(0.80, 0.44, y), lite);
      v = float4(mix(b, base, mix(t, max(t, 0.82), dens)), 1.0);
    } else {
      float a = mix(mix(0.78, 0.80, lite), 0.92, dens);
      v = live < -0.5 ? float4(own.rgb * own.a, own.a) : float4(base * a, a);
    }
    float hi = pow(max(f, 0.0), 2.0) + 0.6 * pow(max(-f, 0.0), 3.0);
    v.rgb *= 1.0 - exp(d / 5.0) * 0.16 * (1.0 - abs(f));
    float shine = clamp(exp(d / 1.25) * (0.16 + hi * 0.85) + exp(d / 7.0) * hi * 0.17, 0.0, 1.0);
    v = v * (1.0 - shine) + shine;
    float band = 0.5 + 0.5 * sin(p.x * 0.028 - p.y * 0.036 + T * 2.1);
    float run = clamp(glow * (0.08 + 0.2 * band) * mix(1.0, 0.7, lite) + glow * exp(d / 8.0) * 0.6, 0.0, 1.0);
    v = mix(v, float4(rib, 1.0), run);
    o = mix(o, v, smoothstep(0.7, -0.7, d * u));
  }
  return half4(o);
}
"""

    /** This Android draws the shader. One that refuses it gets the painted glass of Android 12 instead of a crash at the first
     *  frame. The CI emulator looks for the first line (emulator-selftest.sh). */
    val usable by lazy {
        Build.VERSION.SDK_INT >= 33 && try { Program(); android.util.Log.i("AIBGlass", "shader ready, API ${Build.VERSION.SDK_INT}"); true }
        catch (e: IllegalArgumentException) { android.util.Log.e("AIBGlass", "shader refused: ${e.message}"); false }
    }
    private val pane by lazy { Program() }
    private val panePaint = Paint()
    private val paneShape = FloatArray(5)
    /** one pane into [b] (px): its rounded box is [box] (px), [radius] px, tint [own]. Main thread. */
    fun pane(c: Canvas, b: Rect, box: RectF, radius: Float, own: Int, px: Float, glow: Float = 0f, time: Float = 0f) {
        paneShape[0] = box.centerX() / px; paneShape[1] = box.centerY() / px; paneShape[2] = box.width() / 2 / px; paneShape[3] = box.height() / 2 / px
        paneShape[4] = min(radius / px, min(paneShape[2], paneShape[3]))
        pane.set(0, paneShape, 0f, glow, 0f, 0f); pane.n = 1
        // one shader object for every pane: what it is set to is copied into the picture at the moment of drawing
        panePaint.shader = pane.ready(px, 0f, 0f, PANE, own, REST_X, REST_Y, time)
        c.drawRect(b, panePaint)
    }
    const val PANE = -1f; const val STILL = 0f; const val LIVE = 1f
    /** where the light comes from when nobody touches the glass */
    const val REST_X = -0.55f; const val REST_Y = -0.83f

    /** the uniforms of [AGSL]: set the bodies, then [ready]. */
    class Program {
        val shader = RuntimeShader(AGSL)
        private val none = LinearGradient(0f, 0f, 1f, 0f, 0, 0, Shader.TileMode.CLAMP)
        val p = FloatArray(MAX * 4); val q = FloatArray(MAX * 4); val d = FloatArray(MAX); var n = 0

        fun set(i: Int, o: FloatArray, melt: Float, glow: Float, lite: Float, dense: Float) {
            p[i * 4] = o[0]; p[i * 4 + 1] = o[1]; p[i * 4 + 2] = o[2]; p[i * 4 + 3] = o[3]
            q[i * 4] = o[4]; q[i * 4 + 1] = max(0.05f, melt); q[i * 4 + 2] = glow.coerceIn(0f, 1f); q[i * 4 + 3] = lite.coerceIn(0f, 1f)
            d[i] = dense
        }
        fun ready(px: Float, left: Float, top: Float, mode: Float, own: Int, lx: Float, ly: Float, time: Float) = shader.apply {
            val m = max(0.001f, kotlin.math.hypot(lx, ly))
            if (mode != LIVE) setInputShader("bg", none)
            setFloatUniform("org", left, top); setFloatUniform("u", px); setFloatUniform("live", mode); setIntUniform("n", n)
            setFloatUniform("P", p); setFloatUniform("Q", q); setFloatUniform("D", d)
            setFloatUniform("own", android.graphics.Color.red(own) / 255f, android.graphics.Color.green(own) / 255f, android.graphics.Color.blue(own) / 255f, android.graphics.Color.alpha(own) / 255f)
            setFloatUniform("L", lx / m, ly / m); setFloatUniform("T", time)
        }
    }
}

/**
 * The page under the glass. While [live] it is drawn into a layer of its own once, and both the screen and the [glass] above it
 * show that layer: the WebView itself is never drawn twice in a frame. Off, it is a plain frame that costs nothing. A film on
 * the page turns it off (the layer would be redrawn for every video frame); so do battery saver and Android 12 and older.
 */
class GlassStage(a: Activity) : FrameLayout(a) {
    var glass: GlassLayer? = null
    var live = false
        set(on) { val v = on && Build.VERSION.SDK_INT >= 33; if (field != v) { field = v; if (!v) node = null; invalidate(); glass?.invalidate() } }
    internal var node: RenderNode? = null
        private set

    override fun dispatchDraw(c: Canvas) {
        if (!live || Build.VERSION.SDK_INT < 33 || !c.isHardwareAccelerated || width == 0 || height == 0) { super.dispatchDraw(c); return }
        val n = node ?: RenderNode("aib-page").also { it.setUseCompositingLayer(true, null); node = it }
        n.setPosition(0, 0, width, height)
        val rec = n.beginRecording(width, height)
        try { super.dispatchDraw(rec) } finally { n.endRecording() }
        c.drawRenderNode(n)
    }
    override fun onDescendantInvalidated(child: View, target: View) { super.onDescendantInvalidated(child, target); if (live) glass?.pageChanged() }
}

/**
 * The glass itself: one see-through view over the page that draws all [drops] and carries the views written on them along. It
 * draws only while something moves (or the page under live glass changes). With Android's animations switched off everything
 * jumps to its place.
 */
class GlassLayer(private val a: Activity, private val stage: GlassStage? = null) : View(a) {
    val drops = ArrayList<Drop>()
    /** where the light comes from; it leans toward the finger */
    private val lightX = Spring(GlassShader.REST_X, 60f); private val lightY = Spring(GlassShader.REST_Y, 60f)
    private val px = a.resources.displayMetrics.density
    private val shape = FloatArray(5)
    private val box = Rect()
    private var program: Any? = null
    private var effectNode: RenderNode? = null
    private val paint = Paint()
    private val plain by lazy { Ui.GlassDrawable(px, Ui.GLASS, FloatArray(8), false) }
    private var last = 0L; private var time = 0f; private var running = false
    private val frame = Choreographer.FrameCallback { now -> running = false; tick(now) }
    /** called once, when everything has come to rest */
    private val atRest = ArrayList<() -> Unit>()

    init {
        importantForAccessibility = IMPORTANT_FOR_ACCESSIBILITY_NO; tag = TAG
        stage?.glass = this
    }

    /** [view] is written on a drop of its own: the drop follows its place in the layout and the view follows the drop on the way. */
    fun bind(view: View, from: Drop? = null, dense: Float = 0f): Drop = Drop().also { it.view = view; it.from = from; it.dense = dense; it.gone = true; drops.add(it) }

    /**
     * Reads the resting places from the layout (after every layout pass of the bar). A view that appeared comes out of its
     * neighbour, one that is gone goes back into it. [k]: how fast.
     */
    fun sync(k: Float = 230f) {
        for (d in drops.toList()) {
            val v = d.view ?: continue
            val shown = !d.away && v.visibility == VISIBLE && place(v, d.home)
            if (shown) d.home.inset(0f, d.slim)
            val r = min(d.home.width(), d.home.height()) / 2
            if (shown) {
                if (d.gone) {
                    d.gone = false
                    val f = d.from?.takeIf { !it.gone && it.w.v > 1f }
                    if (f != null) { d.put(inner(f), 12f); part(d); part(f) } else if (d.w.v < 1f || !moves()) d.put(d.home, r)
                }
                d.to(d.home, min(r, d.radius ?: r), k)
            } else if (!d.gone) { d.gone = true; d.from?.let { d.to(inner(it), 8f, k) } ?: d.put(RectF(d.x.v, d.y.v, d.x.v, d.y.v), 0f) }
        }
        wake()
    }
    /** a small box in the middle of [f]: where a drop waits before it comes out, and disappears into */
    private fun inner(f: Drop): RectF { val s = min(f.h.t, f.w.t) * 0.4f; return RectF(f.x.t - s / 2, f.y.t - s / 2, f.x.t + s / 2, f.y.t + s / 2) }
    private fun part(d: Drop) { d.melt.v = Drop.OPEN_MELT; d.melt.t = Drop.REST_MELT }

    /** the place of [v] in this layer (dp), as laid out: what the animations add does not count. False when it is not laid out. */
    fun place(v: View, o: RectF): Boolean {
        if (v.width == 0 || v.height == 0) return false
        var x = v.left.toFloat(); var y = v.top.toFloat()
        var p = v.parent
        while (p is ViewGroup && p !== parent) { x += p.left - p.scrollX; y += p.top - p.scrollY; p = p.parent }
        if (p !== parent) return false
        x -= left; y -= top
        o.set(x / px, y / px, (x + v.width) / px, (y + v.height) / px)
        return true
    }

    /** All drops melt together or part: wider edges for a moment, so they flow instead of touching. */
    fun flow() { for (d in drops) part(d) }
    /** the drop leans [dx] px after a finger that drags it, less and less; 0: back in its place */
    fun pull(d: Drop, dx: Float) { d.x.t = d.home.centerX() + dx / px * 0.3f; wake() }
    fun press(d: Drop, on: Boolean) {
        d.press.t = if (on) 1f else 0f
        if (width > 0) { lightX.t = if (on) (d.x.t * px / width - 0.5f) * 2 else GlassShader.REST_X; lightY.t = if (on) -0.6f else GlassShader.REST_Y }
        wake()
    }
    /** [v] presses its drop: the glass swells under the finger, the click still happens as usual */
    @android.annotation.SuppressLint("ClickableViewAccessibility")
    fun pressable(v: View, d: Drop) = v.setOnTouchListener { _, e ->
        when (e.actionMasked) { android.view.MotionEvent.ACTION_DOWN -> press(d, true); android.view.MotionEvent.ACTION_UP, android.view.MotionEvent.ACTION_CANCEL -> press(d, false) }
        false
    }
    /** a panel that has just closed comes back into its button: [d] starts as [box] (dp of this layer) and runs home */
    fun receive(d: Drop, box: RectF) {
        if (d.gone || !moves() || !isShown) return
        val r = d.r.t
        d.put(box, 32f); d.to(d.home, r, 200f, 0.8f); part(d); wake()
    }
    fun wake() { if (!running && isAttachedToWindow) { running = true; Choreographer.getInstance().postFrameCallback(frame) } }
    /** the drop at a point of the screen (px), or null */
    fun dropAt(sx: Float, sy: Float): Drop? {
        val at = IntArray(2).also { getLocationOnScreen(it) }
        val x = (sx - at[0]) / px; val y = (sy - at[1]) / px
        return drops.firstOrNull { !it.gone && it.home.contains(x, y) }
    }
    fun whenAtRest(run: () -> Unit) { atRest.add(run); wake() }
    /** the page below was drawn anew: so is what is seen through the glass */
    fun pageChanged() { if (visibility == VISIBLE && drops.any { !it.gone }) invalidate() }

    /** Android's animation switch («إزالة الصور المتحركة») */
    private fun moves() = ValueAnimator.areAnimatorsEnabled()

    private fun tick(now: Long) {
        val dt = if (last == 0L) 1 / 60f else min((now - last) / 1e9f, 0.05f)
        last = now; time += dt
        var moving = false
        val calm = !moves()
        for (d in drops) for (s in d.all) { if (calm) s.set(s.t) else if (s.step(dt)) moving = true }
        for (s in arrayOf(lightX, lightY)) { if (calm) s.set(s.t) else if (s.step(dt)) moving = true }
        for (d in drops) follow(d)
        invalidate()
        if (moving || (!calm && drops.any { it.glow.v > 0.02f })) wake()
        else { last = 0L; if (atRest.isNotEmpty()) { val runs = atRest.toList(); atRest.clear(); runs.forEach { it() } } }
    }
    /** what is written on the drop goes where the drop is; it fades while the drop is still too small for it */
    private fun follow(d: Drop) {
        val v = d.view ?: return
        if (d.home.isEmpty) return
        d.shape(shape)
        val z = min(shape[2] * 2 / d.home.width(), shape[3] * 2 / d.home.height())
        v.translationX = (shape[0] - d.home.centerX()) * px; v.translationY = (shape[1] - d.home.centerY()) * px
        val s = z.coerceIn(0.2f, 1.12f).let { if (abs(it - 1f) < 0.004f) 1f else it }
        v.scaleX = s; v.scaleY = s
        // ... and while it is still much larger: the drop on its way to another size shows neither writing
        val big = max(shape[2] * 2 / d.home.width(), shape[3] * 2 / d.home.height())
        v.alpha = ((z - 0.5f) / 0.38f).coerceIn(0f, 1f) * ((1.38f - big) / 0.18f).coerceIn(0f, 1f) * d.ink
    }

    override fun onDetachedFromWindow() { super.onDetachedFromWindow(); running = false; last = 0L; Choreographer.getInstance().removeFrameCallback(frame) }

    override fun onDraw(c: Canvas) {
        box.setEmpty()
        val reach = GlassShader.REACH
        var n = 0
        for (d in drops) {
            d.shape(shape)
            if (shape[2] < 1.5f || shape[3] < 1.5f || n == GlassShader.MAX || (d.gone && d.x.still && d.y.still && d.w.still)) continue
            box.union(((shape[0] - shape[2] - reach) * px).toInt(), ((shape[1] - shape[3] - reach) * px).toInt(), ((shape[0] + shape[2] + reach) * px).toInt(), ((shape[1] + shape[3] + reach) * px).toInt())
            if (Build.VERSION.SDK_INT >= 33 && GlassShader.usable && c.isHardwareAccelerated) (program ?: GlassShader.Program().also { program = it }).let { (it as GlassShader.Program).set(n, shape, d.melt.v, d.glow.v, d.lite.v, d.dense) }
            else drawPlain(c, d)
            n++
        }
        if (n == 0 || Build.VERSION.SDK_INT < 33 || !GlassShader.usable || !c.isHardwareAccelerated || !box.intersect(0, 0, width, height)) return
        val g = program as GlassShader.Program; g.n = n
        val page = stage?.takeIf { it.live }?.node
        if (page == null) { paint.shader = g.ready(px, 0f, 0f, GlassShader.STILL, 0, lightX.v, lightY.v, time); c.drawRect(box, paint); return }
        val e = effectNode ?: RenderNode("aib-glass").also { effectNode = it }
        e.setPosition(box)
        val rec = e.beginRecording(box.width(), box.height())
        try { rec.translate(-box.left.toFloat() + stage.left - left, -box.top.toFloat() + stage.top - top); rec.drawRenderNode(page) } finally { e.endRecording() }
        val glass = RenderEffect.createRuntimeShaderEffect(g.ready(px, box.left.toFloat(), box.top.toFloat(), GlassShader.LIVE, 0, lightX.v, lightY.v, time), "bg")
        e.setRenderEffect(RenderEffect.createChainEffect(glass, RenderEffect.createBlurEffect(BLUR * px, BLUR * px, Shader.TileMode.CLAMP)))
        c.drawRenderNode(e)
    }
    /** Android 12 and older: every drop as the painted glass the app had, with the new motion */
    private fun drawPlain(c: Canvas, d: Drop) {
        plain.shape(((shape[0] - shape[2]) * px).toInt(), ((shape[1] - shape[3]) * px).toInt(), ((shape[0] + shape[2]) * px).toInt(), ((shape[1] + shape[3]) * px).toInt(), shape[4] * px)
        plain.tint(if (d.lite.v > 0.5f) 0xE0FFFFFF.toInt() else if (d.dense > 0.5f) Ui.SHEET else Ui.GLASS)
        plain.draw(c)
    }

    companion object {
        const val TAG = "aib-glass"
        /** dp: enough to calm the page behind the words on the glass */
        private const val BLUR = 7f
        /** the layer of the window [v] is in, if it has one */
        fun of(v: View): GlassLayer? = v.rootView.findViewWithTag(TAG)
    }
}

/**
 * A sheet: its content on one pane of glass that pours out of the place that was touched and grows until it fills the sheet;
 * when the sheet closes, the pane runs back into that button in the window below ([GlassLayer.receive]). Only the pane moves
 * on springs; the content comes in once there is room for it.
 */
internal class Pour(private val a: Activity, tint: Int, private val corner: Float) : LinearLayout(a) {
    private val px = a.resources.displayMetrics.density
    private val drop = Drop()
    private val glass = Ui.GlassDrawable(px, tint, FloatArray(8) { corner }, a.resources.configuration.layoutDirection == LAYOUT_DIRECTION_RTL)
    private val shape = FloatArray(5); private val clip = android.graphics.Path(); private val at = IntArray(2)
    private var begun = false; private var moving = false; private var last = 0L
    /** the drop of the window below this sheet came out of */
    private var source: Drop? = null
    private val step = Runnable { step() }

    init { orientation = VERTICAL; setWillNotDraw(false) }

    override fun dispatchTouchEvent(e: android.view.MotionEvent): Boolean { Ui.touched(e); return super.dispatchTouchEvent(e) }
    override fun onLayout(changed: Boolean, l: Int, t: Int, r: Int, b: Int) {
        super.onLayout(changed, l, t, r, b)
        if (width == 0 || height == 0) return
        val full = RectF(0f, 0f, width / px, height / px)
        if (!begun) {
            begun = true
            if (!isHardwareAccelerated || !ValueAnimator.areAnimatorsEnabled()) return
            getLocationOnScreen(at)
            val p = Ui.lastTouch()
            source = p?.let { GlassLayer.of(a.window.decorView)?.dropAt(it.x, it.y) }
            // from under the finger; a place outside the sheet: from the nearest point of its edge
            val x = (((p?.x ?: (at[0] + width / 2f)) - at[0]) / px).coerceIn(26f, max(26f, full.right - 26f))
            val y = (((p?.y ?: (at[1] + height.toFloat())) - at[1]) / px).coerceIn(26f, max(26f, full.bottom - 26f))
            drop.put(RectF(x - 26, y - 26, x + 26, y + 26), 26f); moving = true; last = 0L
            postOnAnimation(step)
        }
        if (moving) drop.to(full, corner / px, 190f, 0.8f) // (also when the content changes its height on the way)
    }
    private fun step() {
        val now = android.view.animation.AnimationUtils.currentAnimationTimeMillis()
        val dt = if (last == 0L) 1 / 60f else min((now - last) / 1000f, 0.05f); last = now
        moving = false
        for (s in drop.all) if (s.step(dt)) moving = true
        drop.shape(shape)
        val room = if (moving) ((min(shape[2] * 2 * px / width, shape[3] * 2 * px / height) - 0.5f) / 0.4f).coerceIn(0f, 1f) else 1f
        for (i in 0 until childCount) getChildAt(i).let { it.alpha = room; it.translationY = (1 - room) * 26 * px }
        invalidate()
        if (moving) postOnAnimation(step)
    }
    override fun onDraw(c: Canvas) {
        if (moving) { drop.shape(shape); glass.shape(((shape[0] - shape[2]) * px).toInt(), ((shape[1] - shape[3]) * px).toInt(), ((shape[0] + shape[2]) * px).toInt(), ((shape[1] + shape[3]) * px).toInt(), shape[4] * px) }
        else glass.shape(0, 0, width, height, corner)
        glass.draw(c)
    }
    override fun dispatchDraw(c: Canvas) {
        if (moving) { clip.rewind(); glass.bounds.let { clip.addRoundRect(it.left.toFloat(), it.top.toFloat(), it.right.toFloat(), it.bottom.toFloat(), shape[4] * px, shape[4] * px, android.graphics.Path.Direction.CW) }; c.clipPath(clip) }
        super.dispatchDraw(c)
    }
    override fun onDetachedFromWindow() {
        val s = source
        val below = if (s == null) null else a.window.peekDecorView()?.let { GlassLayer.of(it) }
        if (s != null && below != null) {
            getLocationOnScreen(at); val o = IntArray(2).also { below.getLocationOnScreen(it) }
            below.receive(s, RectF((at[0] - o[0]) / px, (at[1] - o[1]) / px, (at[0] - o[0] + width) / px, (at[1] - o[1] + height) / px))
        }
        super.onDetachedFromWindow()
    }
}
