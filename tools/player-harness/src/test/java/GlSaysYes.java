import android.opengl.GLES20;
import org.robolectric.annotation.Implementation;
import org.robolectric.annotation.Implements;

/** The GPU's answers without a GPU: shaders compile and link, framebuffers are complete (engine-tests runs the shaders for real). */
@Implements(GLES20.class)
public class GlSaysYes {
  public static volatile boolean floatTargets = true;
  /** what waiting for the GPU takes, on the pipeline's clock, and how often it was waited for */
  public static volatile long finishMs = 0;
  public static final java.util.concurrent.atomic.AtomicInteger finishes = new java.util.concurrent.atomic.AtomicInteger();
  @Implementation protected static void glFinish() { finishes.incrementAndGet(); android.os.SystemClock.setCurrentTimeMillis(android.os.SystemClock.uptimeMillis() + finishMs); }
  @Implementation protected static int glCreateShader(int type) { return 1; }
  @Implementation protected static int glCreateProgram() { return 1; }
  @Implementation protected static void glGetShaderiv(int s, int name, int[] v, int at) { v[at] = 1; }
  @Implementation protected static void glGetProgramiv(int p, int name, int[] v, int at) { v[at] = 1; }
  @Implementation protected static int glCheckFramebufferStatus(int t) { return floatTargets ? GLES20.GL_FRAMEBUFFER_COMPLETE : 0x8CDD; }
}
