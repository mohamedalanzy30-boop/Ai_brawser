plugins { id("com.android.library") }

android {
    namespace = "com.aib.shield"
    compileSdk = 37
    defaultConfig { minSdk = 26; consumerProguardFiles("consumer-rules.pro") }
    compileOptions { sourceCompatibility = JavaVersion.VERSION_21; targetCompatibility = JavaVersion.VERSION_21 }
}
kotlin { compilerOptions { jvmTarget.set(org.jetbrains.kotlin.gradle.dsl.JvmTarget.JVM_21) } }

dependencies {
    testImplementation("junit:junit:4.13.2")
    testImplementation("org.json:json:20260814") // real org.json: the android.jar of unit tests only has stubs
}
