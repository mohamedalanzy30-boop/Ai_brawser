# Consumer R8 rules of :media-engine, applied to every app that uses it (browser, SR Bench).

# ONNX Runtime Java API: the JNI code (libonnxruntime4j_jni.so) looks classes, constructors, fields and methods up
# by name (FindClass / GetMethodID / GetFieldID), so none of them may be renamed or removed.
-keep class ai.onnxruntime.** { *; }
-keep interface ai.onnxruntime.** { *; }
-keep enum ai.onnxruntime.** { *; }
-keepclasseswithmembernames,includedescriptorclasses class * { native <methods>; }
-dontwarn ai.onnxruntime.**

# Qualcomm QNN runtime (NPU driver libraries; any Java glue it ships is reached from native code)
-keep class com.qualcomm.** { *; }
-dontwarn com.qualcomm.**
