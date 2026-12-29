import android.opengl.GLES20;
import org.robolectric.annotation.Implementation;
import org.robolectric.annotation.Implements;

/** The GPU's answers without a GPU: shaders compile and link, framebuffers are complete (engine-tests runs the shaders for real). */
@Implements(GLES20.class)
public class GlSaysYes {
  public static volatile boolean floatTargets = true;
  @Implementation protected static int glCreateShader(int type) { return 1; }
  @Implementation protected static int glCreateProgram() { return 1; }
  @Implementation protected static void glGetShaderiv(int s, int name, int[] v, int at) { v[at] = 1; }
  @Implementation protected static void glGetProgramiv(int p, int name, int[] v, int at) { v[at] = 1; }
  @Implementation protected static int glCheckFramebufferStatus(int t) { return floatTargets ? GLES20.GL_FRAMEBUFFER_COMPLETE : 0x8CDD; }
}
