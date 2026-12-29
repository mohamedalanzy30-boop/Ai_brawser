import java.util.zip.ZipFile

// The native player for real, under Robolectric: PlayerActivity, MediaGlue and media-engine as the app has them, with the real Media3
// and ONNX Runtime's desktop build (the same Java classes; it has no Qualcomm NPU). ui-harness leaves these files out.
// Run: android/gradlew -p tools/player-harness test (SHOTS=<folder> for the pictures of the controls)
plugins { kotlin("jvm") version "2.5.0" }
repositories { maven("https://maven-central.storage-download.googleapis.com/maven2"); google() }
val repo: String = rootDir.parentFile.parentFile.absolutePath
val aa = "14-robolectric-10818077-i6"
/** the version the app itself uses, read from its build file */
fun used(file: String, module: String) = Regex(Regex.escape(module) + ":([0-9.]+)").find(File(repo, file).readText())!!.groupValues[1]
val media3 = used("android/app/build.gradle.kts", "androidx.media3:media3-exoplayer")
val ort = used("android/media-engine/build.gradle.kts", "com.microsoft.onnxruntime:onnxruntime-android-qnn")
val srcs = listOf("app", "shield", "data", "ui", "media-engine").map { "$repo/android/$it/src/main/java" } + "$repo/tools/ui-harness/stubs" + "stubs"
val skip = listOf("AibApp.kt", "FrameBridgeProbe.kt", "PlayerStub.kt", "MediaGlueStub.kt").map { "**/$it" }
/** BuildConfig comes from stubs/ here (MediaGlue reads the pack list too) */
val uiOnly = { f: FileTreeElement -> f.name == "BuildConfig.java" && "ui-harness" in f.file.path }
sourceSets { main { java.srcDirs(srcs); java.exclude(skip); java.exclude(uiOnly); kotlin.srcDirs(srcs); kotlin.exclude(skip); kotlin.exclude(uiOnly) } }

// Media3 is published as .aar files; a JVM build uses the classes.jar inside
val aars = configurations.create("aars") { isTransitive = false }
val aarOut = layout.buildDirectory.dir("aars")
val aarJars = tasks.register("aarJars") {
  val from = aars.incoming.files; val to = aarOut
  inputs.files(from); outputs.dir(to)
  doLast {
    to.get().asFile.listFiles()?.forEach { it.delete() }
    for (f in from) ZipFile(f).use { z -> z.getInputStream(z.getEntry("classes.jar")).use { i -> File(to.get().asFile, f.name + ".jar").outputStream().use { o -> i.copyTo(o) } } }
  }
}
dependencies {
  for (m in listOf("common", "container", "database", "datasource", "decoder", "extractor", "exoplayer", "exoplayer-hls", "exoplayer-dash")) aars("androidx.media3:media3-$m:$media3@aar")
  aars("androidx.annotation:annotation-experimental:1.3.1@aar")
  implementation(fileTree(aarOut) { include("*.jar"); builtBy(aarJars) })
  implementation("com.google.guava:guava:33.3.1-android") // what Media3 asks for
  implementation("androidx.annotation:annotation-jvm:1.9.1")
  implementation("com.microsoft.onnxruntime:onnxruntime:$ort")
  compileOnly("org.robolectric:android-all:14-robolectric-10818077")
  testImplementation("org.robolectric:robolectric:4.13") { exclude(group = "androidx.test"); exclude(group = "androidx.test.espresso") }
  testImplementation("junit:junit:4.13.2")
  testCompileOnly("org.robolectric:android-all:14-robolectric-10818077")
  testRuntimeOnly("org.robolectric:android-all-instrumented:$aa")
}
kotlin { compilerOptions { jvmTarget.set(org.jetbrains.kotlin.gradle.dsl.JvmTarget.JVM_21) } }
java { sourceCompatibility = JavaVersion.VERSION_21; targetCompatibility = JavaVersion.VERSION_21 }
// Robolectric looks for the Android framework jar in this folder (offline): copied from the Gradle cache before the tests run
val copyAndroidAll = tasks.register<Copy>("copyAndroidAll") {
  from(configurations.testRuntimeClasspath.map { c -> c.filter { it.name.startsWith("android-all-instrumented") } })
  into(layout.buildDirectory.dir("android-all"))
}
sourceSets { test { java.srcDir("$repo/tools/ui-harness/src/test/java") } } // (Robolectric without androidx.test)
tasks.test {
  dependsOn(copyAndroidAll)
  systemProperty("robolectric.offline", "true")
  systemProperty("robolectric.resourcesMode", "legacy")
  systemProperty("robolectric.dependency.dir", layout.buildDirectory.dir("android-all").get().asFile.absolutePath)
  systemProperty("repo", repo)
  systemProperty("shots", System.getenv("SHOTS") ?: layout.buildDirectory.dir("shots").get().asFile.absolutePath)
  systemProperty("robolectric.graphicsMode", "NATIVE")
  maxHeapSize = "3g"
  testLogging { showStandardStreams = true; exceptionFormat = org.gradle.api.tasks.testing.logging.TestExceptionFormat.FULL }
  outputs.upToDateWhen { false }
}
