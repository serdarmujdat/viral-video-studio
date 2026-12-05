import fs from 'node:fs';
import path from 'node:path';
import { execFile, spawn } from 'node:child_process';
import { promisify } from 'node:util';
import {
  ROOT_DIR,
  DATA_DIR,
  UPLOADS_DIR,
  OUTPUTS_DIR,
  EMBLEMS_DIR,
  PYTHON_BIN,
  getSetting,
  setSetting,
  getJobById,
  updateJobStage,
  updateJobContent,
  addJobOutput,
  generateId,
} from './db.mjs';
import { probeVideo, generateThumbnail } from './media.mjs';
import { broadcastEvent } from './sse.mjs';
import { searchImages as searchOpenverseImages, searchAudio as searchOpenverseAudio, downloadOpenverseAsset } from './openverse.mjs';
import {
  getHealthyVisionModels,
  getHealthyTextModels,
  blacklistModel,
  inspectAndHealJob,
  registerProductionHooks,
} from './self-heal.mjs';
import {
  recognizeOrResearchEmblem,
  CURATED_COUNTRY_MATCHUPS,
  CURATED_TEAM_MATCHUPS,
} from './emblem-research.mjs';
import {
  watchVideoWithClaudeVideo,
  buildSkillMemoryPrompt,
  evolveSkillFromWatchedVideo,
} from './claude-video.mjs';

const execFileAsync = promisify(execFile);
const FFMPEG_BIN = fs.existsSync('C:\\ffmpeg\\bin\\ffmpeg.exe') ? 'C:\\ffmpeg\\bin\\ffmpeg.exe' : 'ffmpeg';

const NVIDIA_CHAT_URL = 'https://integrate.api.nvidia.com/v1/chat/completions';
const NVIDIA_FLUX_ENDPOINTS = [
  { url: 'https://ai.api.nvidia.com/v1/genai/black-forest-labs/flux.1-dev', steps: 10 },
  { url: 'https://ai.api.nvidia.com/v1/genai/black-forest-labs/flux.1-schnell', steps: 4 },
];

const runningJobs = new Set();

export function getNvidiaApiKey() {
  return (getSetting('nvidia_api_key') || process.env.NVIDIA_API_KEY || '').trim();
}

export function setNvidiaApiKey(key) {
  setSetting('nvidia_api_key', String(key || '').trim());
}

export function isAutoProduceEnabled() {
  const val = getSetting('auto_produce');
  return val === null ? true : val === 'true';
}

export function setAutoProduceEnabled(enabled) {
  setSetting('auto_produce', enabled ? 'true' : 'false');
}

export function maskApiKey(key) {
  if (!key) return '';
  if (key.length <= 12) return '••••••';
  return `${key.slice(0, 8)}••••••${key.slice(-4)}`;
}

export function isJobRunning(jobId) {
  return runningJobs.has(jobId);
}

function pushStage(jobId, stage, progress, statusMessage) {
  const updated = updateJobStage(jobId, { stage, progress, statusMessage });
  if (updated) broadcastEvent('job:updated', updated);
  return updated;
}

async function extractKeyframes(videoPath, outDir, durationSec, count = 6) {
  fs.mkdirSync(outDir, { recursive: true });
  const dur = durationSec && durationSec > 0.5 ? durationSec : 12;
  const frames = [];

  for (let i = 0; i < count; i++) {
    const ratio = count === 1 ? 0.5 : i / (count - 1);
    const ts = Math.max(0, Math.min(dur - 0.15, dur * ratio * 0.94));
    const frameFile = path.join(outDir, `frame_${i}.jpg`);
    try {
      await execFileAsync(
        FFMPEG_BIN,
        [
          '-nostdin',
          '-y',
          '-ss',
          ts.toFixed(2),
          '-i',
          videoPath,
          '-vframes',
          '1',
          '-vf',
          'scale=512:-2',
          '-q:v',
          '5',
          frameFile,
        ],
        { timeout: 20000, windowsHide: true }
      );
      if (fs.existsSync(frameFile) && fs.statSync(frameFile).size > 200) {
        const b64 = fs.readFileSync(frameFile).toString('base64');
        frames.push({ ts: Number(ts.toFixed(1)), dataUrl: `data:image/jpeg;base64,${b64}` });
      }
    } catch {
      // Skip frame if seeking past end
    }
  }
  return frames;
}

async function callNvidiaChat(apiKey, models, messages, { maxTokens = 2500, temperature = 0.7, timeoutMs = 60000 } = {}) {
  let lastError = null;
  for (const model of models) {
    const ac = new AbortController();
    const timer = setTimeout(() => ac.abort(), timeoutMs);
    try {
      const res = await fetch(NVIDIA_CHAT_URL, {
        method: 'POST',
        signal: ac.signal,
        headers: {
          Authorization: `Bearer ${apiKey}`,
          'Content-Type': 'application/json',
        },
        body: JSON.stringify({
          model,
          messages,
          max_tokens: maxTokens,
          temperature,
        }),
      });
      clearTimeout(timer);

      if (!res.ok) {
        const errText = await res.text().catch(() => '');
        if (res.status === 404 || res.status === 403) {
          blacklistModel(model, `HTTP ${res.status}`);
        }
        lastError = new Error(`${model} HTTP ${res.status}: ${errText.slice(0, 200)}`);
        continue;
      }

      const data = await res.json();
      const msg = data.choices?.[0]?.message || {};
      const content = (msg.content || '').trim();
      if (content) {
        return { model, content };
      }
      lastError = new Error(`${model} boş yanıt döndürdü.`);
    } catch (err) {
      clearTimeout(timer);
      lastError = err;
    }
  }
  throw lastError || new Error('NVIDIA API yanıt vermedi.');
}

function resolveCanvasFormat(job) {
  const fmt = (job.target_format || '').toLowerCase();
  if (fmt.includes('9:16')) {
    return { width: 1080, height: 1920, fluxW: 768, fluxH: 1344, label: '9:16 Dikey' };
  }
  if (fmt.includes('16:9')) {
    return { width: 1920, height: 1080, fluxW: 1344, fluxH: 768, label: '16:9 Yatay' };
  }
  if (fmt.includes('1:1')) {
    return { width: 1080, height: 1080, fluxW: 1024, fluxH: 1024, label: '1:1 Kare' };
  }
  // Match reference aspect ratio
  if (job.width && job.height) {
    if (job.width > job.height * 1.15) {
      return { width: 1920, height: 1080, fluxW: 1344, fluxH: 768, label: '16:9 Yatay' };
    }
    if (Math.abs(job.width - job.height) / Math.max(job.width, job.height) < 0.15) {
      return { width: 1080, height: 1080, fluxW: 1024, fluxH: 1024, label: '1:1 Kare' };
    }
  }
  return { width: 1080, height: 1920, fluxW: 768, fluxH: 1344, label: '9:16 Dikey' };
}

async function generateFluxImage(apiKey, prompt, width, height, outPath) {
  for (const ep of NVIDIA_FLUX_ENDPOINTS) {
    const ac = new AbortController();
    const timer = setTimeout(() => ac.abort(), 22000);
    try {
      const res = await fetch(ep.url, {
        method: 'POST',
        signal: ac.signal,
        headers: {
          Authorization: `Bearer ${apiKey}`,
          'Content-Type': 'application/json',
          Accept: 'application/json',
        },
        body: JSON.stringify({
          prompt,
          width,
          height,
          steps: ep.steps,
        }),
      });
      clearTimeout(timer);

      if (!res.ok) continue;
      const data = await res.json();
      const b64 = data?.artifacts?.[0]?.base64 || data?.image || data?.data?.[0]?.b64_json;
      if (b64 && b64.length > 500) {
        fs.writeFileSync(outPath, Buffer.from(b64, 'base64'));
        return true;
      }
    } catch {
      clearTimeout(timer);
    }
  }
  return false;
}

