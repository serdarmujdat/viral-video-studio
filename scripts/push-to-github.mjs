import fs from 'node:fs';
import path from 'node:path';

const ROOT = path.resolve(import.meta.dirname, '..');
const API = 'https://api.github.com';

const SKIP_DIRS = new Set([
  '.git',
  'node_modules',
  'logs',
  'bin',
  '__pycache__',
  '.venv',
  'venv',
]);

const SKIP_REL_PREFIXES = [
  'storage/uploads/',
  'storage/outputs/',
  'storage/thumbs/',
  'data/work/',
  'data/sfx_cache/',
  'tools/earshot/',
];

const ALLOW_DATA_FILES = new Set(['data/world-flags-pack.json']);

function shouldInclude(relPosix) {
  if (!relPosix) return false;
  for (const pref of SKIP_REL_PREFIXES) {
    if (relPosix.startsWith(pref)) return false;
  }
  if (relPosix.startsWith('data/')) {
    return ALLOW_DATA_FILES.has(relPosix);
  }
  if (/\.(db|db-shm|db-wal|log|pid|pyc|pyo|env)$/i.test(relPosix)) return false;
  if (path.basename(relPosix).startsWith('.env')) return false;
  return true;
}

function collectFiles(dir, base = '') {
  const out = [];
  for (const entry of fs.readdirSync(dir, { withFileTypes: true })) {
    if (entry.isDirectory()) {
      if (SKIP_DIRS.has(entry.name)) continue;
      const rel = base ? `${base}/${entry.name}` : entry.name;
      if (SKIP_REL_PREFIXES.some((p) => `${rel}/`.startsWith(p))) continue;
      out.push(...collectFiles(path.join(dir, entry.name), rel));
    } else if (entry.isFile()) {
      const rel = base ? `${base}/${entry.name}` : entry.name;
      if (shouldInclude(rel)) {
        const full = path.join(dir, entry.name);
        const stat = fs.statSync(full);
        if (stat.size <= 15 * 1024 * 1024) {
          out.push({ rel, full, size: stat.size });
        }
      }
    }
  }
  return out;
}

async function gh(token, method, endpoint, body = null) {
  const res = await fetch(`${API}${endpoint}`, {
    method,
    headers: {
      Authorization: `Bearer ${token}`,
      Accept: 'application/vnd.github+json',
      'User-Agent': 'ViralVideoStudio-Deployer/1.0',
      'X-GitHub-Api-Version': '2022-11-28',
      ...(body ? { 'Content-Type': 'application/json' } : {}),
    },
    body: body ? JSON.stringify(body) : undefined,
  });
  const text = await res.text();
  let json = null;
  try {
    json = text ? JSON.parse(text) : null;
  } catch {
    json = { raw: text };
  }
  return { ok: res.ok, status: res.status, data: json };
}

