"""————— صفحاتُ اختبارٍ كاملة: ما يُقاس به قارئُ العين حقاً —————

أسطرُ `letters_data.py` نظيفةٌ ومقصوصةٌ ومطبَّعة، وهذا يجعل رقمَ CER عليها أجملَ
من الواقع. الاختبارُ الصادق **صفحةٌ كاملة** تمرّ على الطريق كلِّه: تقطيعُ الأسطر،
وتقديرُ الحجم، وقراءةُ كلِّ سطر — بعد أن أُفسدت كما يفعل الماسح: ضبابيّةٌ وضجيجٌ
وميلٌ خفيفٌ وضغطُ JPEG.

يرسمها المتصفّح (كما في `letters_data.py`) وتُلَفّ في PDF ممسوحٍ حقيقيّ: صفحتُه
صورةُ JPEG واحدة، لا نصَّ فيه أبداً. فيمرّ الاختبارُ على `pdf.page_images` أيضاً.

    python -m zubair.tools.letters_pages --font "Times New Roman" --out tests/fixtures
"""

from __future__ import annotations

import argparse
import gzip
import json
import threading
import time
from pathlib import Path

import numpy as np

from .letters_data import DEFAULT_DB, sample_lines

_PAGE = r"""<!doctype html><meta charset="utf-8"><title>صفحات</title>
<body style="background:#222;color:#ddd;font:16px sans-serif"><pre id="log">…</pre>
<script>
const job = %(job)s;
const log = (s) => { document.getElementById('log').textContent = s; };
const rnd = (() => { let s = job.seed; return () => (s = (s * 1664525 + 1013904223) %% 4294967296) / 4294967296; })();
const gauss = () => { let u = 0; while (u === 0) u = rnd(); return Math.sqrt(-2 * Math.log(u)) * Math.cos(2 * Math.PI * rnd()); };

(async () => {
  const W = job.width, H = job.height;
  const c = document.createElement('canvas'); c.width = W; c.height = H;
  const x = c.getContext('2d', { willReadFrequently: true });
  x.fillStyle = '#f4f2ec'; x.fillRect(0, 0, W, H);            // ورقٌ غيرُ أبيض تماماً
  x.save();
  x.translate(W / 2, H / 2); x.rotate(job.tilt * Math.PI / 180); x.translate(-W / 2, -H / 2);
  x.filter = 'blur(' + job.blur + 'px)';
  x.fillStyle = '#1a1a1a'; x.direction = 'rtl'; x.textAlign = 'right'; x.textBaseline = 'alphabetic';
  x.font = (job.bold ? 'bold ' : '') + job.size + 'px "' + job.font + '"';
  let y = job.margin + job.size;
  for (const line of job.lines) { x.fillText(line, W - job.margin, y); y += Math.round(job.size * job.leading); }
  x.restore();
  const img = x.getImageData(0, 0, W, H); const d = img.data;   // ضجيجُ الماسح
  for (let i = 0; i < d.length; i += 4) {
    const n = gauss() * job.noise;
    d[i] = Math.max(0, Math.min(255, d[i] + n)); d[i+1] = Math.max(0, Math.min(255, d[i+1] + n)); d[i+2] = Math.max(0, Math.min(255, d[i+2] + n));
  }
  x.putImageData(img, 0, 0);
  const blob = await new Promise(r => c.toBlob(r, 'image/jpeg', job.quality));
  await fetch('/save', { method: 'POST', body: blob });
  // ورماديُّها كما فكّه المتصفّح من الـJPEG نفسه — بايثون لا يفكّ JPEG، فيقرأ الاختبارُ هذا
  const back = new Image(); back.src = URL.createObjectURL(blob); await back.decode();
  x.drawImage(back, 0, 0);
  const px = x.getImageData(0, 0, W, H).data; const gray = new Uint8Array(W * H);
  for (let i = 0, j = 0; j < gray.length; i += 4, j++) gray[j] = (px[i] * 77 + px[i+1] * 150 + px[i+2] * 29) >> 8;
  const z = await new Response(new Blob([gray]).stream().pipeThrough(new CompressionStream('gzip'))).arrayBuffer();
  await fetch('/gray', { method: 'POST', body: z });
  log('تمّ — ' + blob.size + ' بايت');
})();
</script>"""


def scanned_pdf(pages: list[tuple[bytes, int, int]]) -> bytes:
    """PDF ممسوحٌ: كلُّ صفحةٍ صورةُ JPEG بملء الصفحة، ولا نصَّ ولا خطوطَ فيه أبداً."""
    objects: list[bytes] = []

    def add(body: bytes) -> int:
        objects.append(body)
        return len(objects)

    catalog = add(b"")
    pages_obj = add(b"")
    kids: list[int] = []
    for jpeg, w, h in pages:
        image = add(
            f"<< /Type /XObject /Subtype /Image /Width {w} /Height {h} /ColorSpace /DeviceRGB "
            f"/BitsPerComponent 8 /Filter /DCTDecode /Length {len(jpeg)} >>\nstream\n".encode()
            + jpeg
            + b"\nendstream"
        )
        content = f"q {w} 0 0 {h} 0 0 cm /Im0 Do Q".encode()
        stream = add(f"<< /Length {len(content)} >>\nstream\n".encode() + content + b"\nendstream")
        page = add(
            f"<< /Type /Page /Parent {pages_obj} 0 R /MediaBox [0 0 {w} {h}] "
            f"/Resources << /XObject << /Im0 {image} 0 R >> >> /Contents {stream} 0 R >>".encode()
        )
        kids.append(page)
    objects[catalog - 1] = f"<< /Type /Catalog /Pages {pages_obj} 0 R >>".encode()
    refs = " ".join(f"{k} 0 R" for k in kids)
    objects[pages_obj - 1] = f"<< /Type /Pages /Kids [{refs}] /Count {len(kids)} >>".encode()

    out = bytearray(b"%PDF-1.4\n")
    offsets = []
    for i, body in enumerate(objects, 1):
        offsets.append(len(out))
        out += f"{i} 0 obj\n".encode() + body + b"\nendobj\n"
    xref = len(out)
    out += f"xref\n0 {len(objects) + 1}\n0000000000 65535 f \n".encode()
    for off in offsets:
        out += f"{off:010d} 00000 n \n".encode()
    out += f"trailer\n<< /Size {len(objects) + 1} /Root {catalog} 0 R >>\nstartxref\n{xref}\n%%EOF\n".encode()
    return bytes(out)