function extractJsonObject(text) {
  const cleaned = text
    .replace(/^```(?:json)?/gim, '')
    .replace(/```$/gim, '')
    .trim();
  const start = cleaned.indexOf('{');
  const end = cleaned.lastIndexOf('}');
  if (start === -1 || end === -1 || end <= start) {
    throw new Error('Model geçerli JSON senaryosu üretmedi.');
  }
  const raw = cleaned.slice(start, end + 1);
  try {
    return JSON.parse(raw);
  } catch {
    // Attempt cleanup of trailing commas and smart quotes
    const repaired = raw
      .replace(/,\s*([}\]])/g, '$1')
      .replace(/[\u201C\u201D]/g, '"')
      .replace(/[\u2018\u2019]/g, "'");
    return JSON.parse(repaired);
  }
}

function formatScriptMarkdown(plan) {
  const lines = [
    `# ${plan.videoTitle || 'Özgün Viral Video'}`,
    '',
    `**Konsept:** ${plan.conceptSummary || ''}`,
    `**Dil / Ses:** ${plan.voiceLanguage === 'en' ? 'İngilizce' : 'Türkçe'} (${plan.voiceGender === 'female' ? 'Kadın' : 'Erkek'})`,
    `**Görsel Stil:** ${plan.visualStyleGuide || ''}`,
    '',
    '---',
    '',
  ];
  for (let i = 0; i < (plan.scenes || []).length; i++) {
    const s = plan.scenes[i];
    lines.push(`### Sahne ${i + 1} (${s.motion || 'zoom_in'})`);
    lines.push(`- **Seslendirme:** ${s.narration}`);
    lines.push(`- **Ekran Yazısı:** ${s.caption}`);
    lines.push(`- **Görsel Prompt:** ${s.imagePrompt}`);
    lines.push('');
  }
  return lines.join('\n');
}

