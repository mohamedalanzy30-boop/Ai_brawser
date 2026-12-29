plugins { kotlin("jvm") version "2.5.0" }
repositories { maven("https://maven-central.storage-download.googleapis.com/maven2") }
val repo = System.getenv("REPO") ?: rootDir.parentFile.parentFile.absolutePath // repository root
val rv = "4.13"
val aa = "14-robolectric-10818077-i6"
// the app's sources plus the library modules they use (not media-engine: it needs ONNX Runtime);
// PlayerActivity and its FilmBuffer (Media3; tools/player-harness has them), the NPU self test, MediaGlue and the frame bridge probe (use media-engine / ONNX Runtime) are left out
// (stand-ins: stubs/com/aib/browser/PlayerStub.kt, MediaGlueStub.kt, FrameBridgeStub.kt); AibApp too (AibAppStub.kt: no freeze watchdog,
// whose real-time thread would report the paused test looper as a frozen screen)
val srcs = listOf("app", "shield", "data", "ui").map { "$repo/android/$it/src/main/java" } + "stubs"
val skip = listOf("**/PlayerActivity.kt", "**/FilmBuffer.kt", "**/SelfTest*.kt", "**/MediaGlue.kt", "**/FrameBridgeProbe.kt", "**/AibApp.kt")
sourceSets {
  main { java.srcDirs(srcs); java.exclude(skip); kotlin.srcDirs(srcs); kotlin.exclude(skip) }
}
dependencies {
  compileOnly("org.robolectric:android-all:14-robolectric-10818077")
  testImplementation("org.robolectric:robolectric:$rv") { exclude(group = "androidx.test"); exclude(group = "androidx.test.espresso") }
  testImplementation("junit:junit:4.13.2")
  testCompileOnly("org.robolectric:android-all:14-robolectric-10818077")
  testRuntimeOnly("org.robolectric:android-all-instrumented:$aa")
}
kotlin { compilerOptions { jvmTarget.set(org.jetbrains.kotlin.gradle.dsl.JvmTarget.JVM_21) } }
java { sourceCompatibility = JavaVersion.VERSION_21; targetCompatibility = JavaVersion.VERSION_21 }
// Robolectric looks for the Android framework jar in this folder (offline): copy it from the Gradle cache before the tests run
val copyAndroidAll = tasks.register<Copy>("copyAndroidAll") {
  from(configurations.testRuntimeClasspath.map { c -> c.filter { it.name.startsWith("android-all-instrumented") } })
  into(System.getenv("ROBOLECTRIC_JARS") ?: layout.buildDirectory.dir("android-all").get().asFile.absolutePath)
}
tasks.test {
  dependsOn(copyAndroidAll)
  systemProperty("robolectric.offline", "true")
  systemProperty("robolectric.resourcesMode", "legacy")
  systemProperty("robolectric.dependency.dir", System.getenv("ROBOLECTRIC_JARS") ?: layout.buildDirectory.dir("android-all").get().asFile.absolutePath)
  systemProperty("repo", repo)
  systemProperty("shots", System.getenv("SHOTS") ?: layout.buildDirectory.dir("shots").get().asFile.absolutePath)
  systemProperty("robolectric.graphicsMode", "NATIVE")
  maxHeapSize = "4g"
  testLogging { showStandardStreams = true; exceptionFormat = org.gradle.api.tasks.testing.logging.TestExceptionFormat.FULL }
  outputs.upToDateWhen { false }
}
