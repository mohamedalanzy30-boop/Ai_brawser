// SR Bench: measures the x4v3 4x4 pattern and NPU time on the phone (tools/srq). Separate app id, installs next to the browser.
plugins {
    id("com.android.application")
    id("org.jetbrains.kotlin.android")
}

dependencies {
    implementation("com.microsoft.onnxruntime:onnxruntime-android-qnn:1.29.0") // same runtime as the browser
}

android {
    namespace = "com.aib.srbench"
    compileSdk = 35
    defaultConfig {
        applicationId = "com.aib.srbench"
        minSdk = 26
        targetSdk = 35
        val vc = (project.findProperty("vc") as String?)?.toIntOrNull() ?: 1
        versionCode = vc
        versionName = "0.1.$vc"
        ndk { abiFilters += listOf("arm64-v8a") }
    }
    signingConfigs {
        getByName("debug") {
            storeFile = file("../../../../android/app/debug.keystore")
            storePassword = "android"; keyAlias = "androiddebugkey"; keyPassword = "android"
        }
    }
    compileOptions { sourceCompatibility = JavaVersion.VERSION_17; targetCompatibility = JavaVersion.VERSION_17 }
    kotlinOptions { jvmTarget = "17" }
    packaging {
        jniLibs {
            useLegacyPackaging = true // the NPU driver looks for its DSP library in nativeLibraryDir
            // the two supported chips: V79 = Snapdragon 8 Elite (S25 Ultra), V68 = Snapdragon 888
            excludes += listOf("**/libQnnDsp*.so", "**/libQnnGpu.so", "**/libQnnHtpV69*.so", "**/libQnnHtpV73*.so",
                "**/libQnnHtpV75*.so", "**/libQnnHtpV81*.so")
        }
    }
}
