plugins {
    id("com.android.application") // AGP 9: Kotlin support is built in, no separate Kotlin plugin
}

dependencies {
    implementation(project(":media-engine")) // neural / GPU video enhancement (also brings ONNX Runtime QNN + the Qualcomm runtime)
    implementation(project(":shield"))
    implementation(project(":data"))
    implementation(project(":ui"))
    implementation("androidx.webkit:webkit:1.18.0")
    implementation("androidx.swiperefreshlayout:swiperefreshlayout:1.2.0") // pull down to refresh
    // native player: hardware decoding + HLS
    implementation("androidx.media3:media3-exoplayer:1.11.1")
    implementation("androidx.media3:media3-exoplayer-hls:1.11.1")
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
        // the NPU runtime is arm64 only. -Pabi=x86_64 REPLACES the filter (CI emulator self-test: no NPU there, the player uses its GPU path)
        val abi = (project.findProperty("abi") as String?)?.takeIf { it.isNotBlank() }
        ndk { abiFilters.clear(); abiFilters += if (abi != null) listOf(abi) else listOf("arm64-v8a") }
    }
    signingConfigs {
        // fixed key so updates install over previous builds (debug-only key, not a secret)
        getByName("debug") {
            storeFile = file("debug.keystore")
            storePassword = "android"
            keyAlias = "androiddebugkey"
            keyPassword = "android"
        }
        // release key: only from the environment (GitHub Secrets in CI) or -P properties, never from the repository.
        // RELEASE_KEYSTORE_FILE = path of the keystore (CI decodes the secret RELEASE_KEYSTORE_BASE64 into a temp file),
        // RELEASE_KEYSTORE_PASSWORD, RELEASE_KEY_ALIAS, RELEASE_KEY_PASSWORD. Missing => the release APK is left unsigned.
        val rel = listOf("RELEASE_KEYSTORE_FILE", "RELEASE_KEYSTORE_PASSWORD", "RELEASE_KEY_ALIAS", "RELEASE_KEY_PASSWORD")
            .associateWith { k -> (project.findProperty(k) as String?) ?: System.getenv(k) }
        if (rel.values.all { !it.isNullOrBlank() } && file(rel.getValue("RELEASE_KEYSTORE_FILE")!!).isFile) {
            create("release") {
                storeFile = file(rel.getValue("RELEASE_KEYSTORE_FILE")!!)
                storePassword = rel.getValue("RELEASE_KEYSTORE_PASSWORD")
                keyAlias = rel.getValue("RELEASE_KEY_ALIAS")
                keyPassword = rel.getValue("RELEASE_KEY_PASSWORD")
            }
        }
    }
    buildTypes {
        release {
            // not debuggable (default), R8 shrinking + obfuscation; keep rules for ORT / QNN come from :media-engine's consumer rules
            isMinifyEnabled = true
            isShrinkResources = true
            proguardFiles(getDefaultProguardFile("proguard-android-optimize.txt"), "proguard-rules.pro")
            signingConfig = signingConfigs.findByName("release") // null = unsigned (no fallback to the debug key)
        }
    }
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
