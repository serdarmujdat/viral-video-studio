import fs from 'node:fs';
import path from 'node:path';
import http from 'node:http';
import crypto from 'node:crypto';
import { spawn } from 'node:child_process';
import {
  ROOT_DIR,
  DATA_DIR,
  UPLOADS_DIR,
  PYTHON_BIN,
  db,
  listFactoryEpisodes,
  getNextEpisodeNumber,
  hasConceptHash,
  createFactoryEpisode,
  updateFactoryEpisodeStatus,
  getFactoryState,
  setFactoryState,
  createJob,
  updateJobContent,
  deleteJob,
  generateId,
} from './lib/db.mjs';
import { ensureAuthInitialized } from './lib/auth.mjs';
import { getNvidiaApiKey } from './lib/pipeline.mjs';
import { probeVideo, generateThumbnail } from './lib/media.mjs';
import { getHealthyTextModels, blacklistModel } from './lib/self-heal.mjs';
import {
  recognizeOrResearchEmblem,
  CURATED_COUNTRY_MATCHUPS,
  CURATED_TEAM_MATCHUPS,
} from './lib/emblem-research.mjs';

const PORT = Number(process.env.PORT || 3456);
const BASE_URL = `http://127.0.0.1:${PORT}`;
const TOKEN_FILE = path.join(DATA_DIR, 'agent-token.txt');
const FAC_PID_FILE = path.join(DATA_DIR, 'factory.pid');
const FACTORY_WORK_ROOT = path.join(DATA_DIR, 'factory_work');
const COOLDOWN_SEC = Number(process.env.FACTORY_COOLDOWN_SEC || 20);

fs.mkdirSync(FACTORY_WORK_ROOT, { recursive: true });

// Single-instance guard
if (fs.existsSync(FAC_PID_FILE)) {
  const existingPid = Number(fs.readFileSync(FAC_PID_FILE, 'utf8').trim());
  if (existingPid && existingPid !== process.pid) {
    try {
      process.kill(existingPid, 0);
      process.exit(0);
    } catch {
      // stale pid
    }
  }
}
fs.writeFileSync(FAC_PID_FILE, String(process.pid));

const ARCHETYPES = [
  {
    key: 'ring_escape',
    trName: 'Kaçış Halkaları',
    hudDefault: 'RING ESCAPE',
    desc: 'İç içe dönen 8 neon halka; top her boşluktan kaçtığında halka parçalanır ve toplar üstel olarak çoğalır.',
  },
  {
    key: 'laser_slicer',
    trName: 'Lazer Bölücü',
    hudDefault: 'LASER CLONER',
    desc: 'Oda içinde dönen çift plazma lazer ışını dokunduğu her küreyi ikiye böler, oda %100 dolunca patlar.',
  },
  {
    key: 'growing_ball',
    trName: 'Büyüyen Küre',
    hudDefault: 'MEGA ORB',
    desc: 'Her duvar sekmesinde büyüyüp renk değiştiren tek bir dev neon küre odayı doldurup duvarları parçalar.',
  },
  {
    key: 'portal_duplicator',
    trName: 'Kuantum Solucan Deliği',
    hudDefault: 'QUANTUM PORTAL',
    desc: 'Giriş portalına çekilen her top çıkış portalından yüksek hızla 2-3 neon küre olarak fırlatılır.',
  },
  {
    key: 'gravity_flip',
    trName: 'Yerçekimi Çevirici',
    hudDefault: 'GRAVITY FLIP',
    desc: 'Her 2.75 saniyede yerçekimi 90° dönerek tüm topları yeni duvara çarpar ve yeni renk dalgaları çoğaltır.',
  },
  {
    key: 'plinko_multiplier',
    trName: 'Neon Plinko Çoğaltıcı',
    hudDefault: 'PLINKO X2',
    desc: 'Müzikal neon çivilerden sekip ×2 plazma kapılarından geçen toplar hazneyi doldurup tabanı patlatır.',
  },
  {
    key: 'color_war',
    trName: 'Renk Savaşı Arenası',
    hudDefault: 'COLOR WAR',
    desc: '4 neon takımın dinamik bölge savaşı; her çarpışmada renk dönüşümü yaşanır, kazanan renk %100 ile patlar.',
  },
  {
    key: 'pinball_bumpers',
    trName: 'Hiper Pinball Çarpıştırıcı',
    hudDefault: 'HYPER BUMPER',
    desc: '4 elektrikli neon pinball tamponu topları süper hızla fırlatır ve her darbede yeni küre dalgası saçar.',
  },
  {
    key: 'country_battle',
    trName: 'Ülke Bayrakları Arena Savaşı',
    hudDefault: 'COUNTRY VS',
    desc: 'Web araştırmasıyla öğrenilen iki gerçek ülke bayrağının 60 FPS arenada plazma atışları ve güçlendirmelerle mücadelesi.',
  },
  {
    key: 'team_battle',
    trName: 'Takım Armaları Arena Savaşı',
    hudDefault: 'CLUB VS',
    desc: 'Web araştırmasıyla öğrenilen iki gerçek spor kulübü armasının 60 FPS arenada kafa kafaya çarpışması.',
  },
];

