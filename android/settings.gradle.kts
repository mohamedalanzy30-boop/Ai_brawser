pluginManagement { repositories { google(); mavenCentral(); gradlePluginPortal() } }
dependencyResolutionManagement { repositories { google(); mavenCentral() } }
rootProject.name = "AIBrowser"
// browser-core = the installable app (folder "app" kept so build paths, the signing setup and open PRs stay valid)
include(":browser-core"); project(":browser-core").projectDir = file("app")
include(":media-engine") // frame source -> enhancer (NPU / GPU) -> presenter; shared with SR Bench
include(":shield")       // ad / tracker blocking and privacy helpers
include(":data")         // saved state: resume positions, problems log
include(":ui")           // shared views and styles
include(":srbench")      // SR Bench test app (com.aib.srbench): measures models through :media-engine, like the browser
