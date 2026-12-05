import fs from 'node:fs';
import path from 'node:path';
import { execFile } from 'node:child_process';
import { promisify } from 'node:util';
import {
  ROOT_DIR,
  PYTHON_BIN,
  listSkillLessons,
  addSkillLesson,
  markSkillLessonsApplied,
  deleteSkillLesson,
} from './db.mjs';
import { getHealthyTextModels, blacklistModel } from './self-heal.mjs';
import { broadcastEvent } from './sse.mjs';

const execFileAsync = promisify(execFile);

export const CLAUDE_VIDEO_SKILL_DIR = path.join(ROOT_DIR, '.agents', 'skills', 'claude-video');
export const CLAUDE_VIDEO_WATCH_SCRIPT = path.join(CLAUDE_VIDEO_SKILL_DIR, 'scripts', 'watch.py');
export const CLAUDE_VIDEO_PLAYBOOK_PATH = path.join(CLAUDE_VIDEO_SKILL_DIR, 'PLAYBOOK.md');

const SEED_LESSONS = [
  {
    category: 'user_preference',
    ruleText: 'Ülke ve takım isimleri yazılırken başlarına veya sonlarına Flag, Flag of, Bayrağı, FlagCDN gibi ekler yazılmaz — yalnızca saf isim yazılır.',
    evidence: 'Kullanıcı tercihi',
    source: 'user',
    confidence: 1.0,
  },
  {
    category: 'user_preference',
    ruleText: 'Openverse API üzerinden ses aranırken yalnızca Freesound kaynağı ve CC0 lisansı seçilir.',
    evidence: 'Kullanıcı tercihi',
    source: 'user',
    confidence: 1.0,
  },
  {
    category: 'hook',
    ruleText: 'İlk 2 saniyede koyu/siyah arka plan üzerinde yüksek kontrastlı tek bir odak nesnesi veya doğrudan VS rakip karşılaşması güçlü merak kancası oluşturur.',
    evidence: 'İzlenen viral referans videolar (1000149868, 1000149924)',
    source: 'claude-video',
    confidence: 0.92,
  },
  {
    category: 'retention',
    ruleText: 'Ekranda canlı yüzde/doluluk barı veya azalan can barı (HP) göstermek izleyiciyi final patlamasına/kazanana kadar tutar.',
    evidence: 'İzlenen viral referans videolar',
    source: 'claude-video',
    confidence: 0.92,
  },
  {
    category: 'audio',
    ruleText: 'Her çarpışma, geçiş ve patlama karesine senkronize sfxwright/ASMR ses efekti eklenip -14 LUFS mastering yapılır.',
    evidence: 'Viral video üretim standardı',
    source: 'claude-video',
    confidence: 0.9,
  },
  {
    category: 'pacing',
    ruleText: 'Video sonunda boş/hareketsiz saniye bırakılmaz; final zirvesinden hemen sonra temiz kısa kapanış yapılır.',
    evidence: 'Görsel kalite kontrolü (Neon Hex-Core)',
    source: 'claude-video',
    confidence: 0.9,
  },
];

export function ensureSkillInitialized() {
  const existing = listSkillLessons(5);
  if (existing.length === 0) {
    for (const item of SEED_LESSONS) {
      addSkillLesson(item);
    }
  }
  syncPlaybookMarkdown();
}

export function syncPlaybookMarkdown() {
  try {
    const lessons = listSkillLessons(100);
    const lines = [
      '# claude-video — Kendi Kendini Geliştiren Viral Video Playbook',
      '',
      `> Son güncelleme: ${new Date().toISOString()} • Toplam öğrenilmiş kural: **${lessons.length}**`,
      '> Bu dosya, `bradautomates/claude-video` ile izlenen her referans videodan ve kullanıcı notlarından sonra otomatik güncellenir.',
      '',
      '## Aktif Öğrenilmiş Kurallar',
      '',
    ];
    for (const l of lessons) {
      lines.push(
        `- **[${l.category}]** ${l.rule_text}${l.evidence ? ` *(Kaynak: ${l.evidence})*` : ''} [güven: ${Math.round(l.confidence * 100)}%, kullanım: ${l.times_applied}]`
      );
    }
    fs.mkdirSync(path.dirname(CLAUDE_VIDEO_PLAYBOOK_PATH), { recursive: true });
    fs.writeFileSync(CLAUDE_VIDEO_PLAYBOOK_PATH, lines.join('\n') + '\n', 'utf8');
  } catch {
    // ignore
  }
}