const ARENAS = ['circle', 'hexagon', 'octagon', 'pentagon', 'diamond', 'square'];
const PALETTES = [
  'Cyberpunk Tokyo',
  'Solar Flare',
  'Arctic Aurora',
  'Emerald Matrix',
  'Royal Amethyst',
  'Crimson Synthwave',
  'Candy Pop',
  'Deep Ocean',
];
const SCALES = [
  'C Pentatonic',
  'A Minor',
  'F Lydian',
  'D Dorian',
  'G Euphoric',
  'E Hijaz',
  'B Minor Epic',
];

function sleep(ms) {
  return new Promise((r) => setTimeout(r, ms));
}

async function interruptibleSleep(seconds) {
  const end = Date.now() + seconds * 1000;
  while (Date.now() < end) {
    if (!getFactoryState().enabled) return false;
    await sleep(Math.min(2000, end - Date.now()));
  }
  return getFactoryState().enabled;
}

function getToken() {
  ensureAuthInitialized();
  return fs.readFileSync(TOKEN_FILE, 'utf8').trim();
}

async function apiCall(method, urlPath, body = null) {
  const token = getToken();
  const res = await fetch(`${BASE_URL}${urlPath}`, {
    method,
    headers: {
      Authorization: `Bearer ${token}`,
      ...(body ? { 'Content-Type': 'application/json' } : {}),
    },
    body: body ? JSON.stringify(body) : undefined,
  });
  const data = await res.json().catch(() => ({}));
  if (!res.ok) {
    throw new Error(data.error || `Panel HTTP ${res.status}`);
  }
  return data;
}

async function syncFactoryStatus(patch) {
  setFactoryState(patch);
  try {
    await apiCall('POST', '/api/factory/notify', { state: getFactoryState() });
  } catch {
    // Server may be starting up
  }
}

async function waitForServer() {
  for (let i = 0; i < 60; i++) {
    try {
      const r = await fetch(`${BASE_URL}/api/health`);
      if (r.ok) return true;
    } catch {
      // retry
    }
    await sleep(1000);
  }
  return false;
}

function uploadVideoToJob(jobId, filePath, { title, notes }) {
  return new Promise((resolve, reject) => {
    const stat = fs.statSync(filePath);
    const token = getToken();
    const req = http.request(
      {
        hostname: '127.0.0.1',
        port: PORT,
        path: `/api/jobs/${encodeURIComponent(jobId)}/outputs/upload`,
        method: 'POST',
        headers: {
          Authorization: `Bearer ${token}`,
          'Content-Type': 'video/mp4',
          'Content-Length': stat.size,
          'X-File-Name': encodeURIComponent(path.basename(filePath)),
          'X-Title': encodeURIComponent(title),
          'X-Notes': encodeURIComponent(notes),
          'X-Complete': 'true',
        },
      },
      (res) => {
        const chunks = [];
        res.on('data', (c) => chunks.push(c));
        res.on('end', () => {
          const raw = Buffer.concat(chunks).toString('utf8');
          let data = {};
          try {
            data = JSON.parse(raw);
          } catch {
            // ignore
          }
          if (res.statusCode >= 200 && res.statusCode < 300) resolve(data);
          else reject(new Error(data.error || `Upload HTTP ${res.statusCode}`));
        });
      }
    );
    req.on('error', reject);
    fs.createReadStream(filePath).pipe(req);
  });
}

