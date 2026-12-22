import assert from 'node:assert/strict'
import { execFileSync, spawnSync } from 'node:child_process'
import { setTimeout as pause } from 'node:timers/promises'

/**
 * Runs the finished Docker image the way a host does, on a disk that belongs to root, and then
 * replaces it the way an update does. Needs Docker:  docker build -t saladoux . && node tests/image.js
 */
const docker = (...args) => execFileSync('docker', args, { encoding: 'utf8' }).trim()
const password = 'only for this check'
const url = 'http://localhost:8080'
const settings = ['-e', `PUBLIC_URL=${url}`, '-e', `STAFF_PASSWORD=${password}`]
const say = (done) => console.log(`ok  ${done}`)

async function run(name) {
  docker('run', '-d', '--name', name, '-p', '8080:8080', '-v', 'saladoux-check:/data', '--health-interval', '1s', ...settings, 'saladoux')
  for (let tries = 0; docker('inspect', '-f', '{{.State.Health.Status}}', name) !== 'healthy'; tries += 1) {
    if (tries > 30) throw new Error(`The site did not become healthy.\n${docker('logs', name)}`)
    await pause(1000)
  }
}
function stop(name) {
  docker('stop', name)
  assert.equal(docker('inspect', '-f', '{{.State.ExitCode}}', name), '0', 'it should stop cleanly')
}
let cookie = ''
async function call(method, path, body) {
  const res = await fetch(`${url}/api${path}`, { method, headers: { 'content-type': 'application/json', cookie }, body: JSON.stringify(body) })
  cookie = res.headers.get('set-cookie')?.split(';')[0] ?? cookie
  assert.ok(res.ok, `${method} ${path}: ${res.status} ${await res.clone().text()}`)
  return res.json()
}

const names = ['saladoux-check-1', 'saladoux-check-2']
try {
  const before = spawnSync('docker', ['run', '--rm', ...settings, 'saladoux', 'node', '/app/server/preflight.js', '--quick'], { encoding: 'utf8' })
  assert.equal(before.status, 0, before.stdout + before.stderr)
  say('the check before an update passes in the image')

  docker('volume', 'create', 'saladoux-check')
  assert.equal(docker('run', '--rm', '--entrypoint', 'stat', '-v', 'saladoux-check:/data', 'saladoux', '-c', '%U', '/data'), 'root')
  await run(names[0])
  assert.equal(docker('exec', names[0], 'stat', '-c', '%U', '/proc/1'), 'node')
  say('it runs as an ordinary user on a disk that belonged to root')

  await call('POST', '/staff/session', { password })
  await call('PATCH', '/staff/cafe', { closures: [], daysAhead: 14 }) // so there is always a day to order for
  const { menu, days } = await call('GET', '/shop')
  const day = days.find((d) => d.times.some((t) => t.left > 0))
  const [size, ...salads] = ['small', 'sumac-tomatoes', 'peas-beans']
  const { token } = await call('POST', '/orders', {
    requestId: 'request-for-this-check', date: day.date, time: day.times.find((t) => t.left > 0).time, name: 'Sample', email: 'sample@example.com', phone: '07700 900456',
    items: [{ key: 'b1', qty: 1, bowl: { size, salads, toppings: [] } }], total: menu.find((i) => i.id === size).price, allergens: null,
  })
  assert.equal((await call('POST', `/orders/${token}/demo-payment`, {})).status, 'paid')
  stop(names[0])
  await run(names[1])
  assert.equal((await call('GET', `/orders/${token}`)).status, 'paid')
  assert.equal((await call('GET', '/staff/cafe')).details.daysAhead, 14)
  say('orders, settings and sign-ins are still there after an update')

  const check = docker('exec', names[1], '/app/server/entrypoint.sh', 'node', '/app/server/preflight.js')
  assert.match(check, /The database is on a disk of its own/)
  assert.match(check, /The last backup is from/)
  assert.match(check, /Nothing to fix/)
  stop(names[1])
  say('the full check passes in the image')
} finally {
  spawnSync('docker', ['rm', '-f', ...names])
  spawnSync('docker', ['volume', 'rm', '-f', 'saladoux-check'])
}
