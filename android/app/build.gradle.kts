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
    implementation("com.microsoft.onnxruntime:onnxruntime-android-qnn:1.29.0")
}

android {
    namespace = "com.aib.browser"
    compileSdk = 37
    defaultConfig {
        applicationId = "com.aib.browser"
        minSdk = 26
        targetSdk = 36
        // CI passes -Pvc=<run number> so every build can be installed over the previous one
        val vc = (project.findProperty("vc") as String?)?.toIntOrNull() ?: 1
        versionCode = vc
        versionName = "0.1.$vc"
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
        sourceCompatibility = JavaVersion.VERSION_17
        targetCompatibility = JavaVersion.VERSION_17
    }
    // assets are read through streams, so they can be compressed (wasm shrinks ~4x)
    packaging {
        jniLibs {
            useLegacyPackaging = true // extracted to nativeLibraryDir, where the NPU driver looks for its DSP library
            // NPU (Hexagon HTP) of Snapdragon 8 Gen 2 (V73), 8 Gen 3 (V75), 8 Elite / Galaxy S25 Ultra (V79) and 8 Elite Gen 5 (V81),
            // ~4 MB each in the APK. Older chips (V68/V69, 2021) are left out to keep the APK small; the DSP / QNN-GPU backends are unused.
            // A phone without a usable NPU falls back to the GPU path (the player tests the NPU speed first).
            excludes += listOf("**/libQnnDsp*.so", "**/libQnnGpu.so", "**/libQnnHtpV68*.so", "**/libQnnHtpV69*.so")
        }
    }
}

kotlin { compilerOptions { jvmTarget.set(org.jetbrains.kotlin.gradle.dsl.JvmTarget.JVM_17) } }