export function getSkillPlaybookState() {
  ensureSkillInitialized();
  const lessons = listSkillLessons(80);
  const byCategory = {};
  for (const l of lessons) {
    byCategory[l.category] = (byCategory[l.category] || 0) + 1;
  }
  return {
    installed: fs.existsSync(CLAUDE_VIDEO_WATCH_SCRIPT),
    sourceRepo: 'https://github.com/bradautomates/claude-video',
    skillPath: '.agents/skills/claude-video/SKILL.md',
    playbookPath: '.agents/skills/claude-video/PLAYBOOK.md',
    totalLessons: lessons.length,
    byCategory,
    lessons,
  };
}

export function buildSkillMemoryPrompt(limit = 16) {
  ensureSkillInitialized();
  const lessons = listSkillLessons(limit);
  if (lessons.length === 0) return '';
  markSkillLessonsApplied(lessons.map((l) => l.id));
  const bullets = lessons.map((l) => `- [${l.category}] ${l.rule_text}`).join('\n');
  return `\nÖĞRENİLMİŞ SKILL KURALLARI (claude-video Playbook — bunlara KESİNLİKLE uy):\n${bullets}\n`;
}

/**
 * Watches a video file using bradautomates/claude-video (watch.py --engine local),
 * extracting scene-aware deduplicated frames with exact source timestamps and transcript.
 */
export async function watchVideoWithClaudeVideo(
  videoPath,
  workDir,
  { maxFrames = 8, detail = 'balanced', resolution = 512 } = {}
) {
  if (!fs.existsSync(CLAUDE_VIDEO_WATCH_SCRIPT)) {
    throw new Error('claude-video watch.py bulunamadı.');
  }

  fs.mkdirSync(workDir, { recursive: true });
  const { stdout } = await execFileAsync(
    PYTHON_BIN,
    [
      CLAUDE_VIDEO_WATCH_SCRIPT,
      videoPath,
      '--engine',
      'local',
      '--detail',
      detail,
      '--max-frames',
      String(maxFrames),
      '--resolution',
      String(resolution),
      '--no-whisper',
      '--out-dir',
      workDir,
    ],
    {
      timeout: 45000,
      windowsHide: true,
      maxBuffer: 4 * 1024 * 1024,
    }
  );

  const report = stdout || '';
  const frames = [];
  // Match lines like: - `C:\...\frame_0001.jpg` (t=00:00, reason=scene)
  const frameRe = /^-\s+`([^`]+\.jpg)`\s+\(t=([0-9:]+)(?:,\s*reason=([^)]+))?\)/gm;
  let m;
  while ((m = frameRe.exec(report)) !== null) {
    const filePath = m[1];
    const timestamp = m[2];
    const reason = m[3] || 'scene';
    if (fs.existsSync(filePath) && fs.statSync(filePath).size > 200) {
      const b64 = fs.readFileSync(filePath).toString('base64');
      frames.push({
        filePath,
        timestamp,
        reason,
        dataUrl: `data:image/jpeg;base64,${b64}`,
      });
    }
  }

  let transcript = '';
  const trIdx = report.indexOf('## Transcript');
  if (trIdx !== -1) {
    const tail = report.slice(trIdx + '## Transcript'.length).split('\n---')[0].trim();
    if (tail && !/no captions available|fallback disabled/i.test(tail)) {
      transcript = tail;
    }
  }

  const durM = /\*\*Duration:\*\*\s*([^\r\n]+)/.exec(report);
  const resM = /\*\*Resolution:\*\*\s*([^\r\n]+)/.exec(report);

  return {
    report,
    durationLabel: durM ? durM[1].trim() : '',
    resolutionLabel: resM ? resM[1].trim() : '',
    frames,
    transcript,
  };
}

/**
 * Self-improvement step: distills 1-3 new reusable viral filmmaking lessons from a newly watched video
 * and persists them to SQLite + PLAYBOOK.md.
 */
export async function evolveSkillFromWatchedVideo(apiKey, { jobId, title, analysisMarkdown, userNotes = '' }) {
  ensureSkillInitialized();
  if (!apiKey || !analysisMarkdown) return [];

  const existingRules = listSkillLessons(25)
    .map((l) => `- [${l.category}] ${l.rule_text}`)
    .join('\n');

  const prompt = `Sen kendi kendini geliştiren bir viral video analiz ve üretim becerisisin (claude-video evolving skill).
