import fs from 'node:fs';
import path from 'node:path';
import http from 'node:http';
import { ROOT_DIR, DATA_DIR, UPLOADS_DIR, OUTPUTS_DIR, listJobs, getJobById } from './lib/db.mjs';
import { ensureAuthInitialized, updatePassword } from './lib/auth.mjs';

const PORT = Number(process.env.PORT || 3456);
const BASE_URL = process.env.STUDIO_URL || `http://127.0.0.1:${PORT}`;
const TOKEN_FILE = path.join(DATA_DIR, 'agent-token.txt');

function getToken() {
  ensureAuthInitialized();
  return fs.readFileSync(TOKEN_FILE, 'utf8').trim();
}

async function apiRequest(method, urlPath, body = null) {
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
    throw new Error(data.error || `HTTP ${res.status}`);
  }
  return data;
}

function uploadOutputFile(jobId, filePath, { title, notes, complete = true }) {
  return new Promise((resolve, reject) => {
    const absPath = path.resolve(filePath);
    if (!fs.existsSync(absPath)) {
      reject(new Error(`Dosya bulunamadı: ${absPath}`));
      return;
    }
    const stat = fs.statSync(absPath);
    const filename = path.basename(absPath);
    const url = new URL(`${BASE_URL}/api/jobs/${encodeURIComponent(jobId)}/outputs/upload`);
    const token = getToken();

    const headers = {
      Authorization: `Bearer ${token}`,
      'Content-Type': 'application/octet-stream',
      'Content-Length': stat.size,
      'X-File-Name': encodeURIComponent(filename),
      'X-Complete': complete ? 'true' : 'false',
    };
    if (title) headers['X-Title'] = encodeURIComponent(title);
    if (notes) headers['X-Notes'] = encodeURIComponent(notes);

    const req = http.request(
      {
        hostname: url.hostname,
        port: url.port || 80,
        path: url.pathname,
        method: 'POST',
        headers,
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
          if (res.statusCode >= 200 && res.statusCode < 300) {
            resolve(data);
          } else {
            reject(new Error(data.error || `HTTP ${res.statusCode}: ${raw}`));
          }
        });
      }
    );

    req.on('error', reject);
    fs.createReadStream(absPath).pipe(req);
  });
}

function parseFlags(args) {
  const positional = [];
  const flags = {};
  for (let i = 0; i < args.length; i++) {
    const a = args[i];
    if (a.startsWith('--')) {
      const key = a.slice(2);
      const next = args[i + 1];
      if (!next || next.startsWith('--')) {
        flags[key] = true;
      } else {
        flags[key] = next;
        i++;
      }
    } else {
      positional.push(a);
    }
  }
  return { positional, flags };
}

