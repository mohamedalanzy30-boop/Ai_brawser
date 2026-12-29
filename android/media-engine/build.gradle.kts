plugins { id("com.android.library") }

android {
    namespace = "com.aib.media"
    compileSdk = 37
    defaultConfig { minSdk = 26; consumerProguardFiles("consumer-rules.pro") }
    compileOptions { sourceCompatibility = JavaVersion.VERSION_21; targetCompatibility = JavaVersion.VERSION_21 }
}
kotlin { compilerOptions { jvmTarget.set(org.jetbrains.kotlin.gradle.dsl.JvmTarget.JVM_21) } }

dependencies {
    // a new version of either goes into Npu.RUNTIME too (NpuCacheTest), so compiled models are made again
    // neural super-resolution on the Snapdragon NPU (QNN execution provider, bundles the Qualcomm runtime)
    api("com.microsoft.onnxruntime:onnxruntime-android-qnn:1.29.0") // newest Android build of ONNX Runtime QNN
    // newest Qualcomm QNN runtime (NPU driver libraries); ONNX Runtime 1.29 itself only asks for 2.42
    api("com.qualcomm.qti:qnn-runtime:2.52.0")
    testImplementation("junit:junit:4.13.2")
}
