import fs from 'node:fs';
import path from 'node:path';
import { execFile } from 'node:child_process';
import { promisify } from 'node:util';
import { THUMBS_DIR } from './db.mjs';

const execFileAsync = promisify(execFile);

const FFMPEG_BIN = fs.existsSync('C:\\ffmpeg\\bin\\ffmpeg.exe') ? 'C:\\ffmpeg\\bin\\ffmpeg.exe' : 'ffmpeg';

const MIME_BY_EXT = {
  '.mp4': 'video/mp4',
  '.m4v': 'video/mp4',
  '.mov': 'video/quicktime',
  '.webm': 'video/webm',
  '.mkv': 'video/x-matroska',
  '.avi': 'video/x-msvideo',
  '.ogv': 'video/ogg',
};

export const ALLOWED_VIDEO_EXTS = new Set(Object.keys(MIME_BY_EXT));

export function getVideoMimeType(filename) {
  const ext = path.extname(filename || '').toLowerCase();
  return MIME_BY_EXT[ext] || 'video/mp4';
}

export function sanitizeFilename(name) {
  const base = path.basename(name || 'video.mp4').replace(/[<>:"/\\|?*\x00-\x1f]/g, '_');
  return base.slice(0, 140) || 'video.mp4';
}

export async function probeVideo(filePath) {
  let infoText = '';
  try {
    const { stderr } = await execFileAsync(
      FFMPEG_BIN,
      ['-nostdin', '-hide_banner', '-i', filePath],
      { timeout: 15000, windowsHide: true }
    );
    infoText = stderr || '';
  } catch (err) {
    // ffmpeg -i without output exits with code 1 while printing full stream metadata to stderr
    infoText = err?.stderr || '';
  }

  let durationSec = null;
  const durMatch = /Duration:\s*(\d+):(\d+):(\d+(?:\.\d+)?)/.exec(infoText);
  if (durMatch) {
    const sec = Number(durMatch[1]) * 3600 + Number(durMatch[2]) * 60 + Number(durMatch[3]);
    if (Number.isFinite(sec)) durationSec = Math.round(sec * 10) / 10;
  }

  let width = null;
  let height = null;
  const videoLineMatch = /Stream\s+#[^\r\n]*Video:[^\r\n]*/.exec(infoText);
  if (videoLineMatch) {
    const dimMatch = /,\s*(\d{2,5})x(\d{2,5})(?:\s|,|\[)/.exec(videoLineMatch[0]);
    if (dimMatch) {
      width = Number(dimMatch[1]);
      height = Number(dimMatch[2]);
    }
  }

  return { durationSec, width, height };
}

export async function generateThumbnail(videoPath, thumbName) {
  const outPath = path.join(THUMBS_DIR, thumbName);
  try {
    await execFileAsync(
      FFMPEG_BIN,
      [
        '-nostdin',
        '-y',
        '-ss',
        '00:00:01',
        '-i',
        videoPath,
        '-vframes',
        '1',
        '-vf',
        'scale=640:-2',
        '-q:v',
        '4',
        outPath,
      ],
      { timeout: 30000, windowsHide: true }
    );
    return thumbName;
  } catch {
    // Retry at 0s for very short videos (< 1s)
    try {
      await execFileAsync(
        FFMPEG_BIN,
        [
          '-nostdin',
          '-y',
          '-ss',
          '00:00:00',
          '-i',
          videoPath,
          '-vframes',
          '1',
          '-vf',
          'scale=640:-2',
          '-q:v',
          '4',
          outPath,
        ],
        { timeout: 30000, windowsHide: true }
      );
      return thumbName;
    } catch {
      return null;
    }
  }
}
