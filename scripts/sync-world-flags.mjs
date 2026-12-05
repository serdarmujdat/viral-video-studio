import fs from 'node:fs';
import path from 'node:path';
import { DATA_DIR, EMBLEMS_DIR } from '../lib/db.mjs';

const WORLD_COUNTRIES = [
  ['tr', 'Türkiye'], ['br', 'Brezilya'], ['ar', 'Arjantin'], ['de', 'Almanya'],
  ['es', 'İspanya'], ['fr', 'Fransa'], ['it', 'İtalya'], ['gb-eng', 'İngiltere'],
  ['pt', 'Portekiz'], ['nl', 'Hollanda'], ['be', 'Belçika'], ['jp', 'Japonya'],
  ['kr', 'Güney Kore'], ['us', 'ABD'], ['mx', 'Meksika'], ['ca', 'Kanada'],
  ['ma', 'Fas'], ['hr', 'Hırvatistan'], ['uy', 'Uruguay'], ['co', 'Kolombiya'],
  ['cl', 'Şili'], ['az', 'Azerbaycan'], ['ru', 'Rusya'], ['ua', 'Ukrayna'],
  ['pl', 'Polonya'], ['se', 'İsveç'], ['no', 'Norveç'], ['dk', 'Danimarka'],
  ['ch', 'İsviçre'], ['at', 'Avusturya'], ['gr', 'Yunanistan'], ['eg', 'Mısır'],
  ['ng', 'Nijerya'], ['sn', 'Senegal'], ['gh', 'Gana'], ['cm', 'Kamerun'],
  ['cn', 'Çin'], ['in', 'Hindistan'], ['au', 'Avustralya'], ['sa', 'Suudi Arabistan'],
  ['qa', 'Katar'], ['id', 'Endonezya'], ['rs', 'Sırbistan'], ['ro', 'Romanya'],
  ['hu', 'Macaristan'], ['cz', 'Çekya'], ['gb-sct', 'İskoçya'], ['ie', 'İrlanda'],
  ['pe', 'Peru'], ['ec', 'Ekvador'], ['ve', 'Venezuela'], ['py', 'Paraguay'],
  ['cr', 'Kosta Rika'], ['za', 'Güney Afrika'], ['nz', 'Yeni Zelanda'], ['ir', 'İran'],
  ['iq', 'Irak'], ['uz', 'Özbekistan'], ['kz', 'Kazakistan'], ['ge', 'Gürcistan'],
  ['ba', 'Bosna'], ['al', 'Arnavutluk'], ['fi', 'Finlandiya'], ['pk', 'Pakistan'],
];

const results = [];
await Promise.all(
  WORLD_COUNTRIES.map(async ([code, name]) => {
    const filename = `flag_${code}.png`;
    const dest = path.join(EMBLEMS_DIR, filename);
    if (!fs.existsSync(dest)) {
      try {
        const res = await fetch(`https://flagcdn.com/w160/${code}.png`);
        if (res.ok) {
          fs.writeFileSync(dest, Buffer.from(await res.arrayBuffer()));
        }
      } catch {
        // skip
      }
    }
    if (fs.existsSync(dest)) {
      results.push({ code, name, path: dest });
    }
  })
);

fs.writeFileSync(path.join(DATA_DIR, 'world-flags-pack.json'), JSON.stringify(results, null, 2));
console.log(`Cached ${results.length}/${WORLD_COUNTRIES.length} world flags.`);
