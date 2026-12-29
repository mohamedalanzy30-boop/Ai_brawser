import android.opengl.GLES20;
import org.robolectric.annotation.Implementation;
import org.robolectric.annotation.Implements;

/** The GPU's answers without a GPU: shaders compile and link, framebuffers are complete (engine-tests runs the shaders for real). */
@Implements(GLES20.class)
public class GlSaysYes {
  public static volatile boolean floatTargets = true;
  /** what waiting for the GPU takes, on the pipeline's clock: this long, and as long as the pixels drawn since it was last waited for */
  public static volatile long finishMs = 0, msPerMegapixel = 0;
  /** how often it was waited for, and the most work it was ever given in one go */
  public static final java.util.concurrent.atomic.AtomicInteger finishes = new java.util.concurrent.atomic.AtomicInteger();
  public static volatile long longestMs = 0;
  public static volatile double drawn = 0;
  private static double pixels = 0;
  @Implementation protected static void glViewport(int x, int y, int w, int h) { pixels = (double) w * h; }
  @Implementation protected static void glDrawArrays(int mode, int first, int count) { drawn += pixels; }
  @Implementation protected static void glFinish() {
    long ms = finishMs + Math.round(drawn / 1e6 * msPerMegapixel); drawn = 0; longestMs = Math.max(longestMs, ms);
    finishes.incrementAndGet(); android.os.SystemClock.setCurrentTimeMillis(android.os.SystemClock.uptimeMillis() + ms);
  }
  @Implementation protected static int glCreateShader(int type) { return 1; }
  @Implementation protected static int glCreateProgram() { return 1; }
  @Implementation protected static void glGetShaderiv(int s, int name, int[] v, int at) { v[at] = 1; }
  @Implementation protected static void glGetProgramiv(int p, int name, int[] v, int at) { v[at] = 1; }
  @Implementation protected static int glCheckFramebufferStatus(int t) { return floatTargets ? GLES20.GL_FRAMEBUFFER_COMPLETE : 0x8CDD; }
}