function pickUniqueConcept(history) {
  // Prefer least-used archetype first so every consecutive episode has a completely different mechanic!
  const archCounts = new Map(ARCHETYPES.map((a) => [a.key, 0]));
  for (const h of history) {
    archCounts.set(h.archetype, (archCounts.get(h.archetype) || 0) + 1);
  }
  const minCount = Math.min(...archCounts.values());
  const leastUsedArches = ARCHETYPES.filter((a) => (archCounts.get(a.key) || 0) === minCount);
  const lastArch = history[0]?.archetype;
  const nonRepeatArches = leastUsedArches.filter((a) => a.key !== lastArch);
  const pool = nonRepeatArches.length > 0 ? nonRepeatArches : leastUsedArches;

  for (let attempt = 0; attempt < 200; attempt++) {
    const arch = pool[crypto.randomInt(0, pool.length)];
    // ring_escape looks best in circle/octagon/hexagon; others look great in any arena
    const arenaPool = arch.key === 'ring_escape' ? ['circle', 'octagon', 'hexagon'] : ARENAS;
    const arenaShape = arenaPool[crypto.randomInt(0, arenaPool.length)];
    const paletteName = PALETTES[crypto.randomInt(0, PALETTES.length)];
    const scaleName = SCALES[crypto.randomInt(0, SCALES.length)];
    const hash = `${arch.key}|${arenaShape}|${paletteName}|${scaleName}`;
    if (!hasConceptHash(hash)) {
      return {
        archetype: arch,
        arenaShape,
        paletteName,
        scaleName,
        conceptHash: hash,
      };
    }
  }

  // Fallback with unique episode salt if all 2,688 combos ever exhausted
  const ep = getNextEpisodeNumber();
  const arch = ARCHETYPES[ep % ARCHETYPES.length];
  const arenaShape = ARENAS[ep % ARENAS.length];
  const paletteName = PALETTES[ep % PALETTES.length];
  const scaleName = SCALES[ep % SCALES.length];
  return {
    archetype: arch,
    arenaShape,
    paletteName,
    scaleName,
    conceptHash: `${arch.key}|${arenaShape}|${paletteName}|${scaleName}|v${ep}`,
  };
}

class QuotaLimitError extends Error {
  constructor(message, retryAfterSec = 180) {
    super(message);
    this.name = 'QuotaLimitError';
    this.retryAfterSec = retryAfterSec;
  }
}

async function brainstormEpisodeWithNvidia(concept, episodeNum, history) {
  const apiKey = getNvidiaApiKey();
  if (!apiKey) {
    return {
      title: `#${String(episodeNum).padStart(2, '0')} ${concept.archetype.trName} — ${concept.paletteName}`,
      hudTitle: concept.archetype.hudDefault,
      summary: `${concept.archetype.desc} Arena: ${concept.arenaShape}, Renk paleti: ${concept.paletteName}, Müzik gamı: ${concept.scaleName}.`,
    };
  }

  const prevTitles = history
    .slice(0, 15)
    .map((h) => `- ${h.title} (${h.archetype}, ${h.arena_shape}, ${h.palette_name})`)
    .join('\n');

  const prompt = `Sen viral Reels/Shorts/TikTok fizik tatmini (satisfying physics) yapımcısısın.
Yeni üretilecek Bölüm #${episodeNum} için daha öncekilerden tamamen FARKLI, merak uyandıran kısa bir Türkçe başlık ve 2-3 kelimelik İngilizce HUD başlığı üret.

SEÇİLEN MEKANİK: ${concept.archetype.trName} (${concept.archetype.key}) — ${concept.archetype.desc}
ARENA ŞEKLİ: ${concept.arenaShape}
RENK PALETİ: ${concept.paletteName}
MÜZİK GAMI: ${concept.scaleName}

DAHA ÖNCE ÜRETİLENLER (TEKRAR ETME):
${prevTitles || '(İlk bölüm)'}

SADECE GEÇERLİ JSON DÖNDÜR:
{
  "title": "Kısa vurucu özgün Türkçe başlık (en fazla 55 karakter)",
  "hudTitle": "2-3 KELİME İNGİLİZCE HUD ETİKETİ",
  "summary": "2 cümlelik Türkçe viral konsept açıklaması"
}`;

  const models = getHealthyTextModels();
  for (const model of models.slice(0, 3)) {
    const ac = new AbortController();
    const timer = setTimeout(() => ac.abort(), 30000);
    try {
      const res = await fetch('https://integrate.api.nvidia.com/v1/chat/completions', {
        method: 'POST',
        signal: ac.signal,
        headers: {
          Authorization: `Bearer ${apiKey}`,
          'Content-Type': 'application/json',
        },
        body: JSON.stringify({
          model,
          messages: [{ role: 'user', content: prompt }],
          max_tokens: 1500,
          temperature: 0.85,
        }),
      });
      clearTimeout(timer);

      if (res.status === 429 || res.status === 402 || res.status === 503) {
        const ra = Number(res.headers.get('retry-after'));
        const waitSec = Number.isFinite(ra) && ra > 0 ? Math.min(3600, ra) : 180;
        throw new QuotaLimitError(`NVIDIA API limit/yoğunluk (HTTP ${res.status})`, waitSec);
      }

      if (res.status === 404 || res.status === 403) {
        blacklistModel(model, `HTTP ${res.status}`);
        continue;
      }

      if (!res.ok) continue;

      const data = await res.json();
      const raw = (data.choices?.[0]?.message?.content || '').trim();
      const cleaned = raw.replace(/^```(?:json)?/gim, '').replace(/```$/gim, '').trim();
      const s = cleaned.indexOf('{');
      const e = cleaned.lastIndexOf('}');
      if (s !== -1 && e > s) {
        const parsed = JSON.parse(cleaned.slice(s, e + 1));
        if (parsed.title) {
          return {
            title: `#${String(episodeNum).padStart(2, '0')} ${String(parsed.title).trim().slice(0, 80)}`,
            hudTitle: String(parsed.hudTitle || concept.archetype.hudDefault).trim().slice(0, 24),
            summary: String(parsed.summary || concept.archetype.desc).trim(),
          };
        }
      }
    } catch (err) {
      clearTimeout(timer);
      if (err instanceof QuotaLimitError) throw err;
    }
  }

  return {
    title: `#${String(episodeNum).padStart(2, '0')} ${concept.archetype.trName} • ${concept.paletteName}`,
    hudTitle: concept.archetype.hudDefault,
    summary: `${concept.archetype.desc} (${concept.arenaShape} arena, ${concept.paletteName} renk paleti, ${concept.scaleName} ASMR gamı.)`,
  };
}

