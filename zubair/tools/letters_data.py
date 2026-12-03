"""————— أمثلةُ تعليم العين: أسطرٌ عربيةٌ يرسمها المتصفّح، وبايثون يطبّعها —————

القارئُ (`brain/core/letters.py`) يتعلّم من **صورةِ سطرٍ ونصِّه**. ولا سبيلَ إلى
آلاف الصفحات الممسوحة المصحَّحة، فتُولَّد: نصٌّ حقيقيّ من مدوّنة ويكيبيديا،
مرسومٌ بخطوطٍ عربيةٍ حقيقية.

——— ولماذا المتصفّح هو الراسم ———

رسمُ العربية المتّصلة (اختيارُ شكل كل حرفٍ بحسب موضعه، والاتجاهُ من اليمين)
صناعةٌ لا تُكتب من الصفر في يومٍ، وقد كتبها المتصفّح. وهذا هو **المبدأ نفسه**
في `eyes.py`: المتصفّح يفكّ الصورة، وبايثون يستقبل أرقاماً. هنا المتصفّح يرسم،
وبايثون يستقبل أرقاماً. ولا شيء من هذا يصل الجوال: الجوال لا يرسم نصّاً ليقرأه،
بل يقرأ صفحةً وصلته.

    zubair letters-data           ← يشغّل خادماً محلياً على 8019 ويطبع الرابط
    (يُفتَح الرابط في أيّ متصفّحٍ على الجهاز نفسه، ويُترَك مفتوحاً حتى ينتهي)

——— ما يُولَّد ———

  • سطورُ تعليمٍ بثمانية خطوط، وسطورُ تحقّقٍ بها نفسِها (نصوصٌ لم يرها في التعليم)
  • **وسطورٌ بخطٍّ حُجِز كلُّه**: هي الاختبار الصادق، لأن السطور المولَّدة بخطوط
    التعليم نفسها تقيس الحفظ لا القراءة.
  • مقياسُ كل خطٍّ يُقاس (وسيطُ ارتفاع أسطره) قبل التوليد، ويُطبَّع به كل سطر:
    كما يُطبَّع سطرُ الصفحة الحقيقية بوسيط أسطرها — وإلا تعلّمت الشبكة مقياساً
    لا يصله شيءٌ يوماً.
"""

from __future__ import annotations

import gzip
import json
import random
import re
import sqlite3
import struct
import threading
import time
from dataclasses import dataclass, field
from pathlib import Path

import numpy as np

from ..brain.core import letters as L

DEFAULT_DB = Path(r"C:\arabic-corpus\corpus.db")
DEFAULT_OUT = Path(r"C:\arabic-corpus\letters")

#: خطوطُ التعليم. وكلُّ ما يُذكر هنا يُتحقَّق من وجوده في المتصفّح قبل الرسم.
FONTS = [
    "Traditional Arabic",
    "Simplified Arabic",
    "Andalus",
    "Sakkal Majalla",
    "Arabic Typesetting",
    "Tahoma",
    "Arial",
    "Segoe UI",
    "Times New Roman",
]

#: الخطُّ المحجوز — لا يدخل التعليم أبداً، وبه وحده يُقاس التعميم على خطٍّ لم يُرَ
HELD_OUT = "Times New Roman"

RENDER_SIZE = 72
BATCH = 48


# ————— نصوص من المدوّنة —————

_SENTENCE = re.compile(r"[\n.!؟?؛]+")


def sample_lines(db: Path, count: int, seed: int) -> list[str]:
    """أسطرٌ من نصّ ويكيبيديا: نافذةٌ من ٣–٩ كلماتٍ من جملةٍ عشوائية، طولُها ١٢–٥٠ حرفاً."""
    import zstandard as zstd

    rng = random.Random(seed)
    conn = sqlite3.connect(f"file:{db}?mode=ro", uri=True)
    try:
        dict_bytes = conn.execute("SELECT v FROM meta WHERE k = 'dict'").fetchone()[0]
        low, high = conn.execute("SELECT min(rowid), max(rowid) FROM articles").fetchone()
        decomp = zstd.ZstdDecompressor(dict_data=zstd.ZstdCompressionDict(dict_bytes))
        out: list[str] = []
        seen: set[str] = set()
        while len(out) < count:
            row = conn.execute(
                "SELECT text FROM articles WHERE rowid >= ? LIMIT 1", (rng.randint(low, high),)
            ).fetchone()
            if row is None:
                continue
            text = decomp.decompress(row[0]).decode("utf-8")
            sentences = [s.strip() for s in _SENTENCE.split(text) if len(s.split()) >= 4]
            rng.shuffle(sentences)
            for sentence in sentences[:6]:
                words = sentence.split()
                n = rng.randint(3, 9)
                start = rng.randint(0, max(0, len(words) - n))
                line = L.clean(" ".join(words[start : start + n]))
                if line and 12 <= len(line) <= 50 and line not in seen:
                    seen.add(line)
                    out.append(line)
                    if len(out) >= count:
                        break
        return out
    finally:
        conn.close()


