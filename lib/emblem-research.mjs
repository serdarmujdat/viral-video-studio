import fs from 'node:fs';
import path from 'node:path';
import { execFile } from 'node:child_process';
import { promisify } from 'node:util';
import {
  ROOT_DIR,
  DATA_DIR,
  EMBLEMS_DIR,
  PYTHON_BIN,
  findEmblemBySlugOrAlias,
  upsertEmblem,
  listEmblems,
  getSetting,
} from './db.mjs';
import { getHealthyTextModels, blacklistModel } from './self-heal.mjs';

const execFileAsync = promisify(execFile);
const USER_AGENT = 'ViralVideoStudio/1.0 (+http://localhost:3456)';
const FLAGCDN_CODES_CACHE = path.join(DATA_DIR, 'flagcdn-codes.json');

// Quick Turkish & English country names -> ISO / FlagCDN code
const COUNTRY_MAP = {
  turkiye: ['tr', 'Türkiye'],
  turkey: ['tr', 'Türkiye'],
  brezilya: ['br', 'Brezilya'],
  brazil: ['br', 'Brezilya'],
  arjantin: ['ar', 'Arjantin'],
  argentina: ['ar', 'Arjantin'],
  almanya: ['de', 'Almanya'],
  germany: ['de', 'Almanya'],
  ispanya: ['es', 'İspanya'],
  spain: ['es', 'İspanya'],
  fransa: ['fr', 'Fransa'],
  france: ['fr', 'Fransa'],
  italya: ['it', 'İtalya'],
  italy: ['it', 'İtalya'],
  ingiltere: ['gb-eng', 'İngiltere'],
  england: ['gb-eng', 'İngiltere'],
  birlesik_krallik: ['gb', 'Birleşik Krallık'],
  uk: ['gb', 'Birleşik Krallık'],
  portekiz: ['pt', 'Portekiz'],
  portugal: ['pt', 'Portekiz'],
  hollanda: ['nl', 'Hollanda'],
  netherlands: ['nl', 'Hollanda'],
  belcika: ['be', 'Belçika'],
  belgium: ['be', 'Belçika'],
  japonya: ['jp', 'Japonya'],
  japan: ['jp', 'Japonya'],
  guney_kore: ['kr', 'Güney Kore'],
  south_korea: ['kr', 'Güney Kore'],
  korea: ['kr', 'Güney Kore'],
  abd: ['us', 'ABD'],
  amerika: ['us', 'ABD'],
  usa: ['us', 'ABD'],
  united_states: ['us', 'ABD'],
  meksika: ['mx', 'Meksika'],
  mexico: ['mx', 'Meksika'],
  kanada: ['ca', 'Kanada'],
  canada: ['ca', 'Kanada'],
  fas: ['ma', 'Fas'],
  morocco: ['ma', 'Fas'],
  hirvatistan: ['hr', 'Hırvatistan'],
  croatia: ['hr', 'Hırvatistan'],
  uruguay: ['uy', 'Uruguay'],
  kolombiya: ['co', 'Kolombiya'],
  colombia: ['co', 'Kolombiya'],
  sili: ['cl', 'Şili'],
  chile: ['cl', 'Şili'],
  azerbaycan: ['az', 'Azerbaycan'],
  azerbaijan: ['az', 'Azerbaycan'],
  rusya: ['ru', 'Rusya'],
  russia: ['ru', 'Rusya'],
  ukrayna: ['ua', 'Ukrayna'],
  ukraine: ['ua', 'Ukrayna'],
  polonya: ['pl', 'Polonya'],
  poland: ['pl', 'Polonya'],
  isvec: ['se', 'İsveç'],
  sweden: ['se', 'İsveç'],
  norvec: ['no', 'Norveç'],
  norway: ['no', 'Norveç'],
  danimarka: ['dk', 'Danimarka'],
  denmark: ['dk', 'Danimarka'],
  isvicre: ['ch', 'İsviçre'],
  switzerland: ['ch', 'İsviçre'],
  avusturya: ['at', 'Avusturya'],
  austria: ['at', 'Avusturya'],
  yunanistan: ['gr', 'Yunanistan'],
  greece: ['gr', 'Yunanistan'],
  misir: ['eg', 'Mısır'],
  egypt: ['eg', 'Mısır'],
  nijerya: ['ng', 'Nijerya'],
  nigeria: ['ng', 'Nijerya'],
  senegal: ['sn', 'Senegal'],
  gana: ['gh', 'Gana'],
  ghana: ['gh', 'Gana'],
  kamerun: ['cm', 'Kamerun'],
  cameroon: ['cm', 'Kamerun'],
  cin: ['cn', 'Çin'],
  china: ['cn', 'Çin'],
  hindistan: ['in', 'Hindistan'],
  india: ['in', 'Hindistan'],
  avustralya: ['au', 'Avustralya'],
  australia: ['au', 'Avustralya'],
  suudi_arabistan: ['sa', 'Suudi Arabistan'],
  saudi_arabia: ['sa', 'Suudi Arabistan'],
  katar: ['qa', 'Katar'],
  qatar: ['qa', 'Katar'],
  endonezya: ['id', 'Endonezya'],
  indonesia: ['id', 'Endonezya'],
  sirbistan: ['rs', 'Sırbistan'],
  serbia: ['rs', 'Sırbistan'],
  romanya: ['ro', 'Romanya'],
  romania: ['ro', 'Romanya'],
  macaristan: ['hu', 'Macaristan'],
  hungary: ['hu', 'Macaristan'],
  cekya: ['cz', 'Çekya'],
  czechia: ['cz', 'Çekya'],
  iskocya: ['gb-sct', 'İskoçya'],
  scotland: ['gb-sct', 'İskoçya'],
  galler: ['gb-wls', 'Galler'],
  wales: ['gb-wls', 'Galler'],
  irlanda: ['ie', 'İrlanda'],
  ireland: ['ie', 'İrlanda'],
  peru: ['pe', 'Peru'],
  ekvador: ['ec', 'Ekvador'],
  ecuador: ['ec', 'Ekvador'],
  venezuela: ['ve', 'Venezuela'],
  paraguay: ['py', 'Paraguay'],
  kosta_rika: ['cr', 'Kosta Rika'],
  costa_rica: ['cr', 'Kosta Rika'],
  guney_afrika: ['za', 'Güney Afrika'],
  south_africa: ['za', 'Güney Afrika'],
  yeni_zelanda: ['nz', 'Yeni Zelanda'],
  new_zealand: ['nz', 'Yeni Zelanda'],
  iran: ['ir', 'İran'],
  irak: ['iq', 'Irak'],
  iraq: ['iq', 'Irak'],
  ozbekistan: ['uz', 'Özbekistan'],
  uzbekistan: ['uz', 'Özbekistan'],
  kazakistan: ['kz', 'Kazakistan'],
  kazakhstan: ['kz', 'Kazakistan'],
  gurcistan: ['ge', 'Gürcistan'],
  georgia: ['ge', 'Gürcistan'],
  bosna: ['ba', 'Bosna Hersek'],
  bosnia: ['ba', 'Bosna Hersek'],
  arnavutluk: ['al', 'Arnavutluk'],
  albania: ['al', 'Arnavutluk'],
};

