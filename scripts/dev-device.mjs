/** Run the actual app + API locally over verified TLS for ESP32. No upload, push or cloud DB. */
import { spawn } from 'node:child_process';
import { readFileSync } from 'node:fs';
import { networkInterfaces } from 'node:os';
import { createConnection } from 'node:net';
import https from 'node:https';
import path from 'node:path';
import { fileURLToPath } from 'node:url';

const root = path.dirname(path.dirname(fileURLToPath(import.meta.url)));
const runtime = path.join(root, 'apps/api/.local-device');
const python = path.join(root, 'apps/api/.venv/bin/python');
const interfaces = networkInterfaces();
const addresses = [...(interfaces.en0 ?? []), ...Object.values(interfaces).flat()];
const host = process.argv.slice(2).find(arg => arg !== '--') ?? addresses.find(a => a.family === 'IPv4' && !a.internal &&
  /^(10\.|192\.168\.|172\.(1[6-9]|2[0-9]|3[01])\.)/.test(a.address))?.address;
if (!host) throw new Error('No local Wi-Fi address found. Run pnpm dev:device -- YOUR_LAPTOP_IP');
const children = [];
let stopping = false;
function launch(command, args, cwd, env) {
  const child = spawn(command, args, { cwd, env, stdio: 'inherit' });
  children.push(child);
  child.on('error', error => { console.error(error.message); void stop(1); });
  return child;
}
async function stop(code = 0) {
  if (stopping) return;
  stopping = true;
  // API/frontend stop before the database we started; an existing database is never stopped.
  for (const child of [...children].reverse()) {
    if (child.exitCode !== null || child.signalCode !== null) continue;
    const done = new Promise(resolve => child.once('exit', resolve));
    child.kill('SIGTERM');
    await done;
  }
  process.exit(code);
}
process.on('SIGINT', () => void stop());
process.on('SIGTERM', () => void stop());
const pause = ms => new Promise(resolve => setTimeout(resolve, ms));
const databaseReady = () => new Promise(resolve => {
  const socket = createConnection({ host: '127.0.0.1', port: 5432 });
  socket.setTimeout(500);
  socket.on('connect', () => { socket.destroy(); resolve(true); });
  socket.on('error', () => { socket.destroy(); resolve(false); });
  socket.on('timeout', () => { socket.destroy(); resolve(false); });
});
try {
  if (!await databaseReady()) {
    launch(process.execPath, ['scripts/dev-db.mjs'], root, process.env);
    for (let attempt = 0; !await databaseReady(); attempt++) {
      if (attempt > 60) throw new Error('Local database did not start');
      await pause(250);
    }
  }
  const setup = launch(python, [path.join(root, 'scripts/prepare-device-local.py')], path.join(root, 'apps/api'),
    { ...process.env, HOMEVOLVE_LOCAL_IP: host, PYTHONDONTWRITEBYTECODE: '1' });
  const code = await new Promise(resolve => setup.once('exit', resolve));
  if (code !== 0) throw new Error('Local WSS preparation failed');
  const config = JSON.parse(readFileSync(path.join(runtime, 'config.json'), 'utf8'));
  const env = { ...process.env, APP_ENV: 'development', DATABASE_URL: config.database_url,
    JWT_SECRET: config.jwt_secret, DEVICE_MASTER_KEY: config.device_master_key,
    APP_WEB_URL: 'http://localhost:5173', CORS_ORIGINS: 'http://localhost:5173',
    STRIPE_SECRET_KEY: '', STRIPE_WEBHOOK_SECRET: '', PYTHONDONTWRITEBYTECODE: '1' };
  const api = launch(python, ['-m', 'uvicorn', 'app.main:app', '--host', '0.0.0.0', '--port', '3443',
    '--ssl-keyfile', path.join(runtime, 'server.key'), '--ssl-certfile', path.join(runtime, 'server.crt')],
    path.join(root, 'apps/api'), env);
  const agent = new https.Agent({ ca: readFileSync(path.join(runtime, 'ca.crt')) });
  const healthy = () => new Promise(resolve => {
    const request = https.get('https://127.0.0.1:3443/api/health', { agent, timeout: 1000 }, response => {
      response.resume(); resolve(response.statusCode === 200);
    });
    request.on('error', () => resolve(false));
    request.on('timeout', () => { request.destroy(); resolve(false); });
  });
  for (let attempt = 0; !await healthy(); attempt++) {
    if (attempt > 60 || api.exitCode !== null) throw new Error('Local TLS API did not start');
    await pause(250);
  }
  const web = launch(process.execPath, [path.join(root, 'apps/mobile/node_modules/vite/bin/vite.js')],
    path.join(root, 'apps/mobile'), { ...env, VITE_API_URL: 'http://localhost:5173/api',
      HOMEVOLVE_LOCAL_TLS_CA: path.join(runtime, 'ca.crt') });
  for (const child of [api, web]) child.on('exit', code => { if (!stopping) void stop(code ?? 1); });
  console.log(`\nLocal app: http://localhost:5173\nESP32: wss://${host}:3443/api/devices/ws\n` +
    'Upload the existing esp32.ino to apply its updated private settings. Ctrl+C stops local services.\n');
} catch (error) {
  console.error(error.message);
  await stop(1);
}
