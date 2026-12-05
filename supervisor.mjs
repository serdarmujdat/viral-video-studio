import fs from 'node:fs';
import path from 'node:path';
import { spawn } from 'node:child_process';

const ROOT_DIR = import.meta.dirname;
const DATA_DIR = path.join(ROOT_DIR, 'data');
const LOGS_DIR = path.join(ROOT_DIR, 'logs');
const BIN_DIR = path.join(ROOT_DIR, 'bin');

const SUP_PID_FILE = path.join(DATA_DIR, 'supervisor.pid');
const SRV_PID_FILE = path.join(DATA_DIR, 'server.pid');
const TUN_PID_FILE = path.join(DATA_DIR, 'tunnel.pid');
const FAC_PID_FILE = path.join(DATA_DIR, 'factory.pid');
const TUN_URL_FILE = path.join(DATA_DIR, 'tunnel-url.txt');
const TUN_TOKEN_FILE = path.join(DATA_DIR, 'tunnel-token.txt');

const SERVER_LOG = path.join(LOGS_DIR, 'server.log');
const TUNNEL_LOG = path.join(LOGS_DIR, 'tunnel.log');
const FACTORY_LOG = path.join(LOGS_DIR, 'factory.log');
const MAX_LOG_BYTES = 5 * 1024 * 1024;
const PORT = Number(process.env.PORT || 3456);

fs.mkdirSync(DATA_DIR, { recursive: true });
fs.mkdirSync(LOGS_DIR, { recursive: true });

function isPidAlive(pid) {
  if (!pid || Number.isNaN(pid) || pid <= 0) return false;
  try {
    process.kill(pid, 0);
    return true;
  } catch {
    return false;
  }
}

// Single-instance guard
if (fs.existsSync(SUP_PID_FILE)) {
  const existingPid = Number(fs.readFileSync(SUP_PID_FILE, 'utf8').trim());
  if (existingPid !== process.pid && isPidAlive(existingPid)) {
    process.exit(0);
  }
}
fs.writeFileSync(SUP_PID_FILE, String(process.pid));

function rotateLogIfNeeded(logPath) {
  try {
    if (fs.existsSync(logPath) && fs.statSync(logPath).size > MAX_LOG_BYTES) {
      const backup = `${logPath}.old`;
      if (fs.existsSync(backup)) fs.unlinkSync(backup);
      fs.renameSync(logPath, backup);
    }
  } catch {
    // ignore
  }
}

function logLine(logPath, msg) {
  rotateLogIfNeeded(logPath);
  try {
    fs.appendFileSync(logPath, `[${new Date().toISOString()}] ${msg}\n`);
  } catch {
    // ignore
  }
}

function resolveCloudflaredBin() {
  const localBin = path.join(BIN_DIR, 'cloudflared.exe');
  if (fs.existsSync(localBin)) return localBin;
  const programFilesBin = 'C:\\Program Files (x86)\\cloudflared\\cloudflared.exe';
  if (fs.existsSync(programFilesBin)) return programFilesBin;
  const programFiles64 = 'C:\\Program Files\\cloudflared\\cloudflared.exe';
  if (fs.existsSync(programFiles64)) return programFiles64;
  return null;
}

let serverChild = null;
let tunnelChild = null;
let factoryChild = null;
let stopping = false;
let serverCrashCount = 0;
let serverLastStart = 0;
let tunnelCrashCount = 0;
let tunnelLastStart = 0;
let factoryCrashCount = 0;
let factoryLastStart = 0;

function startServer() {
  if (stopping) return;
  rotateLogIfNeeded(SERVER_LOG);
  serverLastStart = Date.now();

  const outFd = fs.openSync(SERVER_LOG, 'a');
  serverChild = spawn(process.execPath, ['--use-system-ca', path.join(ROOT_DIR, 'server.mjs')], {
    cwd: ROOT_DIR,
    env: { ...process.env, PORT: String(PORT) },
    stdio: ['ignore', outFd, outFd],
    windowsHide: true,
  });

  fs.writeFileSync(SRV_PID_FILE, String(serverChild.pid));
  logLine(SERVER_LOG, `[supervisor] Sunucu başlatıldı (PID ${serverChild.pid})`);

  serverChild.on('exit', (code, signal) => {
    try {
      fs.closeSync(outFd);
    } catch {
      // ignore
    }
    serverChild = null;
    if (stopping) return;

    const uptimeMs = Date.now() - serverLastStart;
    serverCrashCount = uptimeMs > 30000 ? 0 : serverCrashCount + 1;
    const delayMs = Math.min(15000, 1500 * Math.max(1, serverCrashCount));
    logLine(
      SERVER_LOG,
      `[supervisor] Sunucu kapandı (code=${code}, signal=${signal}). ${Math.round(delayMs / 1000)}sn sonra yeniden başlatılıyor...`
    );
    setTimeout(startServer, delayMs);
  });
}

