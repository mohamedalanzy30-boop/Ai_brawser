// SR Bench: measures the x4v3 4x4 pattern and NPU time on the phone (tools/srq). Separate app id, installs next to the browser.
// Built inside the browser's Gradle build and opens its models through :media-engine (com.aib.media.Npu), so it runs the same
// ONNX Runtime, the same Qualcomm QNN runtime and the same session options as the browser's player.
plugins {
    id("com.android.application") // AGP 9: Kotlin support is built in, no separate Kotlin plugin
}

dependencies {
    implementation(project(":media-engine")) // ONNX Runtime QNN + Qualcomm qnn-runtime (api), Npu session options
}

android {
    namespace = "com.aib.srbench"
    compileSdk = 37
    defaultConfig {
        applicationId = "com.aib.srbench"
        minSdk = 26
        targetSdk = 36 // same as the browser: the library-folder test must see the browser's rules
        val vc = (project.findProperty("vc") as String?)?.toIntOrNull() ?: 1
        versionCode = vc
        versionName = "0.1.$vc"
        ndk { abiFilters += listOf("arm64-v8a") }
    }
    signingConfigs {
        getByName("debug") {
            storeFile = file("../app/debug.keystore")
            storePassword = "android"; keyAlias = "androiddebugkey"; keyPassword = "android"
        }
    }
    compileOptions {
        sourceCompatibility = JavaVersion.VERSION_21
        targetCompatibility = JavaVersion.VERSION_21
    }
    packaging {
        jniLibs {
            useLegacyPackaging = true // the NPU driver looks for its DSP library in nativeLibraryDir
            // same list as the browser (android/app/build.gradle.kts), so both ship the same HTP libraries:
            // V79 = Snapdragon 8 Elite (S25 Ultra), V68 = Snapdragon 888
            excludes += listOf("**/libQnnDsp*.so", "**/libQnnGpu.so", "**/libQnnHtpV69*.so",
                "**/libQnnHtpV73*.so", "**/libQnnHtpV75*.so", "**/libQnnHtpV81*.so", "**/libQnnHtpV85*.so")
        }
    }
}

kotlin { compilerOptions { jvmTarget.set(org.jetbrains.kotlin.gradle.dsl.JvmTarget.JVM_21) } }