const TEAM_SHORTCUTS = {
  gs: 'Galatasaray',
  cimbom: 'Galatasaray',
  fb: 'Fenerbahce',
  fener: 'Fenerbahce',
  fenerbahce: 'Fenerbahce',
  bjk: 'Besiktas',
  besiktas: 'Besiktas',
  ts: 'Trabzonspor',
  rm: 'Real Madrid',
  barca: 'Barcelona',
  fcb: 'Barcelona',
  mancity: 'Manchester City',
  manutd: 'Manchester United',
  psg: 'Paris Saint-Germain',
  bayern: 'Bayern Munich',
  juve: 'Juventus',
  inter: 'Inter Milan',
  milan: 'AC Milan',
  atletico: 'Atletico Madrid',
  dortmund: 'Borussia Dortmund',
  bvb: 'Borussia Dortmund',
  lakers: 'Los Angeles Lakers',
  warriors: 'Golden State Warriors',
};

export function cleanEntityName(str) {
  let s = String(str || '').trim();
  s = s.replace(/\s*\([^)]*\)\s*/g, ' ');
  s = s.replace(/^(?:the\s+)?(?:flag\s+of\s+(?:the\s+)?|flag\s+|coat\s+of\s+arms\s+of\s+(?:the\s+)?|emblem\s+of\s+(?:the\s+)?|crest\s+of\s+(?:the\s+)?|logo\s+of\s+(?:the\s+)?|bayragi\s+|bayrağı\s+|armasi\s+|arması\s+)/i, '');
  s = s.replace(/\s+(?:flag|bayragi|bayrağı|armasi|arması|logo|crest|emblem)$/i, '');
  s = s.replace(/\s+/g, ' ').trim();
  const n = normalizeKey(s);
  if (COUNTRY_MAP[n]) {
    return COUNTRY_MAP[n][1];
  }
  return s;
}

