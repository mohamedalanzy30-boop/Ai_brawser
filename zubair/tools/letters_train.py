"""————— تعليمُ العين قراءةَ الحروف —————

يدرّب `LetterNet` (`brain/core/letters.py`) على الأسطر التي ولّدها
`letters_data.py`: صورةُ سطرٍ ونصُّه، لا غير. ولا يُخبَر أين يقع كلُّ حرفٍ.

    zubair letters-train --steps 12000

——— المقياس: نسبةُ خطأ الحروف (CER) ———

مسافةُ التحرير (إدراجٌ وحذفٌ واستبدال) بين ما قرأه وما هو مكتوب، مقسومةً على
عدد الحروف الحقيقية. صفرٌ كمال، وواحدٌ يعني أن كل حرفٍ أخطأ. وتُقاس على ثلاث
مجموعاتٍ لا واحدة، لأن واحدةً منها تكذب:

  • **التعليم** (مع التكبير العشوائي): يقول إن الشبكة تتعلّم أصلاً.
  • **التحقّق**: أسطرٌ بنصوصٍ لم تُرَ، بخطوط التعليم — يقيس القراءة لا الحفظ.
  • **الخطّ المحجوز**: خطٌّ لم تره قط — وهو الاختبار الصادق لما سيجيء من ملفٍّ
    ممسوحٍ بخطٍّ لا نعرفه.

ولا يُدَّعى شيءٌ فوق هذه الأرقام: هي على **أسطرٍ مولَّدة نظيفةٍ نسبياً**، لا على
ورقٍ ممسوح بجوّالٍ في ضوءٍ سيّئ. والفرقُ بين الاثنين يُقاس على صفحاتٍ بعد
التركيب كله (انظر `tests/test_scan.py`)، لا يُفترَض.
"""

from __future__ import annotations

import argparse
import time
from itertools import pairwise
from pathlib import Path

import numpy as np

from ..brain.core import letters as L

DEFAULT_DATA = Path(r"C:\arabic-corpus\letters")
DEFAULT_SAVE = Path(__file__).resolve().parents[1] / "brain" / "data" / "letters.npz"


# ————— البيانات —————


class Lines:
    """أسطرٌ محمّلة: صورةٌ (٣٢×عرض) ونصٌّ، بلا نسخٍ زائدة."""

    def __init__(self, path: Path) -> None:
        z = np.load(path)
        self.widths = z["widths"]
        offs = np.concatenate([[0], np.cumsum(self.widths.astype(np.int64) * L.LINE_H)])
        pixels = z["pixels"]
        self.images = [
            pixels[offs[i] : offs[i + 1]].reshape(L.LINE_H, int(self.widths[i]))
            for i in range(len(self.widths))
        ]
        self.texts = z["texts"].tolist()
        # التسميةُ بترتيب **الصورة** لا ترتيب القراءة: الشبكةُ تمسح من اليسار، وCTC يشترط
        # محاذاةً رتيبة (انظر `letters.visual`). والنصوصُ المخزَّنة تبقى بترتيب القراءة.
        self.labels = [L.encode(L.visual(t)) for t in self.texts]
        self.fonts = z["fonts"].tolist()

    def __len__(self) -> int:
        return len(self.images)


def _shift_rows(img: np.ndarray, shifts: np.ndarray) -> np.ndarray:
    """يزيح كل صفٍّ بمقداره (موجبٌ ← يميناً) ويملأ الفراغ بالورق."""
    w = img.shape[1]
    cols = np.arange(w)[None, :] - shifts[:, None]
    ok = (cols >= 0) & (cols < w)
    return np.where(ok, np.take_along_axis(img, np.clip(cols, 0, w - 1), axis=1), 0.0)


