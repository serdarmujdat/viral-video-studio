import fs from 'node:fs';
import path from 'node:path';
import crypto from 'node:crypto';
import { DatabaseSync } from 'node:sqlite';

export const ROOT_DIR = path.resolve(import.meta.dirname, '..');
const VOLUME_ROOT = (process.env.STUDIO_VOLUME_DIR || process.env.RAILWAY_VOLUME_MOUNT_PATH || '').trim();
export const DATA_DIR = (process.env.STUDIO_DATA_DIR || '').trim() || (VOLUME_ROOT ? path.join(VOLUME_ROOT, 'data') : path.join(ROOT_DIR, 'data'));
export const STORAGE_DIR = (process.env.STUDIO_STORAGE_DIR || '').trim() || (VOLUME_ROOT ? path.join(VOLUME_ROOT, 'storage') : path.join(ROOT_DIR, 'storage'));
export const UPLOADS_DIR = path.join(STORAGE_DIR, 'uploads');
export const OUTPUTS_DIR = path.join(STORAGE_DIR, 'outputs');
export const THUMBS_DIR = path.join(STORAGE_DIR, 'thumbs');
export const EMBLEMS_DIR = path.join(STORAGE_DIR, 'emblems');
export const LOGS_DIR = (process.env.STUDIO_LOGS_DIR || '').trim() || (VOLUME_ROOT ? path.join(VOLUME_ROOT, 'logs') : path.join(ROOT_DIR, 'logs'));
export const PYTHON_BIN = (process.env.STUDIO_PYTHON || '').trim() || (process.platform === 'win32' ? 'python' : 'python3');

for (const dir of [DATA_DIR, STORAGE_DIR, UPLOADS_DIR, OUTPUTS_DIR, THUMBS_DIR, EMBLEMS_DIR, LOGS_DIR]) {
  fs.mkdirSync(dir, { recursive: true });
}

export const STAGES = [
  { key: 'uploaded', label: 'Yüklendi / Sırada', defaultProgress: 5 },
  { key: 'analyzing', label: 'İzleniyor & Analiz', defaultProgress: 22 },
  { key: 'scripting', label: 'Senaryo & Viral Kanca', defaultProgress: 42 },
  { key: 'producing', label: 'Sahne & Görsel Üretimi', defaultProgress: 65 },
  { key: 'editing', label: 'Ses & Kurgu & Montaj', defaultProgress: 85 },
  { key: 'completed', label: 'Hazır', defaultProgress: 100 },
];

export const VALID_STAGES = new Set([...STAGES.map((s) => s.key), 'failed']);

const dbPath = path.join(DATA_DIR, 'studio.db');
export const db = new DatabaseSync(dbPath);

