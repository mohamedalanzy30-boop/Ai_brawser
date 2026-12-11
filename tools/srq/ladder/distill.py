"""Distil the current video model (Real-ESRGAN realesr-general-x4v3) into a phase 4 student (models.py).

Target = what the app would show if x4v3 itself ran on the frame:
  lite*      : teacher x4 of the crop (the app's AvgPool/Resize tail is fixed and added at export, so it is not trained)
  unshuf720  : teacher x4 of the 720p crop, then 2x2 average (= tools/fix_model.py's tail for a 0.5 shrink) -> 2x = the screen
Loss L1 (+ optional FFT and LPIPS terms), AdamW, warm-up + cosine LR, EMA of the weights, AMP on CUDA, checkpoints + resume.

Stronger recipe (run_all.sh PRESET=strong):
  --teacher-arch x4plus  target = Real-ESRGAN x4plus (RRDBNet, the app's picture model), stronger than x4v3; the student still
                         starts from x4v3's layers. x4plus is ~20x heavier, so it runs on the second GPU when there is one
                         (two GPUs) and feeds a replay buffer; the student reuses each teacher batch at most --max-reuse
                         times, with a random flip / 90-degree turn applied to input and target together.
  --jpeg P               share of input crops JPEG-compressed (quality --jpeg-q) BEFORE the teacher sees them: web video is
                         compressed, so the student learns the teacher's clean-up of blocks and ringing, not only upscaling.
  --fft W                L1 between the 2-D spectra (fine detail / sharpness term).
  --rep                  RepConv training branches (models.py), merged into plain 3x3 convs at export: same phone speed.

  python distill.py --arch unshuf720 --data clips/ photos/ --out out/unshuf720
  python distill.py --arch lite      --data clips/ --out out/lite --steps 60000
  python distill.py ... --resume      (continues from out/<arch>/last.pt)
Writes out/<arch>/last.pt (every --ckpt-every steps), best.pt (best validation PSNR vs teacher), log.txt.
"""
import argparse, math, os, sys, time
import numpy as np
import torch
import torch.nn.functional as F

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path[:0] = [HERE, os.path.join(HERE, '..')]
import models, data  # noqa: E402
import net  # noqa: E402  (tools/srq/net.py)

TEACHER_URLS = {'x4v3': 'https://github.com/xinntao/Real-ESRGAN/releases/download/v0.2.5.0/realesr-general-x4v3.pth',
                'x4plus': 'https://github.com/xinntao/Real-ESRGAN/releases/download/v0.1.0/RealESRGAN_x4plus.pth'}


def pick_device(name):
    if name != 'auto':
        return torch.device(name)
    if torch.cuda.is_available():
        return torch.device('cuda')
    if getattr(torch.backends, 'mps', None) and torch.backends.mps.is_available():
        return torch.device('mps')
    return torch.device('cpu')


def teacher_weights(path, arch='x4v3'):
    if path and os.path.exists(path):
        return path
    url = TEACHER_URLS[arch]
    path = path or os.path.join(HERE, 'out', url.rsplit('/', 1)[1])
    if os.path.exists(path):
        return path
    os.makedirs(os.path.dirname(path), exist_ok=True)
    print('downloading teacher weights', url, flush=True)
    torch.hub.download_url_to_file(url, path)
    return path


def jpeg(crops, p, qlo, qhi, rng):
    """JPEG-compress a share p of the uint8 N x S x S x 3 crops in place (quality uniform in [qlo, qhi])."""
    if p <= 0:
        return crops
    import io
    from PIL import Image
    for i in range(len(crops)):
        if rng.random() < p:
            b = io.BytesIO(); Image.fromarray(crops[i]).save(b, 'JPEG', quality=int(rng.integers(qlo, qhi + 1)))
            crops[i] = np.asarray(Image.open(io.BytesIO(b.getvalue())).convert('RGB'))
    return crops


def dihedral(x, k):
    """One of the 8 flips / 90-degree turns (k in 0..7), the same for input and target (square crops)."""
    if k & 1: x = x.flip(-1)
    if k & 2: x = x.flip(-2)
    if k & 4: x = x.transpose(-1, -2)
    return x