function runPythonScriptWithProgress(scriptRelPath, specPath, onProgress) {
  return new Promise((resolve, reject) => {
    const scriptPath = path.join(ROOT_DIR, scriptRelPath);
    const proc = spawn(PYTHON_BIN, [scriptPath, specPath], {
      cwd: ROOT_DIR,
      stdio: ['ignore', 'pipe', 'pipe'],
      windowsHide: true,
    });

    let stderrBuf = '';
    let stdoutLineBuf = '';
    proc.stdout.on('data', (chunk) => {
      stdoutLineBuf += chunk.toString('utf8');
      const lines = stdoutLineBuf.split(/\r?\n/);
      stdoutLineBuf = lines.pop();
      for (const line of lines) {
        const m = /^PROGRESS\s+(\d+)/.exec(line.trim());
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
      else reject(new Error(`${scriptRelPath} render hatası (kod ${code}): ${stderrBuf.slice(-350)}`));
    });
  });
}

function loadWorldFlagsPack() {
  const candidates = [
    path.join(DATA_DIR, 'world-flags-pack.json'),
    path.join(ROOT_DIR, 'data', 'world-flags-pack.json'),
  ];
  for (const p of candidates) {
    try {
      if (fs.existsSync(p)) {
        const raw = JSON.parse(fs.readFileSync(p, 'utf8'));
        const bundledEmblems = path.join(ROOT_DIR, 'storage', 'emblems');
        return raw.map((fl) => {
          const base = path.basename(String(fl.path || '').replace(/\\/g, '/'));
          const volPath = path.join(EMBLEMS_DIR, base);
          const appPath = path.join(bundledEmblems, base);
          const resolved = fs.existsSync(volPath) ? volPath : fs.existsSync(appPath) ? appPath : fl.path;
          return { ...fl, path: resolved };
        });
      }
    } catch {
      // ignore
    }
  }
  return [];
}

const STRING_WARS_TRIOS = [
  ['Türkiye', 'Almanya', 'Fransa'],
  ['İspanya', 'İtalya', 'İngiltere'],
  ['Portekiz', 'Hollanda', 'Belçika'],
  ['Arjantin', 'Meksika', 'ABD'],
  ['Fas', 'Hırvatistan', 'Uruguay'],
  ['Güney Kore', 'Avustralya', 'Kanada'],
  ['İsveç', 'Norveç', 'İsviçre'],
  ['Galatasaray', 'Fenerbahçe', 'Beşiktaş'],
];

function normalizeEntityKey(name) {
  return String(name || '')
    .toLowerCase()
    .replace(/^(?:the\s+)?(?:flag\s+of\s+(?:the\s+)?|flag\s+|bayrağı\s+)/i, '')
    .replace(/[^a-z0-9ğüşıöç]/gi, '');
}

function pickFreshFighters(requested, excluded, fallbackPool, count, offset = 0) {
  const exSet = new Set((excluded || []).map(normalizeEntityKey).filter(Boolean));
  const out = [];
  const seen = new Set();
  const tryAdd = (name) => {
    const clean = String(name || '').trim();
    const k = normalizeEntityKey(clean);
    if (!clean || !k || seen.has(k) || exSet.has(k)) return;
    seen.add(k);
    out.push(clean);
  };
  for (const r of requested || []) tryAdd(r);
  for (let i = 0; i < fallbackPool.length && out.length < count; i++) {
    const group = fallbackPool[(offset + i) % fallbackPool.length];
    const items = Array.isArray(group) ? group : [group];
    for (const item of items) {
      if (out.length < count) tryAdd(item);
    }
  }
  return out.slice(0, count);
}

async function classifyReferenceFormat(apiKey, frames, analysisText, userNotes, revisionText, existingOutputsCount) {
  const classifyPrompt = `Sen bir viral video mekaniği sınıflandırıcısısın. Aşağıdaki referans videonun karelerine ve analizine bakarak TAM OLARAK hangi video formatında olduğunu seç!
AMAÇ: Referans videonun görsel düzenine, oyun mekaniğine ve temposuna %100 SADIK kalmak; ama birebir kopya olmaması için FARKLI ülkeler/takımlar/renkler seçmek!

MÜMKÜN FORMATLAR (sadece birini seç):
1. "string_wars": Bir çember içinde 3 veya 4 bayrak/top duvarlara renkli lazer İPLERLE (strings) bağlıdır, birbirlerinin iplerini keserek yarışırlar (örn. "FLAG WARS - Last flag with strings wins", altta 3 bayrak ve ip sayacı).
2. "portal_elimination": Dikdörtgen dikey parkurda EĞİMLİ BEYAZ RAMPALAR, yuvarlak pinball çivileri (pegs), alt/üst parlayan MAVİ-TURKUAZ ve PEMBE-MAGENTA oval TELEPORT PORTALLARI ve alt ortada yeşil "SAFE" çıkışı olan bir parkurda çok sayıda gözlü ülke bayrağı düşerek yarışır ("LAST ONE INSIDE IS OUT"). Dönen tek büyük çember YOKSA ve rampa/çivi/portal/yeşil SAFE varsa KESİNLİKLE bunu seç!
3. "ring_elimination": SADECE ortada TEK BİR DÖNEN BEYAZ ÇEMBER (açık boşluklu tek daire) varsa ve eğimli rampa/portal/çivi YOKSA seç! İçinde çok sayıda (20-180 adet) gözlü ülke bayrağı topu vardır, dönen boşluktan düşenler SAFE olur, en son içeride kalan ELENİR ("LAST ONE INSIDE IS OUT").
4. "weapon_duel": Bir çember arenada 2 tane gözlü ülke/takım topu vardır; üstte renkli KALP (can) sıraları vardır; arenada silah/tüfek/pompalı/el bombası/bıçak simgeleri çıkar, alıp birbirine ateş ederler ve boya sıçramaları oluşur.
5. "physics_multiplier": Siyah arka planda çember/altıgen/çokgen içinde toplar çarpışarak veya dönen bir mekanizmayla ÜSTEL OLARAK ÇOĞALIR (1 -> 10 -> 100 -> 800+ top), odayı doldurup patlatır (ülke bayrağı yoktur, renkli neon toplar vardır).
6. "custom_simulation": Yukarıdaki 5 motorun dışındaki HERHANGİ BİR 2D animasyon, simülasyon, yarış, harita fethi, çark, misket yarışı, kule savaşı, piyano topu, futbol simülasyonu veya görsel oyun formatı ise bunu seç!
7. "narrated_story": Sadece gerçek insan, belgesel, ürün tanıtımı veya seslendirmeli hikaye videosu ise bunu seç (2D simülasyon/oyun videosu için ASLA bunu seçme!).

ANALİZ ÖZETİ:
${analysisText.slice(0, 1400)}
KULLANICI NOTU: ${userNotes || 'Yok'}
REVİZE NOTU: ${revisionText || 'Yok'}
ÜRETİM TURU: #${existingOutputsCount + 1}

KURALLAR:
- "referenceEntities": Referans videoda görülen ülke veya takım isimlerini listele (bunları yeni videoda HARİÇ TUTACAĞIZ ki birebir kopya olmasın!).
- Eğer format "string_wars" ise referanstaki ülkelerden KESİNLİKLE FARKLI 3 ülke (veya kullanıcı takım istediyse 3 takım) seç.
- Eğer format "weapon_duel" ise referanstaki ülkelerden KESİNLİKLE FARKLI 2 ülke (veya kullanıcı notunda özel 2 isim verdiyse onları) seç.
- Ülke/takım isimlerinin başına ASLA "Flag" veya "Flag of" yazma, sadece saf Türkçe isim yaz (örn. "Türkiye", "Almanya", "Fransa").
- "visualBlueprint": Eğer "custom_simulation" ise, referans videonun arka plan rengini, arena geometrisini, HUD metin düzenini, oyun kurallarını ve farklılaştırma planını 3-4 cümleyle somut tarif et.

SADECE GEÇERLİ JSON DÖNDÜR:
{
  "format": "string_wars|ring_elimination|portal_elimination|weapon_duel|physics_multiplier|custom_simulation|narrated_story",
  "entityKind": "country|team",
  "referenceEntities": ["Referanstaki Ülke 1"],
  "fighters": ["Yeni İsim 1", "Yeni İsim 2"],
  "physicsArchetype": "ring_escape|laser_slicer|growing_ball|portal_duplicator|gravity_flip|plinko_multiplier|pinball_bumpers",
  "visualBlueprint": "Referansın görsel düzeni ve özgün varyasyon özeti",
  "title": "Kısa vurucu Türkçe başlık"
}`;

  try {
    const contentParts = [
      { type: 'text', text: classifyPrompt },
      ...frames.slice(0, 6).map((f) => ({ type: 'image_url', image_url: { url: f.dataUrl } })),
    ];
    const resp = await callNvidiaChat(apiKey, getHealthyVisionModels(), [{ role: 'user', content: contentParts }], {
      maxTokens: 4096,
      temperature: 0.2,
      timeoutMs: 55000,
    });
    const parsed = extractJsonObject(resp.content);
    if (parsed && parsed.format) {
      return parsed;
    }
  } catch (err) {
    console.warn('[format classifier fallback]', err.message);
  }

  // Deterministic heuristic fallback from analysis text
  const low = `${analysisText} ${userNotes}`.toLowerCase();
  if (/string|ip|flag wars|lazer ip|çizgi.*kes|halat|bağlı.*ip/i.test(low)) {
    return { format: 'string_wars', entityKind: 'country', referenceEntities: [], fighters: STRING_WARS_TRIOS[existingOutputsCount % STRING_WARS_TRIOS.length] };
  }
  if (/portal|rampa|ramp|teleport|pembe.*mavi|cyan.*magenta/i.test(low) && /inside|safe|ülke|bayrak|country/i.test(low)) {
    return { format: 'portal_elimination', entityKind: 'country', referenceEntities: [], fighters: [] };
  }
  if (/last one inside|inside.*safe|eliminated|dönen.*boşluk|halka.*bayrak|son kalan/i.test(low)) {
    return { format: 'ring_elimination', entityKind: 'country', referenceEntities: [], fighters: [] };
  }
  if (/kalp|heart|silah|weapon|grenade|bomba|tüfek|shotgun|pompalı|shooter|düello/i.test(low) && /ülke|bayrak|takım|country|ball|vs/i.test(low)) {
    return { format: 'weapon_duel', entityKind: 'country', referenceEntities: [], fighters: CURATED_COUNTRY_MATCHUPS[existingOutputsCount % CURATED_COUNTRY_MATCHUPS.length] };
  }
  if (/çoğal|multiplier|bouncing ball|altıgen|hexagon|neon top|fizik simülasyon/i.test(low)) {
    return { format: 'physics_multiplier', entityKind: 'country', referenceEntities: [], fighters: [] };
  }
  return { format: 'narrated_story', entityKind: 'country', referenceEntities: [], fighters: [] };
}

function extractPythonCode(text) {
  const m = /```(?:python|py)?\s*\n([\s\S]*?)```/i.exec(text);
  if (m && m[1]) return m[1].trim();
  return text.trim();
}

async function runCustomSimulationFromReference(apiKey, { job, frames, analysisText, classified, workDir, outputPath, onProgress }) {
  const flagsPackPath = path.join(DATA_DIR, 'world-flags-pack.json');
  const scriptOutPath = path.join(workDir, 'custom_sim.py');
  const specPath = path.join(workDir, 'custom_spec.json');
  fs.writeFileSync(
    specPath,
    JSON.stringify({
      output_mp4: outputPath,
      work_dir: path.join(workDir, 'render'),
      flags_pack: flagsPackPath,
      seed: Date.now() % 100000,
    })
  );

  const basePrompt = `Sen uzman bir 60 FPS Python (Pillow + NumPy + FFmpeg) viral kısa video animasyon geliştiricisisin.
Kullanıcının yüklediği referans videonun karelerine ve analizine %100 SADIK (aynı görsel konsept, aynı arena/ekran düzeni, aynı renk atmosferi, aynı oyun/fizik mekaniği ve ritmi) ama BİREBİR KOPYA OLMAYAN (farklı ülkeler/renkler/düzenlemeler) tek dosya, bağımsız bir Python scripti yaz.

REFERANS ANALİZİ:
${analysisText.slice(0, 1800)}

GÖRSEL PLAN:
${classified.visualBlueprint || ''}
KULLANICI NOTU: ${job.user_notes || 'Yok'}
HARİÇ TUTULACAK ÜLKELER/TAKIMLAR (kopya olmasın): ${(classified.referenceEntities || []).join(', ') || 'Yok'}

TEKNİK KURALLAR (ZORUNLU):
- Script \`sys.argv[1]\` olarak JSON spec dosyasını alır: \`{"output_mp4": "...", "work_dir": "...", "flags_pack": "...", "seed": 1234}\`.
- 1080x1920, 60 FPS, 32-44 saniye (1920-2640 kare) RGB video üret; kareleri doğrudan \`subprocess.Popen([FFMPEG_BIN, "-y", "-f", "rawvideo", "-pix_fmt", "rgb24", "-s", "1080x1920", "-r", "60", "-i", "-", "-c:v", "libx264", "-preset", "veryfast", "-crf", "18", "-pix_fmt", "yuv420p", video_only], stdin=subprocess.PIPE, stderr=subprocess.DEVNULL)\` borusuna yaz (ASLA stderr=subprocess.PIPE koyma, kilitlenir!).
- FFMPEG yolu: \`FFMPEG_BIN = r"C:\\ffmpeg\\bin\\ffmpeg.exe" if os.path.exists(r"C:\\ffmpeg\\bin\\ffmpeg.exe") else "ffmpeg"\`.
- SADECE Python stdlib + \`numpy\` + \`PIL\` (Image, ImageDraw, ImageFont) kullan. \`scipy\`, \`cv2\`, \`pygame\`, \`matplotlib\` KULLANMA!
- Eğer bayrak gerekiyorsa \`spec["flags_pack"]\` JSON listesinden (\`[{"code","name","imagePath","primaryRgb"}]\`) gerçek bayrak PNG'lerini yükle; ülke isimlerinin başına ASLA "Flag" yazma.
- NumPy ile 48 kHz stereo WAV ses efekti sentezle (çarpışma/puan/elendi/final sesleri, \`wave\` modülüyle kaydet) ve FFmpeg ile \`-af loudnorm=I=-14:TP=-1.5:LRA=11\` uygulayıp \`spec["output_mp4"]\` olarak birleştir.
- Her 120 karede bir \`print(f"PROGRESS {pct}", flush=True)\` yaz.
- Sadece \`\`\`python ... \`\`\` bloğu içinde tam, çalışır Python kodu döndür.`;

  let messages = [
    {
      role: 'user',
      content: [
        { type: 'text', text: basePrompt },
        ...frames.slice(0, 4).map((f) => ({ type: 'image_url', image_url: { url: f.dataUrl } })),
      ],
    },
  ];

  let lastErr = null;
  for (let attempt = 1; attempt <= 3; attempt++) {
    const models = attempt === 1 ? getHealthyVisionModels() : getHealthyTextModels();
    const resp = await callNvidiaChat(apiKey, models, messages, {
      maxTokens: 6144,
      temperature: 0.35,
      timeoutMs: 90000,
    });
    const code = extractPythonCode(resp.content);
    if (!code || code.length < 200) {
      lastErr = new Error('AI geçerli Python simülasyon kodu üretmedi.');
      continue;
    }
    fs.writeFileSync(scriptOutPath, code, 'utf8');
    try {
      await runPythonScriptWithProgress(path.relative(ROOT_DIR, scriptOutPath), specPath, onProgress);
      if (fs.existsSync(outputPath) && fs.statSync(outputPath).size > 20000) {
        return true;
      }
      lastErr = new Error('Özel simülasyon çıktı MP4 üretmedi.');
    } catch (err) {
      lastErr = err;
      messages = [
        { role: 'user', content: `Aşağıdaki Python scripti çalışırken şu hatayı verdi:\n${err.message}\n\nMevcut kod:\n\`\`\`python\n${code}\n\`\`\`\n\nHatayı düzelt ve çalışan TAM Python kodunu sadece \`\`\`python ... \`\`\` bloğunda döndür.` },
      ];
    }
  }
  throw lastErr || new Error('Özel referans simülasyonu üretilemedi.');
}

function runPythonRenderer(specPath, onSceneProgress) {
  return new Promise((resolve, reject) => {
    const scriptPath = path.join(ROOT_DIR, 'scripts', 'render_video.py');
    const proc = spawn(PYTHON_BIN, [scriptPath, specPath], {
      cwd: ROOT_DIR,
      stdio: ['ignore', 'pipe', 'pipe'],
      windowsHide: true,
    });

    let stderrBuf = '';
    let stdoutLineBuf = '';

    proc.stdout.on('data', (chunk) => {
      stdoutLineBuf += chunk.toString('utf8');
      const lines = stdoutLineBuf.split(/\r?\n/);
      stdoutLineBuf = lines.pop();
      for (const line of lines) {
        const m = /^RENDERED_SCENE\s+(\d+)\/(\d+)/.exec(line.trim());
        if (m && onSceneProgress) {
          onSceneProgress(Number(m[1]), Number(m[2]));
        }
      }
    });

    proc.stderr.on('data', (chunk) => {
      stderrBuf += chunk.toString('utf8');
      if (stderrBuf.length > 4000) stderrBuf = stderrBuf.slice(-4000);
    });

    proc.on('error', reject);
    proc.on('exit', (code) => {
      if (code === 0) {
        resolve();
      } else {
        reject(new Error(`Video render hatası (kod ${code}): ${stderrBuf.slice(-400)}`));
      }
    });
  });
}

export async function runAutoProduction(jobId) {
  if (runningJobs.has(jobId)) {
    throw new Error('Bu video zaten şu anda üretiliyor.');
  }

  const apiKey = getNvidiaApiKey();
  if (!apiKey) {
    throw new Error('NVIDIA API anahtarı ayarlı değil. Ayarlar bölümünden ekleyin.');
  }

  const job = getJobById(jobId);
  if (!job) {
    throw new Error('Proje bulunamadı.');
  }

  runningJobs.add(jobId);
  const workDir = path.join(DATA_DIR, 'work', `${jobId}_${Date.now()}`);
  fs.mkdirSync(workDir, { recursive: true });

  try {
    const refPath = path.join(UPLOADS_DIR, path.basename(job.stored_filename));
    if (!fs.existsSync(refPath)) {
      throw new Error('Referans video dosyası diskte bulunamadı.');
    }

    // 1. ANALYZING — Watch uploaded video via bradautomates/claude-video (scene-aware deduplicated frames + timestamps + transcript)
    pushStage(jobId, 'analyzing', 14, '👁️ claude-video skili ile sahne değişimleri ve kareler çıkarılıyor...');
    const meta = job.duration_sec ? { durationSec: job.duration_sec, width: job.width, height: job.height } : await probeVideo(refPath);

    let frames = [];
    let claudeTranscript = '';
    let watchEngineLabel = 'claude-video (scene-aware)';
    try {
      const watched = await watchVideoWithClaudeVideo(refPath, path.join(workDir, 'claude_watch'), {
        maxFrames: 8,
        detail: 'balanced',
        resolution: 512,
      });
      frames = watched.frames || [];
      claudeTranscript = watched.transcript || '';
    } catch (watchErr) {
      console.warn('[claude-video fallback]', watchErr.message);
      watchEngineLabel = 'ffmpeg-keyframes';
      const fallbackFrames = await extractKeyframes(refPath, path.join(workDir, 'frames'), meta.durationSec, 6);
      frames = fallbackFrames.map((f) => ({ timestamp: `${f.ts}s`, reason: 'uniform', dataUrl: f.dataUrl }));
    }

    pushStage(
      jobId,
      'analyzing',
      24,
      `👁️ claude-video + NVIDIA Vision AI ile ${frames.length} zaman damgalı sahne izleniyor...`
    );

    const revisionText = (job.notes || [])
      .map((n) => `- [${n.author}]: ${n.message}`)
      .join('\n');
    const skillMemoryBlock = buildSkillMemoryPrompt(16);
    const frameTimeList = frames.map((f, idx) => `#${idx + 1} (t=${f.timestamp}, ${f.reason})`).join(', ');

    const analysisContentParts = [
      {
        type: 'text',
        text: `Sen üst düzey bir viral kısa video stratejistisin. Aşağıda kullanıcının yüklediği referans videodan claude-video skiliyle kronolojik olarak seçilmiş ${frames.length} sahne karesi var (${frameTimeList}).
Video süresi: ${meta.durationSec || 'bilinmiyor'} saniye. Çözünürlük: ${meta.width || '?'}x${meta.height || '?'}.
Kullanıcı başlığı: ${job.title}
Kullanıcı notları: ${job.user_notes || 'Yok'}
${claudeTranscript ? `Altyazı / Transkript:\n${claudeTranscript.slice(0, 1200)}` : ''}
${revisionText ? `Revize/ek notlar:\n${revisionText}` : ''}
${skillMemoryBlock}
Bu videoyu dikkatle izle ve TÜRKÇE olarak şunları zaman damgalarıyla (t=MM:SS) analiz et:
1. İlk 3 saniye kancası (Hook) nasıl çalışıyor?
2. Görsel dil, renk paleti, kadraj, tempo ve varsa bayrak/arma/karakter öğeleri neler?
3. İzleyiciyi sonuna kadar tutan psikolojik tetikleyici (retention mantığı) nedir?
4. Aynı viral formülü birebir kopyalamadan, %100 özgün bir konuda nasıl yeniden kurgulayabiliriz?`,
      },
      ...frames.map((f) => ({
        type: 'image_url',
        image_url: { url: f.dataUrl },
      })),
    ];

    const analysisResp = await callNvidiaChat(
      apiKey,
      getHealthyVisionModels(),
      [{ role: 'user', content: analysisContentParts }],
      { maxTokens: 4096, temperature: 0.6, timeoutMs: 75000 }
    );

    // Self-improvement step: evolve claude-video Playbook with new lessons learned from watching this video!
    const learnedLessons = await evolveSkillFromWatchedVideo(apiKey, {
      jobId,
      title: job.title,
      analysisMarkdown: analysisResp.content,
      userNotes: job.user_notes || '',
    }).catch(() => []);

    const learnedSection =
      learnedLessons.length > 0
        ? `\n\n### 🧠 claude-video Skilinin Bu Videodan Öğrendikleri\n${learnedLessons.map((l) => `- **[${l.category}]** ${l.rule_text}`).join('\n')}`
        : '';

    const analysisMarkdown = `${analysisResp.content}${learnedSection}\n\n---\n*İzleme motoru: \`${watchEngineLabel}\` • Analiz modeli: \`${analysisResp.model}\`*`;
    const afterAnalysis = updateJobContent(jobId, { analysisMarkdown });
    if (afterAnalysis) broadcastEvent('job:updated', afterAnalysis);

    if (learnedLessons.length > 0) {
      pushStage(
        jobId,
        'analyzing',
        34,
        `🧠 claude-video skili bu videodan ${learnedLessons.length} yeni kural öğrenip Playbook'u güncelledi!`
      );
    }

    // 1b. Classify the EXACT visual format of the uploaded reference video so our output truly matches its style & mechanic!
    const existingCount = (job.outputs || []).length;
    const classified = await classifyReferenceFormat(
      apiKey,
      frames,
      analysisResp.content,
      job.user_notes || '',
      revisionText,
      existingCount
    );

    const fmt = classified?.format || 'narrated_story';
    const entityKind = classified?.entityKind === 'team' ? 'team' : 'country';

    if (['string_wars', 'ring_elimination', 'portal_elimination', 'weapon_duel', 'physics_multiplier', 'custom_simulation'].includes(fmt)) {
      const outputId = generateId('out');
      const storedFilename = `${outputId}.mp4`;
      const outputPath = path.join(OUTPUTS_DIR, storedFilename);
      const specPath = path.join(workDir, 'viral_spec.json');
      let safeTitle = classified.title || `${job.title} — Özgün Viral`;
      let outNotes = '';
      let scriptMd = '';
      let scriptRel = 'scripts/viral_formats.py';
      let customDone = false;

      if (fmt === 'custom_simulation') {
        safeTitle = `${classified.title || job.title} — Referans Tarzı Simülasyon (60FPS)`;
        outNotes = `Referans videonun görsel düzenine ve mekaniğine %100 sadık, özgün dinamik 1080×1920 60 FPS üretim.`;
        scriptMd = `# ${safeTitle}\n- **Tespit Edilen Format:** Özel Referans Simülasyonu\n- **Görsel Plan:** ${classified.visualBlueprint || 'Referans video düzeni ve kuralları temel alınarak özgün varyasyon'}\n- **Hariç Tutulan Referans Öğeleri:** ${(classified.referenceEntities || []).join(', ') || 'Yok'}`;
        const afterScript = updateJobContent(jobId, { scriptMarkdown: scriptMd });
        if (afterScript) broadcastEvent('job:updated', afterScript);
        pushStage(jobId, 'producing', 48, `🎨 Referans videoya özel 60 FPS simülasyon motoru sentezleniyor...`);
        let lastPct = 48;
        await runCustomSimulationFromReference(apiKey, {
          job,
          frames,
          analysisText: analysisResp.content,
          classified,
          workDir,
          outputPath,
          onProgress: (rp) => {
            const mapped = Math.min(95, Math.max(54, Math.round(52 + rp * 0.43)));
            if (mapped - lastPct >= 8) {
              lastPct = mapped;
              pushStage(jobId, rp >= 90 ? 'editing' : 'producing', mapped, `${safeTitle} 60 FPS render ediliyor (%${rp})...`);
            }
          },
        });
        customDone = true;
      } else if (fmt === 'string_wars') {
        const pickedNames = pickFreshFighters(
          classified.fighters,
          classified.referenceEntities,
          STRING_WARS_TRIOS,
          3,
          existingCount
        );
        pushStage(jobId, 'scripting', 42, `🎯 'FLAG WARS (İp Kesme)' formatı algılandı! Referanstan farklı bayraklar hazırlanıyor: ${pickedNames.join(', ')}...`);
        const embs = (await Promise.all(pickedNames.map((n) => recognizeOrResearchEmblem(n, entityKind)))).filter(Boolean);
        while (embs.length < 3) {
          const fb = await recognizeOrResearchEmblem(STRING_WARS_TRIOS[0][embs.length], 'country');
          if (fb) embs.push(fb);
          else break;
        }
        safeTitle = `${embs.map((e) => e.display_name).join(' vs ')} — İp Savaşı (60FPS)`;
        outNotes = `Referansla aynı 'Flag Wars (İp Kesme)' kurgusunda, farklı ülkeler/takımlarla 1080×1920 60 FPS üretim.`;
        scriptMd = `# ${safeTitle}\n- **Tespit Edilen Format:** Flag Wars (İp Kesme Savaşı)\n- **Yarışmacılar:** ${embs.map((e) => e.display_name).join(' • ')}\n- **Referanstan Hariç Tutulanlar:** ${(classified.referenceEntities || []).join(', ') || 'Referans ülkeleri'}\n- **Mekanik:** Her duvar sekmesinde yeni lazer ipi bağlanır, rakiplerin iplerinden geçerek ipleri kesip sıfırlayan kazanır.`;
        fs.writeFileSync(
          specPath,
          JSON.stringify({
            format: 'string_wars',
            seed: Date.now() % 100000,
            work_dir: path.join(workDir, 'render'),
            output_mp4: outputPath,
            sfx_dir: path.join(DATA_DIR, 'sfx_cache'),
            fighters: embs.map((e) => ({
              name: e.display_name,
              kind: e.kind,
              imagePath: e.localPath,
              primaryRgb: e.primaryRgb,
            })),
          })
        );
      } else if (fmt === 'ring_elimination' || fmt === 'portal_elimination') {
        const flagsPack = loadWorldFlagsPack();
        const label = fmt === 'ring_elimination' ? 'Dönen Halka Eleme' : 'Portal & Rampa Eleme';
        pushStage(jobId, 'scripting', 42, `🎯 '${label} (Son Kalan Elenir)' formatı algılandı! ${flagsPack.length} gerçek ülke bayrağı yükleniyor...`);
        const epNum = 10 + existingCount + (Date.now() % 70);
        safeTitle = `Son Kalan Elenir #${epNum} — ${label} (60FPS)`;
        outNotes = `Referansla aynı '${label}' kurgusunda ${flagsPack.length} gerçek gözlü ülke bayrağıyla 1080×1920 60 FPS üretim.`;
        scriptMd = `# ${safeTitle}\n- **Tespit Edilen Format:** ${label} (Last One Inside Is Out)\n- **Ülke Sayısı:** ${flagsPack.length} gerçek bayrak (gözlü countryball)\n- **Mekanik:** ${fmt === 'ring_elimination' ? 'Dönen çember boşluğundan kaçan kurtulur, son 8 canlı takip listesiyle en son içeride kalan elenir.' : 'Eğimli rampalar, ışıklı çiviler ve mavi/pembe teleport portalları arasında yeşil SAFE kapısından kaçan kurtulur, en son kalan elenir.'}`;
        fs.writeFileSync(
          specPath,
          JSON.stringify({
            format: fmt,
            episode_num: epNum,
            seed: Date.now() % 100000,
            work_dir: path.join(workDir, 'render'),
            output_mp4: outputPath,
            flags: flagsPack,
          })
        );
      } else if (fmt === 'weapon_duel') {
        const pool = entityKind === 'team' ? CURATED_TEAM_MATCHUPS : CURATED_COUNTRY_MATCHUPS;
        const picked = pickFreshFighters(
          classified.fighters,
          classified.referenceEntities,
          pool,
          2,
          existingCount
        );
        pushStage(jobId, 'scripting', 42, `🎯 'Silahlı Countryball Düello' formatı algılandı! Referanstan farklı rakipler hazırlanıyor: ${picked[0]} VS ${picked[1]}...`);
        const [embA, embB] = await Promise.all([
          recognizeOrResearchEmblem(picked[0], entityKind),
          recognizeOrResearchEmblem(picked[1], entityKind),
        ]);
        if (embA && embB) {
          safeTitle = `${embA.display_name} VS ${embB.display_name} — Silahlı Düello (60FPS)`;
          outNotes = `Referansla aynı silah toplamalı, gözlü countryball, kalp barlı ve boya sıçramalı 1080×1920 60 FPS düello.`;
          scriptMd = `# ${safeTitle}\n- **Tespit Edilen Format:** Silah Toplamalı Countryball Düello\n- **Rakipler:** ${embA.display_name} VS ${embB.display_name}\n- **Referanstan Hariç Tutulanlar:** ${(classified.referenceEntities || []).join(', ') || 'Referans ülkeleri'}\n- **Mekanik:** Arenada çıkan tüfek (AK), pompalı (SG), el bombası, bıçak ve can (+♥) simgelerini toplayarak kalp barlarını bitiren kazanır.`;
          fs.writeFileSync(
            specPath,
            JSON.stringify({
              format: 'weapon_duel',
              seed: Date.now() % 100000,
              work_dir: path.join(workDir, 'render'),
              output_mp4: outputPath,
              sfx_dir: path.join(DATA_DIR, 'sfx_cache'),
              fighterA: { name: embA.display_name, kind: embA.kind, imagePath: embA.localPath, primaryRgb: embA.primaryRgb },
              fighterB: { name: embB.display_name, kind: embB.kind, imagePath: embB.localPath, primaryRgb: embB.primaryRgb },
            })
          );
        }
      } else if (fmt === 'physics_multiplier') {
        scriptRel = 'scripts/physics_factory.py';
        const arch = classified.physicsArchetype || 'ring_escape';
        const shapes = ['hexagon', 'circle', 'octagon', 'pentagon', 'diamond'];
        const palettes = ['Cyberpunk Tokyo', 'Crimson Synthwave', 'Arctic Aurora', 'Solar Flare', 'Emerald Matrix'];
        safeTitle = `${classified.title || 'Neon Fizik Çoğaltıcı'} (60FPS)`;
        outNotes = `Referansla aynı tatmin edici fizik çoğalma & patlama mantığında 1080×1920 60 FPS üretim.`;
        scriptMd = `# ${safeTitle}\n- **Tespit Edilen Format:** Fizik Çoğaltıcı (${arch})\n- **Mekanik:** Üstel top çoğalması, senkronize pentatonik ASMR sesler ve %100 dolulukta parçalanma finali.`;
        fs.writeFileSync(
          specPath,
          JSON.stringify({
            seed: Date.now() % 100000,
            archetype: arch,
            arena_shape: shapes[existingCount % shapes.length],
            palette_name: palettes[existingCount % palettes.length],
            scale_name: 'C Pentatonic',
            hud_title: 'NEON REACTOR',
            work_dir: path.join(workDir, 'render'),
            output_mp4: outputPath,
            sfx_dir: path.join(DATA_DIR, 'sfx_cache'),
          })
        );
      }

      if (customDone || fs.existsSync(specPath)) {
        if (!customDone) {
          const afterScript = updateJobContent(jobId, { scriptMarkdown: scriptMd });
          if (afterScript) broadcastEvent('job:updated', afterScript);
          pushStage(jobId, 'producing', 52, `60 FPS 1080×1920 '${safeTitle}' üretiliyor...`);

          let lastPct = 52;
          await runPythonScriptWithProgress(scriptRel, specPath, (rp) => {
            const mapped = Math.min(95, Math.max(54, Math.round(52 + rp * 0.43)));
            if (mapped - lastPct >= 8) {
              lastPct = mapped;
              pushStage(
                jobId,
                rp >= 90 ? 'editing' : 'producing',
                mapped,
                rp >= 90 ? `${safeTitle} ses mastering (-14 LUFS) yapılıyor...` : `${safeTitle} 60 FPS render ediliyor (%${rp})...`
              );
            }
          });
        }

        const outStat = fs.statSync(outputPath);
        const outMeta = await probeVideo(outputPath);
        const outThumb = await generateThumbnail(outputPath, `${outputId}.jpg`);
        const slug = safeTitle.replace(/[^a-zA-Z0-9ğüşıöçĞÜŞİÖÇ _-]+/g, '').trim().replace(/\s+/g, '_') || outputId;
        addJobOutput({
          id: outputId,
          jobId,
          title: safeTitle,
          storedFilename,
          originalFilename: `${slug}.mp4`,
          fileSize: outStat.size,
          mimeType: 'video/mp4',
          ...outMeta,
          thumbFilename: outThumb,
          notes: outNotes,
        });
        pushStage(jobId, 'completed', 100, `Referans tarzına birebir uyumlu özgün video hazır: ${safeTitle}`);
        return;
      }
    }

    // 2. SCRIPTING — Generate original viral storyboard JSON (ONLY for narrated/story videos)
    pushStage(jobId, 'scripting', 40, 'Aynı viral mantıkta %100 özgün konsept ve sahne senaryosu yazılıyor...');

    const canvas = resolveCanvasFormat(job);
    const scriptPrompt = `Sen viral Reels/Shorts/TikTok ve YouTube video yönetmenisin.
Aşağıdaki referans video analizine dayanarak, AYNI viral psikolojik mantıkta ama %100 ÖZGÜN ve izlenme potansiyeli çok yüksek YENİ bir kısa video senaryosu üret.

REFERANS ANALİZİ:
${analysisResp.content}

KULLANICI İSTEKLERİ:
- Proje adı: ${job.title}
- Hedef format: ${canvas.label}
- Özel notlar: ${job.user_notes || 'Yok'}
${revisionText ? `- Revize notları:\n${revisionText}` : ''}
${skillMemoryBlock}

KURALLAR:
- Kullanıcı özellikle İngilizce istemedikçe seslendirme ("narration") ve ekran yazısı ("caption") kesinlikle doğal, akıcı, vurucu TÜRKÇE olsun.
- Tam 6 sahne oluştur (toplam ~20-30 saniye hızlı viral tempo).
- Sahne 1 çok güçlü bir merak kancası (hook) olsun.
- Sahne 6 güçlü bir kapanış / paylaşım veya yorum tetikleyici (twist / CTA) olsun.
- "caption" her sahnede ekranda büyük puntoyla gözükecek kısa vurucu metin olsun (en fazla 6-8 kelime).
- "imagePrompt" her sahne için İNGİLİZCE, sinematik, görsel metin/harf içermeyen ("no text, no watermark"), tek bir tutarlı görsel tarza sahip detaylı AI görsel üretim promptu olsun.
- "searchKeywords" her sahne için Openverse görsel aramasında kullanılabilecek 2-4 kelimelik sade İNGİLİZCE anahtar kelimeler olsun (örn. "neon city night", "clock gear macro").
- "sfxPrompt" her sahnenin girişinde çalacak kısa sinematik ses efekti açıklaması olsun (İNGİLİZCE, örn. "deep cinematic impact hit", "fast air whoosh transition", "subtle ui pop", "dramatic bass swell").
- "bgmQuery" tüm videonun altında çok kısık çalacak ambient/enstrümantal müzik araması olsun (İNGİLİZCE 2-3 kelime, örn. "dark ambient synth", "cinematic tension pulse").
- "motion" şunlardan biri olsun: "zoom_in", "zoom_out", "pan_left", "pan_right".

SADECE GEÇERLİ JSON DÖNDÜR (başka hiçbir açıklama ekleme):
{
  "videoTitle": "Vurucu kısa Türkçe video başlığı",
  "conceptSummary": "1-2 cümlelik özgün viral fikir özeti",
  "voiceLanguage": "tr",
  "voiceGender": "male",
  "bgmQuery": "cinematic ambient pulse",
  "visualStyleGuide": "consistent cinematic lighting and art style in English",
  "scenes": [
    {
      "narration": "Kısa, akıcı, enerjik konuşma cümlesi.",
      "caption": "KISA VURUCU EKRAN YAZISI",
      "imagePrompt": "Detailed cinematic English visual prompt without any text or letters",
      "searchKeywords": "dark neon street",
      "sfxPrompt": "deep cinematic impact hit",
      "motion": "zoom_in"
    }
  ]
}`;

    const scriptResp = await callNvidiaChat(
      apiKey,
      getHealthyTextModels(),
      [{ role: 'user', content: scriptPrompt }],
      { maxTokens: 6144, temperature: 0.7, timeoutMs: 75000 }
    );

    const plan = extractJsonObject(scriptResp.content);
    if (!Array.isArray(plan.scenes) || plan.scenes.length === 0) {
      throw new Error('Senaryo sahneleri oluşturulamadı.');
    }
    plan.scenes = plan.scenes.slice(0, 8);

    const scriptMarkdown = `${formatScriptMarkdown(plan)}\n*Senaryo modeli: \`${scriptResp.model}\`*`;
    const afterScript = updateJobContent(jobId, { scriptMarkdown });
    if (afterScript) broadcastEvent('job:updated', afterScript);

    // 3. PRODUCING — Generate scene visuals via NVIDIA FLUX, falling back cleanly to Openverse CC images
    const sceneCount = plan.scenes.length;
    const stylePrefix = plan.visualStyleGuide ? `${plan.visualStyleGuide}, ` : 'cinematic lighting, high contrast, ultra detailed, ';
    const ovAspect = canvas.width < canvas.height ? 'tall' : canvas.width > canvas.height ? 'wide' : 'square';
    let fluxSuccessCount = 0;
    let openverseImgCount = 0;
    let fluxAvailable = true;

    for (let i = 0; i < sceneCount; i++) {
      const pct = Math.round(52 + ((i + 1) / sceneCount) * 22);
      const imgPath = path.join(workDir, `scene_img_${i}.jpg`);
      let gotImage = false;

      if (fluxAvailable) {
        pushStage(
          jobId,
          'producing',
          pct,
          `Sahne ${i + 1}/${sceneCount} görseli NVIDIA FLUX ile üretiliyor...`
        );
        const fullPrompt = `${stylePrefix}${plan.scenes[i].imagePrompt}, no text, no letters, no watermark, 8k photorealistic`;
        const ok = await generateFluxImage(apiKey, fullPrompt, canvas.fluxW, canvas.fluxH, imgPath);
        if (ok) {
          gotImage = true;
          fluxSuccessCount += 1;
        } else if (i === 0) {
          fluxAvailable = false;
          pushStage(
            jobId,
            'producing',
            Math.max(pct, 58),
            'FLUX kuyruğu yoğun — Openverse CC görsel API ile sahne görselleri alınıyor...'
          );
        }
      }

      if (!gotImage) {
        const kw = plan.scenes[i].searchKeywords || plan.scenes[i].imagePrompt?.split(',').slice(0, 2).join(' ') || 'cinematic abstract';
        try {
          const ov = await searchOpenverseImages(kw, { pageSize: 5, aspectRatio: ovAspect });
          const candidates = (ov.results || []).filter((r) => r.url || r.thumbnail);
          for (const cand of candidates.slice(0, 3)) {
            const downloaded = await downloadOpenverseAsset(cand.url || cand.thumbnail, imgPath, 12000);
            if (downloaded) {
              gotImage = true;
              openverseImgCount += 1;
              break;
            }
          }
        } catch {
          // Fall back to procedural canvas in renderer
        }
      }

      plan.scenes[i].imagePath = gotImage ? imgPath : null;
    }

    // Fetch subtle CC0 Freesound background music/ambient bed from Openverse Audio API
    let bgmPath = null;
    try {
      pushStage(jobId, 'editing', 76, 'Openverse (Freesound • CC0) telifsiz ses ve sfxwright efektleri hazırlanıyor...');
      const bgmQuery = plan.bgmQuery || 'ambient loop';
      const ovAud = await searchOpenverseAudio(bgmQuery, { pageSize: 6, source: 'freesound', license: 'cc0' });
      for (const track of (ovAud.results || []).slice(0, 3)) {
        if (!track.url) continue;
        const candidatePath = path.join(workDir, 'bgm_track.audio');
        const ok = await downloadOpenverseAsset(track.url, candidatePath, 15000);
        if (ok) {
          bgmPath = candidatePath;
          break;
        }
      }
    } catch {
      bgmPath = null;
    }

    // 4. EDITING — Neural TTS Voiceover + earshot/sfxwright SFX + Openverse BGM + Ken Burns + Captions + -14 LUFS Mastering
    pushStage(
      jobId,
      'editing',
      79,
      `Görseller hazır (FLUX: ${fluxSuccessCount}, Openverse: ${openverseImgCount}). Seslendirme, earshot SFX ve kurgu birleştiriliyor...`
    );

    const voice =
      plan.voiceLanguage === 'en'
        ? plan.voiceGender === 'female'
          ? 'en-US-AvaNeural'
          : 'en-US-AndrewNeural'
        : plan.voiceGender === 'female'
          ? 'tr-TR-EmelNeural'
          : 'tr-TR-AhmetNeural';

    const outputId = generateId('out');
    const storedFilename = `${outputId}.mp4`;
    const outputPath = path.join(OUTPUTS_DIR, storedFilename);
    const specPath = path.join(workDir, 'render_spec.json');

    fs.writeFileSync(
      specPath,
      JSON.stringify(
        {
          workDir: path.join(workDir, 'render'),
          outputPath,
          width: canvas.width,
          height: canvas.height,
          fps: 30,
          voice,
          bgmPath,
          scenes: plan.scenes,
        },
        null,
        2
      )
    );

    await runPythonRenderer(specPath, (doneScenes, totalScenes) => {
      const pct = Math.round(80 + (doneScenes / Math.max(1, totalScenes)) * 15);
      pushStage(jobId, 'editing', pct, `Sahne ${doneScenes}/${totalScenes} seslendirme ve kurgusu tamamlandı...`);
    });

    if (!fs.existsSync(outputPath) || fs.statSync(outputPath).size < 1000) {
      throw new Error('Çıktı video dosyası oluşturulamadı.');
    }

    pushStage(jobId, 'editing', 97, 'Video son ses mastering ve kapak görseli hazırlanıyor...');

    const outStat = fs.statSync(outputPath);
    const outMeta = await probeVideo(outputPath);
    const outThumb = await generateThumbnail(outputPath, `${outputId}.jpg`);
    const safeTitle = (plan.videoTitle || `${job.title} — Viral Versiyon`).slice(0, 140);
    const downloadSlug = safeTitle.replace(/[^a-zA-Z0-9ğüşıöçĞÜŞİÖÇ _-]+/g, '').trim().replace(/\s+/g, '_') || outputId;

    addJobOutput({
      id: outputId,
      jobId,
      title: safeTitle,
      storedFilename,
      originalFilename: `${downloadSlug}.mp4`,
      fileSize: outStat.size,
      mimeType: 'video/mp4',
      ...outMeta,
      thumbFilename: outThumb,
      notes: plan.conceptSummary || 'NVIDIA AI ile üretilmiş özgün viral video.',
    });

    pushStage(jobId, 'completed', 100, `Özgün viral video hazır: ${safeTitle}`);
  } catch (err) {
    console.error('[pipeline error]', jobId, err);
    pushStage(jobId, 'failed', undefined, `Üretim hatası: ${err.message}`);
    setTimeout(() => {
      inspectAndHealJob(jobId, err.message).catch((e) => console.error('[self-heal trigger err]', e));
    }, 1500);
  } finally {
    runningJobs.delete(jobId);
    try {
      fs.rmSync(workDir, { recursive: true, force: true });
    } catch {
      // ignore temp cleanup errors
    }
  }
}

registerProductionHooks({ runJob: runAutoProduction, isRunning: isJobRunning });

export async function runWatchAndLearnOnly(jobId) {
  if (runningJobs.has(jobId)) {
    throw new Error('Bu video zaten şu anda işleniyor.');
  }
  const apiKey = getNvidiaApiKey();
  if (!apiKey) throw new Error('NVIDIA API anahtarı tanımlı değil.');
  const job = getJobById(jobId);
  if (!job) throw new Error('Proje bulunamadı.');
  const refPath = path.join(UPLOADS_DIR, path.basename(job.stored_filename));
  if (!fs.existsSync(refPath)) throw new Error('Referans video dosyası bulunamadı.');

  runningJobs.add(jobId);
  const workDir = path.join(DATA_DIR, 'work', `watch_${jobId}_${Date.now()}`);
  fs.mkdirSync(workDir, { recursive: true });
  try {
    pushStage(jobId, 'analyzing', 20, '👁️ claude-video skili ile video kareleri çıkarılıyor...');
    const watched = await watchVideoWithClaudeVideo(refPath, workDir, { maxFrames: 8, detail: 'balanced', resolution: 512 });
    const frames = watched.frames || [];
    pushStage(jobId, 'analyzing', 55, `👁️ claude-video + Vision AI ${frames.length} sahneyi izleyip ders çıkarıyor...`);
    const skillMemoryBlock = buildSkillMemoryPrompt(16);
    const frameTimeList = frames.map((f, i) => `#${i + 1} (t=${f.timestamp})`).join(', ');
    const resp = await callNvidiaChat(
      apiKey,
      getHealthyVisionModels(),
      [
        {
          role: 'user',
          content: [
            {
              type: 'text',
              text: `claude-video skiliyle seçilmiş ${frames.length} kareyi (${frameTimeList}) izle ve Türkçe olarak viral kanca, tempo, görsel tarz ve retention analizini çıkar.\n${skillMemoryBlock}`,
            },
            ...frames.map((f) => ({ type: 'image_url', image_url: { url: f.dataUrl } })),
          ],
        },
      ],
      { maxTokens: 4096, temperature: 0.5, timeoutMs: 75000 }
    );
    const learned = await evolveSkillFromWatchedVideo(apiKey, {
      jobId,
      title: job.title,
      analysisMarkdown: resp.content,
      userNotes: job.user_notes || '',
    });
    const learnedMd =
      learned.length > 0
        ? `\n\n### 🧠 claude-video Skilinin Bu Videodan Öğrendikleri\n${learned.map((l) => `- **[${l.category}]** ${l.rule_text}`).join('\n')}`
        : '';
    const updated = updateJobContent(jobId, {
      analysisMarkdown: `${resp.content}${learnedMd}\n\n---\n*claude-video izleme (${frames.length} sahne) • Model: \`${resp.model}\`*`,
    });
    if (updated) broadcastEvent('job:updated', updated);
    const prevStage = job.outputs && job.outputs.length > 0 ? 'completed' : 'uploaded';
    const prevProg = prevStage === 'completed' ? 100 : 35;
    pushStage(
      jobId,
      prevStage,
      prevProg,
      `👁️ claude-video izleme tamamlandı — ${learned.length} yeni kural Playbook'a eklendi!`
    );
    return { framesCount: frames.length, learned };
  } finally {
    runningJobs.delete(jobId);
    try {
      fs.rmSync(workDir, { recursive: true, force: true });
    } catch {
      // ignore
    }
  }
}