Az önce "${title}" videosunu izledin ve aşağıdaki analizi çıkardın.
Bu videodan gelecekte daha viral videolar üretmek için **1 ila 2 adet SOMUT, GENELLENEBİLİR ve MEVCUT KURALLARI TEKRAR ETMEYEN** yeni kural öğren.

MEVCUT ÖĞRENİLMİŞ KURALLAR (AYNISINI YAZMA):
${existingRules}

YENİ İZLENEN VİDEO ANALİZİ:
${analysisMarkdown.slice(0, 1800)}
${userNotes ? `\nKULLANICI NOTU: ${userNotes}` : ''}

SADECE GEÇERLİ JSON DÖNDÜR:
{"lessons":[{"category":"hook|pacing|visual|audio|retention","rule":"Kısa, net, uygulanabilir tek cümlelik Türkçe kural"}]}`;

  const models = getHealthyTextModels();
  for (const model of models.slice(0, 3)) {
    const ac = new AbortController();
    const tm = setTimeout(() => ac.abort(), 35000);
    try {
      const res = await fetch('https://integrate.api.nvidia.com/v1/chat/completions', {
        method: 'POST',
        signal: ac.signal,
        headers: { Authorization: `Bearer ${apiKey}`, 'Content-Type': 'application/json' },
        body: JSON.stringify({
          model,
          messages: [{ role: 'user', content: prompt }],
          max_tokens: 4096,
          temperature: 0.4,
        }),
      });
      clearTimeout(tm);
      if (res.status === 404 || res.status === 403) {
        blacklistModel(model, `HTTP ${res.status}`);
        continue;
      }
      if (!res.ok) continue;
      const data = await res.json();
      const raw = (data.choices?.[0]?.message?.content || '').trim();
      const s = raw.indexOf('{');
      const e = raw.lastIndexOf('}');
      if (s === -1 || e <= s) continue;
      const parsed = JSON.parse(raw.slice(s, e + 1));
      const added = [];
      for (const item of (parsed.lessons || []).slice(0, 2)) {
        if (!item?.rule) continue;
        const cat = ['hook', 'pacing', 'visual', 'audio', 'retention'].includes(item.category)
          ? item.category
          : 'viral';
        const saved = addSkillLesson({
          jobId,
          category: cat,
          ruleText: item.rule,
          evidence: `İzlenen video: ${title}`,
          source: 'claude-video',
          confidence: 0.85,
        });
        if (saved) added.push(saved);
      }
      if (added.length > 0) {
        syncPlaybookMarkdown();
        broadcastEvent('skill:updated', getSkillPlaybookState());
      }
      return added;
    } catch {
      clearTimeout(tm);
    }
  }
  return [];
}

export function learnUserFeedbackRule(jobId, jobTitle, noteMessage) {
  ensureSkillInitialized();
  const clean = String(noteMessage || '').trim();
  if (clean.length < 8) return null;
  const saved = addSkillLesson({
    jobId,
    category: 'user_preference',
    ruleText: clean,
    evidence: `Kullanıcı revize notu (${jobTitle})`,
    source: 'user_feedback',
    confidence: 0.98,
  });
  if (saved) {
    syncPlaybookMarkdown();
    broadcastEvent('skill:updated', getSkillPlaybookState());
  }
  return saved;
}

export function teachSkillRule({ category = 'user_preference', ruleText, evidence = 'Panelden öğretildi' }) {
  ensureSkillInitialized();
  const saved = addSkillLesson({
    category,
    ruleText,
    evidence,
    source: 'user',
    confidence: 1.0,
  });
  if (saved) {
    syncPlaybookMarkdown();
    broadcastEvent('skill:updated', getSkillPlaybookState());
  }
  return saved;
}

export function removeSkillRule(id) {
  const ok = deleteSkillLesson(id);
  if (ok) {
    syncPlaybookMarkdown();
    broadcastEvent('skill:updated', getSkillPlaybookState());
  }
  return ok;
}

ensureSkillInitialized();