db.exec(`
  PRAGMA journal_mode = WAL;
  PRAGMA foreign_keys = ON;
  PRAGMA busy_timeout = 5000;

  CREATE TABLE IF NOT EXISTS settings (
    key TEXT PRIMARY KEY,
    value TEXT NOT NULL
  );

  CREATE TABLE IF NOT EXISTS jobs (
    id TEXT PRIMARY KEY,
    title TEXT NOT NULL,
    original_filename TEXT NOT NULL,
    stored_filename TEXT NOT NULL,
    file_size INTEGER NOT NULL DEFAULT 0,
    mime_type TEXT NOT NULL DEFAULT 'video/mp4',
    duration_sec REAL,
    width INTEGER,
    height INTEGER,
    thumb_filename TEXT,
    target_format TEXT NOT NULL DEFAULT 'Referansla Aynı',
    user_notes TEXT NOT NULL DEFAULT '',
    stage TEXT NOT NULL DEFAULT 'uploaded',
    progress INTEGER NOT NULL DEFAULT 5,
    status_message TEXT NOT NULL DEFAULT 'Referans video yüklendi, inceleme bekleniyor.',
    analysis_markdown TEXT NOT NULL DEFAULT '',
    script_markdown TEXT NOT NULL DEFAULT '',
    created_at TEXT NOT NULL,
    updated_at TEXT NOT NULL
  );

  CREATE TABLE IF NOT EXISTS outputs (
    id TEXT PRIMARY KEY,
    job_id TEXT NOT NULL REFERENCES jobs(id) ON DELETE CASCADE,
    title TEXT NOT NULL,
    stored_filename TEXT NOT NULL,
    original_filename TEXT NOT NULL,
    file_size INTEGER NOT NULL DEFAULT 0,
    mime_type TEXT NOT NULL DEFAULT 'video/mp4',
    duration_sec REAL,
    width INTEGER,
    height INTEGER,
    thumb_filename TEXT,
    notes TEXT NOT NULL DEFAULT '',
    created_at TEXT NOT NULL
  );

  CREATE TABLE IF NOT EXISTS job_logs (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    job_id TEXT NOT NULL REFERENCES jobs(id) ON DELETE CASCADE,
    stage TEXT NOT NULL,
    progress INTEGER NOT NULL,
    message TEXT NOT NULL,
    created_at TEXT NOT NULL
  );

  CREATE TABLE IF NOT EXISTS job_notes (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    job_id TEXT NOT NULL REFERENCES jobs(id) ON DELETE CASCADE,
    author TEXT NOT NULL DEFAULT 'Kullanıcı',
    message TEXT NOT NULL,
    created_at TEXT NOT NULL
  );

  CREATE TABLE IF NOT EXISTS factory_episodes (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    episode_num INTEGER NOT NULL,
    job_id TEXT,
    title TEXT NOT NULL,
    archetype TEXT NOT NULL,
    arena_shape TEXT NOT NULL,
    palette_name TEXT NOT NULL,
    scale_name TEXT NOT NULL,
    concept_hash TEXT NOT NULL UNIQUE,
    status TEXT NOT NULL DEFAULT 'producing',
    created_at TEXT NOT NULL
  );

  CREATE TABLE IF NOT EXISTS self_heal_events (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    job_id TEXT,
    error_type TEXT NOT NULL,
    original_error TEXT NOT NULL,
    diagnosis TEXT NOT NULL,
    action_taken TEXT NOT NULL,
    outcome TEXT NOT NULL DEFAULT 'retrying',
    created_at TEXT NOT NULL
  );

  CREATE TABLE IF NOT EXISTS emblem_knowledge (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    slug TEXT NOT NULL UNIQUE,
    kind TEXT NOT NULL DEFAULT 'country',
    display_name TEXT NOT NULL,
    aliases_json TEXT NOT NULL DEFAULT '[]',
    code TEXT NOT NULL DEFAULT '',
    subtitle TEXT NOT NULL DEFAULT '',
    image_filename TEXT NOT NULL DEFAULT '',
    source_url TEXT NOT NULL DEFAULT '',
    source_provider TEXT NOT NULL DEFAULT '',
    primary_rgb TEXT NOT NULL DEFAULT '[0,229,255]',
    secondary_rgb TEXT NOT NULL DEFAULT '[255,255,255]',
    accent_rgb TEXT NOT NULL DEFAULT '[255,208,0]',
    created_at TEXT NOT NULL,
    updated_at TEXT NOT NULL
  );

  CREATE TABLE IF NOT EXISTS skill_lessons (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    job_id TEXT,
    category TEXT NOT NULL DEFAULT 'viral',
    rule_text TEXT NOT NULL,
    evidence TEXT NOT NULL DEFAULT '',
    source TEXT NOT NULL DEFAULT 'claude-video',
    confidence REAL NOT NULL DEFAULT 0.85,
    times_applied INTEGER NOT NULL DEFAULT 0,
    created_at TEXT NOT NULL
  );

  CREATE INDEX IF NOT EXISTS idx_jobs_created_at ON jobs(created_at DESC);
  CREATE INDEX IF NOT EXISTS idx_outputs_job_id ON outputs(job_id);
  CREATE INDEX IF NOT EXISTS idx_logs_job_id ON job_logs(job_id);
  CREATE INDEX IF NOT EXISTS idx_notes_job_id ON job_notes(job_id);
  CREATE INDEX IF NOT EXISTS idx_factory_ep_num ON factory_episodes(episode_num DESC);
  CREATE INDEX IF NOT EXISTS idx_self_heal_created ON self_heal_events(created_at DESC);
  CREATE INDEX IF NOT EXISTS idx_emblem_kind ON emblem_knowledge(kind);
  CREATE INDEX IF NOT EXISTS idx_skill_lessons_cat ON skill_lessons(category);
`);

export function getSetting(key) {
  const row = db.prepare('SELECT value FROM settings WHERE key = ?').get(key);
  return row ? row.value : null;
}

export function setSetting(key, value) {
  db.prepare('INSERT INTO settings (key, value) VALUES (?, ?) ON CONFLICT(key) DO UPDATE SET value = excluded.value').run(
    key,
    String(value)
  );
}

export function nowIso() {
  return new Date().toISOString();
}