# ————— الخادم —————

_PAGE = r"""<!doctype html><html lang="ar"><meta charset="utf-8"><title>رسم أمثلة</title>
<body style="font:16px sans-serif;background:#111;color:#ddd;padding:20px">
<h3>رسم أمثلة تعليم العين</h3><pre id="log">…</pre>
<script>
const log = (s) => { document.getElementById('log').textContent = s; };
const SIZE = %(size)d;

// خطٌّ غائب يُرسَم ببديله — فلا يُصدَّق اسمُه: يُقارَن عرضُ نصٍّ عربي به بعرضه بلا اسم.
function present(font) {
  const c = document.createElement('canvas').getContext('2d');
  const probe = 'سلام عليكم ورحمة الله';
  c.font = `${SIZE}px monospace`; const base = c.measureText(probe).width;
  c.font = `${SIZE}px "${font}", monospace`;
  return Math.abs(c.measureText(probe).width - base) > 0.5;
}

const canvas = document.createElement('canvas');
const ctx = canvas.getContext('2d', { willReadFrequently: true });

function render(item) {
  const font = `${item.bold ? 'bold ' : ''}${SIZE}px "${item.font}"`;
  ctx.font = font; ctx.direction = 'rtl'; ctx.textAlign = 'right'; ctx.textBaseline = 'alphabetic';
  const w = Math.ceil(ctx.measureText(item.text).width) + 60;
  const h = Math.ceil(SIZE * 2.4);
  canvas.width = w; canvas.height = h;
  ctx.fillStyle = '#fff'; ctx.fillRect(0, 0, w, h);
  ctx.fillStyle = '#000';
  ctx.font = font; ctx.direction = 'rtl'; ctx.textAlign = 'right'; ctx.textBaseline = 'alphabetic';
  ctx.fillText(item.text, w - 30, Math.round(SIZE * 1.5));
  const data = ctx.getImageData(0, 0, w, h).data;
  let r0 = h, r1 = -1, c0 = w, c1 = -1;
  for (let y = 0; y < h; y++) for (let x = 0; x < w; x++) {
    if (data[(y * w + x) * 4] < 250) {
      if (y < r0) r0 = y; if (y > r1) r1 = y; if (x < c0) c0 = x; if (x > c1) c1 = x;
    }
  }
  if (r1 < 0) return new Uint8Array([0,0,0,0]);
  r0 = Math.max(0, r0 - 4); r1 = Math.min(h - 1, r1 + 4); c0 = Math.max(0, c0 - 4); c1 = Math.min(w - 1, c1 + 4);
  const oh = r1 - r0 + 1, ow = c1 - c0 + 1;
  const out = new Uint8Array(4 + oh * ow);
  new DataView(out.buffer).setUint16(0, oh, true); new DataView(out.buffer).setUint16(2, ow, true);
  let k = 4;
  for (let y = r0; y <= r1; y++) for (let x = c0; x <= c1; x++) out[k++] = data[(y * w + x) * 4];
  return out;
}

async function gz(buf) {
  const s = new Blob([buf]).stream().pipeThrough(new CompressionStream('gzip'));
  return await new Response(s).arrayBuffer();
}

(async () => {
  const have = %(fonts)s.filter(present);
  await fetch('/fonts', { method: 'POST', body: JSON.stringify(have) });
  log('الخطوط الموجودة: ' + have.join('، '));
  for (;;) {
    const job = await (await fetch('/job')).json();
    if (job.done) { log('انتهى — ' + job.summary); return; }
    if (job.id < 0) { log(job.progress); await new Promise(r => setTimeout(r, 300)); continue; }
    const parts = job.items.map(render);
    let total = 0; for (const p of parts) total += p.length;
    const body = new Uint8Array(total); let o = 0;
    for (const p of parts) { body.set(p, o); o += p.length; }
    await fetch('/put?id=' + job.id, { method: 'POST', body: await gz(body) });
    log(job.progress);
  }
})();
</script></body></html>"""


