import fs from 'node:fs';
import path from 'node:path';
import { getSetting, setSetting } from './db.mjs';

const OPENVERSE_BASE = 'https://api.openverse.org/v1';
const USER_AGENT = 'ViralVideoStudio/1.0 (+http://localhost:3456)';

let cachedToken = null;
let tokenExpiresAt = 0;

export function getOpenverseCredentials() {
  return {
    clientId: (getSetting('openverse_client_id') || process.env.OPENVERSE_CLIENT_ID || '').trim(),
    clientSecret: (getSetting('openverse_client_secret') || process.env.OPENVERSE_CLIENT_SECRET || '').trim(),
  };
}

export function setOpenverseCredentials({ clientId, clientSecret }) {
  if (clientId !== undefined) setSetting('openverse_client_id', String(clientId).trim());
  if (clientSecret !== undefined) setSetting('openverse_client_secret', String(clientSecret).trim());
  cachedToken = null;
  tokenExpiresAt = 0;
}

async function getAccessToken() {
  const { clientId, clientSecret } = getOpenverseCredentials();
  if (!clientId || !clientSecret) return null;

  if (cachedToken && Date.now() < tokenExpiresAt - 60000) {
    return cachedToken;
  }

  const form = new URLSearchParams({
    grant_type: 'client_credentials',
    client_id: clientId,
    client_secret: clientSecret,
  });

  const res = await fetch(`${OPENVERSE_BASE}/auth_tokens/token/`, {
    method: 'POST',
    headers: {
      'Content-Type': 'application/x-www-form-urlencoded',
      'User-Agent': USER_AGENT,
    },
    body: form.toString(),
  });

  if (!res.ok) return null;
  const data = await res.json();
  if (data.access_token) {
    cachedToken = data.access_token;
    tokenExpiresAt = Date.now() + Number(data.expires_in || 36000) * 1000;
    return cachedToken;
  }
  return null;
}

async function openverseGet(endpointPath, params = {}) {
  const url = new URL(`${OPENVERSE_BASE}${endpointPath}`);
  for (const [k, v] of Object.entries(params)) {
    if (v !== undefined && v !== null && String(v).trim() !== '') {
      url.searchParams.set(k, String(v));
    }
  }

  const headers = {
    'User-Agent': USER_AGENT,
    Accept: 'application/json',
  };

  const token = await getAccessToken().catch(() => null);
  if (token) {
    headers.Authorization = `Bearer ${token}`;
  }

  const ac = new AbortController();
  const timer = setTimeout(() => ac.abort(), 15000);
  try {
    const res = await fetch(url.toString(), { headers, signal: ac.signal });
    clearTimeout(timer);
    if (!res.ok) {
      const txt = await res.text().catch(() => '');
      throw new Error(`Openverse HTTP ${res.status}: ${txt.slice(0, 180)}`);
    }
    return await res.json();
  } catch (err) {
    clearTimeout(timer);
    throw err;
  }
}

export async function searchImages(
  query,
  { pageSize = 8, page = 1, license = 'cc0', aspectRatio = '' } = {}
) {
  const data = await openverseGet('/images/', {
    q: query,
    page_size: pageSize,
    page,
    license,
    aspect_ratio: aspectRatio || undefined,
    mature: 'false',
  });

  const filtered = (data.results || []).filter(
    (item) => String(item.license || '').toLowerCase() === 'cc0'
  );

  return {
    resultCount: data.result_count || 0,
    results: filtered.map((item) => ({
      id: item.id,
      title: item.title || 'Untitled',
      url: item.url,
      thumbnail: item.thumbnail,
      width: item.width || null,
      height: item.height || null,
      creator: item.creator || '',
      license: item.license || 'cc0',
      licenseVersion: item.license_version || '',
      attribution: item.attribution || '',
      source: item.source || 'openverse',
    })),
  };
}

export async function searchAudio(
  query,
  { pageSize = 8, page = 1, source = 'freesound', license = 'cc0', category = '', length = '' } = {}
) {
  const data = await openverseGet('/audio/', {
    q: query,
    page_size: pageSize,
    page,
    source,
    license,
    category: category || undefined,
    length: length || undefined,
    mature: 'false',
  });

  const filtered = (data.results || []).filter(
    (item) =>
      String(item.source || '').toLowerCase() === 'freesound' &&
      String(item.license || '').toLowerCase() === 'cc0'
  );

  return {
    resultCount: data.result_count || 0,
    results: filtered.map((item) => ({
      id: item.id,
      title: item.title || 'Untitled Audio',
      url: item.url,
      durationMs: item.duration || null,
      creator: item.creator || '',
      license: item.license || 'cc0',
      licenseVersion: item.license_version || '',
      attribution: item.attribution || '',
      category: item.category || '',
      source: item.source || 'freesound',
    })),
  };
}

export async function downloadOpenverseAsset(assetUrl, destPath, timeoutMs = 20000) {
  const ac = new AbortController();
  const timer = setTimeout(() => ac.abort(), timeoutMs);
  try {
    const res = await fetch(assetUrl, {
      signal: ac.signal,
      headers: { 'User-Agent': USER_AGENT },
      redirect: 'follow',
    });
    clearTimeout(timer);
    if (!res.ok) return false;
    const buf = Buffer.from(await res.arrayBuffer());
    if (buf.length < 1500) return false;
    fs.mkdirSync(path.dirname(destPath), { recursive: true });
    fs.writeFileSync(destPath, buf);
    return true;
  } catch {
    clearTimeout(timer);
    return false;
  }
}