export function generateId(prefix = 'job') {
  return `${prefix}_${Date.now().toString(36)}_${crypto.randomBytes(4).toString('hex')}`;
}

export function listJobs() {
  const jobs = db.prepare('SELECT * FROM jobs ORDER BY created_at DESC').all();
  return jobs.map((job) => hydrateJob(job));
}

export function getJobById(id) {
  const job = db.prepare('SELECT * FROM jobs WHERE id = ?').get(id);
  if (!job) return null;
  return hydrateJob(job);
}

export function hydrateJob(job) {
  const outputs = db
    .prepare('SELECT * FROM outputs WHERE job_id = ? ORDER BY created_at DESC')
    .all(job.id);
  const logs = db
    .prepare('SELECT * FROM job_logs WHERE job_id = ? ORDER BY id DESC LIMIT 100')
    .all(job.id);
  const notes = db
    .prepare('SELECT * FROM job_notes WHERE job_id = ? ORDER BY id ASC')
    .all(job.id);
  return {
    ...job,
    outputs,
    logs,
    notes,
  };
}

export function createJob({
  id,
  title,
  originalFilename,
  storedFilename,
  fileSize,
  mimeType,
  durationSec = null,
  width = null,
  height = null,
  thumbFilename = null,
  targetFormat = 'Referansla Aynı',
  userNotes = '',
}) {
  const ts = nowIso();
  const initialMsg = 'Referans video yüklendi, analiz sırasına alındı.';
  db.prepare(
    `INSERT INTO jobs (
      id, title, original_filename, stored_filename, file_size, mime_type,
      duration_sec, width, height, thumb_filename, target_format, user_notes,
      stage, progress, status_message, created_at, updated_at
    ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, 'uploaded', 5, ?, ?, ?)`
  ).run(
    id,
    title,
    originalFilename,
    storedFilename,
    fileSize,
    mimeType,
    durationSec,
    width,
    height,
    thumbFilename,
    targetFormat,
    userNotes,
    initialMsg,
    ts,
    ts
  );

  addJobLog(id, 'uploaded', 5, initialMsg);
  return getJobById(id);
}

export function updateJobMediaMeta(id, { durationSec, width, height, thumbFilename }) {
  db.prepare(
    `UPDATE jobs SET duration_sec = ?, width = ?, height = ?, thumb_filename = ?, updated_at = ? WHERE id = ?`
  ).run(durationSec ?? null, width ?? null, height ?? null, thumbFilename ?? null, nowIso(), id);
  return getJobById(id);
}

export function updateJobStage(id, { stage, progress, statusMessage }) {
  const existing = db.prepare('SELECT * FROM jobs WHERE id = ?').get(id);
  if (!existing) return null;

  const nextStage = stage && VALID_STAGES.has(stage) ? stage : existing.stage;
  const stageMeta = STAGES.find((s) => s.key === nextStage);
  let nextProgress = existing.progress;
  if (typeof progress === 'number' && !Number.isNaN(progress)) {
    nextProgress = Math.max(0, Math.min(100, Math.round(progress)));
  } else if (stage && stageMeta) {
    nextProgress = stageMeta.defaultProgress;
  }

  const nextMsg =
    typeof statusMessage === 'string' && statusMessage.trim().length > 0
      ? statusMessage.trim()
      : existing.status_message;

  const ts = nowIso();
  db.prepare(
    `UPDATE jobs SET stage = ?, progress = ?, status_message = ?, updated_at = ? WHERE id = ?`
  ).run(nextStage, nextProgress, nextMsg, ts, id);

  addJobLog(id, nextStage, nextProgress, nextMsg);
  return getJobById(id);
}

export function updateJobContent(id, { title, analysisMarkdown, scriptMarkdown, targetFormat, userNotes }) {
  const existing = db.prepare('SELECT * FROM jobs WHERE id = ?').get(id);
  if (!existing) return null;

  db.prepare(
    `UPDATE jobs
     SET title = ?, analysis_markdown = ?, script_markdown = ?, target_format = ?, user_notes = ?, updated_at = ?
     WHERE id = ?`
  ).run(
    title !== undefined ? title : existing.title,
    analysisMarkdown !== undefined ? analysisMarkdown : existing.analysis_markdown,
    scriptMarkdown !== undefined ? scriptMarkdown : existing.script_markdown,
    targetFormat !== undefined ? targetFormat : existing.target_format,
    userNotes !== undefined ? userNotes : existing.user_notes,
    nowIso(),
    id
  );
  return getJobById(id);
}