function runBattleRenderer(specPath, onProgress) {
  return new Promise((resolve, reject) => {
    const scriptPath = path.join(ROOT_DIR, 'scripts', 'emblem_battle.py');
    const proc = spawn(PYTHON_BIN, [scriptPath, specPath], {
      cwd: ROOT_DIR,
      stdio: ['ignore', 'pipe', 'pipe'],
      windowsHide: true,
    });
    let stdoutBuf = '';
    let stderrBuf = '';
    proc.stdout.on('data', (chunk) => {
      stdoutBuf += chunk.toString('utf8');
      const lines = stdoutBuf.split(/\r?\n/);
      stdoutBuf = lines.pop();
      for (const ln of lines) {
        const m = /^PROGRESS\s+(\d+)/.exec(ln.trim());
        if (m && onProgress) onProgress(Number(m[1]));
      }
    });
    proc.stderr.on('data', (chunk) => {
      stderrBuf += chunk.toString('utf8');
      if (stderrBuf.length > 3000) stderrBuf = stderrBuf.slice(-3000);
    });
    proc.on('error', reject);
    proc.on('exit', (code) => {
      if (code === 0) resolve();
      else reject(new Error(`Battle render hatası (kod ${code}): ${stderrBuf.slice(-350)}`));
    });
  });
}

function runPhysicsRenderer(specPath, onProgress) {
  return new Promise((resolve, reject) => {
    const scriptPath = path.join(ROOT_DIR, 'scripts', 'physics_factory.py');
    const proc = spawn(PYTHON_BIN, [scriptPath, specPath], {
      cwd: ROOT_DIR,
      stdio: ['ignore', 'pipe', 'pipe'],
      windowsHide: true,
    });

    let stdoutBuf = '';
    let stderrBuf = '';

    proc.stdout.on('data', (chunk) => {
      stdoutBuf += chunk.toString('utf8');
      const lines = stdoutBuf.split(/\r?\n/);
      stdoutBuf = lines.pop();
      for (const ln of lines) {
        const m = /^PROGRESS\s+(\d+)/.exec(ln.trim());
        if (m && onProgress) {
          onProgress(Number(m[1]));
        }
      }
    });

    proc.stderr.on('data', (chunk) => {
      stderrBuf += chunk.toString('utf8');
      if (stderrBuf.length > 3000) stderrBuf = stderrBuf.slice(-3000);
    });

    proc.on('error', reject);
    proc.on('exit', (code) => {
      if (code === 0) resolve();
      else reject(new Error(`Physics render hatası (kod ${code}): ${stderrBuf.slice(-350)}`));
    });
  });
}

