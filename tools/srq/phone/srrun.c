/* srrun: run one ONNX model on the phone with ONNX Runtime (QNN HTP = NPU, or CPU), as the app does.
 *   srrun MODEL BACKEND IN.f32 OUT.f32 RUNS
 *   BACKEND: htp (quantized model), htp16 (float model in fp16 on the NPU, like the app's fallback), cpu (fp32 reference)
 * IN.f32 is the raw float32 NCHW input; OUT.f32 gets the raw float32 output of the last run (skipped if OUT is "-").
 * Prints one line: "ok load_ms=.. first_ms=.. median_ms=.. min_ms=.. out=1x3xHxW cpu_fallback=0|1"
 * Built in Termux: clang -O2 srrun.c -I headers -L lib -lonnxruntime -o srrun */
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <time.h>
#include "onnxruntime_c_api.h"

static const OrtApi *A;
static double now_ms(void) { struct timespec t; clock_gettime(CLOCK_MONOTONIC, &t); return t.tv_sec * 1e3 + t.tv_nsec / 1e6; }
static int cmpd(const void *a, const void *b) { double x = *(const double *)a, y = *(const double *)b; return x < y ? -1 : x > y; }
#define CK(e) do { OrtStatus *s_ = (e); if (s_) { fprintf(stdout, "fail %s\n", A->GetErrorMessage(s_)); A->ReleaseStatus(s_); return 1; } } while (0)

static int make_session(OrtEnv *env, const char *model, const char *be, int no_fallback, OrtSession **out) {
  OrtSessionOptions *so; CK(A->CreateSessionOptions(&so));
  CK(A->SetSessionGraphOptimizationLevel(so, ORT_ENABLE_ALL));
  if (strcmp(be, "cpu") != 0) {
    char path[4096]; const char *ld = getenv("SRQ_LIB"); snprintf(path, sizeof path, "%s/libQnnHtp.so", ld ? ld : ".");
    const char *k[4] = {"backend_path", "htp_performance_mode", "htp_graph_finalization_optimization_mode", "enable_htp_fp16_precision"};
    const char *v[4] = {path, "burst", "3", "1"};
    CK(A->SessionOptionsAppendExecutionProvider(so, "QNN", k, v, strcmp(be, "htp16") == 0 ? 4 : 3));
    if (no_fallback) CK(A->AddSessionConfigEntry(so, "session.disable_cpu_ep_fallback", "1"));
  } else {
    CK(A->SetIntraOpNumThreads(so, 4));
  }
  OrtStatus *st = A->CreateSession(env, model, so, out);
  A->ReleaseSessionOptions(so);
  if (st) {
    if (!no_fallback || strcmp(be, "cpu") == 0) fprintf(stdout, "fail %s\n", A->GetErrorMessage(st));
    else fprintf(stderr, "npu_only_failed: %s\n", A->GetErrorMessage(st));  /* why the model did not run fully on the NPU */
    A->ReleaseStatus(st); return 1;
  }
  return 0;
}

int main(int argc, char **argv) {
  if (argc < 6) { fprintf(stderr, "usage: srrun MODEL htp|htp16|cpu IN.f32 OUT.f32 RUNS\n"); return 2; }
  A = OrtGetApiBase()->GetApi(ORT_API_VERSION);
  const char *model = argv[1], *be = argv[2]; int runs = atoi(argv[5]); if (runs < 1) runs = 1;
  OrtEnv *env; CK(A->CreateEnv(getenv("SRQ_VERBOSE") ? ORT_LOGGING_LEVEL_VERBOSE : ORT_LOGGING_LEVEL_WARNING, "srrun", &env));
  double t0 = now_ms(); OrtSession *s = NULL; int fallback = 0;
  if (make_session(env, model, be, 1, &s)) { fallback = 1; if (make_session(env, model, be, 0, &s)) return 1; }
  double load = now_ms() - t0;
  OrtAllocator *al; CK(A->GetAllocatorWithDefaultOptions(&al));
  char *in_name, *out_name; CK(A->SessionGetInputName(s, 0, al, &in_name)); CK(A->SessionGetOutputName(s, 0, al, &out_name));
  OrtTypeInfo *ti; CK(A->SessionGetInputTypeInfo(s, 0, &ti)); const OrtTensorTypeAndShapeInfo *tsi; CK(A->CastTypeInfoToTensorInfo(ti, &tsi));
  int64_t ish[4]; CK(A->GetDimensions(tsi, ish, 4)); size_t in_n = ish[0] * ish[1] * ish[2] * ish[3];
  float *in = malloc(in_n * 4); FILE *f = fopen(argv[3], "rb");
  if (!f || fread(in, 4, in_n, f) != in_n) { printf("fail input %s does not hold %zu floats\n", argv[3], in_n); return 1; } fclose(f);
  OrtMemoryInfo *mi; CK(A->CreateCpuMemoryInfo(OrtArenaAllocator, OrtMemTypeDefault, &mi));
  OrtValue *iv = NULL; CK(A->CreateTensorWithDataAsOrtValue(mi, in, in_n * 4, ish, 4, ONNX_TENSOR_ELEMENT_DATA_TYPE_FLOAT, &iv));
  double *ts = malloc(sizeof(double) * runs), first = 0; OrtValue *ov = NULL;
  const char *in_names[1] = {in_name}, *out_names[1] = {out_name};
  for (int r = 0; r <= runs; r++) {  /* run 0 warms the NPU up */
    if (ov) { A->ReleaseValue(ov); ov = NULL; }
    double a = now_ms(); CK(A->Run(s, NULL, in_names, (const OrtValue *const *)&iv, 1, out_names, 1, &ov)); double d = now_ms() - a;
    if (r == 0) first = d; else ts[r - 1] = d;
  }
  qsort(ts, runs, sizeof(double), cmpd);
  OrtTensorTypeAndShapeInfo *oi; CK(A->GetTensorTypeAndShape(ov, &oi)); int64_t osh[4]; CK(A->GetDimensions(oi, osh, 4));
  size_t on = osh[0] * osh[1] * osh[2] * osh[3]; float *od; CK(A->GetTensorMutableData(ov, (void **)&od));
  if (strcmp(argv[4], "-") != 0) { FILE *o = fopen(argv[4], "wb"); fwrite(od, 4, on, o); fclose(o); }
  printf("ok load_ms=%.0f first_ms=%.1f median_ms=%.2f min_ms=%.2f out=%lldx%lldx%lldx%lld cpu_fallback=%d\n", load, first, ts[runs / 2], ts[0],
         (long long)osh[0], (long long)osh[1], (long long)osh[2], (long long)osh[3], fallback);
  return 0;
}
