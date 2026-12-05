import http from 'node:http';
import fs from 'node:fs';
import path from 'node:path';
import os from 'node:os';
import { URL } from 'node:url';
import {
  ROOT_DIR,
  DATA_DIR,
  UPLOADS_DIR,
  OUTPUTS_DIR,
  THUMBS_DIR,
  EMBLEMS_DIR,
  STAGES,
  VALID_STAGES,
  generateId,
  listJobs,
  getJobById,
  createJob,
  updateJobMediaMeta,
  updateJobStage,
  updateJobContent,
  addJobNote,
  addJobOutput,
  getOutputById,
  deleteJob,
  getFactoryState,
  setFactoryState,
  listFactoryEpisodes,
} from './lib/db.mjs';
import {
  ensureAuthInitialized,
  checkPassword,
  updatePassword,
  createSessionToken,
  isAuthenticated,
  checkRateLimit,
  recordFailedLogin,
  clearFailedLogins,
  buildSessionCookie,
  buildClearCookie,
} from './lib/auth.mjs';
import {
  ALLOWED_VIDEO_EXTS,
  getVideoMimeType,
  sanitizeFilename,
  probeVideo,
  generateThumbnail,
} from './lib/media.mjs';
import { addSseClient, broadcastEvent, getConnectedClientCount } from './lib/sse.mjs';
import {
  getNvidiaApiKey,
  setNvidiaApiKey,
  isAutoProduceEnabled,
  setAutoProduceEnabled,
  maskApiKey,
  isJobRunning,
  runAutoProduction,
  runWatchAndLearnOnly,
} from './lib/pipeline.mjs';
import {
  getSkillPlaybookState,
  teachSkillRule,
  removeSkillRule,
  learnUserFeedbackRule,
} from './lib/claude-video.mjs';
import {
  searchImages as searchOpenverseImages,
  searchAudio as searchOpenverseAudio,
} from './lib/openverse.mjs';
import {
  startSelfHealWatchdog,
  runSelfHealScan,
  getSelfHealFullStatus,
} from './lib/self-heal.mjs';
import {
  recognizeOrResearchEmblem,
  getLearnedEmblemStats,
} from './lib/emblem-research.mjs';

const PORT = Number(process.env.PORT || 3456);
const HOST = process.env.HOST || '0.0.0.0';
const MAX_UPLOAD_BYTES = Number(process.env.MAX_UPLOAD_MB || 2048) * 1024 * 1024;
const PUBLIC_DIR = path.join(ROOT_DIR, 'public');

const authInit = ensureAuthInitialized();

const STATIC_MIME = {
  '.html': 'text/html; charset=utf-8',
  '.css': 'text/css; charset=utf-8',
  '.js': 'application/javascript; charset=utf-8',
  '.json': 'application/json; charset=utf-8',
  '.svg': 'image/svg+xml',
  '.png': 'image/png',
  '.jpg': 'image/jpeg',
  '.jpeg': 'image/jpeg',
  '.ico': 'image/x-icon',
};

function sendJson(res, status, data, extraHeaders = {}) {
  const body = JSON.stringify(data);
  res.writeHead(status, {
    'Content-Type': 'application/json; charset=utf-8',
    'Cache-Control': 'no-store',
    'X-Content-Type-Options': 'nosniff',
    'X-Frame-Options': 'SAMEORIGIN',
    ...extraHeaders,
  });
  res.end(body);
}

function sendRedirect(res, location, extraHeaders = {}) {
  res.writeHead(302, {
    Location: location,
    'Cache-Control': 'no-store',
    ...extraHeaders,
  });
  res.end();
}

function serveStaticFile(res, filePath, cacheControl = 'no-cache') {
  if (!fs.existsSync(filePath)) {
    sendJson(res, 404, { error: 'Dosya bulunamadı' });
    return;
  }
  const ext = path.extname(filePath).toLowerCase();
  const mime = STATIC_MIME[ext] || 'application/octet-stream';
  const stat = fs.statSync(filePath);
  res.writeHead(200, {
    'Content-Type': mime,
    'Content-Length': stat.size,
    'Cache-Control': cacheControl,
    'X-Content-Type-Options': 'nosniff',
    'X-Frame-Options': 'SAMEORIGIN',
  });
  fs.createReadStream(filePath).pipe(res);
}