export function addJobLog(jobId, stage, progress, message) {
  const ts = nowIso();
  const info = db
    .prepare('INSERT INTO job_logs (job_id, stage, progress, message, created_at) VALUES (?, ?, ?, ?, ?)')
    .run(jobId, stage, progress, message, ts);
  return {
    id: Number(info.lastInsertRowid),
    job_id: jobId,
    stage,
    progress,
    message,
    created_at: ts,
  };
}

export function addJobNote(jobId, author, message) {
  const ts = nowIso();
  const info = db
    .prepare('INSERT INTO job_notes (job_id, author, message, created_at) VALUES (?, ?, ?, ?)')
    .run(jobId, author, message, ts);
  db.prepare('UPDATE jobs SET updated_at = ? WHERE id = ?').run(ts, jobId);
  return {
    id: Number(info.lastInsertRowid),
    job_id: jobId,
    author,
    message,
    created_at: ts,
  };
}

export function addJobOutput({
  id,
  jobId,
  title,
  storedFilename,
  originalFilename,
  fileSize,
  mimeType,
  durationSec = null,
  width = null,
  height = null,
  thumbFilename = null,
  notes = '',
}) {
  const ts = nowIso();
  db.prepare(
    `INSERT INTO outputs (
      id, job_id, title, stored_filename, original_filename, file_size, mime_type,
      duration_sec, width, height, thumb_filename, notes, created_at
    ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)`
  ).run(
    id,
    jobId,
    title,
    storedFilename,
    originalFilename,
    fileSize,
    mimeType,
    durationSec,
    width,
    height,
    thumbFilename,
    notes,
    ts
  );
  db.prepare('UPDATE jobs SET updated_at = ? WHERE id = ?').run(ts, jobId);
  return db.prepare('SELECT * FROM outputs WHERE id = ?').get(id);
}

export function getOutputById(outputId) {
  return db.prepare('SELECT * FROM outputs WHERE id = ?').get(outputId) || null;
}

export function listFactoryEpisodes() {
  return db.prepare('SELECT * FROM factory_episodes ORDER BY episode_num DESC').all();
}

export function getNextEpisodeNumber() {
  const row = db.prepare('SELECT MAX(episode_num) AS max_num FROM factory_episodes').get();
  return Number(row?.max_num || 0) + 1;
}

export function hasConceptHash(hash) {
  const row = db.prepare('SELECT 1 FROM factory_episodes WHERE concept_hash = ?').get(hash);
  return Boolean(row);
}

export function createFactoryEpisode({
  episodeNum,
  jobId,
  title,
  archetype,
  arenaShape,
  paletteName,
  scaleName,
  conceptHash,
}) {
  const ts = nowIso();
  const info = db
    .prepare(
      `INSERT INTO factory_episodes (
        episode_num, job_id, title, archetype, arena_shape, palette_name, scale_name, concept_hash, status, created_at
      ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, 'producing', ?)`
    )
    .run(episodeNum, jobId, title, archetype, arenaShape, paletteName, scaleName, conceptHash, ts);
  return db.prepare('SELECT * FROM factory_episodes WHERE id = ?').get(Number(info.lastInsertRowid));
}

export function updateFactoryEpisodeStatus(id, status) {
  db.prepare('UPDATE factory_episodes SET status = ? WHERE id = ?').run(status, id);
}

export function getFactoryState() {
  const enabled = getSetting('factory_enabled') === 'true';
  const status = getSetting('factory_status') || (enabled ? 'starting' : 'stopped');
  const message = getSetting('factory_message') || (enabled ? 'Otomatik fabrika hazırlanıyor...' : 'Otomatik fabrika durduruldu.');
  const currentJobId = getSetting('factory_current_job_id') || '';
  const retryAt = getSetting('factory_retry_at') || '';
  const completedRow = db.prepare("SELECT COUNT(*) AS c FROM factory_episodes WHERE status = 'completed'").get();
  const totalRow = db.prepare('SELECT COUNT(*) AS c FROM factory_episodes').get();
  return {
    enabled,
    status,
    message,
    currentJobId: currentJobId || null,
    retryAt: retryAt || null,
    completedCount: Number(completedRow?.c || 0),
    totalCount: Number(totalRow?.c || 0),
  };
}