export function normalizeKey(str) {
  return String(str || '')
    .toLowerCase()
    .replace(/ğ/g, 'g')
    .replace(/ü/g, 'u')
    .replace(/ş/g, 's')
    .replace(/ı/g, 'i')
    .replace(/İ/g, 'i')
    .replace(/ö/g, 'o')
    .replace(/ç/g, 'c')
    .normalize('NFD')
    .replace(/[\u0300-\u036f]/g, '')
    .replace(/[^a-z0-9]+/g, '_')
    .replace(/^_+|_+$/g, '');
}

async function fetchWithTimeout(url, options = {}, timeoutMs = 12000) {
  const ac = new AbortController();
  const tm = setTimeout(() => ac.abort(), timeoutMs);
  try {
    const res = await fetch(url, {
      ...options,
      signal: ac.signal,
      headers: { 'User-Agent': USER_AGENT, ...(options.headers || {}) },
    });
    clearTimeout(tm);
    return res;
  } catch (err) {
    clearTimeout(tm);
    throw err;
  }
}

async function getFlagCdnCodes() {
  try {
    if (fs.existsSync(FLAGCDN_CODES_CACHE)) {
      return JSON.parse(fs.readFileSync(FLAGCDN_CODES_CACHE, 'utf8'));
    }
  } catch {
    // refresh
  }
  try {
    const res = await fetchWithTimeout('https://flagcdn.com/en/codes.json', {}, 10000);
    if (res.ok) {
      const codes = await res.json();
      fs.writeFileSync(FLAGCDN_CODES_CACHE, JSON.stringify(codes, null, 2));
      return codes;
    }
  } catch {
    // ignore
  }
  return {};
}

async function downloadImageToFile(url, destPath) {
  try {
    const res = await fetchWithTimeout(url, { redirect: 'follow' }, 15000);
    if (!res.ok) return false;
    const ct = String(res.headers.get('content-type') || '').toLowerCase();
    if (ct && !ct.includes('image') && !ct.includes('octet-stream')) return false;
    const buf = Buffer.from(await res.arrayBuffer());
    if (buf.length < 300) return false;
    fs.mkdirSync(path.dirname(destPath), { recursive: true });
    fs.writeFileSync(destPath, buf);
    return true;
  } catch {
    return false;
  }
}

async function extractEmblemColors(imgPath) {
  try {
    const script = path.join(ROOT_DIR, 'scripts', 'extract_emblem_colors.py');
    const { stdout } = await execFileAsync(PYTHON_BIN, [script, imgPath], { timeout: 10000, windowsHide: true });
    const parsed = JSON.parse((stdout || '').trim());
    return {
      primaryRgb: parsed.primary || [0, 229, 255],
      secondaryRgb: parsed.secondary || [255, 255, 255],
      accentRgb: parsed.accent || [255, 208, 0],
    };
  } catch {
    return {
      primaryRgb: [0, 229, 255],
      secondaryRgb: [255, 255, 255],
      accentRgb: [255, 208, 0],
    };
  }
}

