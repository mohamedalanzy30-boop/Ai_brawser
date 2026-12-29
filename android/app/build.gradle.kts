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
    implementation("androidx.media3:media3-exoplayer-dash:1.11.1")
}

// -Ppacks=true -PpacksList=<packs.txt>: lean APK without the Qualcomm HTP libraries and the NPU video models; they come as
// one downloadable pack per HTP version (tools/packs/build_packs.py writes the zips and packs.txt). NOT the default:
// the normal build (no -Ppacks) carries libraries and models inside the APK exactly as before.
val packs = (project.findProperty("packs") as String?) == "true"
// -PpacksList alone (no -Ppacks): the NORMAL APK with a model pack (build_packs.py --models-only, plan 3.6): libraries and the 640x360 model
// stay inside, the model at bigger sizes is an optional download
val packsList: String = (project.findProperty("packsList") as String?)?.let { file(it).readText().trim() }
    ?: if (packs) throw GradleException("-Ppacks=true needs -PpacksList=<packs.txt from tools/packs/build_packs.py>") else ""
// GitHub release folder the packs are downloaded from; the tag carries the build number so a pack always matches its app
val packsUrl: String = (project.findProperty("packsUrl") as String?)
    ?: "https://github.com/mohamedalanzy30-boop/Ai_brawser/releases/download/npu-packs-${(project.findProperty("vc") as String?) ?: "1"}/"
// the repository whose `latest` release the daily update check asks about (UpdateCheck.kt): CI passes the one its release job
// publishes the APK to (android.yml, ORG_GRADLE_PROJECT_releaseRepo); only owner/name is accepted
val releaseRepo: String = (project.findProperty("releaseRepo") as String?)?.trim()?.takeIf { it.isNotEmpty() }?.also {
    if (!it.matches(Regex("[A-Za-z0-9](?:[A-Za-z0-9-]{0,38})/[A-Za-z0-9._-]{1,100}")) || it.substringAfter('/') in listOf(".", ".."))
        throw GradleException("-PreleaseRepo must be owner/name, got: $it")
} ?: "mohamedalanzy30-boop/Ai_brawser"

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
        // NPU packs (see `packs` below): the pack list (HTP version, size, SHA-256, file) is built into the app; empty = normal build
        buildConfigField("String", "NPU_PACKS", "\"" + packsList.replace("\\", "\\\\").replace("\"", "\\\"").replace("\n", "\\n") + "\"")
        buildConfigField("String", "NPU_PACK_URL", "\"$packsUrl\"")
        // which build this is, for Settings > About and the phone report: CI passes -Pcommit=<sha> -Pchannel=latest|preview|ci
        // (android.yml); a build on a computer says "local" and run 1
        val commit = (project.findProperty("commit") as String?)?.trim()?.takeIf { it.matches(Regex("[0-9a-f]{7,40}")) } ?: ""
        val channel = (project.findProperty("channel") as String?)?.takeIf { it in listOf("latest", "preview", "ci") } ?: "local"
        buildConfigField("int", "RUN", "$vc")
        buildConfigField("String", "CHANNEL", "\"$channel\"")
        buildConfigField("String", "COMMIT", "\"$commit\"")
        buildConfigField("String", "RELEASE_REPO", "\"$releaseRepo\"")
    }
    buildFeatures { buildConfig = true }
    signingConfigs {
        // fixed key so updates install over previous builds (debug-only key, not a secret)
        getByName("debug") {
            storeFile = file("debug.keystore")
            storePassword = "android"
            keyAlias = "androiddebugkey"
            keyPassword = "android"
            // v1 (JAR) as well as v2/v3: build 1032 had v2 only and was refused on the phone ("App not installed",
            // file managers report "signature verification failed"); all three schemes are written explicitly
            enableV1Signing = true
            enableV2Signing = true
            enableV3Signing = true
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
            // Qualcomm's model compiler, over half of the installed app until 0.2.166: the APK's models are compiled ahead of time for
            // the two phones (tools/srq/precompile.py). Another qnn-runtime needs them made again (NpuCacheTest)
            excludes += "**/libQnnHtpPrepare.so"
            if (packs) excludes += "**/libQnn*.so" // lean build: every HTP library comes from the pack
        }
    }
    // lean build: the NPU video models (lsdir-<size>-w8a8.onnx) come from the pack
    // (aapt's default patterns are listed again: a non-empty list replaces them)
    if (packs) androidResources { ignoreAssetsPatterns += listOf("!.svn", "!.git", "!.ds_store", "!*.scc", ".*", "<dir>_*", "!CVS", "!thumbs.db", "!picasa.ini", "!*~", "!lsdir-*") }
}

kotlin { compilerOptions { jvmTarget.set(org.jetbrains.kotlin.gradle.dsl.JvmTarget.JVM_21) } }
