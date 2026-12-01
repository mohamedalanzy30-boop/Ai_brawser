plugins {
    id("com.android.application") version "9.5.3" apply false
    id("com.android.library") version "9.5.3" apply false
    // AGP 9 compiles Kotlin itself; this only picks the Kotlin version it uses (newer than AGP's bundled default)
    id("org.jetbrains.kotlin.android") version "2.4.21" apply false
}