async function produceOneEpisode() {
  const history = listFactoryEpisodes();
  const episodeNum = getNextEpisodeNumber();
  const concept = pickUniqueConcept(history);

  await syncFactoryStatus({
    status: 'producing',
    retryAt: '',
    message: `Bölüm #${episodeNum} için özgün konsept tasarlanıyor (${concept.archetype.trName})...`,
  });

  const isEmblemBattle = concept.archetype.key === 'country_battle' || concept.archetype.key === 'team_battle';
  let battleFighters = null;
  let creative;

  if (isEmblemBattle) {
    const kind = concept.archetype.key === 'team_battle' ? 'team' : 'country';
    const pool = kind === 'team' ? CURATED_TEAM_MATCHUPS : CURATED_COUNTRY_MATCHUPS;
    const usedMatchups = new Set(history.map((h) => h.palette_name));
    const pair = pool.find(([a, b]) => !usedMatchups.has(`${a} vs ${b}`)) || pool[episodeNum % pool.length];
    concept.paletteName = `${pair[0]} vs ${pair[1]}`;
    concept.conceptHash = `${concept.archetype.key}|${pair[0]}_vs_${pair[1]}|ep${episodeNum}`;

    await syncFactoryStatus({
      status: 'producing',
      retryAt: '',
      message: `Bölüm #${episodeNum} için web üzerinden bayrak/arma araştırılıyor: ${pair[0]} VS ${pair[1]}...`,
    });
    const [embA, embB] = await Promise.all([
      recognizeOrResearchEmblem(pair[0], kind),
      recognizeOrResearchEmblem(pair[1], kind),
    ]);
    if (embA && embB) {
      battleFighters = { embA, embB, kind };
      creative = {
        title: `#${String(episodeNum).padStart(2, '0')} ${embA.display_name} VS ${embB.display_name}`,
        hudTitle: `${embA.display_name} VS ${embB.display_name}`.slice(0, 24),
        summary: `${embA.display_name} (${embA.source_provider}) ile ${embB.display_name} (${embB.source_provider}) arasında gerçek ${kind === 'team' ? 'takım armalarıyla' : 'ülke bayraklarıyla'} 60 FPS Arena Savaşı.`,
      };
    }
  }

  if (!creative) {
    // 1. Brainstorm fresh title & concept via NVIDIA NIM (throws QuotaLimitError on 429/402)
    creative = await brainstormEpisodeWithNvidia(concept, episodeNum, history);
  }

  // 2. Create panel job & factory episode history record
  const jobId = generateId('auto');
  const epWorkDir = path.join(FACTORY_WORK_ROOT, `ep_${episodeNum}_${Date.now()}`);
  fs.mkdirSync(epWorkDir, { recursive: true });
  const outMp4 = path.join(epWorkDir, `ep${String(episodeNum).padStart(2, '0')}_${concept.archetype.key}.mp4`);

  // Create placeholder job in DB so live progress immediately appears on the panel!
  const placeholderStored = `${jobId}.mp4`;
  const job = createJob({
    id: jobId,
    title: creative.title,
    originalFilename: path.basename(outMp4),
    storedFilename: placeholderStored,
    fileSize: 0,
    mimeType: 'video/mp4',
    targetFormat: '9:16 Reels / Shorts / TikTok',
    userNotes: `Otomatik Fabrika • Bölüm #${episodeNum} • ${concept.archetype.trName} • ${concept.arenaShape} • ${concept.paletteName}`,
  });

  const epRecord = createFactoryEpisode({
    episodeNum,
    jobId,
    title: creative.title,
    archetype: concept.archetype.key,
    arenaShape: concept.arenaShape,
    paletteName: concept.paletteName,
    scaleName: concept.scaleName,
    conceptHash: concept.conceptHash,
  });

  const analysisMd = `### Otomatik Özgün Konsept (Bölüm #${episodeNum})
- **Mekanik:** ${concept.archetype.trName} (\`${concept.archetype.key}\`)
- **Arena Geometrisi:** ${concept.arenaShape}
- **Renk Paleti:** ${concept.paletteName}
- **ASMR Müzik Gamı:** ${concept.scaleName}
- **Özet:** ${creative.summary}`;

  const scriptMd = `# ${creative.title}
- **HUD Başlığı:** \`${creative.hudTitle}\`
- **Format:** 1080×1920 • 60 FPS • 32 saniye • -14 LUFS Stereo ASMR + sfxwright
- **Tekrarsızlık Kodu:** \`${concept.conceptHash}\``;

  updateJobContent(jobId, { analysisMarkdown: analysisMd, scriptMarkdown: scriptMd });

  await syncFactoryStatus({
    status: 'rendering',
    currentJobId: jobId,
    message: `Bölüm #${episodeNum} üretiliyor: ${creative.title}`,
  });

  try {
    await apiCall('POST', `/api/jobs/${encodeURIComponent(jobId)}/stage`, {
      stage: 'producing',
      progress: 18,
      statusMessage: `60 FPS 1080×1920 '${concept.archetype.trName}' fizik motoru başlatıldı...`,
    });

    const specPath = path.join(epWorkDir, 'spec.json');
    let lastReportedPct = 18;
    const progressCb = (renderPct) => {
      const mapped = Math.min(94, Math.max(20, Math.round(18 + renderPct * 0.76)));
      if (mapped - lastReportedPct >= 8) {
        lastReportedPct = mapped;
        const stage = renderPct >= 90 ? 'editing' : 'producing';
        const msg =
          renderPct >= 90
            ? `Bölüm #${episodeNum} ASMR ses senkronizasyonu ve -14 LUFS mastering yapılıyor...`
            : `Bölüm #${episodeNum} 60 FPS simülasyonu render ediliyor (%${renderPct})...`;
        apiCall('POST', `/api/jobs/${encodeURIComponent(jobId)}/stage`, {
          stage,
          progress: mapped,
          statusMessage: msg,
        }).catch(() => {});
        syncFactoryStatus({
          status: 'rendering',
          currentJobId: jobId,
          message: `Bölüm #${episodeNum} (%${mapped}): ${creative.title}`,
        }).catch(() => {});
      }
    };

    if (battleFighters) {
      fs.writeFileSync(
        specPath,
        JSON.stringify(
          {
            seed: episodeNum * 997 + crypto.randomInt(1, 500),
            work_dir: epWorkDir,
            output_mp4: outMp4,
            sfx_dir: path.join(DATA_DIR, 'sfx_cache'),
            fighterA: {
              name: battleFighters.embA.display_name,
              kind: battleFighters.embA.kind,
              imagePath: battleFighters.embA.localPath,
              primaryRgb: battleFighters.embA.primaryRgb,
              accentRgb: battleFighters.embA.accentRgb,
            },
            fighterB: {
              name: battleFighters.embB.display_name,
              kind: battleFighters.embB.kind,
              imagePath: battleFighters.embB.localPath,
              primaryRgb: battleFighters.embB.primaryRgb,
              accentRgb: battleFighters.embB.accentRgb,
            },
          },
          null,
          2
        )
      );
      await runBattleRenderer(specPath, progressCb);
    } else {
      fs.writeFileSync(
        specPath,
        JSON.stringify(
          {
            seed: episodeNum * 997 + crypto.randomInt(1, 500),
            archetype: concept.archetype.key,
            arena_shape: concept.arenaShape,
            palette_name: concept.paletteName,
            scale_name: concept.scaleName,
            hud_title: creative.hudTitle,
            work_dir: epWorkDir,
            output_mp4: outMp4,
            sfx_dir: path.join(DATA_DIR, 'sfx_cache'),
          },
          null,
          2
        )
      );
      await runPhysicsRenderer(specPath, progressCb);
    }

    if (!fs.existsSync(outMp4) || fs.statSync(outMp4).size < 10000) {
      throw new Error('Üretilen video dosyası oluşturulamadı.');
    }

    // Copy finished video as reference copy & extract thumbnail so the project card looks crisp
    const refDest = path.join(UPLOADS_DIR, placeholderStored);
    fs.copyFileSync(outMp4, refDest);
    const meta = await probeVideo(refDest);
    const thumb = await generateThumbnail(refDest, `${jobId}.jpg`);
    await apiCall('PATCH', `/api/jobs/${encodeURIComponent(jobId)}`, {
      title: creative.title,
      analysisMarkdown: analysisMd,
      scriptMarkdown: scriptMd,
    });
    // Also update media meta directly via DB before publishing output
    const { updateJobMediaMeta } = await import('./lib/db.mjs');
    updateJobMediaMeta(jobId, { ...meta, thumbFilename: thumb });

    await uploadVideoToJob(jobId, outMp4, {
      title: `${creative.title} (1080×1920 60FPS)`,
      notes: creative.summary,
    });

    updateFactoryEpisodeStatus(epRecord.id, 'completed');
    console.log(`[factory] Bölüm #${episodeNum} tamamlandı ve panele eklendi: ${creative.title}`);
  } catch (err) {
    updateFactoryEpisodeStatus(epRecord.id, 'failed');
    await apiCall('POST', `/api/jobs/${encodeURIComponent(jobId)}/stage`, {
      stage: 'failed',
      statusMessage: `Otomatik üretim hatası: ${err.message}`,
    }).catch(() => {});
    throw err;
  } finally {
    try {
      fs.rmSync(epWorkDir, { recursive: true, force: true });
    } catch {
      // ignore
    }
  }
}