def render(job: dict) -> tuple[bytes, bytes, int, int]:
    """يرسم صفحةً واحدةً في المتصفّح ويعيد JPEG — يُفتَح الرابطُ ويُترَك حتى يعود."""
    import uvicorn
    from starlette.applications import Starlette
    from starlette.requests import Request
    from starlette.responses import HTMLResponse, Response
    from starlette.routing import Route

    saved: dict[str, bytes] = {}

    async def page(_: Request) -> HTMLResponse:
        return HTMLResponse(_PAGE % {"job": json.dumps(job, ensure_ascii=False)})

    async def save(request: Request) -> Response:
        saved["jpeg"] = await request.body()
        return Response(status_code=204)

    async def gray(request: Request) -> Response:
        saved["gray"] = await request.body()
        return Response(status_code=204)

    app = Starlette(
        routes=[
            Route("/", page),
            Route("/save", save, methods=["POST"]),
            Route("/gray", gray, methods=["POST"]),
        ]
    )
    server = uvicorn.Server(uvicorn.Config(app, host="127.0.0.1", port=job["port"], log_level="warning"))
    thread = threading.Thread(target=server.run, daemon=True)
    thread.start()
    print(f"افتح: http://127.0.0.1:{job['port']}/", flush=True)
    deadline = time.time() + 300
    while ("jpeg" not in saved or "gray" not in saved) and time.time() < deadline:
        time.sleep(0.2)
    time.sleep(0.5)
    server.should_exit = True
    thread.join(timeout=5)
    if "jpeg" not in saved or "gray" not in saved:
        raise SystemExit("لم تصل الصفحة")
    return saved["jpeg"], saved["gray"], job["width"], job["height"]


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description="يرسم صفحةَ اختبارٍ ممسوحةً ويلفّها في PDF")
    ap.add_argument("--font", default="Times New Roman")
    ap.add_argument("--out", type=Path, required=True)
    ap.add_argument("--name", default="")
    ap.add_argument("--lines", type=int, default=10)
    ap.add_argument("--size", type=int, default=30)
    ap.add_argument("--seed", type=int, default=424242)
    ap.add_argument("--port", type=int, default=8020)
    ap.add_argument("--bold", action="store_true")
    ap.add_argument("--quality", type=float, default=0.72)
    ap.add_argument("--tilt", type=float, default=0.35, help="ميلُ الورق بالدرجات")
    ap.add_argument("--blur", type=float, default=0.55, help="ضبابيّة بالبكسل")
    ap.add_argument("--noise", type=float, default=7.0, help="ضجيجُ الماسح (انحرافٌ معياريّ بمستويات الرماديّ)")
    args = ap.parse_args(argv)

    # نحو ٦٠ حرفاً في السطر: أسطرُ صفحةٍ حقيقية لا أسطرُ تدريب، وتتّسع لها الصفحة
    lines: list[str] = []
    current = ""
    for text in sample_lines(DEFAULT_DB, args.lines * 4, args.seed):
        if current and len(current) + 1 + len(text) > 62:
            lines.append(current)
            current = ""
            if len(lines) == args.lines:
                break
        current = f"{current} {text}".strip() if len(current) + 1 + len(text) <= 62 else current
    job = {
        "font": args.font,
        "size": args.size,
        "bold": args.bold,
        "lines": lines,
        "width": 1000,
        "height": int(args.size * 1.85 * args.lines + 160),
        "margin": 70,
        "leading": 1.85,
        "tilt": args.tilt,
        "blur": args.blur,
        "noise": args.noise,
        "quality": args.quality,
        "seed": args.seed,
        "port": args.port,
    }
    jpeg, gray_gz, w, h = render(job)
    args.out.mkdir(parents=True, exist_ok=True)
    stem = args.name or f"page-{args.font.lower().replace(' ', '-')}"
    (args.out / f"{stem}.pdf").write_bytes(scanned_pdf([(jpeg, w, h)]))
    (args.out / f"{stem}.txt").write_text("\n".join(lines), encoding="utf-8")
    gray = np.frombuffer(gzip.decompress(gray_gz), np.uint8).reshape(h, w)
    np.savez_compressed(args.out / f"{stem}.gray.npz", gray=gray)
    print(f"حُفظ {stem}.pdf ({len(jpeg) // 1024} KB) و{stem}.txt")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
