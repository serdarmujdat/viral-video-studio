import fs from 'node:fs';
import path from 'node:path';
import {
  LOGS_DIR,
  UPLOADS_DIR,
  getSetting,
  setSetting,
  listJobs,
  getJobById,
  updateJobStage,
  recordSelfHealEvent,
  updateSelfHealOutcome,
  listSelfHealEvents,
  countJobHealAttempts,
  getSelfHealSummary,
} from './db.mjs';
import { broadcastEvent } from './sse.mjs';

const SELF_HEAL_LOG = path.join(LOGS_DIR, 'self-heal.log');
const NVIDIA_MODELS_URL = 'https://integrate.api.nvidia.com/v1/models';
const NVIDIA_CHAT_URL = 'https://integrate.api.nvidia.com/v1/chat/completions';

// Live-verified fast models on this NVIDIA NIM account
export const DEFAULT_VISION_MODELS = [
  'nvidia/nemotron-3.5-super-vl-120b-a12b',
  'nvidia/nemotron-3-nano-omni-30b-a3b-reasoning',
];

export const DEFAULT_TEXT_MODELS = [
  'nvidia/nemotron-3-nano-omni-30b-a3b-reasoning',
  'nvidia/nemotron-3.5-lightning-30b-a3b',
  'nvidia/nemotron-3-ultra-550b-a55b',
  'nvidia/nemotron-3.5-super-vl-120b-a12b',
  'minimaxai/minimax-m3.1-flash',
  'mistralai/mistral-large-4-1t-a52b',
];

const MAX_AUTO_RETRIES_PER_JOB = 3;
const STUCK_MINUTES = 8;

let productionRunner = null;
let jobRunningChecker = null;
let watchdogTimer = null;
const scheduledRetryJobs = new Set();

function logHeal(msg) {
  try {
    fs.appendFileSync(SELF_HEAL_LOG, `[${new Date().toISOString()}] ${msg}\n`);
  } catch {
    // ignore
  }
}

export function registerProductionHooks({ runJob, isRunning }) {
  productionRunner = runJob;
  jobRunningChecker = isRunning;
}

export function getBlacklistedModels() {
  try {
    const raw = getSetting('blacklisted_models');
    return raw ? JSON.parse(raw) : {};
  } catch {
    return {};
  }
}

export function blacklistModel(modelId, reason = 'HTTP 404') {
  if (!modelId) return;
  const map = getBlacklistedModels();
  if (!map[modelId]) {
    map[modelId] = { reason, at: new Date().toISOString() };
    setSetting('blacklisted_models', JSON.stringify(map));
    logHeal(`Model kara listeye alındı: ${modelId} (${reason})`);
  }
}

export function getHealthyVisionModels() {
  const blocked = getBlacklistedModels();
  let custom = [];
  try {
    const raw = getSetting('healthy_vision_models');
    if (raw) custom = JSON.parse(raw);
  } catch {
    custom = [];
  }
  const merged = [...new Set([...custom, ...DEFAULT_VISION_MODELS])].filter((m) => !blocked[m]);
  return merged.length > 0 ? merged : DEFAULT_VISION_MODELS;
}

export function getHealthyTextModels() {
  const blocked = getBlacklistedModels();
  let custom = [];
  try {
    const raw = getSetting('healthy_text_models');
    if (raw) custom = JSON.parse(raw);
  } catch {
    custom = [];
  }
  const merged = [...new Set([...custom, ...DEFAULT_TEXT_MODELS])].filter((m) => !blocked[m]);
  return merged.length > 0 ? merged : DEFAULT_TEXT_MODELS;
}

