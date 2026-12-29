import android.opengl.EGLDisplay;
import android.opengl.EGLSurface;
import java.util.concurrent.atomic.AtomicInteger;
import org.robolectric.annotation.Implementation;
import org.robolectric.annotation.Implements;
import org.robolectric.shadows.ShadowEGL14;

/** Counts the frames put on the screen (the GL calls themselves do nothing in Robolectric: engine-tests runs the shaders). */
@Implements(android.opengl.EGL14.class)
public class Screen extends ShadowEGL14 {
  public static final AtomicInteger swaps = new AtomicInteger();
  @Implementation protected static boolean eglSwapBuffers(EGLDisplay d, EGLSurface s) { swaps.incrementAndGet(); return true; }
}
