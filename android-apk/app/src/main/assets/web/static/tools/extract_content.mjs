// Extracts the inline JS data arrays from 1.html into a JSON file that the
// Python seeder can consume.  Run: node tools/extract_content.mjs
import { readFileSync, writeFileSync, mkdirSync } from "node:fs";
import { dirname, resolve } from "node:path";
import { fileURLToPath } from "node:url";

const __dirname = dirname(fileURLToPath(import.meta.url));
const root = resolve(__dirname, "..");
const html = readFileSync(resolve(root, "1.html"), "utf8");

const NAMES = [
  "prayers",
  "wuduStepsData",
  "prayerStepsData",
  "guslData",
  "qazoData",
  "breakBadData",
  "breakOkData",
  "lugatData",
  "farzGroups",
  "asmaData",
  "surahData",
  "duas",
  "faqData",
];

function extractLiteral(source, name) {
  const marker = `const ${name}`;
  const start = source.indexOf(marker);
  if (start === -1) throw new Error(`Declaration not found: ${name}`);
  const eq = source.indexOf("=", start);
  let i = eq + 1;
  // Skip whitespace
  while (i < source.length && /\s/.test(source[i])) i++;
  const open = source[i];
  const close = open === "[" ? "]" : open === "{" ? "}" : null;
  if (!close) throw new Error(`Unsupported literal for ${name}: ${open}`);

  let depth = 0;
  let inString = null;
  let escaped = false;
  let inLineComment = false;
  let inBlockComment = false;

  for (let j = i; j < source.length; j++) {
    const ch = source[j];
    const next = source[j + 1];

    if (inLineComment) {
      if (ch === "\n") inLineComment = false;
      continue;
    }
    if (inBlockComment) {
      if (ch === "*" && next === "/") { inBlockComment = false; j++; }
      continue;
    }
    if (inString) {
      if (escaped) { escaped = false; continue; }
      if (ch === "\\") { escaped = true; continue; }
      if (ch === inString) { inString = null; }
      continue;
    }
    if (ch === "/" && next === "/") { inLineComment = true; j++; continue; }
    if (ch === "/" && next === "*") { inBlockComment = true; j++; continue; }
    if (ch === '"' || ch === "'" || ch === "`") { inString = ch; continue; }

    if (ch === open) depth++;
    else if (ch === close) {
      depth--;
      if (depth === 0) {
        return source.slice(i, j + 1);
      }
    }
  }
  throw new Error(`Unterminated literal for ${name}`);
}

const out = {};
for (const name of NAMES) {
  const literal = extractLiteral(html, name);
  try {
    // eslint-disable-next-line no-new-func
    const value = new Function(`"use strict"; return (${literal});`)();
    out[name] = value;
    console.log(`OK   ${name} (${Array.isArray(value) ? value.length : 1} items)`);
  } catch (err) {
    console.error(`FAIL ${name}: ${err.message}`);
    throw err;
  }
}

mkdirSync(resolve(root, "data"), { recursive: true });
const outPath = resolve(root, "data", "seed_content.json");
writeFileSync(outPath, JSON.stringify(out, null, 2), "utf8");
console.log(`\nWrote ${outPath}`);
