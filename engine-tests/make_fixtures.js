// Writes the files in fixtures/ (they are committed, so the tests need neither ffmpeg nor Python). Run again only to change them:
//   node make_fixtures.js          (the clips need ffmpeg with libvpx)
// - small.webm 160x90 24 fps 8 s (test pattern), red.webm 160x90 4 s (one colour + a moving square),
//   long.webm 160x90 610 s (a "film" for the 10-minute hand-over), clip360.webm / clip720.webm 24 fps 12 s (frame bridge).
const fs = require('fs'); const path = require('path'); const { execFileSync } = require('child_process')
const dir = path.join(__dirname, 'fixtures'); fs.mkdirSync(dir, { recursive: true })

const vp8 = (name, filter, rate) => {
  execFileSync('ffmpeg', ['-v', 'error', '-y', '-f', 'lavfi', '-i', filter, '-c:v', 'libvpx', '-b:v', rate, '-g', '48', '-pix_fmt', 'yuv420p', path.join(dir, name)])
  console.log(name, fs.statSync(path.join(dir, name)).size, 'bytes')
}
const box = (w, h, s) => `drawbox=x='mod(t*${w / 6},${w - s})':y=${(h - s) / 2}:w=${s}:h=${s}:color=0xffcc00:t=fill` // something moves: every frame differs
vp8('small.webm', 'testsrc2=size=160x90:rate=24:duration=8', '40k')
vp8('red.webm', `color=c=0xff0000:size=160x90:rate=24:duration=4,drawbox=x='mod(t*40,150)':y=0:w=6:h=6:color=0x00ff00:t=fill`, '20k')
vp8('long.webm', 'color=c=0x4488cc:size=160x90:rate=2:duration=610', '10k')
vp8('clip360.webm', `color=c=0x3366aa:size=640x360:rate=24:duration=12,${box(640, 360, 60)},drawgrid=w=80:h=45:t=1:c=white`, '40k')
vp8('clip720.webm', `color=c=0x3366aa:size=1280x720:rate=24:duration=12,${box(1280, 720, 120)},drawgrid=w=160:h=90:t=2:c=white`, '60k')