function serveVideoStream(req, res, filePath, mimeType, downloadName = null) {
  if (!fs.existsSync(filePath)) {
    sendJson(res, 404, { error: 'Video dosyası bulunamadı' });
    return;
  }

  const stat = fs.statSync(filePath);
  const totalSize = stat.size;
  const headers = {
    'Content-Type': mimeType || 'video/mp4',
    'Accept-Ranges': 'bytes',
    'X-Content-Type-Options': 'nosniff',
    'Cache-Control': 'private, max-age=3600',
  };

  if (downloadName) {
    const safeAscii = downloadName.replace(/[^\x20-\x7e]/g, '_').replace(/["\\]/g, '_');
    const encodedUtf8 = encodeURIComponent(downloadName);
    headers['Content-Disposition'] = `attachment; filename="${safeAscii}"; filename*=UTF-8''${encodedUtf8}`;
  }

  const rangeHeader = req.headers.range;
  if (rangeHeader && !downloadName) {
    const match = /^bytes=(\d*)-(\d*)$/.exec(rangeHeader.trim());
    if (!match) {
      res.writeHead(416, { 'Content-Range': `bytes */${totalSize}` });
      res.end();
      return;
    }

    const start = match[1] ? Number(match[1]) : 0;
    const end = match[2] ? Math.min(Number(match[2]), totalSize - 1) : totalSize - 1;

    if (Number.isNaN(start) || Number.isNaN(end) || start > end || start >= totalSize) {
      res.writeHead(416, { 'Content-Range': `bytes */${totalSize}` });
      res.end();
      return;
    }

    const chunkSize = end - start + 1;
    res.writeHead(206, {
      ...headers,
      'Content-Range': `bytes ${start}-${end}/${totalSize}`,
      'Content-Length': chunkSize,
    });
    fs.createReadStream(filePath, { start, end }).pipe(res);
    return;
  }

  res.writeHead(200, {
    ...headers,
    'Content-Length': totalSize,
  });
  fs.createReadStream(filePath).pipe(res);
}

function readJsonBody(req, maxBytes = 1024 * 1024) {
  return new Promise((resolve, reject) => {
    const chunks = [];
    let total = 0;
    req.on('data', (chunk) => {
      total += chunk.length;
      if (total > maxBytes) {
        reject(new Error('PAYLOAD_TOO_LARGE'));
        req.destroy();
        return;
      }
      chunks.push(chunk);
    });
    req.on('end', () => {
      try {
        const raw = Buffer.concat(chunks).toString('utf8').trim();
        resolve(raw ? JSON.parse(raw) : {});
      } catch {
        reject(new Error('INVALID_JSON'));
      }
    });
    req.on('error', reject);
  });
}

function decodeHeaderValue(val, fallback = '') {
  if (!val || typeof val !== 'string') return fallback;
  try {
    return decodeURIComponent(val).trim();
  } catch {
    return val.trim();
  }
}

function streamRequestToFile(req, destPath, maxBytes) {
  return new Promise((resolve, reject) => {
    let bytesWritten = 0;
    let settled = false;
    const ws = fs.createWriteStream(destPath);

    function fail(err) {
      if (settled) return;
      settled = true;
      ws.destroy();
      try {
        if (fs.existsSync(destPath)) fs.unlinkSync(destPath);
      } catch {
        // ignore
      }
      reject(err);
    }

    req.on('data', (chunk) => {
      bytesWritten += chunk.length;
      if (bytesWritten > maxBytes) {
        req.unpipe(ws);
        fail(new Error('FILE_TOO_LARGE'));
        req.resume();
      }
    });

    req.on('aborted', () => fail(new Error('UPLOAD_ABORTED')));
    req.on('error', fail);
    ws.on('error', fail);
    ws.on('finish', () => {
      if (settled) return;
      settled = true;
      if (bytesWritten === 0) {
        try {
          if (fs.existsSync(destPath)) fs.unlinkSync(destPath);
        } catch {
          // ignore
        }
        reject(new Error('EMPTY_FILE'));
        return;
      }
      resolve(bytesWritten);
    });

    req.pipe(ws);
  });
}

function getClientIp(req) {
  const cfIp = req.headers['cf-connecting-ip'];
  if (typeof cfIp === 'string' && cfIp.trim()) return cfIp.trim();
  const xff = req.headers['x-forwarded-for'];
  if (typeof xff === 'string' && xff.trim()) return xff.split(',')[0].trim();
  return req.socket?.remoteAddress || 'unknown';
}

function isHttpsRequest(req) {
  const proto = String(req.headers['x-forwarded-proto'] || '').toLowerCase();
  if (proto === 'https') return true;
  const cfVisitor = String(req.headers['cf-visitor'] || '');
  return cfVisitor.includes('"https"');
}

function getTunnelUrl() {
  try {
    const p = path.join(DATA_DIR, 'tunnel-url.txt');
    if (fs.existsSync(p)) {
      return fs.readFileSync(p, 'utf8').trim() || null;
    }
  } catch {
    // ignore
  }
  return null;
}

function getLocalNetworkIps() {
  const nets = os.networkInterfaces();
  const ips = [];
  for (const name of Object.keys(nets)) {
    for (const net of nets[name] || []) {
      if (net.family === 'IPv4' && !net.internal) {
        ips.push(net.address);
      }
    }
  }
  return ips;
}

const server = http.createServer(async (req, res) => {
  try {
    const url = new URL(req.url || '/', `http://${req.headers.host || 'localhost'}`);
    const pathname = url.pathname;
    const method = req.method || 'GET';

    // 1. Public health check (minimal info)
    if (method === 'GET' && pathname === '/api/health') {
      sendJson(res, 200, {
        ok: true,
        uptimeSec: Math.round(process.uptime()),
        sseClients: getConnectedClientCount(),
      });
      return;
    }

    // 2. Public static assets needed by login page
    if (method === 'GET' && pathname === '/styles.css') {
      serveStaticFile(res, path.join(PUBLIC_DIR, 'styles.css'));
      return;
    }

    // 3. Login page & Auth endpoints
    if (method === 'GET' && pathname === '/login') {
      if (isAuthenticated(req)) {
        sendRedirect(res, '/');
        return;
      }
      serveStaticFile(res, path.join(PUBLIC_DIR, 'login.html'));
      return;
    }

    if (method === 'POST' && pathname === '/api/auth/login') {
      const ip = getClientIp(req);
      const rate = checkRateLimit(ip);
      if (!rate.allowed) {
        sendJson(res, 429, {
          error: `Çok fazla başarısız deneme. Lütfen ${Math.ceil(rate.retryAfterSec / 60)} dakika sonra tekrar deneyin.`,
        });
        return;
      }

      const body = await readJsonBody(req);
      const password = typeof body.password === 'string' ? body.password : '';
      const remember = body.remember !== false;

      if (!checkPassword(password)) {
        recordFailedLogin(ip);
        sendJson(res, 401, { error: 'Şifre hatalı. Lütfen tekrar deneyin.' });
        return;
      }

      clearFailedLogins(ip);
      const { token, maxAgeSec } = createSessionToken(remember);
      sendJson(res, 200, { ok: true }, { 'Set-Cookie': buildSessionCookie(token, maxAgeSec, isHttpsRequest(req)) });
      return;
    }

    if (method === 'POST' && pathname === '/api/auth/logout') {
      sendJson(res, 200, { ok: true }, { 'Set-Cookie': buildClearCookie(isHttpsRequest(req)) });
      return;
    }

    // 4. Auth Gate for everything else
    const authed = isAuthenticated(req);
    if (!authed) {
      if (pathname.startsWith('/api/') || pathname.startsWith('/media/')) {
        sendJson(res, 401, { error: 'Oturum gerekli. Lütfen giriş yapın.' });
      } else {
        sendRedirect(res, '/login');
      }
      return;
    }

    // 5. Protected UI pages & assets
    if (method === 'GET' && (pathname === '/' || pathname === '/index.html')) {
      serveStaticFile(res, path.join(PUBLIC_DIR, 'index.html'));
      return;
    }
    if (method === 'GET' && pathname === '/app.js') {
      serveStaticFile(res, path.join(PUBLIC_DIR, 'app.js'));
      return;
    }

    // 6. Password change
    if (method === 'POST' && pathname === '/api/auth/change-password') {
      const body = await readJsonBody(req);
      const currentPassword = typeof body.currentPassword === 'string' ? body.currentPassword : '';
      const newPassword = typeof body.newPassword === 'string' ? body.newPassword.trim() : '';

      if (!checkPassword(currentPassword)) {
        sendJson(res, 400, { error: 'Mevcut şifre yanlış.' });
        return;
      }
      if (newPassword.length < 6) {
        sendJson(res, 400, { error: 'Yeni şifre en az 6 karakter olmalıdır.' });
        return;
      }

      updatePassword(newPassword);
      const { token, maxAgeSec } = createSessionToken(true);
      sendJson(
        res,
        200,
        { ok: true, message: 'Şifreniz başarıyla güncellendi.' },
        { 'Set-Cookie': buildSessionCookie(token, maxAgeSec, isHttpsRequest(req)) }
      );
      return;
    }

    // 7. Real-time SSE stream
    if (method === 'GET' && pathname === '/api/events') {
      addSseClient(req, res);
      return;
    }

    // 8. System metadata & AI settings
    if (method === 'GET' && pathname === '/api/meta') {
      const nvKey = getNvidiaApiKey();
      sendJson(res, 200, {
        stages: STAGES,
        maxUploadMb: Math.round(MAX_UPLOAD_BYTES / (1024 * 1024)),
        uptimeSec: Math.round(process.uptime()),
        tunnelUrl: getTunnelUrl(),
        tools: {
          earshot: fs.existsSync(path.join(ROOT_DIR, 'tools', 'earshot', 'pyproject.toml')),
          sfxwright: fs.existsSync(
            path.join(ROOT_DIR, 'tools', 'sfxwright', 'skills', 'sfxwright', 'scripts', 'sfx.py')
          ),
          openverse: true,
          claudeVideo: fs.existsSync(
            path.join(ROOT_DIR, '.agents', 'skills', 'claude-video', 'scripts', 'watch.py')
          ),
        },
        factory: getFactoryState(),
        selfHeal: getSelfHealFullStatus(),
        emblems: getLearnedEmblemStats(),
        skillPlaybook: getSkillPlaybookState(),
        ai: {
          provider: 'NVIDIA NIM',
          configured: Boolean(nvKey),
          maskedKey: maskApiKey(nvKey),
          autoProduce: isAutoProduceEnabled(),
        },
      });
      return;
    }

    // 8b. Openverse CC media search API proxy (images & audio)
    if (method === 'GET' && pathname === '/api/openverse/search') {
      const q = (url.searchParams.get('q') || '').trim();
      const type = url.searchParams.get('type') === 'audio' ? 'audio' : 'images';
      const pageSize = Math.min(20, Math.max(1, Number(url.searchParams.get('limit') || 8)));
      if (!q) {
        sendJson(res, 400, { error: 'Arama terimi (q) gerekli.' });
        return;
      }
      const data =
        type === 'audio'
          ? await searchOpenverseAudio(q, { pageSize })
          : await searchOpenverseImages(q, { pageSize });
      sendJson(res, 200, { type, query: q, ...data });
      return;
    }

    if (method === 'POST' && pathname === '/api/settings/ai') {
      const body = await readJsonBody(req);
      if (typeof body.nvidiaApiKey === 'string' && body.nvidiaApiKey.trim()) {
        setNvidiaApiKey(body.nvidiaApiKey.trim());
      }
      if (typeof body.autoProduce === 'boolean') {
        setAutoProduceEnabled(body.autoProduce);
      }
      const nvKey = getNvidiaApiKey();
      sendJson(res, 200, {
        ok: true,
        message: 'AI ayarları güncellendi.',
        ai: {
          provider: 'NVIDIA NIM',
          configured: Boolean(nvKey),
          maskedKey: maskApiKey(nvKey),
          autoProduce: isAutoProduceEnabled(),
        },
      });
      return;
    }

    // 8c. 24/7 Autonomous Video Factory controls
    if (method === 'GET' && pathname === '/api/factory/status') {
      sendJson(res, 200, {
        state: getFactoryState(),
        episodes: listFactoryEpisodes().slice(0, 50),
      });
      return;
    }

    if (method === 'POST' && pathname === '/api/factory/toggle') {
      const body = await readJsonBody(req);
      const enabled = Boolean(body.enabled);
      const next = setFactoryState({
        enabled,
        status: enabled ? 'starting' : 'stopped',
        message: enabled
          ? '7/24 Otomatik Video Fabrikası başlatılıyor...'
          : 'Otomatik fabrika durduruldu. Devam eden bölüm bittikten sonra yeni üretim duracak.',
      });
      broadcastEvent('factory:updated', next);
      sendJson(res, 200, { ok: true, state: next });
      return;
    }

    if (method === 'POST' && pathname === '/api/factory/notify') {
      const state = getFactoryState();
      broadcastEvent('factory:updated', state);
      sendJson(res, 200, { ok: true, state });
      return;
    }

    // 8d. Automatic Error Inspection & Self-Healing endpoints
    if (method === 'GET' && pathname === '/api/self-heal/status') {
      sendJson(res, 200, getSelfHealFullStatus());
      return;
    }

    if (method === 'POST' && pathname === '/api/self-heal/scan') {
      const triggered = await runSelfHealScan();
      sendJson(res, 200, {
        ok: true,
        triggered,
        status: getSelfHealFullStatus(),
      });
      return;
    }

    // 8e. Country Flag & Team Crest Web Research + Knowledge Base
    if (method === 'GET' && pathname === '/api/emblems') {
      sendJson(res, 200, getLearnedEmblemStats());
      return;
    }

    if (method === 'POST' && pathname === '/api/emblems/research') {
      const body = await readJsonBody(req);
      const query = typeof body.query === 'string' ? body.query.trim() : '';
      const kind = body.kind === 'country' || body.kind === 'team' ? body.kind : 'auto';
      if (!query) {
        sendJson(res, 400, { error: 'Araştırılacak ülke veya takım adı gerekli.' });
        return;
      }
      const learned = await recognizeOrResearchEmblem(query, kind);
      if (!learned) {
        sendJson(res, 404, { error: `"${query}" için web üzerinde uygun bayrak/arma bulunamadı.` });
        return;
      }
      const stats = getLearnedEmblemStats();
      broadcastEvent('emblems:updated', stats);
      sendJson(res, 200, { ok: true, emblem: learned, stats });
      return;
    }

    // 8f. Self-Improving claude-video Skill Playbook API
    if (method === 'GET' && pathname === '/api/skill/playbook') {
      sendJson(res, 200, getSkillPlaybookState());
      return;
    }

    if (method === 'POST' && pathname === '/api/skill/learn') {
      const body = await readJsonBody(req);
      const ruleText = typeof body.ruleText === 'string' ? body.ruleText.trim() : '';
      const category = typeof body.category === 'string' ? body.category.trim() : 'user_preference';
      if (!ruleText) {
        sendJson(res, 400, { error: 'Öğretilecek kural boş olamaz.' });
        return;
      }
      const lesson = teachSkillRule({ category, ruleText, evidence: 'Panelden öğretildi' });
      sendJson(res, 201, { ok: true, lesson, playbook: getSkillPlaybookState() });
      return;
    }

    const delLessonMatch = /^\/api\/skill\/lessons\/(\d+)$/.exec(pathname);
    if (method === 'DELETE' && delLessonMatch) {
      removeSkillRule(Number(delLessonMatch[1]));
      sendJson(res, 200, { ok: true, playbook: getSkillPlaybookState() });
      return;
    }

    // 9. Jobs list
    if (method === 'GET' && pathname === '/api/jobs') {
      sendJson(res, 200, { jobs: listJobs(), stages: STAGES });
      return;
    }

    // 10. Upload new reference video (streaming raw binary body + URI-encoded metadata headers)
    if (method === 'POST' && pathname === '/api/jobs/upload') {
      const originalFilename = sanitizeFilename(decodeHeaderValue(req.headers['x-file-name'], 'video.mp4'));
      const ext = path.extname(originalFilename).toLowerCase() || '.mp4';
      if (!ALLOWED_VIDEO_EXTS.has(ext)) {
        sendJson(res, 400, {
          error: `Desteklenmeyen dosya formatı (${ext}). Desteklenen formatlar: MP4, MOV, WEBM, MKV, AVI.`,
        });
        return;
      }

      const defaultTitle = path.basename(originalFilename, ext).replace(/[_-]+/g, ' ').trim() || 'Yeni Video Projesi';
      const title = decodeHeaderValue(req.headers['x-title'], defaultTitle).slice(0, 140) || defaultTitle;
      const targetFormat = decodeHeaderValue(req.headers['x-format'], 'Referansla Aynı').slice(0, 60);
      const userNotes = decodeHeaderValue(req.headers['x-notes'], '').slice(0, 2000);

      const id = generateId('job');
      const storedFilename = `${id}${ext}`;
      const destPath = path.join(UPLOADS_DIR, storedFilename);

      let fileSize;
      try {
        fileSize = await streamRequestToFile(req, destPath, MAX_UPLOAD_BYTES);
      } catch (err) {
        if (err.message === 'FILE_TOO_LARGE') {
          sendJson(res, 413, { error: 'Dosya boyutu maksimum sınırı (2 GB) aşıyor.' });
          return;
        }
        if (err.message === 'EMPTY_FILE') {
          sendJson(res, 400, { error: 'Boş dosya yüklenemez.' });
          return;
        }
        sendJson(res, 400, { error: 'Video yüklemesi tamamlanamadı.' });
        return;
      }

      const mimeType = getVideoMimeType(originalFilename);
      const job = createJob({
        id,
        title,
        originalFilename,
        storedFilename,
        fileSize,
        mimeType,
        targetFormat,
        userNotes,
      });

      broadcastEvent('job:created', job);
      sendJson(res, 201, { job });

      // Extract duration/resolution & thumbnail asynchronously, then auto-start AI production if enabled
      (async () => {
        const meta = await probeVideo(destPath);
        const thumbFilename = await generateThumbnail(destPath, `${id}.jpg`);
        const updated = updateJobMediaMeta(id, { ...meta, thumbFilename });
        if (updated) {
          broadcastEvent('job:updated', updated);
        }
        if (getNvidiaApiKey() && isAutoProduceEnabled()) {
          runAutoProduction(id).catch((err) => console.error('[auto-produce error]', err));
        }
      })();
      return;
    }

    // Job-specific routes: /api/jobs/:id/...
    const jobMatch = /^\/api\/jobs\/([a-zA-Z0-9_-]+)(?:\/(.*))?$/.exec(pathname);
    if (jobMatch) {
      const jobId = jobMatch[1];
      const subPath = jobMatch[2] || '';

      if (method === 'GET' && subPath === '') {
        const job = getJobById(jobId);
        if (!job) {
          sendJson(res, 404, { error: 'Proje bulunamadı.' });
          return;
        }
        sendJson(res, 200, { job });
        return;
      }

      if (method === 'DELETE' && subPath === '') {
        const deleted = deleteJob(jobId);
        if (!deleted) {
          sendJson(res, 404, { error: 'Proje bulunamadı.' });
          return;
        }
        broadcastEvent('job:deleted', { id: jobId });
        sendJson(res, 200, { ok: true, id: jobId });
        return;
      }

      if (method === 'PATCH' && subPath === '') {
        const body = await readJsonBody(req, 2 * 1024 * 1024);
        const updated = updateJobContent(jobId, {
          title: typeof body.title === 'string' ? body.title.trim().slice(0, 140) : undefined,
          analysisMarkdown: typeof body.analysisMarkdown === 'string' ? body.analysisMarkdown : undefined,
          scriptMarkdown: typeof body.scriptMarkdown === 'string' ? body.scriptMarkdown : undefined,
          targetFormat: typeof body.targetFormat === 'string' ? body.targetFormat.trim().slice(0, 60) : undefined,
          userNotes: typeof body.userNotes === 'string' ? body.userNotes.trim().slice(0, 2000) : undefined,
        });
        if (!updated) {
          sendJson(res, 404, { error: 'Proje bulunamadı.' });
          return;
        }
        broadcastEvent('job:updated', updated);
        sendJson(res, 200, { job: updated });
        return;
      }

      if (method === 'POST' && subPath === 'watch') {
        const job = getJobById(jobId);
        if (!job) {
          sendJson(res, 404, { error: 'Proje bulunamadı.' });
          return;
        }
        if (isJobRunning(jobId)) {
          sendJson(res, 409, { error: 'Bu proje zaten şu anda işleniyor.' });
          return;
        }
        runWatchAndLearnOnly(jobId).catch((err) => console.error('[claude-video watch error]', err));
        sendJson(res, 202, { ok: true, message: 'claude-video izleme ve öğrenme başlatıldı.' });
        return;
      }

      if (method === 'POST' && subPath === 'produce') {
        const job = getJobById(jobId);
        if (!job) {
          sendJson(res, 404, { error: 'Proje bulunamadı.' });
          return;
        }
        if (!getNvidiaApiKey()) {
          sendJson(res, 400, { error: 'NVIDIA API anahtarı tanımlı değil. Ayarlar bölümünden ekleyin.' });
          return;
        }
        if (isJobRunning(jobId)) {
          sendJson(res, 409, { error: 'Bu proje zaten şu anda üretiliyor.' });
          return;
        }
        runAutoProduction(jobId).catch((err) => console.error('[manual-produce error]', err));
        sendJson(res, 202, { ok: true, message: 'AI viral video üretimi başlatıldı.' });
        return;
      }

      if (method === 'POST' && subPath === 'stage') {
        const body = await readJsonBody(req);
        if (body.stage && !VALID_STAGES.has(body.stage)) {
          sendJson(res, 400, { error: `Geçersiz aşama: ${body.stage}` });
          return;
        }
        const updated = updateJobStage(jobId, {
          stage: body.stage,
          progress: body.progress !== undefined ? Number(body.progress) : undefined,
          statusMessage: typeof body.statusMessage === 'string' ? body.statusMessage : body.message,
        });
        if (!updated) {
          sendJson(res, 404, { error: 'Proje bulunamadı.' });
          return;
        }
        broadcastEvent('job:updated', updated);
        sendJson(res, 200, { job: updated });
        return;
      }

      if (method === 'POST' && subPath === 'notes') {
        const job = getJobById(jobId);
        if (!job) {
          sendJson(res, 404, { error: 'Proje bulunamadı.' });
          return;
        }
        const body = await readJsonBody(req);
        const message = typeof body.message === 'string' ? body.message.trim() : '';
        const author = typeof body.author === 'string' && body.author.trim() ? body.author.trim().slice(0, 40) : 'Kullanıcı';
        if (!message) {
          sendJson(res, 400, { error: 'Not boş olamaz.' });
          return;
        }
        const note = addJobNote(jobId, author, message.slice(0, 2000));
        if (author === 'Kullanıcı') {
          learnUserFeedbackRule(jobId, job.title, message);
        }
        const updated = getJobById(jobId);
        broadcastEvent('job:updated', updated);
        sendJson(res, 201, { note, job: updated });
        return;
      }

      // Upload a produced output video for a job
      if (method === 'POST' && subPath === 'outputs/upload') {
        const job = getJobById(jobId);
        if (!job) {
          sendJson(res, 404, { error: 'Proje bulunamadı.' });
          return;
        }
        const originalFilename = sanitizeFilename(decodeHeaderValue(req.headers['x-file-name'], 'viral-output.mp4'));
        const ext = path.extname(originalFilename).toLowerCase() || '.mp4';
        if (!ALLOWED_VIDEO_EXTS.has(ext)) {
          sendJson(res, 400, { error: `Desteklenmeyen video formatı: ${ext}` });
          return;
        }
        const title =
          decodeHeaderValue(req.headers['x-title'], `${job.title} — Viral Versiyon ${job.outputs.length + 1}`).slice(
            0,
            140
          );
        const notes = decodeHeaderValue(req.headers['x-notes'], '').slice(0, 1000);
        const markCompleted = req.headers['x-complete'] !== 'false';

        const outputId = generateId('out');
        const storedFilename = `${outputId}${ext}`;
        const destPath = path.join(OUTPUTS_DIR, storedFilename);

        let fileSize;
        try {
          fileSize = await streamRequestToFile(req, destPath, MAX_UPLOAD_BYTES);
        } catch (err) {
          sendJson(res, 400, { error: `Çıktı yüklenemedi: ${err.message}` });
          return;
        }

        const meta = await probeVideo(destPath);
        const thumbFilename = await generateThumbnail(destPath, `${outputId}.jpg`);
        const output = addJobOutput({
          id: outputId,
          jobId,
          title,
          storedFilename,
          originalFilename,
          fileSize,
          mimeType: getVideoMimeType(originalFilename),
          ...meta,
          thumbFilename,
          notes,
        });

        let updatedJob;
        if (markCompleted) {
          updatedJob = updateJobStage(jobId, {
            stage: 'completed',
            progress: 100,
            statusMessage: `Yeni viral video hazır: ${title}`,
          });
        } else {
          updatedJob = getJobById(jobId);
        }

        broadcastEvent('job:updated', updatedJob);
        sendJson(res, 201, { output, job: updatedJob });
        return;
      }
    }

    // 11. Protected Media Streaming & Downloads
    const uploadMediaMatch = /^\/media\/uploads\/([a-zA-Z0-9_-]+)$/.exec(pathname);
    if (method === 'GET' && uploadMediaMatch) {
      const job = getJobById(uploadMediaMatch[1]);
      if (!job) {
        sendJson(res, 404, { error: 'Video bulunamadı.' });
        return;
      }
      const filePath = path.join(UPLOADS_DIR, path.basename(job.stored_filename));
      const download = url.searchParams.get('download') === '1' ? job.original_filename : null;
      serveVideoStream(req, res, filePath, job.mime_type, download);
      return;
    }

    const outputMediaMatch = /^\/media\/outputs\/([a-zA-Z0-9_-]+)$/.exec(pathname);
    if (method === 'GET' && outputMediaMatch) {
      const output = getOutputById(outputMediaMatch[1]);
      if (!output) {
        sendJson(res, 404, { error: 'Üretilen video bulunamadı.' });
        return;
      }
      const filePath = path.join(OUTPUTS_DIR, path.basename(output.stored_filename));
      const download = url.searchParams.get('download') === '1' ? output.original_filename : null;
      serveVideoStream(req, res, filePath, output.mime_type, download);
      return;
    }

    const thumbMediaMatch = /^\/media\/thumbs\/([a-zA-Z0-9_.-]+)$/.exec(pathname);
    if (method === 'GET' && thumbMediaMatch) {
      const safeName = path.basename(thumbMediaMatch[1]);
      const filePath = path.join(THUMBS_DIR, safeName);
      serveStaticFile(res, filePath, 'private, max-age=86400');
      return;
    }

    const emblemMediaMatch = /^\/media\/emblems\/([a-zA-Z0-9_.-]+)$/.exec(pathname);
    if (method === 'GET' && emblemMediaMatch) {
      const safeName = path.basename(emblemMediaMatch[1]);
      const filePath = path.join(EMBLEMS_DIR, safeName);
      serveStaticFile(res, filePath, 'private, max-age=86400');
      return;
    }

    sendJson(res, 404, { error: 'Sayfa veya uç nokta bulunamadı.' });
  } catch (err) {
    console.error('[server error]', err);
    if (!res.headersSent) {
      if (err.message === 'INVALID_JSON') {
        sendJson(res, 400, { error: 'Geçersiz JSON verisi.' });
      } else if (err.message === 'PAYLOAD_TOO_LARGE') {
        sendJson(res, 413, { error: 'İstek boyutu çok büyük.' });
      } else {
        sendJson(res, 500, { error: 'Sunucu hatası oluştu.' });
      }
    }
  }
});

server.requestTimeout = 0; // Allow large video uploads without premature timeout
server.headersTimeout = 60000;

server.listen(PORT, HOST, () => {
  const ips = getLocalNetworkIps();
  console.log(`[Viral Studio] Sunucu aktif: http://localhost:${PORT}`);
  for (const ip of ips) {
    console.log(`[Viral Studio] Yerel Ağ Adresi: http://${ip}:${PORT}`);
  }
  if (authInit.initialPassword) {
    console.log(`[Viral Studio] İlk Giriş Şifresi oluşturuldu (data/initial-password.txt).`);
  }
  startSelfHealWatchdog();
});

function shutdown(signal) {
  console.log(`[Viral Studio] ${signal} alındı, sunucu kapatılıyor...`);
  server.close(() => process.exit(0));
  setTimeout(() => process.exit(0), 3000).unref();
}

process.on('SIGINT', () => shutdown('SIGINT'));
process.on('SIGTERM', () => shutdown('SIGTERM'));
