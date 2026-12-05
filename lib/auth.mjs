import fs from 'node:fs';
import path from 'node:path';
import crypto from 'node:crypto';
import { DATA_DIR, getSetting, setSetting } from './db.mjs';

export const SESSION_COOKIE_NAME = 'viral_studio_session';
const AGENT_TOKEN_FILE = path.join(DATA_DIR, 'agent-token.txt');
const INITIAL_PASSWORD_FILE = path.join(DATA_DIR, 'initial-password.txt');

const loginAttempts = new Map();
const MAX_ATTEMPTS = 10;
const LOCK_WINDOW_MS = 15 * 60 * 1000;

export function hashPassword(password) {
  const salt = crypto.randomBytes(16).toString('hex');
  const hash = crypto.scryptSync(password, salt, 64).toString('hex');
  return `${salt}:${hash}`;
}

export function verifyPassword(password, storedHash) {
  if (!password || !storedHash || !storedHash.includes(':')) return false;
  const [salt, keyHex] = storedHash.split(':');
  const derived = crypto.scryptSync(password, salt, 64);
  const keyBuf = Buffer.from(keyHex, 'hex');
  if (derived.length !== keyBuf.length) return false;
  return crypto.timingSafeEqual(derived, keyBuf);
}

function generateReadablePassword() {
  const words = ['Viral', 'Studio', 'Sahne', 'Kurgu', 'Kanca', 'Video', 'Akis', 'Ritmik'];
  const w1 = words[crypto.randomInt(0, words.length)];
  const w2 = words[crypto.randomInt(0, words.length)];
  const num = crypto.randomInt(1000, 9999);
  return `${w1}-${w2}-${num}!`;
}

export function ensureAuthInitialized() {
  let sessionSecret = getSetting('session_secret');
  if (!sessionSecret) {
    sessionSecret = crypto.randomBytes(32).toString('hex');
    setSetting('session_secret', sessionSecret);
  }

  let tokenVersion = getSetting('token_version');
  if (!tokenVersion) {
    setSetting('token_version', '1');
  }

  let passwordHash = getSetting('password_hash');
  let initialPassword = null;
  if (!passwordHash) {
    initialPassword = process.env.PANEL_PASSWORD || generateReadablePassword();
    passwordHash = hashPassword(initialPassword);
    setSetting('password_hash', passwordHash);
    fs.writeFileSync(INITIAL_PASSWORD_FILE, initialPassword + '\n', { mode: 0o600 });
  }

  let agentToken = getSetting('agent_token');
  if (!agentToken) {
    agentToken = crypto.randomBytes(24).toString('hex');
    setSetting('agent_token', agentToken);
  }
  fs.writeFileSync(AGENT_TOKEN_FILE, agentToken + '\n', { mode: 0o600 });

  return { initialPassword, agentToken };
}

export function getAgentToken() {
  return getSetting('agent_token');
}

export function checkPassword(password) {
  const hash = getSetting('password_hash');
  return verifyPassword(password, hash);
}

export function updatePassword(newPassword) {
  const hash = hashPassword(newPassword);
  setSetting('password_hash', hash);
  const nextVersion = String(Number(getSetting('token_version') || '1') + 1);
  setSetting('token_version', nextVersion);
}

function base64UrlEncode(input) {
  return Buffer.from(input).toString('base64url');
}

function base64UrlDecode(str) {
  return Buffer.from(str, 'base64url').toString('utf8');
}

export function createSessionToken(remember = true) {
  const secret = getSetting('session_secret');
  const version = Number(getSetting('token_version') || '1');
  const maxAgeSec = remember ? 30 * 24 * 60 * 60 : 24 * 60 * 60;
  const payload = {
    v: version,
    iat: Math.floor(Date.now() / 1000),
    exp: Math.floor(Date.now() / 1000) + maxAgeSec,
    jti: crypto.randomBytes(8).toString('hex'),
  };
  const encoded = base64UrlEncode(JSON.stringify(payload));
  const sig = crypto.createHmac('sha256', secret).update(encoded).digest('base64url');
  return { token: `${encoded}.${sig}`, maxAgeSec };
}

export function verifySessionToken(token) {
  if (!token || typeof token !== 'string' || !token.includes('.')) return false;
  const [encoded, sig] = token.split('.');
  if (!encoded || !sig) return false;
  const secret = getSetting('session_secret');
  if (!secret) return false;

  const expectedSig = crypto.createHmac('sha256', secret).update(encoded).digest('base64url');
  const sigBuf = Buffer.from(sig);
  const expBuf = Buffer.from(expectedSig);
  if (sigBuf.length !== expBuf.length || !crypto.timingSafeEqual(sigBuf, expBuf)) {
    return false;
  }

  try {
    const payload = JSON.parse(base64UrlDecode(encoded));
    const currentVersion = Number(getSetting('token_version') || '1');
    if (payload.v !== currentVersion) return false;
    if (!payload.exp || payload.exp < Math.floor(Date.now() / 1000)) return false;
    return true;
  } catch {
    return false;
  }
}

export function parseCookies(req) {
  const header = req.headers.cookie || '';
  const cookies = {};
  for (const part of header.split(';')) {
    const idx = part.indexOf('=');
    if (idx === -1) continue;
    const key = part.slice(0, idx).trim();
    const val = part.slice(idx + 1).trim();
    if (key) cookies[key] = decodeURIComponent(val);
  }
  return cookies;
}

export function isAuthenticated(req) {
  // Check Bearer token (used by local Antigravity CLI)
  const authHeader = req.headers.authorization || '';
  if (authHeader.startsWith('Bearer ')) {
    const provided = authHeader.slice(7).trim();
    const expected = getSetting('agent_token');
    if (expected && provided.length === expected.length) {
      if (crypto.timingSafeEqual(Buffer.from(provided), Buffer.from(expected))) {
        return true;
      }
    }
  }

  // Check session cookie
  const cookies = parseCookies(req);
  const token = cookies[SESSION_COOKIE_NAME];
  return verifySessionToken(token);
}

export function checkRateLimit(ip) {
  const now = Date.now();
  const entry = loginAttempts.get(ip);
  if (!entry) return { allowed: true };
  if (now > entry.resetAt) {
    loginAttempts.delete(ip);
    return { allowed: true };
  }
  if (entry.count >= MAX_ATTEMPTS) {
    const retryAfterSec = Math.ceil((entry.resetAt - now) / 1000);
    return { allowed: false, retryAfterSec };
  }
  return { allowed: true };
}

export function recordFailedLogin(ip) {
  const now = Date.now();
  const entry = loginAttempts.get(ip);
  if (!entry || now > entry.resetAt) {
    loginAttempts.set(ip, { count: 1, resetAt: now + LOCK_WINDOW_MS });
  } else {
    entry.count += 1;
  }
}

export function clearFailedLogins(ip) {
  loginAttempts.delete(ip);
}

export function buildSessionCookie(token, maxAgeSec, isSecure = false) {
  return `${SESSION_COOKIE_NAME}=${encodeURIComponent(token)}; Path=/; HttpOnly; SameSite=Lax; Max-Age=${maxAgeSec}${isSecure ? '; Secure' : ''}`;
}

export function buildClearCookie(isSecure = false) {
  return `${SESSION_COOKIE_NAME}=; Path=/; HttpOnly; SameSite=Lax; Max-Age=0${isSecure ? '; Secure' : ''}`;
}