function cleanupInterruptedEpisodes() {
  try {
    const stale = db.prepare("SELECT * FROM factory_episodes WHERE status = 'producing'").all();
    for (const ep of stale) {
      if (ep.job_id) {
        deleteJob(ep.job_id);
      }
      db.prepare('DELETE FROM factory_episodes WHERE id = ?').run(ep.id);
      console.log(`[factory] Yarım kalan bölüm temizlendi (yeniden üretilecek): #${ep.episode_num} ${ep.title}`);
    }
  } catch (err) {
    console.error('[factory cleanup warn]', err.message);
  }
}

async function mainLoop() {
  console.log('[factory] 7/24 Otomatik Video Fabrikası işçisi başlatıldı.');
  cleanupInterruptedEpisodes();
  await waitForServer();

  let quotaBackoffSec = 120;

  while (true) {
    const state = getFactoryState();
    if (!state.enabled) {
      if (state.status !== 'stopped') {
        await syncFactoryStatus({
          status: 'stopped',
          currentJobId: '',
          retryAt: '',
          message: 'Otomatik fabrika durduruldu. Başlatmak için panele tıklayın.',
        });
      }
      await sleep(3000);
      continue;
    }

    try {
      await produceOneEpisode();
      quotaBackoffSec = 120; // Reset backoff after successful episode

      if (!getFactoryState().enabled) continue;

      const nextTime = new Date(Date.now() + COOLDOWN_SEC * 1000).toLocaleTimeString('tr-TR', {
        hour: '2-digit',
        minute: '2-digit',
        second: '2-digit',
      });
      await syncFactoryStatus({
        status: 'cooldown',
        currentJobId: '',
        retryAt: new Date(Date.now() + COOLDOWN_SEC * 1000).toISOString(),
        message: `Son video panele eklendi! Yeni özgün bölüm ${nextTime} itibarıyla otomatik başlayacak...`,
      });
      await interruptibleSleep(COOLDOWN_SEC);
    } catch (err) {
      if (err instanceof QuotaLimitError) {
        const waitSec = Math.max(err.retryAfterSec, quotaBackoffSec);
        quotaBackoffSec = Math.min(1800, Math.round(quotaBackoffSec * 1.6));
        const resumeAt = new Date(Date.now() + waitSec * 1000);
        const resumeStr = resumeAt.toLocaleTimeString('tr-TR', {
          hour: '2-digit',
          minute: '2-digit',
          second: '2-digit',
        });
        console.log(`[factory] Limit doldu (${err.message}). ${waitSec}sn bekleniyor (devam: ${resumeStr})...`);
        await syncFactoryStatus({
          status: 'waiting_quota',
          currentJobId: '',
          retryAt: resumeAt.toISOString(),
          message: `API kullanım limiti doldu — ${resumeStr} saatinde otomatik kontrol edilip kaldığı yerden devam edilecek...`,
        });
        await interruptibleSleep(waitSec);
      } else {
        console.error('[factory] Üretim döngüsü hatası:', err);
        const resumeAt = new Date(Date.now() + 45 * 1000);
        await syncFactoryStatus({
          status: 'waiting_quota',
          currentJobId: '',
          retryAt: resumeAt.toISOString(),
          message: `Geçici hata (${err.message.slice(0, 90)}) — 45 sn sonra otomatik devam edilecek...`,
        });
        await interruptibleSleep(45);
      }
    }
  }
}

mainLoop().catch((err) => {
  console.error('[factory fatal]', err);
  process.exit(1);
});