export async function probeAndRefreshNvidiaModels(apiKey) {
  if (!apiKey) return { text: getHealthyTextModels(), vision: getHealthyVisionModels() };
  const blocked = getBlacklistedModels();

  let catalog = [];
  try {
    const res = await fetch(NVIDIA_MODELS_URL, {
      headers: { Authorization: `Bearer ${apiKey}` },
    });
    if (res.ok) {
      const data = await res.json();
      catalog = (data.data || []).map((m) => m.id).filter(Boolean);
    }
  } catch {
    catalog = [...DEFAULT_TEXT_MODELS, ...DEFAULT_VISION_MODELS];
  }

  const candidates = catalog.filter(
    (id) =>
      !blocked[id] &&
      !/embed|guard|safety|detector|clip|translate|gliner|starcoder|calibration|bolt|inkling|laguna/i.test(id)
  );

  const workingTextScored = [];
  const workingVisionScored = [];
  const tinyImg =
    'data:image/png;base64,iVBORw0KGgoAAAANSUhEUgAAAAEAAAABCAQAAAC1HAwCAAAAC0lEQVR42mP8/x8AAwMCAO+ip1sAAAAASUVORK5CYII=';

  for (const model of candidates.slice(0, 10)) {
    const ac = new AbortController();
    const timer = setTimeout(() => ac.abort(), 8000);
    try {
      const t0 = Date.now();
      const r = await fetch(NVIDIA_CHAT_URL, {
        method: 'POST',
        signal: ac.signal,
        headers: { Authorization: `Bearer ${apiKey}`, 'Content-Type': 'application/json' },
        body: JSON.stringify({
          model,
          messages: [{ role: 'user', content: 'Return {"ok":true}' }],
          max_tokens: 128,
          temperature: 0.1,
        }),
      });
      clearTimeout(timer);
      if (r.status === 404 || r.status === 403) {
        blacklistModel(model, `HTTP ${r.status}`);
        continue;
      }
      if (r.ok) {
        workingTextScored.push({ model, ms: Date.now() - t0 });
        if (/vl|omni|vision/i.test(model)) {
          const ac2 = new AbortController();
          const t2 = setTimeout(() => ac2.abort(), 9000);
          try {
            const tv0 = Date.now();
            const rv = await fetch(NVIDIA_CHAT_URL, {
              method: 'POST',
              signal: ac2.signal,
              headers: { Authorization: `Bearer ${apiKey}`, 'Content-Type': 'application/json' },
              body: JSON.stringify({
                model,
                messages: [
                  {
                    role: 'user',
                    content: [
                      { type: 'text', text: 'Color?' },
                      { type: 'image_url', image_url: { url: tinyImg } },
                    ],
                  },
                ],
                max_tokens: 128,
              }),
            });
            clearTimeout(t2);
            if (rv.ok) workingVisionScored.push({ model, ms: Date.now() - tv0 });
          } catch {
            clearTimeout(t2);
          }
        }
      }
    } catch {
      clearTimeout(timer);
    }
  }

  const workingText = workingTextScored.sort((a, b) => a.ms - b.ms).map((x) => x.model);
  const workingVision = workingVisionScored.sort((a, b) => a.ms - b.ms).map((x) => x.model);

  if (workingText.length > 0) setSetting('healthy_text_models', JSON.stringify(workingText));
  if (workingVision.length > 0) setSetting('healthy_vision_models', JSON.stringify(workingVision));
  logHeal(`Model taraması tamamlandı. Çalışan metin: ${workingText.length}, görsel: ${workingVision.length}`);
  return { text: getHealthyTextModels(), vision: getHealthyVisionModels() };
}