def augment(img: np.ndarray, rng: np.random.Generator, k: float = 1.0) -> np.ndarray:
    """ما يفعله الورقُ والماسحُ بالسطر النظيف، بعضُه في كل مرّة وبمقاديرَ عشوائية.

    وبلا هذا تحفظ الشبكةُ حوافَّ الخطّ المرسوم على الحاسوب، ولا يصلها ورقٌ قطّ.

    و`k` قسوةُ التشويه من ٠ إلى ١: تضرب احتمالَ كلّ تشويهٍ ومقدارَه. وبها يبدأ التعليم
    من سطورٍ نظيفةٍ ثم تُشتدّ — فشبكةٌ تُقذَف بأقسى التشويه منذ أوّل خطوةٍ تبقى على
    هضبةٍ لا تنكسر (قِيس ذلك: ٦٠٠ خطوةٍ بلا تحسّن على الأسطر المشوّهة كلِّها).
    """
    a = img.astype(np.float32) / 255.0
    if k <= 0:
        return a
    h, w = a.shape

    def happens(p: float) -> bool:
        return bool(rng.random() < p * k)

    if happens(0.7):  # عرضٌ مختلف: مسافةٌ بين الحروف، وتباينُ الماسحات
        nw = max(8, round(w * rng.uniform(1 - 0.15 * k, 1 + 0.15 * k)))
        a = L.area_resize(a, h, nw)
    if happens(0.7):  # سطرٌ غير مركَّز تماماً
        reach = max(1, round(3 * k))
        dy = int(rng.integers(-reach, reach + 1))
        a = np.roll(a, dy, axis=0)
        if dy > 0:
            a[:dy] = 0
        elif dy < 0:
            a[dy:] = 0
    if happens(0.4):  # ورقٌ مائل قليلاً
        slope = rng.uniform(-0.15 * k, 0.15 * k)
        a = _shift_rows(a, np.round(slope * (np.arange(h) - h / 2)).astype(int))
    if happens(0.4):  # ضبابيّة
        p = np.pad(a, ((0, 0), (1, 1)))
        a = 0.25 * p[:, :-2] + 0.5 * p[:, 1:-1] + 0.25 * p[:, 2:]
        p = np.pad(a, ((1, 1), (0, 0)))
        a = 0.25 * p[:-2] + 0.5 * p[1:-1] + 0.25 * p[2:]
    if happens(0.25):  # حبرٌ أثخن
        p = np.pad(a, 1)
        a = np.maximum.reduce([p[i : i + h, j : j + a.shape[1]] for i in range(3) for j in range(3)])
    elif happens(0.15):  # حبرٌ أنحف
        p = np.pad(a, 1)
        a = np.minimum.reduce([p[i : i + h, j : j + a.shape[1]] for i in range(3) for j in range(3)])
    a = a * rng.uniform(1 - 0.4 * k, 1.0)
    if happens(0.6):
        a = a + rng.normal(0, rng.uniform(0.02, 0.15) * k, a.shape).astype(np.float32)
    if happens(0.2):
        a = (a > rng.uniform(0.3, 0.6)).astype(np.float32)
    if happens(0.2):
        a = a + (rng.random(a.shape) < 0.002).astype(np.float32)
    return np.clip(a, 0.0, 1.0).astype(np.float32)


def pad_batch(strips: list[np.ndarray]) -> tuple[np.ndarray, np.ndarray]:
    widths = np.array([s.shape[1] for s in strips])
    out = np.zeros((len(strips), L.LINE_H, int(widths.max())), np.float32)
    for i, s in enumerate(strips):
        out[i, :, : s.shape[1]] = s
    return out, widths


def batches(data: Lines, size: int, rng: np.random.Generator, pool: np.ndarray | None = None):
    """دفعاتٌ من أسطرٍ متقاربة العرض (فلا يُهدَر حسابٌ على حشو) بترتيبٍ عشوائي.

    و`pool` أرقامُ الأسطر المتاحة الآن (وإلا كلُّها): بها يتدرّج المنهجُ بحجم العيّنة.
    """
    order = rng.permutation(pool if pool is not None else np.arange(len(data)))
    for start in range(0, len(order), size * 24):
        chunk = order[start : start + size * 24]
        chunk = chunk[np.argsort(data.widths[chunk])]
        groups = [chunk[i : i + size] for i in range(0, len(chunk), size)]
        rng.shuffle(groups)
        yield from groups


def ctc_fits(label: list[int], steps: int) -> bool:
    """أتتّسع مواضعُ المخرج لهذا النصّ في CTC؟

    لا يكفي أن يكون النصُّ أقصرَ من المواضع: بين حرفين متماثلين متجاورين («لل»، «١١») يلزم
    فراغٌ (`BLANK`) وإلا دُمجا حرفاً واحداً، فأقصرُ محاذاةٍ = الطول + عددُ التكرارات المتجاورة.
    وكان المرشّحُ يفحص الطولَ وحده فيمرّ سطرٌ لا محاذاةَ له أصلاً (أُعيد إنتاجُه بتدقيق 2026-09-23):
    خسارتُه ١e30 تُغرق الدفعة (سطرٌ سليمٌ معه خسارتُه ١٦٫٧ فلا يُرى)، وتدرّجُه بلا معنى — صفوفُه
    مجموعُها ‎−٦ لا صفر، وأكبرُه ٣٫٩٩ والسليمُ دون ١. و`ctc_loss_grad` نفسُها لا تُمَسّ.
    """
    repeats = sum(1 for a, b in pairwise(label) if a == b)
    return len(label) + repeats <= steps