async function resolveUnknownQueryWithNvidia(query) {
  const apiKey = (getSetting('nvidia_api_key') || process.env.NVIDIA_API_KEY || '').trim();
  if (!apiKey) return null;
  const models = getHealthyTextModels();
  const prompt = `Identify this entity: "${query}".
Is it a country/nation flag OR a sports team/club crest?
Return strictly JSON:
{"kind":"country"|"team","englishName":"Official English name","turkishName":"Turkish name","isoCode":"2-letter lowercase ISO code if country else empty string"}`;

  for (const model of models.slice(0, 2)) {
    try {
      const res = await fetchWithTimeout(
        'https://integrate.api.nvidia.com/v1/chat/completions',
        {
          method: 'POST',
          headers: { Authorization: `Bearer ${apiKey}`, 'Content-Type': 'application/json' },
          body: JSON.stringify({
            model,
            messages: [{ role: 'user', content: prompt }],
            max_tokens: 400,
            temperature: 0.1,
          }),
        },
        14000
      );
      if (res.status === 404 || res.status === 403) {
        blacklistModel(model, `HTTP ${res.status}`);
        continue;
      }
      if (!res.ok) continue;
      const data = await res.json();
      const raw = (data.choices?.[0]?.message?.content || '').trim();
      const s = raw.indexOf('{');
      const e = raw.lastIndexOf('}');
      if (s !== -1 && e > s) {
        return JSON.parse(raw.slice(s, e + 1));
      }
    } catch {
      // try next
    }
  }
  return null;
}

async function tryFetchCountryFlag(query, norm, aiHint = null) {
  let code = null;
  let displayName = query.trim();

  if (COUNTRY_MAP[norm]) {
    [code, displayName] = COUNTRY_MAP[norm];
  } else {
    const codes = await getFlagCdnCodes();
    // Exact ISO code match (e.g. "tr", "jp", "gb-eng")
    if (codes[norm.replace(/_/g, '-')]) {
      code = norm.replace(/_/g, '-');
      displayName = codes[code];
    } else {
      // Match against FlagCDN English names
      for (const [k, engName] of Object.entries(codes)) {
        if (normalizeKey(engName) === norm) {
          code = k;
          displayName = engName;
          break;
        }
      }
    }
    if (!code && aiHint?.kind === 'country' && aiHint.isoCode) {
      const cLow = String(aiHint.isoCode).toLowerCase().trim();
      if (codes[cLow]) {
        code = cLow;
        displayName = aiHint.turkishName || aiHint.englishName || codes[cLow];
      }
    }
  }

  if (!code) return null;

  const slug = `country_${normalizeKey(code)}`;
  const filename = `flag_${code.replace(/[^a-z0-9-]/gi, '')}.png`;
  const destPath = path.join(EMBLEMS_DIR, filename);
  const url = `https://flagcdn.com/w320/${code}.png`;

  const ok = fs.existsSync(destPath) || (await downloadImageToFile(url, destPath));
  if (!ok) return null;

  const colors = await extractEmblemColors(destPath);
  return upsertEmblem({
    slug,
    kind: 'country',
    displayName,
    aliases: [norm, normalizeKey(displayName), code.toLowerCase()],
    code: code.toUpperCase(),
    subtitle: 'Ülke Bayrağı',
    imageFilename: filename,
    sourceUrl: url,
    sourceProvider: 'FlagCDN',
    ...colors,
  });
}