function classifyError(message) {
  const msg = String(message || '');
  const modelMatch = /([a-z0-9._-]+\/[a-z0-9._-]+)\s+HTTP\s+(404|403|400)/i.exec(msg);
  if (modelMatch || /HTTP\s+404|Not Found|Function '[^']+': Not found/i.test(msg)) {
    return {
      type: 'MODEL_404',
      failedModel: modelMatch ? modelMatch[1] : null,
      diagnosis: `NVIDIA API model uç noktası bulunamadı (404)${modelMatch ? `: ${modelMatch[1]}` : ''}.`,
      retryDelayMs: 4000,
    };
  }
  if (/429|402|503|rate limit|quota|too many requests/i.test(msg)) {
    return {
      type: 'RATE_LIMIT',
      failedModel: null,
      diagnosis: 'API kullanım limiti veya geçici yoğunluk tespit edildi.',
      retryDelayMs: 90000,
    };
  }
  if (/JSON|Unexpected token|Expected ','|senaryosu üretmedi/i.test(msg)) {
    return {
      type: 'JSON_PARSE',
      failedModel: null,
      diagnosis: 'Model yanıtında JSON biçim hatası oluştu; otomatik onarım ve yedek modelle tekrar denenecek.',
      retryDelayMs: 4000,
    };
  }
  if (/abort|timeout|fetch failed|ECONNRESET|ETIMEDOUT|network/i.test(msg)) {
    return {
      type: 'NETWORK_TIMEOUT',
      failedModel: null,
      diagnosis: 'Ağ zaman aşımı veya geçici bağlantı kopması tespit edildi.',
      retryDelayMs: 8000,
    };
  }
  if (/bulunamadı|diskte bulunamadı/i.test(msg)) {
    return {
      type: 'MISSING_FILE',
      failedModel: null,
      diagnosis: 'Referans video dosyası diskte bulunamadı (otomatik yeniden deneme atlandı).',
      retryDelayMs: null,
    };
  }
  return {
    type: 'PIPELINE_ERROR',
    failedModel: null,
    diagnosis: 'Üretim hattında beklenmeyen çalışma hatası tespit edildi.',
    retryDelayMs: 6000,
  };
}

export function getSelfHealFullStatus() {
  return {
    ...getSelfHealSummary(),
    healthyVisionModels: getHealthyVisionModels(),
    healthyTextModels: getHealthyTextModels(),
    blacklistedModels: getBlacklistedModels(),
    recentEvents: listSelfHealEvents(25),
  };
}

function broadcastHealStatus() {
  broadcastEvent('selfheal:updated', getSelfHealFullStatus());
}

