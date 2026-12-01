"""Distil the current video model (Real-ESRGAN realesr-general-x4v3) into a phase 4 student (models.py).

Target = what the app would show if x4v3 itself ran on the frame:
  lite*      : teacher x4 of the crop (the app's AvgPool/Resize tail is fixed and added at export, so it is not trained)
  unshuf720  : teacher x4 of the 720p crop, then 2x2 average (= tools/fix_model.py's tail for a 0.5 shrink) -> 2x = the screen
Loss L1 (+ optional LPIPS, off by default), AdamW, warm-up + cosine LR, EMA of the weights, AMP on CUDA, checkpoints + resume.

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

TEACHER_URL = 'https://github.com/xinntao/Real-ESRGAN/releases/download/v0.2.5.0/realesr-general-x4v3.pth'


def pick_device(name):
    if name != 'auto':
        return torch.device(name)
    if torch.cuda.is_available():
        return torch.device('cuda')
    if getattr(torch.backends, 'mps', None) and torch.backends.mps.is_available():
        return torch.device('mps')
    return torch.device('cpu')


def teacher_weights(path):
    if path and os.path.exists(path):
        return path
    path = path or os.path.join(HERE, 'out', 'realesr-general-x4v3.pth')
    os.makedirs(os.path.dirname(path), exist_ok=True)
    print('downloading teacher weights', TEACHER_URL, flush=True)
    torch.hub.download_url_to_file(TEACHER_URL, path)
    return path


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument('--arch', required=True, help='preset: ' + ', '.join(models.PRESETS) + ' (or unshuffle / litesr with --feat/--conv)')
    ap.add_argument('--feat', type=int, help='override num_feat'); ap.add_argument('--conv', type=int, help='override num_conv')
    ap.add_argument('--data', nargs='+', required=True, help='video files, image files, folders, or raw.rgb:WxH')
    ap.add_argument('--height', type=int, help='source frame height the student sees (default 720 unshuffle, 540 lite)')
    ap.add_argument('--every', type=int, default=15, help='take every N-th video frame'); ap.add_argument('--per-video', type=int, default=200)
    ap.add_argument('--teacher', default='', help='realesr-general-x4v3.pth (downloaded if missing)')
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

    teacher = net.load(teacher_weights(a.teacher)).to(dev).eval()
    for p in teacher.parameters(): p.requires_grad_(False)
    if a.init == 'teacher':
        say(f'init: {models.init_from_teacher(student, teacher.cpu())} layers copied from the teacher'); teacher.to(dev)
    student.to(dev)
    ema = torch.optim.swa_utils.AveragedModel(student, multi_avg_fn=torch.optim.swa_utils.get_ema_multi_avg_fn(a.ema)) if a.ema > 0 else None

    frames = data.load(a.data, height, a.every, a.per_video)
    rng = np.random.default_rng(a.seed + 1)
    idx = rng.permutation(len(frames))
    nval = max(1, min(len(frames) // 10, 32)) if len(frames) > 1 else 0
    val_frames = [frames[i] for i in idx[:nval]] or frames
    train = data.Crops([frames[i] for i in idx[nval:]] or frames, crop, a.seed)
    val_x = torch.from_numpy(data.Crops(val_frames, crop, 12345)(32))

    amp = a.amp
    if amp == 'auto':
        amp = ('bf16' if torch.cuda.is_bf16_supported() else 'fp16') if dev.type == 'cuda' else 'off'
    adt = {'bf16': torch.bfloat16, 'fp16': torch.float16}.get(amp)
    scaler = torch.amp.GradScaler('cuda', enabled=(amp == 'fp16'))

    def ac():
        return torch.autocast(dev.type, dtype=adt, enabled=adt is not None)

    def target(x):
        with torch.no_grad(), ac():
            t = teacher(x).float()
        if unshuf:
            t = F.avg_pool2d(t, 2)
        return t.clamp(0, 1)

    B = 8 if unshuf else 16  # border (output pixels) left out of the loss: crop edges differ between teacher and student

    def l1(s, t):
        return (s[..., B:-B, B:-B] - t[..., B:-B, B:-B]).abs().mean()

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

    def save(path, step):
        torch.save({'arch': a.arch, 'cls': cls, 'cfg': cfg, 'step': step, 'best': best, 'model': student.state_dict(),
                    'ema': ema.module.state_dict() if ema is not None else None, 'ema_full': ema.state_dict() if ema is not None else None,
                    'opt': opt.state_dict(), 'sched': sched.state_dict(), 'scaler': scaler.state_dict(), 'args': vars(a)}, path + '.tmp')
        os.replace(path + '.tmp', path)

    @torch.no_grad()
    def validate():
        m = ema.module if ema is not None else student
        m.eval(); ps, pb = [], []
        for i in range(0, len(val_x), 8):
            x = val_x[i:i + 8].to(dev); t = target(x)
            with ac():
                s = m(x).float().clamp(0, 1)
            base = F.interpolate(x, scale_factor=student.scale, mode='bicubic', align_corners=False).clamp(0, 1)
            for o, acc in ((s, ps), (base, pb)):
                mse = ((o - t)[..., B:-B, B:-B] ** 2).mean(dim=(1, 2, 3))
                acc += (10 * torch.log10(1 / mse.clamp_min(1e-10))).tolist()
        student.train()
        return float(np.mean(ps)), float(np.mean(pb))

    say(f'{cls} {cfg} params {models.count_params(student)} | device {dev} amp {amp} | crop {crop} batch {a.batch} '
        f'| frames {len(frames)} (val {nval}) height {height} | steps {a.steps}')
    student.train()
    t0, run = time.time(), 0.0
    for step in range(start, a.steps):
        x = torch.from_numpy(train(a.batch)).to(dev, non_blocking=True)
        t = target(x)
        with ac():
            s = student(x).float()
            loss = l1(s, t)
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
            say(f'step {n:6d}  L1 {run / a.log_every * 255:.3f} grey  lr {sched.get_last_lr()[0]:.2e}  {dt * 1000:.0f} ms/step  '
                f'eta {(a.steps - n) * dt / 3600:.2f} h'); run = 0.0
        if n % a.val_every == 0 or n == a.steps:
            p, pb = validate()
            say(f'val step {n}: student vs teacher PSNR {p:.2f} dB (bicubic {pb:.2f})')
            if p > best:
                best = p; save(os.path.join(a.out, 'best.pt'), n)
        if n % a.ckpt_every == 0 or n == a.steps:
            save(last, n)
    say(f'done. best val PSNR vs teacher {best:.2f} dB -> {os.path.join(a.out, "best.pt")}')


if __name__ == '__main__':
    main()
