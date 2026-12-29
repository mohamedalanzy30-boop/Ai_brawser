# R8 rules for the release build of the browser (:browser-core).
# ONNX Runtime / Qualcomm QNN rules live in media-engine/consumer-rules.pro (shared with every app that uses :media-engine).
# Activities named in the manifest are kept by AGP's generated rules.

-keepattributes *Annotation*,Signature,InnerClasses,EnclosingMethod
# readable stack traces in the problems log / crash reports
-keepattributes SourceFile,LineNumberTable

# WebView bridge (Bridge.kt, w.addJavascriptInterface(Bridge(this, w), "AIBNative")): page JavaScript calls these methods by name
-keepclassmembers class * {
    @android.webkit.JavascriptInterface <methods>;
}

# Media3 ships its own consumer rules; these repeat the reflective lookups so they stay safe if those rules change.
# DefaultRenderersFactory creates optional extension renderers (VP9, AV1, Opus, FLAC, FFmpeg, MIDI, IAMF ...) by class name,
# DefaultExtractorsFactory loads the FLAC / MIDI extension extractors, DefaultMediaSourceFactory the DASH / HLS / SS / RTSP factories.
-keepclassmembers class androidx.media3.decoder.**.*Renderer { <init>(...); }
-keepclassmembers class androidx.media3.decoder.**.*Extractor { <init>(...); }
-keepclassmembers class androidx.media3.exoplayer.dash.DashMediaSource$Factory { <init>(...); }
-keepclassmembers class androidx.media3.exoplayer.hls.HlsMediaSource$Factory { <init>(...); }
-keepclassmembers class androidx.media3.exoplayer.smoothstreaming.SsMediaSource$Factory { <init>(...); }
-keepclassmembers class androidx.media3.exoplayer.rtsp.RtspMediaSource$Factory { <init>(...); }
-keepclassmembers class androidx.media3.extractor.flac.FlacExtractor { <init>(...); }
-keepclassmembers class androidx.media3.extractor.DefaultExtractorsFactory { *; }
-keepclassmembers class androidx.media3.exoplayer.DefaultRenderersFactory { *; }