export async function inspectAndHealJob(jobId, explicitError = null) {
  if (!jobId || scheduledRetryJobs.has(jobId)) return false;
  if (jobRunningChecker && jobRunningChecker(jobId)) return false;

  const job = getJobById(jobId);
  if (!job) return false;
  // Don't auto-retry factory-worker episodes here (factory-worker manages its own recovery)
  if (job.id.startsWith('auto_')) return false;

  const errMsg = explicitError || job.status_message || '';
  const attempts = countJobHealAttempts(jobId);
  const info = classifyError(errMsg);

  if (info.type === 'MISSING_FILE') {
    if (attempts === 0) {
      recordSelfHealEvent({
        jobId,
        errorType: info.type,
        originalError: errMsg,
        diagnosis: info.diagnosis,
        actionTaken: 'Dosya eksik olduğu için kullanıcı uyarısı kaydedildi.',
        outcome: 'needs_attention',
      });
      broadcastHealStatus();
    }
    return false;
  }

  if (attempts >= MAX_AUTO_RETRIES_PER_JOB) {
    return false;
  }

  scheduledRetryJobs.add(jobId);
  logHeal(`Denetim başladı [${jobId}] (${info.type}): ${errMsg}`);

  let actionSummary = '';
  if (info.type === 'MODEL_404') {
    if (info.failedModel) {
      blacklistModel(info.failedModel, 'HTTP 404');
    }
    const apiKey = (getSetting('nvidia_api_key') || process.env.NVIDIA_API_KEY || '').trim();
    const refreshed = await probeAndRefreshNvidiaModels(apiKey);
    actionSummary = `${info.failedModel || 'Hatalı model'} kara listeye alındı, ${refreshed.text.length} çalışan NVIDIA modeli doğrulandı ve iş otomatik yeniden başlatılıyor (deneme ${attempts + 1}/${MAX_AUTO_RETRIES_PER_JOB}).`;
  } else if (info.type === 'RATE_LIMIT') {
    actionSummary = `API limiti için ${Math.round(info.retryDelayMs / 1000)}sn bekleme planlandı, ardından otomatik devam edilecek (deneme ${attempts + 1}/${MAX_AUTO_RETRIES_PER_JOB}).`;
  } else {
    actionSummary = `Hata otomatik analiz edildi, temiz durumla yeniden üretim başlatılıyor (deneme ${attempts + 1}/${MAX_AUTO_RETRIES_PER_JOB}).`;
  }

  const ev = recordSelfHealEvent({
    jobId,
    errorType: info.type,
    originalError: errMsg,
    diagnosis: info.diagnosis,
    actionTaken: actionSummary,
    outcome: 'retrying',
  });

  const updated = updateJobStage(jobId, {
    stage: 'uploaded',
    progress: 10,
    statusMessage: `🩺 Otomatik Denetim: ${actionSummary}`,
  });
  if (updated) broadcastEvent('job:updated', updated);
  broadcastHealStatus();

  const delay = info.retryDelayMs || 4000;
  setTimeout(async () => {
    try {
      const freshJob = getJobById(jobId);
      if (!freshJob || freshJob.stage === 'completed') {
        scheduledRetryJobs.delete(jobId);
        return;
      }
      if (!productionRunner) {
        scheduledRetryJobs.delete(jobId);
        return;
      }
      await productionRunner(jobId);
      const after = getJobById(jobId);
      if (after && after.stage === 'completed') {
        updateSelfHealOutcome(ev.id, 'fixed', `${actionSummary} -> Video başarıyla tamamlandı!`);
        logHeal(`Başarıyla kurtarıldı [${jobId}]!`);
      } else {
        updateSelfHealOutcome(ev.id, 'retry_failed');
      }
      broadcastHealStatus();
    } catch (err) {
      updateSelfHealOutcome(ev.id, 'retry_failed', `${actionSummary} -> Sonraki hata: ${err.message}`);
      broadcastHealStatus();
    } finally {
      scheduledRetryJobs.delete(jobId);
    }
  }, delay);

  return true;
}

export async function runSelfHealScan() {
  const jobs = listJobs();
  let healedCount = 0;
  const now = Date.now();

  for (const job of jobs) {
    if (job.id.startsWith('auto_')) continue;
    if (jobRunningChecker && jobRunningChecker(job.id)) continue;

    // 1. Failed jobs -> inspect & auto-recover
    if (job.stage === 'failed') {
      const triggered = await inspectAndHealJob(job.id, job.status_message);
      if (triggered) healedCount += 1;
      continue;
    }

    // 2. Stuck active jobs (server crashed mid-job)
    if (['analyzing', 'scripting', 'producing', 'editing'].includes(job.stage)) {
      const updatedMs = new Date(job.updated_at).getTime();
      if (Number.isFinite(updatedMs) && now - updatedMs > STUCK_MINUTES * 60 * 1000) {
        const refPath = path.join(UPLOADS_DIR, path.basename(job.stored_filename));
        if (fs.existsSync(refPath)) {
          const triggered = await inspectAndHealJob(
            job.id,
            `İş ${STUCK_MINUTES} dakikadır '${job.stage}' aşamasında takılı kaldı.`
          );
          if (triggered) healedCount += 1;
        }
      }
    }
  }
  return healedCount;
}

export function startSelfHealWatchdog() {
  if (watchdogTimer) return;
  logHeal('Otomatik Hata Denetimi & Kurtarma (Self-Heal) servisi başlatıldı.');
  // Initial scan shortly after boot to catch any failed/interrupted jobs immediately
  setTimeout(() => {
    runSelfHealScan().catch((err) => logHeal(`Tarama hatası: ${err.message}`));
  }, 4500);

  watchdogTimer = setInterval(() => {
    runSelfHealScan().catch((err) => logHeal(`Periyodik tarama hatası: ${err.message}`));
  }, 30000);
  watchdogTimer.unref();
}
