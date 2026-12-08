// Writes the files in fixtures/ (they are committed, so the tests need neither ffmpeg nor Python). Run again only to change them:
//   node make_fixtures.js          (the clips need ffmpeg with libvpx)
// - fake_x4.onnx: stand-in for the 4x super-resolution model, same contract (input [1,3,H,W] float -> output [1,3,4H,4W],
//   any size) but a plain nearest-neighbour Resize, so a test can check orientation and colours exactly. Written by hand
//   below (a few protobuf fields): no onnx package needed.
// - small.webm 160x90 24 fps 8 s (test pattern), red.webm / lime.webm 160x90 4 s (one colour + a moving square),
//   long.webm 160x90 610 s (a "film" for the 10-minute hand-over), clip360.webm / clip720.webm 24 fps 12 s (frame bridge).
const fs = require('fs'); const path = require('path'); const { execFileSync } = require('child_process')
const dir = path.join(__dirname, 'fixtures'); fs.mkdirSync(dir, { recursive: true })

/* Minimal protobuf writer, enough for one ONNX ModelProto. */
const varint = (n) => { const b = []; n = BigInt(n); do { let x = Number(n & 0x7fn); n >>= 7n; if (n) x |= 0x80; b.push(x) } while (n); return Buffer.from(b) }
const key = (field, wire) => varint((field << 3) | wire)
const bytesF = (field, buf) => Buffer.concat([key(field, 2), varint(buf.length), buf])
const strF = (field, s) => bytesF(field, Buffer.from(s, 'utf8'))
const intF = (field, n) => Buffer.concat([key(field, 0), varint(n)])
function fakeX4Onnx () {
  const scales = Buffer.alloc(16); [1, 1, 4, 4].forEach((v, i) => scales.writeFloatLE(v, i * 4))
  const tensor = Buffer.concat([intF(1, 4), intF(2, 1), strF(8, 'scales'), bytesF(9, scales)]) // TensorProto: dims [4], FLOAT, name, raw_data
  const node = Buffer.concat([strF(1, 'input'), strF(1, ''), strF(1, 'scales'), strF(2, 'output'), strF(3, 'up'), strF(4, 'Resize'),
    bytesF(5, Buffer.concat([strF(1, 'mode'), bytesF(4, Buffer.from('nearest')), intF(20, 3)]))]) // attribute mode="nearest" (STRING)
  const dim = (d) => bytesF(1, typeof d === 'number' ? intF(1, d) : strF(2, d))
  const valueInfo = (name, dims) => Buffer.concat([strF(1, name), bytesF(2, bytesF(1, Buffer.concat([intF(1, 1), bytesF(2, Buffer.concat(dims.map(dim)))])))])
  const graph = Buffer.concat([bytesF(1, node), strF(2, 'fake_x4'), bytesF(5, tensor),
    bytesF(11, valueInfo('input', [1, 3, 'h', 'w'])), bytesF(12, valueInfo('output', [1, 3, 'H', 'W']))])
  return Buffer.concat([intF(1, 7), strF(2, 'aib-engine-tests'), bytesF(7, graph), bytesF(8, Buffer.concat([strF(1, ''), intF(2, 13)]))]) // ir_version 7, opset 13
}
fs.writeFileSync(path.join(dir, 'fake_x4.onnx'), fakeX4Onnx())
console.log('fake_x4.onnx', fs.statSync(path.join(dir, 'fake_x4.onnx')).size, 'bytes')

const vp8 = (name, filter, rate) => {
  execFileSync('ffmpeg', ['-v', 'error', '-y', '-f', 'lavfi', '-i', filter, '-c:v', 'libvpx', '-b:v', rate, '-g', '48', '-pix_fmt', 'yuv420p', path.join(dir, name)])
  console.log(name, fs.statSync(path.join(dir, name)).size, 'bytes')
}
const box = (w, h, s) => `drawbox=x='mod(t*${w / 6},${w - s})':y=${(h - s) / 2}:w=${s}:h=${s}:color=0xffcc00:t=fill` // something moves: every frame differs
vp8('small.webm', 'testsrc2=size=160x90:rate=24:duration=8', '40k')
vp8('red.webm', `color=c=0xff0000:size=160x90:rate=24:duration=4,drawbox=x='mod(t*40,150)':y=0:w=6:h=6:color=0x00ff00:t=fill`, '20k')
vp8('lime.webm', `color=c=0x00ff00:size=160x90:rate=24:duration=4,drawbox=x='mod(t*40,150)':y=0:w=6:h=6:color=0xff0000:t=fill`, '20k')
vp8('long.webm', 'color=c=0x4488cc:size=160x90:rate=2:duration=610', '10k')
vp8('clip360.webm', `color=c=0x3366aa:size=640x360:rate=24:duration=12,${box(640, 360, 60)},drawgrid=w=80:h=45:t=1:c=white`, '40k')
vp8('clip720.webm', `color=c=0x3366aa:size=1280x720:rate=24:duration=12,${box(1280, 720, 120)},drawgrid=w=160:h=90:t=2:c=white`, '60k')
