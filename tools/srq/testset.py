"""Test inputs (float 0..1, HxWx3): flat greys 0.25/0.5/0.75, colour (0.1,0.2,0.4), horizontal ramp 0.2->0.8,
all with Gaussian noise sigma=2/255 (fixed seed), then quantized to 8-bit like a decoded frame.
Real flat crops from the S25 Ultra camera are added from a folder of PNG/JPG files (crops_from_photos)."""
import numpy as np


def synthetic(h=64, w=64, seed=0):
    rng = np.random.default_rng(seed)
    base = {
        'grey25': np.full((h, w, 3), 0.25), 'grey50': np.full((h, w, 3), 0.5), 'grey75': np.full((h, w, 3), 0.75),
        'colour': np.broadcast_to(np.array([0.1, 0.2, 0.4]), (h, w, 3)).copy(),
        'ramp': np.broadcast_to(np.linspace(0.2, 0.8, w)[None, :, None], (h, w, 3)).copy(),
    }
    out = {}
    for k, v in base.items():
        x = v + rng.normal(0, 2 / 255, v.shape)
        out[k] = (np.round(np.clip(x, 0, 1) * 255) / 255).astype(np.float32)
    return out


def crops_from_photos(paths, size=64, per_photo=4, flat_max_std=6.0):
    """Flattest size x size crops (luma std <= flat_max_std grey levels) from each photo, after a 4x box-downscale
    (a 4x smaller frame is what the model sees for 360p..660p). Returns {name: HxWx3 float32}."""
    from PIL import Image
    out = {}
    for p in paths:
        im = Image.open(p).convert('RGB')
        im = im.resize((im.width // 4, im.height // 4), Image.BOX)
        a = np.asarray(im, np.float32) / 255
        L = a @ np.array([0.299, 0.587, 0.114], np.float32)
        cands = []
        for y in range(0, a.shape[0] - size, size // 2):
            for x in range(0, a.shape[1] - size, size // 2):
                s = L[y:y + size, x:x + size].std() * 255
                if s <= flat_max_std:
                    cands.append((s, y, x))
        cands.sort()
        taken = []
        for s, y, x in cands:
            if all(abs(y - ty) >= size or abs(x - tx) >= size for ty, tx in taken):
                taken.append((y, x))
                out[f'{p.rsplit("/", 1)[-1].rsplit(".", 1)[0]}_{y}_{x}'] = a[y:y + size, x:x + size].copy()
            if len(taken) >= per_photo:
                break
    return out
