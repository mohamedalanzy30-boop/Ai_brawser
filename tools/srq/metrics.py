"""Fixed measurement for the 4x4 checkerboard of x4v3 (thread "إزالة مربعات ٤×٤").

pattern_amplitude: Basil's definition, on luma in 0..255 (BT.601 weights):
  L = luma(out)[16:-16, 16:-16]; r = (L - box_blur_8x8(L))[8:-8, 8:-8]
  ph = mean of r over each of the 16 positions in a 4x4 cell; amplitude = ph.max() - ph.min()
"""
import numpy as np

LUMA = np.array([0.299, 0.587, 0.114], np.float64)


def to_hwc255(x):
    """NCHW/CHW/HWC float 0..1 or uint8 -> HxWx3 float64 0..255 (clipped like a displayed frame)."""
    a = np.asarray(x)
    if a.dtype == np.uint8:
        return a.astype(np.float64)
    a = a.astype(np.float64)
    if a.ndim == 4:
        a = a[0]
    if a.shape[0] == 3 and a.shape[-1] != 3:
        a = a.transpose(1, 2, 0)
    return np.clip(a, 0, 1) * 255.0


def box_blur(img, k=8):
    """k x k mean filter, reflect padding (same size as input)."""
    p0, p1 = k // 2, k - 1 - k // 2
    a = np.pad(img, ((p0, p1), (p0, p1)), mode='reflect')
    c = np.cumsum(np.cumsum(a, 0), 1)
    c = np.pad(c, ((1, 0), (1, 0)))
    H, W = img.shape
    return (c[k:k + H, k:k + W] - c[:H, k:k + W] - c[k:k + H, :W] + c[:H, :W]) / (k * k)


def phase_means(out):
    L = to_hwc255(out) @ LUMA
    L = L[16:-16, 16:-16]
    r = (L - box_blur(L, 8))[8:-8, 8:-8]
    H, W = r.shape
    return r[:H // 4 * 4, :W // 4 * 4].reshape(H // 4, 4, W // 4, 4).mean(axis=(0, 2))


def pattern_amplitude(out):
    ph = phase_means(out)
    return float(ph.max() - ph.min())


def psnr(a, b):
    a, b = to_hwc255(a), to_hwc255(b)
    mse = np.mean((a - b) ** 2)
    return float('inf') if mse == 0 else float(10 * np.log10(255.0 ** 2 / mse))