@dataclass
class Builder:
    """حالةُ الخادم: أيُّ عملٍ يُرسَل للمتصفّح الآن، وما عاد منه."""

    db: Path
    out: Path
    train: int
    val: int
    held: int
    seed: int = 1
    available: list[str] = field(default_factory=list)
    scales: dict[str, float] = field(default_factory=dict)
    finished: threading.Event = field(default_factory=threading.Event)

    def __post_init__(self) -> None:
        self._lock = threading.Lock()
        self._jobs: list[dict] = []
        self._pending: dict[int, dict] = {}
        self._next = 0
        self._store: dict[str, list[tuple[np.ndarray, str, str]]] = {}
        self._phase = "wait"
        self._rng = random.Random(self.seed)
        self._started = time.time()
        self._done = 0
        self._total = 0

    # ——— مراحل ———

    def register_fonts(self, have: list[str]) -> None:
        with self._lock:
            self.available = [f for f in FONTS if f in have]
            if HELD_OUT not in self.available:
                print(f"! الخطّ المحجوز «{HELD_OUT}» غير موجود في المتصفّح — لا اختبارَ لخطٍّ جديد")
            print("الخطوط:", "، ".join(self.available))
            texts = sample_lines(self.db, 400, self.seed + 99)
            self._calib_texts = texts
            for font in self.available:
                self._enqueue(
                    "calib",
                    [{"text": t, "font": font, "bold": False} for t in texts[:32]],
                    font=font,
                )
            self._phase = "calib"

    def _enqueue(self, kind: str, items: list[dict], font: str | None = None) -> None:
        self._jobs.append({"id": self._next, "kind": kind, "items": items, "font": font})
        self._next += 1

    def _plan(self) -> None:
        """بعد معايرة المقاييس: أسطرُ التعليم والتحقّق والخطّ المحجوز."""
        train_fonts = [f for f in self.available if f != HELD_OUT]
        need = self.train + self.val + self.held
        texts = sample_lines(self.db, need, self.seed)
        parts = {
            "train": (texts[: self.train], train_fonts),
            "val": (texts[self.train : self.train + self.val], train_fonts),
            "held": (texts[self.train + self.val :], [HELD_OUT] if HELD_OUT in self.available else []),
        }
        for name, (lines, fonts) in parts.items():
            if not fonts:
                continue
            items = [
                {
                    "text": t,
                    "font": self._rng.choice(fonts),
                    "bold": self._rng.random() < 0.2,
                    "split": name,
                }
                for t in lines
            ]
            for i in range(0, len(items), BATCH):
                self._enqueue("data", items[i : i + BATCH])
        self._total = sum(len(j["items"]) for j in self._jobs if j["kind"] == "data")
        self._phase = "data"

    # ——— طلبات المتصفّح ———

    def next_job(self) -> dict:
        with self._lock:
            if self._phase == "wait":
                return {"id": -1, "items": [], "progress": "بانتظار الخطوط", "done": False}
            if self._phase == "calib" and not self._jobs and not self._pending:
                self._plan()
            if not self._jobs:
                if self._pending:
                    return {"id": -1, "items": [], "progress": "بانتظار الباقي", "done": False}
                return {"done": True, "summary": self._summary()}
            job = self._jobs.pop(0)
            self._pending[job["id"]] = job
            return {
                "id": job["id"],
                "items": job["items"],
                "done": False,
                "progress": f"{self._done}/{self._total} سطراً — {self._phase}",
            }

    def put(self, job_id: int, body: bytes) -> None:
        raw = gzip.decompress(body)
        with self._lock:
            job = self._pending.pop(job_id)
            items = job["items"]
            arrays: list[np.ndarray | None] = []
            pos = 0
            for _ in items:
                h, w = struct.unpack_from("<HH", raw, pos)
                pos += 4
                arr = np.frombuffer(raw, np.uint8, h * w, pos).reshape(h, w) if h and w else None
                pos += h * w
                arrays.append(arr)

            if job["kind"] == "calib":
                bands = []
                for arr in arrays:
                    if arr is None:
                        continue
                    rows = np.flatnonzero((255 - arr).max(axis=1) > 64)
                    if rows.size:
                        bands.append(rows[-1] - rows[0] + 1)
                self.scales[job["font"]] = L.BAND / float(np.median(bands))
                print(
                    f"مقياس {job['font']}: وسيط الارتفاع {np.median(bands):.0f} ← {self.scales[job['font']]:.3f}"
                )
                return

            for item, arr in zip(items, arrays, strict=True):
                if arr is None:
                    continue
                jitter = (
                    float(np.exp(self._rng.uniform(np.log(0.8), np.log(1.25))))
                    if item["split"] == "train"
                    else 1.0
                )
                strip = L.fit_line(1.0 - arr.astype(np.float32) / 255.0, self.scales[item["font"]] * jitter)
                if strip is None:
                    continue
                self._store.setdefault(item["split"], []).append(
                    (np.round(strip * 255).astype(np.uint8), item["text"], item["font"])
                )
            self._done += len(items)
            if self._done % (BATCH * 20) == 0:
                rate = self._done / max(1e-6, time.time() - self._started)
                print(f"{self._done}/{self._total} ({rate:.0f} سطراً/ث)")
            if not self._jobs and not self._pending:
                self._save()

    def _summary(self) -> str:
        return "، ".join(f"{k} {len(v)}" for k, v in self._store.items())

    def _save(self) -> None:
        self.out.mkdir(parents=True, exist_ok=True)
        for name, rows in self._store.items():
            widths = np.array([r[0].shape[1] for r in rows], np.int32)
            flat = np.concatenate([r[0].reshape(-1) for r in rows])
            labels = [L.encode(r[1]) for r in rows]
            np.savez_compressed(
                self.out / f"{name}.npz",
                pixels=flat,
                widths=widths,
                label_flat=np.concatenate([np.array(x, np.int16) for x in labels]),
                label_lens=np.array([len(x) for x in labels], np.int32),
                fonts=np.array([r[2] for r in rows]),
                texts=np.array([r[1] for r in rows]),
            )
            print(f"حُفظ {name}: {len(rows)} سطراً ← {self.out / (name + '.npz')}")
        self.finished.set()


