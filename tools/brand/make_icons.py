# Usage (from android/app/src/main): python3 ../../../../tools/brand/make_icons.py ../../../../tools/brand/logo-source.jpg res assets/brand ../../../../docs/logo.png
# color-to-alpha against the uniform navy background, then the adaptive-icon layers and in-app logo
import sys, os
import numpy as np
from PIL import Image
src, res, assets, docs = sys.argv[1:5]
im = np.asarray(Image.open(src).convert('RGB')).astype(np.float64)
bg = np.array([15, 21, 37], np.float64)
# GIMP-style color to alpha: the least alpha that explains the pixel over the background
d = im - bg
up = np.where(d > 0, d / (255 - bg), 0); dn = np.where(d < 0, -d / bg, 0)
a = np.clip(np.maximum(up, dn).max(-1), 0, 1)
a = np.where(a < 0.035, 0, a)  # JPEG noise around the background
fg = np.where(a[..., None] > 0, bg + d / np.maximum(a[..., None], 1e-6), 0)
rgba = np.dstack([np.clip(fg, 0, 255), a * 255]).astype(np.uint8)
# square crop around the logo circle (bbox 241..782), small margin
c, r = 511.5, 276
box = (int(c - r), int(c - r), int(c + r), int(c + r))
logo = Image.fromarray(rgba, 'RGBA').crop(box)  # 552 x 552, logo fills it
logo.save('/tmp/logo/logo_rgba.png')
dens = {'mdpi': 1, 'hdpi': 1.5, 'xhdpi': 2, 'xxhdpi': 3, 'xxxhdpi': 4}
LOGO_DP = 62.0  # of 108 dp: the logo circle sits in the adaptive icon's safe zone
for k, s in dens.items():
    size = int(round(108 * s)); L = int(round(LOGO_DP * s * 552 / 542))
    canvas = Image.new('RGBA', (size, size), (0, 0, 0, 0))
    canvas.alpha_composite(logo.resize((L, L), Image.LANCZOS), ((size - L) // 2, (size - L) // 2))
    d_ = os.path.join(res, f'mipmap-{k}'); os.makedirs(d_, exist_ok=True)
    canvas.save(os.path.join(d_, 'ic_launcher_foreground.webp'), 'WEBP', quality=92, method=6)
    # themed icon (Android 13+): one colour, shape from the logo's alpha and brightness
    from PIL import ImageFilter
    al = np.asarray(canvas.filter(ImageFilter.GaussianBlur(0.6 * s))).astype(np.float64)
    lum = (0.299 * al[..., 0] + 0.587 * al[..., 1] + 0.114 * al[..., 2]) / 255
    mono_a = np.clip(al[..., 3] / 255 * (0.35 + 0.65 * lum) * 1.6, 0, 1); mono_a = np.where(mono_a < 0.12, 0, mono_a)
    mono = np.dstack([np.full(lum.shape, 255), np.full(lum.shape, 255), np.full(lum.shape, 255), mono_a * 255]).astype(np.uint8)
    Image.fromarray(mono, 'RGBA').save(os.path.join(d_, 'ic_launcher_monochrome.webp'), 'WEBP', quality=85, method=6)
    # legacy square + round icons (launchers that ignore adaptive icons): logo on the navy background
    for name, round_ in (('ic_launcher.png', False), ('ic_launcher_round.png', True)):
        S = int(round(48 * s)); base = Image.new('RGBA', (S, S), (15, 21, 37, 255))
        L2 = int(S * 0.78); base.alpha_composite(logo.resize((L2, L2), Image.LANCZOS), ((S - L2) // 2, (S - L2) // 2))
        if round_:
            m = Image.new('L', (S * 4, S * 4), 0); from PIL import ImageDraw; ImageDraw.Draw(m).ellipse((0, 0, S * 4 - 1, S * 4 - 1), 255)
            base.putalpha(m.resize((S, S), Image.LANCZOS))
        base.save(os.path.join(d_, name.replace('.png', '.webp')), 'WEBP', quality=92, method=6)
# in-app logo (start page, welcome sheet): transparent WebP + PNG for the native views
os.makedirs(assets, exist_ok=True)
logo.resize((288, 288), Image.LANCZOS).save(os.path.join(assets, 'logo.webp'), 'WEBP', quality=90, method=6)
# README / store picture: the original artwork
Image.open(src).convert('RGB').resize((512, 512), Image.LANCZOS).save(docs, optimize=True)
print('ok')
