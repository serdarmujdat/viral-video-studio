import fs from 'node:fs';
import path from 'node:path';
import { spawn } from 'node:child_process';
import { ROOT_DIR, DATA_DIR, EMBLEMS_DIR, LOGS_DIR } from './lib/db.mjs';

// Seed bundled world flags pack & emblem PNGs into persistent volume on first cloud boot
function seedVolumeAssets() {
  try {
    const srcPack = path.join(ROOT_DIR, 'data', 'world-flags-pack.json');
    const dstPack = path.join(DATA_DIR, 'world-flags-pack.json');
    if (srcPack !== dstPack && fs.existsSync(srcPack) && !fs.existsSync(dstPack)) {
      fs.copyFileSync(srcPack, dstPack);
    }

    const srcEmblems = path.join(ROOT_DIR, 'storage', 'emblems');
    if (srcEmblems !== EMBLEMS_DIR && fs.existsSync(srcEmblems)) {
      fs.mkdirSync(EMBLEMS_DIR, { recursive: true });
      for (const file of fs.readdirSync(srcEmblems)) {
        const from = path.join(srcEmblems, file);
        const to = path.join(EMBLEMS_DIR, file);
        if (!fs.existsSync(to) && fs.statSync(from).isFile()) {
          fs.copyFileSync(from, to);
        }
      }
    }
  } catch (err) {
    console.warn('[cloud-entrypoint] seed warning:', err.message);
  }
}

seedVolumeAssets();

let shuttingDown = false;
const children = new Map();

function startChild(name, scriptFile, restartDelayMs = 2500) {
  if (shuttingDown) return;
  const fullScript = path.join(ROOT_DIR, scriptFile);
  console.log(`[cloud-entrypoint] Starting ${name} (${scriptFile})...`);
  const child = spawn(process.execPath, [fullScript], {
    cwd: ROOT_DIR,
    env: process.env,
    stdio: 'inherit',
  });
  children.set(name, child);

  child.on('exit', (code, signal) => {
    children.delete(name);
    if (shuttingDown) return;
    console.error(`[cloud-entrypoint] ${name} exited (code=${code}, signal=${signal}). Restarting in ${restartDelayMs}ms...`);
    setTimeout(() => startChild(name, scriptFile, restartDelayMs), restartDelayMs);
  });
}

startChild('web-server', 'server.mjs', 1500);
setTimeout(() => {
  if (!shuttingDown) startChild('factory-worker', 'factory-worker.mjs', 5000);
}, 3000);

function shutdown(sig) {
  if (shuttingDown) return;
  shuttingDown = true;
  console.log(`[cloud-entrypoint] Received ${sig}, shutting down cleanly...`);
  for (const child of children.values()) {
    try {
      child.kill('SIGTERM');
    } catch {
      // ignore
    }
  }
  setTimeout(() => process.exit(0), 2000);
}

process.on('SIGTERM', () => shutdown('SIGTERM'));
process.on('SIGINT', () => shutdown('SIGINT'));

console.log(`[cloud-entrypoint] Viral Video Studio Cloud active | PORT=${process.env.PORT || 3456} | DATA_DIR=${DATA_DIR} | LOGS_DIR=${LOGS_DIR}`);
