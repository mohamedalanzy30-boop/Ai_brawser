# Phase 4 ladder training on a free Kaggle GPU (T4 x2). Pushed and started by tools/srq/ladder/kaggle/push.sh.
# Each run: clone the repo -> videos (public CC sample films + any video dataset attached to the notebook) -> resume from the
# previous version's checkpoints -> run_all.sh -> out/ (checkpoints, pack) and ladder-pack.zip in /kaggle/working.
# Kaggle stops a session after 12 h: the run ends itself before that; the next version continues from the saved checkpoints.
import glob, os, shutil, subprocess, sys, time

CFG = {  # replaced by push.sh
    'BRANCH': 'main', 'MODELS': 'lite lite_s', 'PRESET': 'strong', 'STEPS': '', 'QAT_STEPS': '', 'EVERY': '60',
    'MAX_HOURS': '11.3', 'VIDEOS': 'all',
}
REPO = 'https://github.com/mohamedalanzy30-boop/Ai_brawser'
WORK = '/kaggle/working'; OUT = WORK + '/out'; TMP = '/tmp/ladder'
# public sample films (Blender open movies CC-BY; Google's test clips): live action, CGI, cartoon, dark, bright, fast motion
BASE = 'https://commondatastorage.googleapis.com/gtv-videos-bucket/sample/'
FILMS = ['TearsOfSteel.mp4', 'Sintel.mp4', 'ElephantsDream.mp4', 'BigBuckBunny.mp4', 'ForBiggerBlazes.mp4', 'ForBiggerEscapes.mp4',
         'ForBiggerFun.mp4', 'ForBiggerJoyrides.mp4', 'ForBiggerMeltdowns.mp4', 'SubaruOutbackOnStreetAndDirt.mp4',
         'VolkswagenGTIReview.mp4', 'WeAreGoingOnBullrun.mp4', 'WhatCarCanYouGetForAGrand.mp4']


def sh(cmd, **kw):
    print('$', cmd, flush=True)
    return subprocess.run(cmd, shell=True, **kw)


t0 = time.time()
# no GPU / no internet = the Kaggle account's phone number is not verified (Settings > Phone verification): stop at once
# instead of spending hours training on the CPU
if sh('nvidia-smi --query-gpu=name,memory.total --format=csv').returncode != 0:
    sys.exit('NO GPU in this session: verify the phone number of the Kaggle account (Settings > Phone verification), then push again')
if sh('curl -fsS -o /dev/null --max-time 20 https://github.com').returncode != 0:
    sys.exit('NO INTERNET in this session: verify the phone number of the Kaggle account, then push again')
sh(f'{sys.executable} -m pip install -q onnx onnxruntime==1.29.0 onnxscript imageio-ffmpeg pillow numpy')
sh(f'rm -rf {TMP} && git clone -q --depth 1 -b {CFG["BRANCH"]} {REPO} {TMP}/repo', check=True)

vids = f'{TMP}/videos'; os.makedirs(vids, exist_ok=True)
films = FILMS if CFG['VIDEOS'] == 'all' else FILMS[:int(CFG['VIDEOS'])]
for f in films:
    sh(f'curl -fsSL --retry 3 -o {vids}/{f} {BASE}{f} || rm -f {vids}/{f}')
mine = [d for d in glob.glob('/kaggle/input/**/', recursive=True)
        if any(x.lower().endswith(('.mp4', '.mkv', '.mov', '.webm', '.m4v', '.ts')) for x in os.listdir(d))]
print('videos:', len(os.listdir(vids)), 'downloaded;', 'attached datasets:', mine, flush=True)

# resume: checkpoints of the previous version of this notebook (attached as its own data source by push.sh)
prev = sorted(glob.glob('/kaggle/input/**/out/*/last.pt', recursive=True))
if prev:
    src = os.path.dirname(os.path.dirname(prev[0]))
    print('resuming from', src, flush=True)
    shutil.copytree(src, OUT, dirs_exist_ok=True)

env = dict(os.environ, OUT=OUT, MODELS=CFG['MODELS'], EVERY=CFG['EVERY'], PRESET=CFG['PRESET'], MAX_GB='10')
for k in ('STEPS', 'QAT_STEPS'):
    if CFG[k]: env[k] = CFG[k]
left = float(CFG['MAX_HOURS']) * 3600 - (time.time() - t0)
r = sh(f'timeout {int(left)} bash {TMP}/repo/tools/srq/ladder/run_all.sh {vids} ' + ' '.join(mine), env=env)
print('run_all exit', r.returncode, '(124 = stopped for the 12 h limit: push again to continue)', flush=True)
if os.path.exists(OUT + '/ladder-pack.zip'):
    shutil.copy(OUT + '/ladder-pack.zip', WORK + '/ladder-pack.zip')
for d in glob.glob(OUT + '/*/'):  # progress for the person reading the log
    print(d, sorted(os.listdir(d))[:12], flush=True)