export function setFactoryState({ enabled, status, message, currentJobId, retryAt }) {
  if (enabled !== undefined) setSetting('factory_enabled', enabled ? 'true' : 'false');
  if (status !== undefined) setSetting('factory_status', String(status));
  if (message !== undefined) setSetting('factory_message', String(message));
  if (currentJobId !== undefined) setSetting('factory_current_job_id', currentJobId ? String(currentJobId) : '');
  if (retryAt !== undefined) setSetting('factory_retry_at', retryAt ? String(retryAt) : '');
  return getFactoryState();
}

export function recordSelfHealEvent({ jobId = null, errorType, originalError, diagnosis, actionTaken, outcome = 'retrying' }) {
  const ts = nowIso();
  const info = db
    .prepare(
      `INSERT INTO self_heal_events (job_id, error_type, original_error, diagnosis, action_taken, outcome, created_at)
       VALUES (?, ?, ?, ?, ?, ?, ?)`
    )
    .run(jobId, errorType, String(originalError || '').slice(0, 1000), diagnosis, actionTaken, outcome, ts);
  return db.prepare('SELECT * FROM self_heal_events WHERE id = ?').get(Number(info.lastInsertRowid));
}

export function updateSelfHealOutcome(eventId, outcome, actionTaken = null) {
  if (actionTaken) {
    db.prepare('UPDATE self_heal_events SET outcome = ?, action_taken = ? WHERE id = ?').run(outcome, actionTaken, eventId);
  } else {
    db.prepare('UPDATE self_heal_events SET outcome = ? WHERE id = ?').run(outcome, eventId);
  }
}

export function listSelfHealEvents(limit = 30) {
  return db.prepare('SELECT * FROM self_heal_events ORDER BY id DESC LIMIT ?').all(limit);
}

export function countJobHealAttempts(jobId) {
  const row = db
    .prepare("SELECT COUNT(*) AS c FROM self_heal_events WHERE job_id = ? AND created_at > datetime('now', '-6 hours')")
    .get(jobId);
  return Number(row?.c || 0);
}

export function getSelfHealSummary() {
  const total = Number(db.prepare('SELECT COUNT(*) AS c FROM self_heal_events').get()?.c || 0);
  const fixed = Number(
    db.prepare("SELECT COUNT(*) AS c FROM self_heal_events WHERE outcome IN ('fixed', 'retrying', 'recovered')").get()?.c || 0
  );
  const last = db.prepare('SELECT * FROM self_heal_events ORDER BY id DESC LIMIT 1').get() || null;
  return {
    active: true,
    totalEvents: total,
    handledCount: fixed,
    lastEvent: last,
  };
}

function hydrateEmblem(row) {
  if (!row) return null;
  return {
    ...row,
    aliases: JSON.parse(row.aliases_json || '[]'),
    primaryRgb: JSON.parse(row.primary_rgb || '[0,229,255]'),
    secondaryRgb: JSON.parse(row.secondary_rgb || '[255,255,255]'),
    accentRgb: JSON.parse(row.accent_rgb || '[255,208,0]'),
    localPath: row.image_filename ? path.join(EMBLEMS_DIR, path.basename(row.image_filename)) : null,
  };
}

export function listEmblems(limit = 100) {
  return db
    .prepare('SELECT * FROM emblem_knowledge ORDER BY updated_at DESC LIMIT ?')
    .all(limit)
    .map(hydrateEmblem);
}

export function findEmblemBySlugOrAlias(normalizedQuery) {
  const rows = db.prepare('SELECT * FROM emblem_knowledge').all();
  for (const r of rows) {
    if (r.slug === normalizedQuery || r.code.toLowerCase() === normalizedQuery) {
      return hydrateEmblem(r);
    }
    const aliases = JSON.parse(r.aliases_json || '[]');
    if (aliases.includes(normalizedQuery)) {
      return hydrateEmblem(r);
    }
  }
  return null;
}

