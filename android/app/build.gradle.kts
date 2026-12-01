plugins {
    id("com.android.application") // AGP 9: Kotlin support is built in, no separate Kotlin plugin
}

dependencies {
    implementation("androidx.webkit:webkit:1.18.0")
    implementation("androidx.swiperefreshlayout:swiperefreshlayout:1.2.0") // pull down to refresh
    // native player: hardware decoding + HLS
    implementation("androidx.media3:media3-exoplayer:1.11.1")
    implementation("androidx.media3:media3-exoplayer-hls:1.11.1")
    // neural super-resolution on the Snapdragon NPU (QNN execution provider, bundles the Qualcomm runtime)
    implementation("com.microsoft.onnxruntime:onnxruntime-android-qnn:1.29.0") // newest Android build of ONNX Runtime QNN
    // newest Qualcomm QNN runtime (NPU driver libraries); ONNX Runtime 1.29 itself only asks for 2.42
    implementation("com.qualcomm.qti:qnn-runtime:2.52.0")
}

android {
    namespace = "com.aib.browser"
    compileSdk = 37
    defaultConfig {
        applicationId = "com.aib.browser"
        minSdk = 26
        targetSdk = 36
        // CI passes -Pvc=<run number> so every build can be installed over the previous one.
        // +1000: builds from the old repository reached versionCode 43, and Android refuses to install a lower
        // versionCode over a higher one ("App not installed"), so run numbers of this repository start above them.
        val vc = (project.findProperty("vc") as String?)?.toIntOrNull() ?: 1
        versionCode = 1000 + vc
        versionName = "0.2.$vc"
        ndk { abiFilters += listOf("arm64-v8a") } // the NPU runtime is arm64 only
    }
    signingConfigs {
        // fixed key so updates install over previous builds (debug-only key, not a secret)
        getByName("debug") {
            storeFile = file("debug.keystore")
            storePassword = "android"
            keyAlias = "androiddebugkey"
            keyPassword = "android"
        }
    }
    buildTypes { release { isMinifyEnabled = false } }
    compileOptions {
        sourceCompatibility = JavaVersion.VERSION_21
        targetCompatibility = JavaVersion.VERSION_21
    }
    // assets are read through streams, so they can be compressed (wasm shrinks ~4x)
    packaging {
        jniLibs {
            useLegacyPackaging = true // extracted to nativeLibraryDir, where the NPU driver looks for its DSP library
            // NPU (Hexagon HTP) runtime for the two target phones only: Snapdragon 888 (V68) and Snapdragon 8 Elite / Galaxy S25 Ultra (V79).
            // Other chips and the DSP / QNN-GPU backends are left out to keep the APK small.
            // If the NPU cannot run a model fast enough (the player tests it first), the GPU path takes over.
            excludes += listOf("**/libQnnDsp*.so", "**/libQnnGpu.so", "**/libQnnHtpV69*.so",
                "**/libQnnHtpV73*.so", "**/libQnnHtpV75*.so", "**/libQnnHtpV81*.so", "**/libQnnHtpV85*.so")
        }
    }
}

kotlin { compilerOptions { jvmTarget.set(org.jetbrains.kotlin.gradle.dsl.JvmTarget.JVM_21) } }