async function main() {
  const [, , cmd, ...rest] = process.argv;

  if (!cmd || cmd === 'help' || cmd === '--help') {
    console.log(`Viral Video Studio CLI

Kullanım:
  node studio-cli.mjs list
  node studio-cli.mjs inspect <jobId>
  node studio-cli.mjs stage <jobId> <uploaded|analyzing|scripting|producing|editing|completed|failed> [progress] [mesaj...]
  node studio-cli.mjs analysis <jobId> [--analysis "..."] [--analysis-file path] [--script "..."] [--script-file path]
  node studio-cli.mjs publish <jobId> <videoPath> [--title "..."] [--notes "..."] [--keep-stage]
  node studio-cli.mjs note <jobId> <mesaj...>
  node studio-cli.mjs reset-password <yeniSifre>
`);
    return;
  }

  if (cmd === 'list') {
    const jobs = listJobs();
    if (jobs.length === 0) {
      console.log('Henüz yüklenmiş proje yok.');
      return;
    }
    for (const j of jobs) {
      const refPath = path.join(UPLOADS_DIR, j.stored_filename);
      console.log(
        `${j.id} | [${j.stage} %${j.progress}] | ${j.title} | Çıktı: ${j.outputs.length} | Dosya: ${refPath}`
      );
    }
    return;
  }

  if (cmd === 'inspect') {
    const id = rest[0];
    if (!id) throw new Error('jobId gerekli.');
    const job = getJobById(id);
    if (!job) throw new Error(`Proje bulunamadı: ${id}`);
    console.log(
      JSON.stringify(
        {
          ...job,
          localReferencePath: path.join(UPLOADS_DIR, job.stored_filename),
          localOutputPaths: job.outputs.map((o) => ({
            id: o.id,
            title: o.title,
            path: path.join(OUTPUTS_DIR, o.stored_filename),
          })),
        },
        null,
        2
      )
    );
    return;
  }

  if (cmd === 'stage') {
    const [jobId, stage, maybeProgress, ...msgParts] = rest;
    if (!jobId || !stage) throw new Error('Kullanım: stage <jobId> <stage> [progress] [mesaj...]');
    let progress;
    let statusMessage;
    if (maybeProgress !== undefined && /^\d+$/.test(maybeProgress)) {
      progress = Number(maybeProgress);
      statusMessage = msgParts.join(' ').trim() || undefined;
    } else {
      statusMessage = [maybeProgress, ...msgParts].filter(Boolean).join(' ').trim() || undefined;
    }
    const res = await apiRequest('POST', `/api/jobs/${encodeURIComponent(jobId)}/stage`, {
      stage,
      progress,
      statusMessage,
    });
    console.log(`Güncellendi: ${res.job.id} -> ${res.job.stage} (%${res.job.progress}) | ${res.job.status_message}`);
    return;
  }

  if (cmd === 'analysis') {
    const { positional, flags } = parseFlags(rest);
    const jobId = positional[0];
    if (!jobId) throw new Error('jobId gerekli.');
    const payload = {};
    if (flags['analysis-file']) {
      payload.analysisMarkdown = fs.readFileSync(path.resolve(flags['analysis-file']), 'utf8');
    } else if (typeof flags.analysis === 'string') {
      payload.analysisMarkdown = flags.analysis;
    }
    if (flags['script-file']) {
      payload.scriptMarkdown = fs.readFileSync(path.resolve(flags['script-file']), 'utf8');
    } else if (typeof flags.script === 'string') {
      payload.scriptMarkdown = flags.script;
    }
    const res = await apiRequest('PATCH', `/api/jobs/${encodeURIComponent(jobId)}`, payload);
    console.log(`Analiz/Senaryo güncellendi: ${res.job.id}`);
    return;
  }

  if (cmd === 'publish') {
    const { positional, flags } = parseFlags(rest);
    const [jobId, videoPath] = positional;
    if (!jobId || !videoPath) {
      throw new Error('Kullanım: publish <jobId> <videoPath> [--title "..."] [--notes "..."] [--keep-stage]');
    }
    const res = await uploadOutputFile(jobId, videoPath, {
      title: typeof flags.title === 'string' ? flags.title : undefined,
      notes: typeof flags.notes === 'string' ? flags.notes : undefined,
      complete: !flags['keep-stage'],
    });
    console.log(`Yayınlandı: ${res.output.id} (${res.output.title}) -> ${res.job.stage} (%${res.job.progress})`);
    return;
  }

  if (cmd === 'note') {
    const [jobId, ...msgParts] = rest;
    const message = msgParts.join(' ').trim();
    if (!jobId || !message) throw new Error('Kullanım: note <jobId> <mesaj...>');
    await apiRequest('POST', `/api/jobs/${encodeURIComponent(jobId)}/notes`, {
      author: 'Antigravity Studio',
      message,
    });
    console.log(`Not eklendi: ${jobId}`);
    return;
  }

  if (cmd === 'reset-password') {
    const newPass = rest[0];
    if (!newPass || newPass.length < 6) {
      throw new Error('Şifre en az 6 karakter olmalıdır.');
    }
    ensureAuthInitialized();
    updatePassword(newPass);
    console.log('Panel şifresi başarıyla sıfırlandı.');
    return;
  }

  throw new Error(`Bilinmeyen komut: ${cmd}`);
}

main().catch((err) => {
  console.error('Hata:', err.message);
  process.exit(1);
});