def build_app(builder: Builder):
    from starlette.applications import Starlette
    from starlette.requests import Request
    from starlette.responses import HTMLResponse, JSONResponse, Response
    from starlette.routing import Route

    async def page(_: Request) -> HTMLResponse:
        return HTMLResponse(_PAGE % {"size": RENDER_SIZE, "fonts": json.dumps(FONTS, ensure_ascii=False)})

    async def fonts(request: Request) -> Response:
        builder.register_fonts(json.loads(await request.body()))
        return Response(status_code=204)

    async def job(_: Request) -> JSONResponse:
        return JSONResponse(builder.next_job())

    async def put(request: Request) -> Response:
        builder.put(int(request.query_params["id"]), await request.body())
        return Response(status_code=204)

    return Starlette(
        routes=[
            Route("/", page),
            Route("/fonts", fonts, methods=["POST"]),
            Route("/job", job),
            Route("/put", put, methods=["POST"]),
        ]
    )


def main(argv: list[str] | None = None) -> int:
    import argparse

    import uvicorn

    ap = argparse.ArgumentParser(description="يولّد أمثلة تعليم العين: أسطراً عربية يرسمها المتصفّح")
    ap.add_argument("--db", type=Path, default=DEFAULT_DB)
    ap.add_argument("--out", type=Path, default=DEFAULT_OUT)
    ap.add_argument("--train", type=int, default=30000)
    ap.add_argument("--val", type=int, default=1500)
    ap.add_argument("--held", type=int, default=1500)
    ap.add_argument("--port", type=int, default=8019)
    args = ap.parse_args(argv)

    builder = Builder(args.db, args.out, args.train, args.val, args.held)
    server = uvicorn.Server(
        uvicorn.Config(build_app(builder), host="127.0.0.1", port=args.port, log_level="warning")
    )
    thread = threading.Thread(target=server.run, daemon=True)
    thread.start()
    print(f"افتح في المتصفّح: http://127.0.0.1:{args.port}/  — وابقِ الصفحة مفتوحة حتى ينتهي")
    builder.finished.wait()
    time.sleep(1)
    server.should_exit = True
    thread.join(timeout=5)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
