# Usage (from the repository's root): python3 tools/brand/make_icons.py
# From the layered artwork beside this file, every picture of the logo the app and the README use:
#   foreground.png  the glass drop alone, transparent, on the 108 dp adaptive canvas (8 px per dp)
#   background.png  the lit navy behind it, on the same canvas (4 px per dp)
#   monochrome.xml  the one-colour vector for themed icons (Android 13+), copied as it is
import os, shutil
import numpy as np
from PIL import Image, ImageDraw
here = os.path.dirname(os.path.abspath(__file__)); root = os.path.join(here, '..', '..')
main = os.path.join(root, 'android/app/src/main'); res = os.path.join(main, 'res')
fg = Image.open(os.path.join(here, 'foreground.png')).convert('RGBA')
bg = Image.open(os.path.join(here, 'background.png')).convert('RGB')

# a launcher may cut away everything outside the middle 66 dp
y, x = np.nonzero(np.asarray(fg)[..., 3] > 8); mid = (fg.width - 1) / 2; dp = fg.width / 108
far = np.hypot(x - mid, y - mid).max() / dp
assert far <= 33, f'the drop reaches {far:.1f} dp from the centre: outside the safe zone'

def masked(im, shape):  # round or rounded-square, supersampled so that the edge is smooth
    n = im.width; m = Image.new('L', (n * 4, n * 4), 0); d = ImageDraw.Draw(m); b = (0, 0, n * 4 - 1, n * 4 - 1)
    d.ellipse(b, 255) if shape == 'round' else d.rounded_rectangle(b, n * 4 * .26, 255)
    im = im.convert('RGBA'); im.putalpha(m.resize((n, n), Image.LANCZOS)); return im
def whole(size):  # both layers, the middle 72 dp of the canvas: what a launcher shows
    im = bg.resize(fg.size, Image.LANCZOS).convert('RGBA'); im.alpha_composite(fg); c = round(18 * dp)
    return im.crop((c, c, fg.width - c, fg.width - c)).convert('RGB').resize((size, size), Image.LANCZOS)

for k, s in {'mdpi': 1, 'hdpi': 1.5, 'xhdpi': 2, 'xxhdpi': 3, 'xxxhdpi': 4}.items():
    out = os.path.join(res, f'mipmap-{k}'); os.makedirs(out, exist_ok=True); canvas = (round(108 * s),) * 2; icon = round(48 * s)
    def save(im, name, q=90): im.save(os.path.join(out, name + '.webp'), 'WEBP', quality=q, method=6)
    save(fg.resize(canvas, Image.LANCZOS), 'ic_launcher_foreground')
    save(bg.resize(canvas, Image.LANCZOS), 'ic_launcher_background', 95)  # a slow gradient: lower qualities show its blocks
    # launchers that ignore adaptive icons
    save(masked(whole(icon), 'square'), 'ic_launcher'); save(masked(whole(icon), 'round'), 'ic_launcher_round')
shutil.copyfile(os.path.join(here, 'monochrome.xml'), os.path.join(res, 'drawable/ic_launcher_monochrome.xml'))

# the drop alone, for the start page and the welcome sheet
r = int(max(abs(x - mid).max(), abs(y - mid).max()) + dp); drop = fg.crop((round(mid) - r, round(mid) - r, round(mid) + r, round(mid) + r))
drop.resize((288, 288), Image.LANCZOS).save(os.path.join(main, 'assets/brand/logo.webp'), 'WEBP', quality=90, method=6)
# README and store picture
masked(whole(512), 'square').save(os.path.join(root, 'docs/logo.png'), optimize=True)
print(f'ok, the drop reaches {far:.1f} dp of 33')
