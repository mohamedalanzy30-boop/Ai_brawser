"""Training / calibration frames for the ladder: video files, image files, image folders, or raw rgb24 files (path.rgb:WxH).

Frames are kept as uint8 HxWx3 numpy arrays, resized (area) so their height is at most `height` (the source size the student
sees in the app: 720 for the unshuffle model, 540 for the lite one).
"""
import os, subprocess
import numpy as np

VIDEO = ('.mp4', '.mkv', '.mov', '.webm', '.avi', '.m4v', '.ts', '.y4m')
IMAGE = ('.png', '.jpg', '.jpeg', '.webp', '.bmp')


def ffmpeg_exe():
    try:
        import imageio_ffmpeg
        return imageio_ffmpeg.get_ffmpeg_exe()
    except Exception:
        return 'ffmpeg'


def _video_size(path):
    import imageio_ffmpeg
    r = imageio_ffmpeg.read_frames(path)
    meta = next(r); r.close()
    return meta['size']


def _transfer(path):
    """'pq' (HDR10 / HDR10+ / Dolby Vision base), 'hlg', or '' (SDR), read from ffmpeg's stream description."""
    try:
        err = subprocess.run([ffmpeg_exe(), '-hide_banner', '-i', path], capture_output=True, text=True, errors='replace').stderr
    except Exception:
        return ''
    line = next((l for l in err.splitlines() if 'Video:' in l), '')
    return 'pq' if 'smpte2084' in line else 'hlg' if 'arib-std-b67' in line else ''


# BT.2020 -> BT.709 primaries (linear light)
_M2020_709 = np.array([[1.6605, -0.5876, -0.0728], [-0.1246, 1.1329, -0.0083], [-0.0182, -0.1006, 1.1187]], np.float32)


def hdr_to_sdr(rgb16, transfer, peak=1000.0, white=203.0):
    """HDR frame (H x W x 3 uint16, BT.2020 PQ or HLG, as ffmpeg gives it) -> SDR BT.709 uint8.
    Without this, HDR videos (phone recordings, many 4K films) decode grey and washed out and teach the model wrong colours.
    PQ / HLG -> nits -> BT.709 primaries -> extended Reinhard on luminance (hue kept), SDR white = 203 nits -> sRGB gamma."""
    e = rgb16.astype(np.float32) / 65535.0
    if transfer == 'pq':
        m1, m2, c1, c2, c3 = 0.1593017578125, 78.84375, 0.8359375, 18.8515625, 18.6875
        p = np.power(e, 1 / m2)
        nits = np.power(np.maximum(p - c1, 0) / (c2 - c3 * p), 1 / m1) * 10000.0
    else:  # HLG: inverse OETF -> scene light, OOTF (gamma 1.2) for a 1000-nit display
        a, b, c = 0.17883277, 0.28466892, 0.55991073
        sc = np.where(e <= 0.5, e * e / 3, (np.exp((e - c) / a) + b) / 12)
        ys = np.maximum(0.2627 * sc[..., 0] + 0.6780 * sc[..., 1] + 0.0593 * sc[..., 2], 1e-6)[..., None]
        nits = 1000.0 * sc * np.power(ys, 0.2)
    lin = np.maximum(nits @ _M2020_709.T, 0) / white
    y = np.maximum(0.2126 * lin[..., 0] + 0.7152 * lin[..., 1] + 0.0722 * lin[..., 2], 1e-6)[..., None]
    lw = peak / white
    yt = y * (1 + y / (lw * lw)) / (1 + y)
    out = np.clip(lin * (yt / y), 0, 1)
    out = np.where(out <= 0.0031308, out * 12.92, 1.055 * np.power(out, 1 / 2.4) - 0.055)
    return (out * 255 + 0.5).astype(np.uint8)


def video_frames(path, height, every=15, limit=200):
    sw, sh = _video_size(path)
    h = min(height, sh) // 2 * 2
    w = int(round(sw * h / sh / 2)) * 2
    tr = _transfer(path)
    sel = f"select='not(mod(n\\,{every}))'"
    if tr:  # 16-bit RGB in the video's own BT.2020 / PQ or HLG encoding; tone-mapped to SDR below
        vf, fmt, bpp = f"{sel},scale={w}:{h}:flags=area:in_color_matrix=bt2020", 'rgb48le', 6
    else:
        vf, fmt, bpp = f"{sel},scale={w}:{h}:flags=area", 'rgb24', 3
    cmd = [ffmpeg_exe(), '-loglevel', 'error', '-i', path, '-vf', vf,
           '-fps_mode', 'vfr', '-frames:v', str(limit), '-f', 'rawvideo', '-pix_fmt', fmt, '-']
    raw = subprocess.run(cmd, capture_output=True, check=True).stdout
    n = len(raw) // (w * h * bpp)
    if not tr:
        return list(np.frombuffer(raw[: n * w * h * 3], np.uint8).reshape(n, h, w, 3))
    fr = np.frombuffer(raw[: n * w * h * 6], '<u2').reshape(n, h, w, 3)
    return [hdr_to_sdr(f, tr) for f in fr]