async function tryFetchTeamFromSportsDb(searchTerm, originalNorm) {
  try {
    const res = await fetchWithTimeout(
      `https://www.thesportsdb.com/api/v1/json/123/searchteams.php?t=${encodeURIComponent(searchTerm)}`,
      {},
      12000
    );
    if (!res.ok) return null;
    const data = await res.json();
    const teams = Array.isArray(data.teams) ? data.teams : [];
    const pick = teams.find((t) => t.strBadge || t.strLogo) || teams[0];
    if (!pick) return null;

    const badgeUrl = pick.strBadge || pick.strLogo;
    if (!badgeUrl) return null;

    const slug = `team_${normalizeKey(pick.strTeam)}`;
    const filename = `${slug}.png`;
    const destPath = path.join(EMBLEMS_DIR, filename);

    const ok = await downloadImageToFile(badgeUrl, destPath);
    if (!ok) return null;

    const colors = await extractEmblemColors(destPath);
    return upsertEmblem({
      slug,
      kind: 'team',
      displayName: pick.strTeam,
      aliases: [
        originalNorm,
        normalizeKey(searchTerm),
        normalizeKey(pick.strTeam),
        ...(pick.strTeamShort ? [normalizeKey(pick.strTeamShort)] : []),
      ],
      code: pick.strTeamShort || '',
      subtitle: [pick.strSport, pick.strLeague, pick.strCountry].filter(Boolean).join(' • '),
      imageFilename: filename,
      sourceUrl: badgeUrl,
      sourceProvider: 'TheSportsDB',
      ...colors,
    });
  } catch {
    return null;
  }
}

async function tryFetchFromWikipedia(searchTerm, originalNorm, preferredKind = 'team') {
  for (const lang of ['en', 'tr']) {
    try {
      const q = preferredKind === 'team' ? `${searchTerm} club logo` : `${searchTerm} flag`;
      const sr = await fetchWithTimeout(
        `https://${lang}.wikipedia.org/w/api.php?action=query&list=search&srsearch=${encodeURIComponent(q)}&format=json&srlimit=3`,
        {},
        10000
      );
      if (!sr.ok) continue;
      const sdata = await sr.json();
      const hits = sdata?.query?.search || [];
      for (const hit of hits) {
        const sumRes = await fetchWithTimeout(
          `https://${lang}.wikipedia.org/api/rest_v1/page/summary/${encodeURIComponent(hit.title)}`,
          {},
          10000
        );
        if (!sumRes.ok) continue;
        const sum = await sumRes.json();
        const thumbUrl = sum?.thumbnail?.source || sum?.originalimage?.source;
        if (!thumbUrl) continue;

        const cleanTitle = cleanEntityName(sum.title || searchTerm);
        const slug = `${preferredKind === 'country' ? 'country' : 'team'}_${normalizeKey(cleanTitle)}`;
        const filename = `${slug}.png`;
        const destPath = path.join(EMBLEMS_DIR, filename);

        const ok = await downloadImageToFile(thumbUrl, destPath);
        if (!ok) continue;

        const colors = await extractEmblemColors(destPath);
        return upsertEmblem({
          slug,
          kind: preferredKind === 'country' ? 'country' : 'team',
          displayName: cleanTitle,
          aliases: [originalNorm, normalizeKey(searchTerm), normalizeKey(cleanTitle)],
          code: '',
          subtitle: sum.description || (preferredKind === 'country' ? 'Ülke Bayrağı' : 'Takım Arması'),
          imageFilename: filename,
          sourceUrl: thumbUrl,
          sourceProvider: `Wikipedia (${lang.toUpperCase()})`,
          ...colors,
        });
      }
    } catch {
      // try next language
    }
  }
  return null;
}

/**
 * Recognizes a country flag or sports team crest from local knowledge base,
 * or actively researches it on the web (FlagCDN -> TheSportsDB -> Wikipedia + NVIDIA AI disambiguation)
 * and permanently learns it in SQLite + storage/emblems/.
 */
