// Runs every engine test (each in its own node process, one after the other) and exits non-zero if any fails.
// npm test  |  node run.js paused review   (only the tests whose file name starts with one of these)
const { spawnSync } = require('child_process'); const fs = require('fs'); const path = require('path')
const skip = new Set(['lib.js', 'glsl-lib.js', 'run.js', 'make_fixtures.js'])
const only = process.argv.slice(2)
const files = fs.readdirSync(__dirname).filter(f => f.endsWith('.js') && !skip.has(f) && (!only.length || only.some(o => f.startsWith(o)))).sort()
if (!files.length) { console.log('no test matches ' + only.join(' ')); process.exit(1) }
const failed = []
for (const f of files) {
  const t0 = Date.now()
  const r = spawnSync(process.execPath, [path.join(__dirname, f)], { stdio: 'inherit', timeout: 420000 })
  const ok = r.status === 0
  if (!ok) failed.push(f + (r.signal ? ' (' + r.signal + ')' : ''))
  console.log(`  -- ${f}: ${ok ? 'passed' : 'FAILED'} in ${((Date.now() - t0) / 1000).toFixed(1)} s\n`)
}
console.log(failed.length ? `FAILED ${failed.length}/${files.length}: ${failed.join(', ')}` : `all ${files.length} engine tests passed`)
process.exit(failed.length ? 1 : 0)
