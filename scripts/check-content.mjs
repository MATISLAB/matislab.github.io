#!/usr/bin/env node
/**
 * MATIS Lab v3 — Provenance, Placeholder, and Privacy Guard (Sections 7.1, 7.3, 9)
 * Fails the build if:
 *  - Any blocked file path/extension exists (*.gds, *.oas, *traveler*, *recipe*, *sop*)
 *  - Any People content or /people route exists
 *  - Any content entry or data file lacks a non-empty `source` field
 *  - Any content/data file contains forbidden strings (TODO, PLACEHOLDER, lorem, MATIS-M0)
 *  - PUBLIC_ALLOW_PLACEHOLDERS=false and any source/public file references PLACEHOLDER
 */

import fs from 'node:fs';
import path from 'node:path';

const ROOT = process.cwd();
const ALLOW_PLACEHOLDERS = process.env.PUBLIC_ALLOW_PLACEHOLDERS !== 'false';

const BLOCKED_NAME_RE = /(\.gds$|\.oas$|traveler|recipe|sop)/i;
const FORBIDDEN_CONTENT_RE = /\b(TODO|PLACEHOLDER|lorem|MATIS-M0\d*)\b/i;

const errors = [];

function walk(dir, onFile) {
  if (!fs.existsSync(dir)) return;
  for (const entry of fs.readdirSync(dir, { withFileTypes: true })) {
    if (entry.name === 'node_modules' || entry.name === '.git' || entry.name === 'dist' || entry.name === '.astro' || entry.name === 'Lab1') {
      continue;
    }
    const full = path.join(dir, entry.name);
    if (entry.isDirectory()) {
      walk(full, onFile);
    } else if (entry.isFile()) {
      onFile(full, path.relative(ROOT, full));
    }
  }
}

function parseFrontmatter(raw) {
  const match = raw.match(/^---\r?\n([\s\S]*?)\r?\n---/);
  if (!match) return null;
  return match[1];
}

// 1. Privacy & path blocklist across entire repo
walk(ROOT, (_full, rel) => {
  if (rel === 'scripts/check-content.mjs' || rel === '.github/workflows/guards.yml' || rel === 'MATIS_MASTER_PLAN_v3.md') {
    return;
  }
  if (BLOCKED_NAME_RE.test(rel)) {
    errors.push(`Blocked private/fab file pattern detected: ${rel}`);
  }
});

// 2. No People content or route
if (fs.existsSync(path.join(ROOT, 'src/content/people'))) {
  errors.push('Forbidden directory exists: src/content/people (People removed by spec)');
}
if (fs.existsSync(path.join(ROOT, 'src/pages/people.astro')) || fs.existsSync(path.join(ROOT, 'src/pages/people'))) {
  errors.push('Forbidden route exists: /people (People removed by spec)');
}

// 3. Content collections provenance & forbidden strings
const contentDir = path.join(ROOT, 'src/content');
walk(contentDir, (full, rel) => {
  if (!/\.(md|mdx)$/i.test(rel)) return;
  const raw = fs.readFileSync(full, 'utf8');
  const fm = parseFrontmatter(raw);
  if (!fm) {
    errors.push(`Missing YAML frontmatter in ${rel}`);
    return;
  }
  const sourceMatch = fm.match(/^source:\s*(.+)$/m);
  if (!sourceMatch || !sourceMatch[1].replace(/['"]/g, '').trim()) {
    errors.push(`Missing or empty \`source\` field in ${rel}`);
  }
  const forbidden = raw.match(FORBIDDEN_CONTENT_RE);
  if (forbidden) {
    errors.push(`Forbidden token "${forbidden[0]}" found in ${rel}`);
  }
});

// 4. Device data files in public/data/
const dataDir = path.join(ROOT, 'public/data');
walk(dataDir, (full, rel) => {
  if (!/\.json$/i.test(rel)) return;
  const raw = fs.readFileSync(full, 'utf8');
  let parsed;
  try {
    parsed = JSON.parse(raw);
  } catch (err) {
    errors.push(`Invalid JSON in ${rel}: ${err.message}`);
    return;
  }
  if (path.basename(rel) === 'devices.json') {
    if (!Array.isArray(parsed.devices)) {
      errors.push(`public/data/devices.json must contain a "devices" array`);
    }
  } else {
    if (!parsed.source || typeof parsed.source !== 'string' || !parsed.source.trim()) {
      errors.push(`Missing or empty "source" field in ${rel}`);
    }
    if (Array.isArray(parsed.cycles)) {
      for (let i = 0; i < parsed.cycles.length; i++) {
        const c = parsed.cycles[i];
        if (!Array.isArray(c.V) || !Array.isArray(c.I) || c.V.length !== c.I.length) {
          errors.push(`${rel} cycle[${i}] must have equal-length V and I arrays`);
        }
        if (c.state && (!Array.isArray(c.state) || c.state.length !== c.V.length)) {
          errors.push(`${rel} cycle[${i}].state length must match V`);
        }
      }
    }
  }
  const forbidden = raw.match(FORBIDDEN_CONTENT_RE);
  if (forbidden) {
    errors.push(`Forbidden token "${forbidden[0]}" found in ${rel}`);
  }
});

// 5. Strict placeholder guard for production builds
if (!ALLOW_PLACEHOLDERS) {
  walk(path.join(ROOT, 'src'), (full, rel) => {
    if (!/\.(astro|ts|tsx|js|mjs|css|md|mdx)$/i.test(rel)) return;
    const raw = fs.readFileSync(full, 'utf8');
    if (/\bPLACEHOLDER\b/.test(raw)) {
      errors.push(`Production build blocked: "PLACEHOLDER" referenced in ${rel}`);
    }
  });
}

if (errors.length > 0) {
  console.error('\n[check-content] FAILED:\n');
  for (const e of errors) {
    console.error(`  - ${e}`);
  }
  console.error('');
  process.exit(1);
}

console.log('[check-content] OK — provenance, privacy, and placeholder checks passed.');