# ————— القياس —————


def edit_distance(a: str, b: str) -> int:
    prev = list(range(len(b) + 1))
    for i, ca in enumerate(a, 1):
        cur = [i]
        for j, cb in enumerate(b, 1):
            cur.append(min(prev[j] + 1, cur[j - 1] + 1, prev[j - 1] + (ca != cb)))
        prev = cur
    return prev[-1]


def predict(net: L.LetterNet, images: list[np.ndarray], batch: int = 32) -> list[str]:
    order = np.argsort([im.shape[1] for im in images])
    out: list[str] = [""] * len(images)
    for i in range(0, len(order), batch):
        idx = order[i : i + batch]
        x, widths = pad_batch([images[j].astype(np.float32) / 255.0 for j in idx])
        logits = net.forward(x, widths)
        for k, j in enumerate(idx):
            steps = net.steps_for(int(widths[k]))
            out[j] = L.visual(L.decode_greedy(logits[k, :steps].argmax(axis=1)))
    return out


def cer(net: L.LetterNet, data: Lines, limit: int | None = None) -> tuple[float, float]:
    """(نسبةُ خطأ الحروف، ونسبةُ الأسطر المقروءة حرفاً بحرف)."""
    n = len(data) if limit is None else min(limit, len(data))
    got = predict(net, data.images[:n])
    errors = sum(edit_distance(g, t) for g, t in zip(got, data.texts[:n], strict=True))
    chars = sum(len(t) for t in data.texts[:n])
    exact = sum(g == t for g, t in zip(got, data.texts[:n], strict=True))
    return errors / max(1, chars), exact / max(1, n)


# ————— التعليم —————


class Adam:
    def __init__(self, params: dict[str, np.ndarray], b1: float = 0.9, b2: float = 0.999) -> None:
        self.m = {k: np.zeros_like(v) for k, v in params.items()}
        self.v = {k: np.zeros_like(v) for k, v in params.items()}
        self.b1, self.b2, self.t = b1, b2, 0

    def step(self, params: dict[str, np.ndarray], grads: dict[str, np.ndarray], lr: float) -> None:
        self.t += 1
        c1, c2 = 1 - self.b1**self.t, 1 - self.b2**self.t
        for k, g in grads.items():
            self.m[k] = self.b1 * self.m[k] + (1 - self.b1) * g
            self.v[k] = self.b2 * self.v[k] + (1 - self.b2) * g * g
            params[k] -= (lr * (self.m[k] / c1) / (np.sqrt(self.v[k] / c2) + 1e-8)).astype(np.float32)