def image_frame(path, height):
    from PIL import Image
    im = Image.open(path).convert('RGB')
    if im.height > height:
        im = im.resize((int(round(im.width * height / im.height)), height), Image.BOX)
    return np.asarray(im, np.uint8).copy()


def raw_frames(spec, height):
    path, _, wh = spec.partition(':')
    w, h = (int(v) for v in (wh or '640x360').split('x'))
    raw = np.fromfile(path, np.uint8)
    fr = raw[: raw.size // (w * h * 3) * w * h * 3].reshape(-1, h, w, 3)
    if h > height:
        from PIL import Image
        nw = int(round(w * height / h))
        return [np.asarray(Image.fromarray(f).resize((nw, height), Image.BOX)) for f in fr]
    return list(fr)


def _videos_in(sources):
    n = 0
    for s in sources:
        if os.path.isdir(s):
            n += sum(f.lower().endswith(VIDEO) for _, _, fs in os.walk(s) for f in fs)
        elif s.lower().endswith(VIDEO):
            n += 1
    return n


def load(sources, height, every=15, per_video=200, verbose=True, max_gb=None):
    """Frames of every source. Every frame stays in RAM, so with many videos the frames per video shrink to fit
    MAX_GB (env, default 6 GB): e.g. 40 videos at 720p get 54 frames each instead of 200 (more videos > more frames of one)."""
    max_gb = float(os.environ.get('MAX_GB', 6)) if max_gb is None else max_gb
    nv = _videos_in(sources)
    if nv:
        fit = int(max_gb * 1e9 / (height * height * 16 / 9 * 3) / nv)
        if fit < per_video:
            per_video = max(8, fit)
            if verbose:
                print(f'data: {nv} videos, {per_video} frames each to stay under {max_gb:g} GB of RAM (MAX_GB)', flush=True)
    frames = []
    for s in sources:
        p = s.partition(':')[0]
        if p.lower().endswith('.rgb'):
            got = raw_frames(s, height)
        elif os.path.isdir(s):
            got = []
            for root, _, files in sorted(os.walk(s)):
                for f in sorted(files):
                    fp = os.path.join(root, f)
                    try:
                        if f.lower().endswith(IMAGE):
                            got.append(image_frame(fp, height))
                        elif f.lower().endswith(VIDEO):
                            v = video_frames(fp, height, every, per_video)
                            if verbose and _transfer(fp):
                                print(f'data: {f}: HDR ({_transfer(fp)}) tone-mapped to SDR', flush=True)
                            got += v
                    except Exception as e:  # one broken / odd file must not stop hours of training
                        print(f'data: skipped {fp}: {str(e)[:120]}', flush=True)
        elif s.lower().endswith(IMAGE):
            got = [image_frame(s, height)]
        else:
            got = video_frames(s, height, every, per_video)
        if verbose:
            print(f'data: {len(got):5d} frames from {s}' + (f' ({got[0].shape[1]}x{got[0].shape[0]})' if got else ''), flush=True)
        frames += got
    if not frames:
        raise SystemExit('no frames found in ' + ', '.join(sources))
    return frames


def mix_heights(frames, heights):
    """Adds area-downscaled copies of every frame at each of `heights` that is lower than the frame (even sizes, same aspect),
    so one training sees 360p and every lower size (288p, 240p, 180p, 144p ...) instead of only one resolution."""
    from PIL import Image
    out = list(frames)
    for h in sorted({int(v) for v in heights}, reverse=True):
        nh = h // 2 * 2
        for f in frames:
            if nh >= f.shape[0]:
                continue
            nw = max(2, int(round(f.shape[1] * nh / f.shape[0] / 2)) * 2)
            out.append(np.asarray(Image.fromarray(f).resize((nw, nh), Image.BOX)))
    return out


def save_rgb(frames, path):
    """All frames must have the same size; returns the 'path:WxH' spec quantize.py / qat_ladder.py read."""
    h, w = frames[0].shape[:2]
    np.stack([f for f in frames if f.shape[:2] == (h, w)]).tofile(path)
    return f'{path}:{w}x{h}'


class Crops:
    """Random S x S crops (S even) with flips / 90-degree turns; returns float32 N x 3 x S x S in 0..1."""

    def __init__(self, frames, size, seed=0):
        self.f = [f for f in frames if f.shape[0] >= size and f.shape[1] >= size]
        if not self.f:
            raise SystemExit(f'every frame is smaller than the crop size {size}')
        self.s, self.rng = size, np.random.default_rng(seed)

    def __call__(self, n):
        return self.uint8(n).transpose(0, 3, 1, 2).astype(np.float32) / 255

    def uint8(self, n):
        """N x S x S x 3 uint8 crops (augmented)."""
        out = np.empty((n, self.s, self.s, 3), np.uint8)
        for i in range(n):
            f = self.f[self.rng.integers(len(self.f))]
            y = self.rng.integers(0, f.shape[0] - self.s + 1) // 2 * 2
            x = self.rng.integers(0, f.shape[1] - self.s + 1) // 2 * 2
            c = f[y:y + self.s, x:x + self.s]
            if self.rng.random() < 0.5: c = c[:, ::-1]
            if self.rng.random() < 0.5: c = c[::-1]
            if self.rng.random() < 0.5: c = c.transpose(1, 0, 2)
            out[i] = c
        return out