async function main() {
  const args = process.argv.slice(2);
  const dryRun = args.includes('--dry-run');
  const repoArgIdx = args.indexOf('--repo');
  const repoName = repoArgIdx !== -1 && args[repoArgIdx + 1] ? args[repoArgIdx + 1] : 'viral-video-studio';
  const isPrivate = !args.includes('--public');

  const files = collectFiles(ROOT);
  const totalKB = Math.round(files.reduce((s, f) => s + f.size, 0) / 1024);
  console.log(`FILES=${files.length} TOTAL_KB=${totalKB}`);

  if (dryRun) {
    for (const f of files.slice(0, 40)) {
      console.log(`  - ${f.rel} (${Math.round(f.size / 1024)} KB)`);
    }
    if (files.length > 40) console.log(`  ... and ${files.length - 40} more files`);
    return;
  }

  const token = (process.env.GITHUB_TOKEN || '').trim();
  if (!token) {
    console.error('ERROR: GITHUB_TOKEN environment variable is required.');
    process.exit(1);
  }

  const me = await gh(token, 'GET', '/user');
  if (!me.ok || !me.data?.login) {
    console.error('ERROR: GitHub auth failed:', me.status, JSON.stringify(me.data));
    process.exit(1);
  }
  const owner = me.data.login;
  console.log(`AUTH_USER=${owner}`);

  // Ensure repository exists (auto_init=true so Git Data API has an initial ref)
  let repoCheck = await gh(token, 'GET', `/repos/${owner}/${repoName}`);
  if (!repoCheck.ok) {
    const created = await gh(token, 'POST', '/user/repos', {
      name: repoName,
      description: '7/24 Viral Video Studio — 60 FPS AI Video Production Panel (Docker + Railway)',
      private: isPrivate,
      auto_init: true,
    });
    if (!created.ok) {
      console.error('ERROR: Repo creation failed:', created.status, JSON.stringify(created.data));
      process.exit(1);
    }
    console.log(`REPO_CREATED=${owner}/${repoName}`);
    await new Promise((r) => setTimeout(r, 1500));
  } else {
    console.log(`REPO_EXISTS=${owner}/${repoName}`);
  }

  // Get current main/master ref (if repo is empty, create README via Contents API first)
  let refResp = await gh(token, 'GET', `/repos/${owner}/${repoName}/git/ref/heads/main`);
  let branch = 'main';
  if (!refResp.ok) {
    const masterResp = await gh(token, 'GET', `/repos/${owner}/${repoName}/git/ref/heads/master`);
    if (masterResp.ok) {
      refResp = masterResp;
      branch = 'master';
    } else {
      await gh(token, 'PUT', `/repos/${owner}/${repoName}/contents/README.md`, {
        message: 'Initialize repository',
        content: Buffer.from('# Viral Video Studio\n').toString('base64'),
      });
      await new Promise((r) => setTimeout(r, 1200));
      refResp = await gh(token, 'GET', `/repos/${owner}/${repoName}/git/ref/heads/main`);
    }
  }
  const parentSha = refResp.data?.object?.sha;
  if (!parentSha) {
    console.error('ERROR: Could not resolve base branch SHA.');
    process.exit(1);
  }

  // Upload all blobs with modest concurrency (6 at a time)
  const treeEntries = [];
  let uploaded = 0;
  const batchSize = 6;
  for (let i = 0; i < files.length; i += batchSize) {
    const batch = files.slice(i, i + batchSize);
    const results = await Promise.all(
      batch.map(async (f) => {
        const b64 = fs.readFileSync(f.full).toString('base64');
        const blob = await gh(token, 'POST', `/repos/${owner}/${repoName}/git/blobs`, {
          content: b64,
          encoding: 'base64',
        });
        if (!blob.ok || !blob.data?.sha) {
          throw new Error(`Blob failed for ${f.rel}: ${blob.status} ${JSON.stringify(blob.data)}`);
        }
        return { path: f.rel, mode: '100644', type: 'blob', sha: blob.data.sha };
      })
    );
    treeEntries.push(...results);
    uploaded += results.length;
    console.log(`UPLOADED=${uploaded}/${files.length}`);
  }

  // Create fresh root tree (no base_tree so old files don't linger)
  const treeResp = await gh(token, 'POST', `/repos/${owner}/${repoName}/git/trees`, {
    tree: treeEntries,
  });
  if (!treeResp.ok || !treeResp.data?.sha) {
    console.error('ERROR: Tree creation failed:', treeResp.status, JSON.stringify(treeResp.data));
    process.exit(1);
  }

  const commitResp = await gh(token, 'POST', `/repos/${owner}/${repoName}/git/commits`, {
    message: 'Deploy Viral Video Studio 7/24 Docker Panel (60 FPS)',
    tree: treeResp.data.sha,
    parents: [parentSha],
  });
  if (!commitResp.ok || !commitResp.data?.sha) {
    console.error('ERROR: Commit creation failed:', commitResp.status, JSON.stringify(commitResp.data));
    process.exit(1);
  }

  const updateRef = await gh(token, 'PATCH', `/repos/${owner}/${repoName}/git/refs/heads/${branch}`, {
    sha: commitResp.data.sha,
    force: true,
  });
  if (!updateRef.ok) {
    console.error('ERROR: Ref update failed:', updateRef.status, JSON.stringify(updateRef.data));
    process.exit(1);
  }

  console.log(`PUSH_SUCCESS=${owner}/${repoName} BRANCH=${branch} COMMIT=${commitResp.data.sha.slice(0, 8)}`);
}

main().catch((err) => {
  console.error('FATAL:', err.message);
  process.exit(1);
});