def train(args: argparse.Namespace) -> None:
    data = Path(args.data)
    train_set = Lines(data / "train.npz")
    val_set = Lines(data / "val.npz")
    held_path = data / "held.npz"
    held_set = Lines(held_path) if held_path.exists() else None
    print(
        f"تعليم {len(train_set)} سطراً، تحقّق {len(val_set)}"
        + (f"، خطٌّ محجوز {len(held_set)}" if held_set else "")
    )

    rng = np.random.default_rng(args.seed)
    net = L.LetterNet.load(Path(args.resume)) if args.resume else L.LetterNet(args.seed)
    opt = Adam(net.params)
    step, started, best = 0, time.time(), 9.9
    running: list[float] = []

    # ————— منهجٌ بحجم العيّنة —————
    #
    # قِيس: شبكةٌ تُقذَف بثلاثين ألف سطرٍ من أوّل خطوة تبقى على هضبةٍ (خسارةٌ ٢٫٩ لكل حرف
    # = تنبّؤٌ بتوزيع الحروف دون النظر إلى الصورة) أكثر من ١٥٠٠ خطوة، بمعمارَين مختلفَين؛
    # وهي نفسُها تحفظ ٦٤ سطراً بطول عادي في ٣٠٠ خطوة. فطولُ الهضبة يزداد مع تنوّع البيانات.
    # فتبدأ بمجموعةٍ صغيرة تنكسر عندها الهضبةُ سريعاً، فتصير الشبكةُ تنظر إلى الصورة، ثم
    # تُوسَّع مرحلةً مرحلة. ولا يُنتقَل قبل أن تنزل الخسارةُ دون العتبة (أو ينفد صبرُ المرحلة).
    permutation = rng.permutation(len(train_set))
    stages = [n for n in args.stages if n < len(train_set)] + [len(train_set)]
    stage, stage_start, final_start = 0, 0, None

    while step < args.steps:
        pool = permutation[: stages[stage]]
        if stage == len(stages) - 1 and final_start is None:
            final_start = step
        for idx in batches(train_set, args.batch, rng, pool):
            if step >= args.steps:
                break
            since_full = 0 if final_start is None else step - final_start
            hardness = min(1.0, max(0.0, (since_full - args.aug_start) / max(1, args.aug_ramp)))
            x, widths = pad_batch([augment(train_set.images[i], rng, hardness) for i in idx])
            labels = [train_set.labels[i] for i in idx]
            steps_ = np.array([net.steps_for(int(w)) for w in widths])
            if not all(ctc_fits(lab, int(s)) for lab, s in zip(labels, steps_, strict=True)):
                continue  # سطرٌ لا يتّسع لنصّه وتكراراته (`ctc_fits`): CTC لا يُعرَّف له

            logits = net.forward(x, widths)
            loss, dlogits, chars = L.ctc_loss_grad(logits, steps_, labels)
            grads = net.backward(dlogits / max(1, chars))
            norm = float(np.sqrt(sum(float((g * g).sum()) for g in grads.values())))
            if norm > 5.0:
                grads = {k: g * (5.0 / norm) for k, g in grads.items()}

            warm = min(1.0, (step + 1) / 300)
            decay = 0.5 * (1 + np.cos(np.pi * min(1.0, step / args.steps)))
            lr = args.lr * warm * (0.03 + 0.97 * decay)
            opt.step(net.params, grads, lr)
            step += 1
            running.append(loss / max(1, chars))

            if step % 50 == 0:
                rate = step / (time.time() - started)
                print(
                    f"خطوة {step:>6}  مرحلة {stages[stage]:>5} سطراً  خسارة/حرف "
                    f"{np.mean(running[-50:]):.3f}  lr {lr:.5f}  {rate:.2f} خطوة/ث",
                    flush=True,
                )
            if (
                stage < len(stages) - 1
                and step - stage_start >= 60
                and (np.mean(running[-60:]) < args.gate or step - stage_start >= args.stage_cap)
            ):
                stage += 1
                stage_start = step
                print(f"  ▸ ننتقل إلى مرحلة {stages[stage]} سطراً", flush=True)
                break
            if step % args.eval_every == 0 or step == args.steps:
                v_cer, v_exact = cer(net, val_set, 400)
                line = f"  ▸ تحقّق: CER {v_cer:.4f}  أسطر سليمة {v_exact:.1%}"
                if held_set:
                    h_cer, h_exact = cer(net, held_set, 400)
                    line += f"   |  خطٌّ محجوز: CER {h_cer:.4f}  أسطر سليمة {h_exact:.1%}"
                print(line, flush=True)
                if v_cer < best:
                    best = v_cer
                    Path(args.save).parent.mkdir(parents=True, exist_ok=True)
                    net.save(Path(args.save), {"steps": step, "val_cer": v_cer})
                    print(f"  ▸ حُفظت الأوزان ← {args.save}", flush=True)

    print("انتهى. أفضل CER تحقّق:", f"{best:.4f}")


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description="يعلّم العين قراءة الحروف من أسطرٍ مولَّدة")
    ap.add_argument("--data", default=str(DEFAULT_DATA))
    ap.add_argument("--save", default=str(DEFAULT_SAVE))
    ap.add_argument("--resume", default="")
    ap.add_argument("--steps", type=int, default=12000)
    ap.add_argument("--batch", type=int, default=32)
    ap.add_argument("--lr", type=float, default=0.002)
    ap.add_argument("--eval-every", type=int, default=500)
    ap.add_argument("--aug-start", type=int, default=1500, help="خطوةُ بدء التشويه (قبلها سطورٌ نظيفة)")
    ap.add_argument("--aug-ramp", type=int, default=3000, help="كم خطوةً حتى تبلغ قسوتُه كاملَها")
    ap.add_argument("--stages", type=int, nargs="+", default=[96, 384, 1536, 6144], help="أحجام مراحل المنهج")
    ap.add_argument("--gate", type=float, default=0.7, help="خسارة/حرف التي تُنتقَل دونها إلى المرحلة التالية")
    ap.add_argument("--stage-cap", type=int, default=1500, help="أقصى خطواتٍ في مرحلة قبل الانتقال قسراً")
    ap.add_argument("--seed", type=int, default=7)
    train(ap.parse_args(argv))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