export function upsertEmblem({
  slug,
  kind,
  displayName,
  aliases = [],
  code = '',
  subtitle = '',
  imageFilename = '',
  sourceUrl = '',
  sourceProvider = '',
  primaryRgb = [0, 229, 255],
  secondaryRgb = [255, 255, 255],
  accentRgb = [255, 208, 0],
}) {
  const ts = nowIso();
  const existing = db.prepare('SELECT * FROM emblem_knowledge WHERE slug = ?').get(slug);
  const mergedAliases = existing
    ? [...new Set([...JSON.parse(existing.aliases_json || '[]'), ...aliases])]
    : [...new Set(aliases)];

  db.prepare(
    `INSERT INTO emblem_knowledge (
      slug, kind, display_name, aliases_json, code, subtitle, image_filename,
      source_url, source_provider, primary_rgb, secondary_rgb, accent_rgb, created_at, updated_at
    ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
    ON CONFLICT(slug) DO UPDATE SET
      kind = excluded.kind,
      display_name = excluded.display_name,
      aliases_json = excluded.aliases_json,
      code = excluded.code,
      subtitle = excluded.subtitle,
      image_filename = CASE WHEN excluded.image_filename != '' THEN excluded.image_filename ELSE emblem_knowledge.image_filename END,
      source_url = CASE WHEN excluded.source_url != '' THEN excluded.source_url ELSE emblem_knowledge.source_url END,
      source_provider = CASE WHEN excluded.source_provider != '' THEN excluded.source_provider ELSE emblem_knowledge.source_provider END,
      primary_rgb = excluded.primary_rgb,
      secondary_rgb = excluded.secondary_rgb,
      accent_rgb = excluded.accent_rgb,
      updated_at = excluded.updated_at`
  ).run(
    slug,
    kind,
    displayName,
    JSON.stringify(mergedAliases),
    code,
    subtitle,
    imageFilename,
    sourceUrl,
    sourceProvider,
    JSON.stringify(primaryRgb),
    JSON.stringify(secondaryRgb),
    JSON.stringify(accentRgb),
    ts,
    ts
  );
  return hydrateEmblem(db.prepare('SELECT * FROM emblem_knowledge WHERE slug = ?').get(slug));
}

export function listSkillLessons(limit = 60) {
  return db
    .prepare(
      `SELECT * FROM skill_lessons
       ORDER BY CASE WHEN category = 'user_preference' THEN 0 ELSE 1 END, confidence DESC, id DESC
       LIMIT ?`
    )
    .all(limit);
}

export function addSkillLesson({ jobId = null, category = 'viral', ruleText, evidence = '', source = 'claude-video', confidence = 0.85 }) {
  const cleanRule = String(ruleText || '').trim().slice(0, 320);
  if (!cleanRule) return null;
  // Simple deduplication on normalized prefix/exact text
  const norm = cleanRule.toLowerCase().replace(/[^a-z0-9ğüşıöç]+/gi, ' ').trim();
  const existing = db.prepare('SELECT id, rule_text FROM skill_lessons').all();
  for (const row of existing) {
    const rn = row.rule_text.toLowerCase().replace(/[^a-z0-9ğüşıöç]+/gi, ' ').trim();
    if (rn === norm || (norm.length > 25 && rn.includes(norm.slice(0, 40)))) {
      db.prepare('UPDATE skill_lessons SET confidence = MIN(1.0, confidence + 0.05) WHERE id = ?').run(row.id);
      return db.prepare('SELECT * FROM skill_lessons WHERE id = ?').get(row.id);
    }
  }
  const ts = nowIso();
  const info = db
    .prepare(
      `INSERT INTO skill_lessons (job_id, category, rule_text, evidence, source, confidence, times_applied, created_at)
       VALUES (?, ?, ?, ?, ?, ?, 0, ?)`
    )
    .run(jobId, category, cleanRule, String(evidence || '').slice(0, 240), source, confidence, ts);
  return db.prepare('SELECT * FROM skill_lessons WHERE id = ?').get(Number(info.lastInsertRowid));
}

export function deleteSkillLesson(id) {
  const info = db.prepare('DELETE FROM skill_lessons WHERE id = ?').run(Number(id));
  return info.changes > 0;
}

export function markSkillLessonsApplied(ids = []) {
  for (const id of ids) {
    db.prepare('UPDATE skill_lessons SET times_applied = times_applied + 1 WHERE id = ?').run(Number(id));
  }
}

export function deleteJob(id) {
  const job = getJobById(id);
  if (!job) return null;

  const filesToDelete = [
    path.join(UPLOADS_DIR, path.basename(job.stored_filename)),
    job.thumb_filename ? path.join(THUMBS_DIR, path.basename(job.thumb_filename)) : null,
    ...job.outputs.flatMap((o) => [
      path.join(OUTPUTS_DIR, path.basename(o.stored_filename)),
      o.thumb_filename ? path.join(THUMBS_DIR, path.basename(o.thumb_filename)) : null,
    ]),
  ].filter(Boolean);

  db.prepare('DELETE FROM jobs WHERE id = ?').run(id);

  for (const filePath of filesToDelete) {
    try {
      if (fs.existsSync(filePath)) fs.unlinkSync(filePath);
    } catch {
      // Ignore cleanup errors
    }
  }
  return job;
}