export async function recognizeOrResearchEmblem(rawQuery, preferredKind = 'auto') {
  const query = cleanEntityName(rawQuery);
  if (!query) return null;

  const norm = normalizeKey(query);
  const expanded = TEAM_SHORTCUTS[norm] || query;
  const expandedNorm = normalizeKey(expanded);

  // 1. Check permanent local Knowledge Base first (instant!)
  const cached = findEmblemBySlugOrAlias(norm) || findEmblemBySlugOrAlias(expandedNorm);
  if (cached && cached.localPath && fs.existsSync(cached.localPath)) {
    return { ...cached, fromCache: true };
  }

  // 2. Fast Country Flag lookup (if auto or country)
  if (preferredKind !== 'team') {
    const flag = await tryFetchCountryFlag(expanded, expandedNorm);
    if (flag) return { ...flag, fromCache: false };
  }

  // 3. Team Crest Web Research via TheSportsDB
  if (preferredKind !== 'country') {
    const team = await tryFetchTeamFromSportsDb(expanded, norm);
    if (team) return { ...team, fromCache: false };
  }

  // 4. Ask NVIDIA AI to disambiguate unknown Turkish/slang/abbreviated name, then re-query web APIs!
  const aiHint = await resolveUnknownQueryWithNvidia(query);
  if (aiHint?.englishName) {
    if (aiHint.kind === 'country' && preferredKind !== 'team') {
      const flag = await tryFetchCountryFlag(aiHint.englishName, normalizeKey(aiHint.englishName), aiHint);
      if (flag) {
        return {
          ...upsertEmblem({
            ...flag,
            displayName: aiHint.turkishName || flag.display_name,
            aliases: [...flag.aliases, norm],
            imageFilename: flag.image_filename,
            sourceUrl: flag.source_url,
            sourceProvider: flag.source_provider,
          }),
          fromCache: false,
        };
      }
    } else {
      const team = await tryFetchTeamFromSportsDb(aiHint.englishName, norm);
      if (team) return { ...team, fromCache: false };
    }
  }

  // 5. Wikipedia / Wikimedia Commons Web Research fallback (catches virtually any club, federation, or flag!)
  const searchStr = aiHint?.englishName || expanded;
  const wikiKind = preferredKind === 'auto' ? (aiHint?.kind || 'team') : preferredKind;
  const wiki = await tryFetchFromWikipedia(searchStr, norm, wikiKind);
  if (wiki) return { ...wiki, fromCache: false };

  return null;
}

export const CURATED_COUNTRY_MATCHUPS = [
  ['Türkiye', 'Almanya'],
  ['Brezilya', 'Arjantin'],
  ['İspanya', 'Fransa'],
  ['İtalya', 'İngiltere'],
  ['Portekiz', 'Hollanda'],
  ['Japonya', 'Güney Kore'],
  ['Türkiye', 'İtalya'],
  ['Meksika', 'ABD'],
  ['Fas', 'İspanya'],
  ['Hırvatistan', 'Brezilya'],
  ['Uruguay', 'Kolombiya'],
  ['Azerbaycan', 'Türkiye'],
  ['İsveç', 'Norveç'],
  ['İsviçre', 'Avusturya'],
  ['Mısır', 'Nijerya'],
  ['Polonya', 'Ukrayna'],
];

export const CURATED_TEAM_MATCHUPS = [
  ['Galatasaray', 'Fenerbahçe'],
  ['Real Madrid', 'Barcelona'],
  ['Beşiktaş', 'Trabzonspor'],
  ['Manchester City', 'Liverpool'],
  ['Bayern Munich', 'Borussia Dortmund'],
  ['AC Milan', 'Inter Milan'],
  ['Galatasaray', 'Real Madrid'],
  ['Paris Saint-Germain', 'Arsenal'],
  ['Juventus', 'Napoli'],
  ['Fenerbahçe', 'Ajax'],
  ['Boca Juniors', 'River Plate'],
  ['Chelsea', 'Manchester United'],
];

export function getLearnedEmblemStats() {
  const all = listEmblems(200);
  return {
    total: all.length,
    countries: all.filter((e) => e.kind === 'country').length,
    teams: all.filter((e) => e.kind === 'team').length,
    items: all,
  };
}