function startTunnel() {
  if (stopping) return;
  const cfBin = resolveCloudflaredBin();
  if (!cfBin) {
    logLine(TUNNEL_LOG, '[supervisor] cloudflared bulunamadı, HTTPS tüneli atlandı.');
    return;
  }

  rotateLogIfNeeded(TUNNEL_LOG);
  tunnelLastStart = Date.now();

  let args;
  if (fs.existsSync(TUN_TOKEN_FILE)) {
    const token = fs.readFileSync(TUN_TOKEN_FILE, 'utf8').trim();
    if (token) {
      args = ['tunnel', '--no-autoupdate', 'run', '--token', token];
    }
  }
  if (!args) {
    args = ['tunnel', '--no-autoupdate', '--protocol', 'quic', '--url', `http://127.0.0.1:${PORT}`];
  }

  tunnelChild = spawn(cfBin, args, {
    cwd: ROOT_DIR,
    stdio: ['ignore', 'pipe', 'pipe'],
    windowsHide: true,
  });

  fs.writeFileSync(TUN_PID_FILE, String(tunnelChild.pid));
  logLine(TUNNEL_LOG, `[supervisor] Cloudflare Tunnel başlatıldı (PID ${tunnelChild.pid})`);

  function handleOutput(chunk) {
    const text = chunk.toString('utf8');
    rotateLogIfNeeded(TUNNEL_LOG);
    try {
      fs.appendFileSync(TUNNEL_LOG, text);
    } catch {
      // ignore
    }
    const match = /https:\/\/[a-z0-9-]+\.trycloudflare\.com/i.exec(text);
    if (match) {
      const url = match[0].trim();
      fs.writeFileSync(TUN_URL_FILE, url + '\n');
      logLine(SERVER_LOG, `[supervisor] Cloudflare HTTPS Linki Aktif: ${url}`);
    }
  }

  tunnelChild.stdout.on('data', handleOutput);
  tunnelChild.stderr.on('data', handleOutput);

  tunnelChild.on('exit', (code, signal) => {
    tunnelChild = null;
    if (stopping) return;
    const uptimeMs = Date.now() - tunnelLastStart;
    tunnelCrashCount = uptimeMs > 30000 ? 0 : tunnelCrashCount + 1;
    const delayMs = Math.min(30000, 3000 * Math.max(1, tunnelCrashCount));
    logLine(
      TUNNEL_LOG,
      `[supervisor] Cloudflare Tunnel kapandı (code=${code}, signal=${signal}). ${Math.round(delayMs / 1000)}sn sonra yeniden başlatılıyor...`
    );
    setTimeout(startTunnel, delayMs);
  });
}

function startFactoryWorker() {
  if (stopping) return;
  const workerPath = path.join(ROOT_DIR, 'factory-worker.mjs');
  if (!fs.existsSync(workerPath)) return;

  rotateLogIfNeeded(FACTORY_LOG);
  factoryLastStart = Date.now();

  const outFd = fs.openSync(FACTORY_LOG, 'a');
  factoryChild = spawn(process.execPath, ['--use-system-ca', workerPath], {
    cwd: ROOT_DIR,
    env: { ...process.env, PORT: String(PORT) },
    stdio: ['ignore', outFd, outFd],
    windowsHide: true,
  });

  fs.writeFileSync(FAC_PID_FILE, String(factoryChild.pid));
  logLine(FACTORY_LOG, `[supervisor] 7/24 Otomatik Video Fabrikası başlatıldı (PID ${factoryChild.pid})`);

  factoryChild.on('exit', (code, signal) => {
    try {
      fs.closeSync(outFd);
    } catch {
      // ignore
    }
    factoryChild = null;
    if (stopping) return;
    const uptimeMs = Date.now() - factoryLastStart;
    factoryCrashCount = uptimeMs > 30000 ? 0 : factoryCrashCount + 1;
    const delayMs = Math.min(30000, 3000 * Math.max(1, factoryCrashCount));
    logLine(
      FACTORY_LOG,
      `[supervisor] Fabrika işçisi kapandı (code=${code}, signal=${signal}). ${Math.round(delayMs / 1000)}sn sonra yeniden başlatılıyor...`
    );
    setTimeout(startFactoryWorker, delayMs);
  });
}

function shutdown(signal) {
  if (stopping) return;
  stopping = true;
  logLine(SERVER_LOG, `[supervisor] ${signal} alındı, durduruluyor...`);
  for (const child of [factoryChild, tunnelChild, serverChild]) {
    if (child && !child.killed) {
      try {
        child.kill('SIGTERM');
      } catch {
        // ignore
      }
    }
  }
  for (const pf of [SUP_PID_FILE, SRV_PID_FILE, TUN_PID_FILE, FAC_PID_FILE]) {
    try {
      if (fs.existsSync(pf)) fs.unlinkSync(pf);
    } catch {
      // ignore
    }
  }
  setTimeout(() => process.exit(0), 600);
}

process.on('SIGINT', () => shutdown('SIGINT'));
process.on('SIGTERM', () => shutdown('SIGTERM'));

startServer();
setTimeout(startTunnel, 1200);
setTimeout(startFactoryWorker, 2200);