class TeacherFeed:
    """Replay buffer of (input, teacher target) batches. With a separate teacher device a background thread keeps refilling it
    while the student trains; otherwise a new batch is made every `reuse` steps on the training device."""

    def __init__(self, make, size, max_reuse, threaded):
        import threading
        self.make, self.size, self.max_reuse, self.threaded = make, size, max(1, max_reuse), threaded
        self.buf, self.made, self.used, self.lock, self.stop = [], 0, 0, threading.Lock(), False
        self.rng = np.random.default_rng(7)
        if threaded:
            self.th = threading.Thread(target=self._loop, daemon=True); self.th.start()

    def _put(self, b):
        with self.lock:
            if len(self.buf) < self.size: self.buf.append(b)
            else: self.buf[self.made % self.size] = b
            self.made += 1

    def _loop(self):
        while not self.stop:
            try:
                self._put(self.make())
            except Exception as e:  # never kill training silently: report and retry
                print('teacher feed error:', e, flush=True); time.sleep(1)

    def get(self, dev):
        if not self.threaded:
            if self.used >= self.made * self.max_reuse or not self.buf:
                self._put(self.make())
        else:  # wait for the teacher: at least a few batches, and never reuse beyond max_reuse on average
            while len(self.buf) < min(4, self.size) or self.used >= self.made * self.max_reuse:
                time.sleep(0.01)
        with self.lock:
            x, t = self.buf[int(self.rng.integers(len(self.buf)))]
        self.used += 1
        k = int(self.rng.integers(8))
        return dihedral(x.to(dev, non_blocking=True).float(), k), dihedral(t.to(dev, non_blocking=True).float(), k)


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument('--arch', required=True, help='preset: ' + ', '.join(models.PRESETS) + ' (or unshuffle / litesr with --feat/--conv)')
    ap.add_argument('--feat', type=int, help='override num_feat'); ap.add_argument('--conv', type=int, help='override num_conv')
    ap.add_argument('--data', nargs='+', required=True, help='video files, image files, folders, or raw.rgb:WxH')
    ap.add_argument('--height', type=int, help='source frame height the student sees (default 720 unshuffle, 540 lite)')
    ap.add_argument('--heights', help='mix of source heights, e.g. 360,288,240,180,144: frames at the tallest, plus smaller copies (run_all.sh PRESET=low); replaces --height')
    ap.add_argument('--every', type=int, default=15, help='take every N-th video frame'); ap.add_argument('--per-video', type=int, default=200)
    ap.add_argument('--teacher', default='', help='teacher weights .pth (downloaded if missing)')
    ap.add_argument('--teacher-arch', default='x4v3', choices=['x4v3', 'x4plus'], help='x4plus = Real-ESRGAN x4plus, stronger')
    ap.add_argument('--teacher-device', default='auto', help="auto = second GPU if there is one, else the training device")
    ap.add_argument('--max-reuse', type=int, default=0, help='times a teacher batch may be used (0 = 8 with a second GPU, '
                    '4 with x4plus on one device, else 1)')
    ap.add_argument('--buffer', type=int, default=192, help='teacher batches kept for reuse')
    ap.add_argument('--jpeg', type=float, default=0.0, help='share of input crops JPEG-compressed (web video artefacts)')
    ap.add_argument('--jpeg-q', default='30,90', help='JPEG quality range lo,hi')
    ap.add_argument('--fft', type=float, default=0.0, help='weight of the spectrum L1 term (fine detail)')
    ap.add_argument('--rep', action='store_true', help='RepConv training branches, merged at export (same phone speed)')
    ap.add_argument('--out', required=True)
    ap.add_argument('--steps', type=int, default=60000); ap.add_argument('--batch', type=int, default=16)
    ap.add_argument('--crop', type=int, help='input crop (default 128 unshuffle, 96 lite)')
    ap.add_argument('--lr', type=float, default=5e-4); ap.add_argument('--wd', type=float, default=1e-4)
    ap.add_argument('--warmup', type=int, default=1000); ap.add_argument('--ema', type=float, default=0.999)
    ap.add_argument('--lpips', type=float, default=0.0, help='weight of LPIPS (pip install lpips); 0 = off (default)')
    ap.add_argument('--init', default='teacher', choices=['teacher', 'random'], help='copy matching teacher layers first')
    ap.add_argument('--device', default='auto'); ap.add_argument('--amp', default='auto', choices=['auto', 'off', 'bf16', 'fp16'])
    ap.add_argument('--workers-threads', type=int, default=0, help='torch CPU threads (0 = default)')
    ap.add_argument('--log-every', type=int, default=100); ap.add_argument('--val-every', type=int, default=2000)
    ap.add_argument('--ckpt-every', type=int, default=2000); ap.add_argument('--resume', action='store_true')
    ap.add_argument('--seed', type=int, default=0)
    a = ap.parse_args()

    torch.manual_seed(a.seed)
    if a.workers_threads: torch.set_num_threads(a.workers_threads)
    dev = pick_device(a.device)
    student, cfg, cls = models.build(a.arch, a.feat, a.conv)
    unshuf = isinstance(student, models.UnshuffleSR)
    height = a.height or (720 if unshuf else 540)
    crop = a.crop or (128 if unshuf else 96)
    assert crop % 2 == 0
    os.makedirs(a.out, exist_ok=True)
    log = open(os.path.join(a.out, 'log.txt'), 'a')

    def say(s):
        print(s, flush=True); log.write(s + '\n'); log.flush()

    if dev.type == 'cuda':
        torch.backends.cudnn.benchmark = True
    tdev = dev
    if a.teacher_device != 'auto':
        tdev = torch.device(a.teacher_device)
    elif dev.type == 'cuda' and torch.cuda.device_count() > 1:
        tdev = torch.device('cuda', (dev.index or 0) + 1 if (dev.index or 0) + 1 < torch.cuda.device_count() else 0)
    teacher = net.load(teacher_weights(a.teacher, a.teacher_arch)).eval()
    for p in teacher.parameters(): p.requires_grad_(False)
    if a.init == 'teacher':  # the student always starts from x4v3's layers (x4plus has another layout)
        init_src = teacher if a.teacher_arch == 'x4v3' else net.load(teacher_weights('', 'x4v3'))
        say(f'init: {models.init_from_teacher(student, init_src)} layers copied from x4v3')
    if a.rep:
        models.make_rep(student)
    teacher.to(tdev); student.to(dev)
    ema = torch.optim.swa_utils.AveragedModel(student, multi_avg_fn=torch.optim.swa_utils.get_ema_multi_avg_fn(a.ema)) if a.ema > 0 else None

    if a.heights:
        hs = sorted({int(v) for v in a.heights.split(',')}, reverse=True)
        height = hs[0]
        # the smaller copies add 1.5x of the tallest frames' memory (360,288,240,180,144 = 2.5x in all): load fewer frames to stay under MAX_GB
        frames = data.mix_heights(data.load(a.data, height, a.every, a.per_video, max_gb=float(os.environ.get('MAX_GB', 6)) / 2.5), hs[1:])
    else:
        frames = data.load(a.data, height, a.every, a.per_video)
    rng = np.random.default_rng(a.seed + 1)
    idx = rng.permutation(len(frames))
    nval = max(1, min(len(frames) // 10, 32)) if len(frames) > 1 else 0
    val_frames = [frames[i] for i in idx[:nval]] or frames
    train = data.Crops([frames[i] for i in idx[nval:]] or frames, crop, a.seed)
    qlo, qhi = (int(v) for v in a.jpeg_q.split(','))
    val_c = data.Crops(val_frames, crop, 12345)
    val_x = torch.from_numpy(jpeg(val_c.uint8(32), a.jpeg, qlo, qhi, np.random.default_rng(99)).transpose(0, 3, 1, 2).astype(np.float32) / 255)

    amp = a.amp
    if amp == 'auto':
        amp = ('bf16' if torch.cuda.is_bf16_supported() else 'fp16') if dev.type == 'cuda' else 'off'
    adt = {'bf16': torch.bfloat16, 'fp16': torch.float16}.get(amp)
    scaler = torch.amp.GradScaler('cuda', enabled=(amp == 'fp16'))

    def ac(d=None):
        d = d or dev
        return torch.autocast(d.type, dtype=adt, enabled=adt is not None and d.type == 'cuda')

    def target(x):  # x on the teacher device
        with torch.no_grad(), ac(tdev):
            t = teacher(x).float()
        if unshuf:
            t = F.avg_pool2d(t, 2)
        return t.clamp(0, 1)

    jrng = np.random.default_rng(a.seed + 2)

    def make_batch():
        x = torch.from_numpy(jpeg(train.uint8(a.batch), a.jpeg, qlo, qhi, jrng).transpose(0, 3, 1, 2).astype(np.float32) / 255).to(tdev)
        return x.half(), target(x).half()  # fp16 in the buffer: half the memory, 8-bit-exact for the 0..1 inputs

    threaded = tdev != dev
    reuse = a.max_reuse or (8 if threaded else 4 if a.teacher_arch == 'x4plus' else 1)
    feed = TeacherFeed(make_batch, a.buffer if reuse > 1 else 1, reuse, threaded)
    with torch.no_grad():
        val_t = torch.cat([target(val_x[i:i + 8].to(tdev)).to(dev) for i in range(0, len(val_x), 8)])

    B = 8 if unshuf else 16  # border (output pixels) left out of the loss: crop edges differ between teacher and student

    def l1(s, t):
        return (s[..., B:-B, B:-B] - t[..., B:-B, B:-B]).abs().mean()

    def fft_l1(s, t):  # orthonormal spectra: same scale as pixel L1
        fs = torch.fft.rfft2(s[..., B:-B, B:-B].float(), norm='ortho'); ft = torch.fft.rfft2(t[..., B:-B, B:-B].float(), norm='ortho')
        return (fs - ft).abs().mean()

    lp = None
    if a.lpips > 0:
        import lpips
        lp = lpips.LPIPS(net='alex').to(dev).eval()

    opt = torch.optim.AdamW(student.parameters(), lr=a.lr, weight_decay=a.wd, betas=(0.9, 0.99))
    sched = torch.optim.lr_scheduler.LambdaLR(
        opt, lambda s: min(1.0, (s + 1) / max(1, a.warmup)) * 0.5 * (1 + math.cos(math.pi * min(1.0, s / max(1, a.steps)))))
    start, best = 0, -1.0
    last = os.path.join(a.out, 'last.pt')
    if a.resume and os.path.exists(last):
        ck = torch.load(last, map_location=dev, weights_only=False)
        student.load_state_dict(ck['model']); opt.load_state_dict(ck['opt']); sched.load_state_dict(ck['sched'])
        scaler.load_state_dict(ck['scaler'])
        if ema is not None and ck.get('ema_full'): ema.load_state_dict(ck['ema_full'])
        start, best = ck['step'], ck.get('best', -1.0)
        say(f'resumed at step {start}')
        old = ck.get('args') or {}
        if (old.get('heights'), old.get('height')) != (a.heights, a.height):
            best = -1.0  # another validation set now: the old best PSNR is not comparable, or best.pt would stay the old one
            say('source heights differ from the checkpoint\'s: best validation PSNR reset')

    def save(path, step):
        torch.save({'arch': a.arch, 'cls': cls, 'cfg': cfg, 'rep': a.rep, 'teacher_arch': a.teacher_arch, 'step': step, 'best': best,
                    'model': student.state_dict(),
                    'ema': ema.module.state_dict() if ema is not None else None, 'ema_full': ema.state_dict() if ema is not None else None,
                    'opt': opt.state_dict(), 'sched': sched.state_dict(), 'scaler': scaler.state_dict(), 'args': vars(a)}, path + '.tmp')
        os.replace(path + '.tmp', path)

    @torch.no_grad()
    def validate():
        m = ema.module if ema is not None else student
        m.eval(); ps, pb = [], []
        for i in range(0, len(val_x), 8):
            x = val_x[i:i + 8].to(dev); t = val_t[i:i + 8]
            with ac():
                s = m(x).float().clamp(0, 1)
            base = F.interpolate(x, scale_factor=student.scale, mode='bicubic', align_corners=False).clamp(0, 1)
            for o, acc in ((s, ps), (base, pb)):
                mse = ((o - t)[..., B:-B, B:-B] ** 2).mean(dim=(1, 2, 3))
                acc += (10 * torch.log10(1 / mse.clamp_min(1e-10))).tolist()
        student.train()
        return float(np.mean(ps)), float(np.mean(pb))

    say(f'{cls} {cfg} params {models.count_params(student)} rep {a.rep} | device {dev} amp {amp} | crop {crop} batch {a.batch} '
        f'| frames {len(frames)} (val {nval}) height {height} | steps {a.steps}')
    say(f'teacher {a.teacher_arch} on {tdev} ({"background thread" if threaded else "same device"}), reuse <= {reuse}, '
        f'jpeg {a.jpeg} q{a.jpeg_q}, fft {a.fft}, lpips {a.lpips}')
    student.train()
    t0, run = time.time(), 0.0
    for step in range(start, a.steps):
        x, t = feed.get(dev)
        with ac():
            s = student(x).float()
            loss = l1(s, t)
            if a.fft > 0:
                loss = loss + a.fft * fft_l1(s, t)
            if lp is not None:
                loss = loss + a.lpips * lp(s[..., B:-B, B:-B] * 2 - 1, t[..., B:-B, B:-B] * 2 - 1).mean()
        opt.zero_grad(set_to_none=True)
        scaler.scale(loss).backward()
        scaler.unscale_(opt); torch.nn.utils.clip_grad_norm_(student.parameters(), 1.0)
        scaler.step(opt); scaler.update(); sched.step()
        if ema is not None: ema.update_parameters(student)
        run += loss.item()
        n = step + 1
        if n % a.log_every == 0 or n == a.steps:
            dt = (time.time() - t0) / max(1, n - start)
            say(f'step {n:6d}  loss {run / a.log_every * 255:.3f} grey  lr {sched.get_last_lr()[0]:.2e}  {dt * 1000:.0f} ms/step  '
                f'eta {(a.steps - n) * dt / 3600:.2f} h  teacher batches {feed.made} (each used {feed.used / max(1, feed.made):.1f}x)'); run = 0.0
        if n % a.val_every == 0 or n == a.steps:
            p, pb = validate()
            say(f'val step {n}: student vs teacher PSNR {p:.2f} dB (bicubic {pb:.2f})')
            if p > best:
                best = p; save(os.path.join(a.out, 'best.pt'), n)
        if n % a.ckpt_every == 0 or n == a.steps:
            save(last, n)
    feed.stop = True
    say(f'done. best val PSNR vs teacher {best:.2f} dB -> {os.path.join(a.out, "best.pt")}')


if __name__ == '__main__':
    main()
