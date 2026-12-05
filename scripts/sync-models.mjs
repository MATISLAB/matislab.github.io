#!/usr/bin/env node
/**
 * MATIS Lab v3 — Model Repository Aggregator (Section 8)
 * Reads model.yml from walislab model repositories via GitHub API.
 * Excludes any model whose CI status is failing.
 */

import fs from 'node:fs';
import path from 'node:path';

const ORG = process.env.MATIS_GITHUB_ORG || 'walislab';
const TOKEN = process.env.GITHUB_TOKEN;
const OUT_FILE = path.join(process.cwd(), 'public/data/synced-models.json');

async function fetchJson(url) {
  const headers = {
    Accept: 'application/vnd.github+json',
    'User-Agent': 'matis-site-sync',
  };
  if (TOKEN) headers.Authorization = `Bearer ${TOKEN}`;
  const res = await fetch(url, { headers });
  if (!res.ok) return null;
  return res.json();
}

async function main() {
  if (!TOKEN) {
    console.log('[sync-models] GITHUB_TOKEN not set; skipping remote sync.');
    return;
  }

  const repos = await fetchJson(`https://api.github.com/orgs/${ORG}/repos?per_page=100`);
  if (!Array.isArray(repos)) {
    console.warn('[sync-models] Could not list org repos; keeping existing index.');
    return;
  }

  const verified = [];
  for (const repo of repos) {
    if (repo.archived || repo.name === 'walislab.github.io' || repo.name === 'fab-recipes') continue;
    const rawRes = await fetch(
      `https://raw.githubusercontent.com/${ORG}/${repo.name}/${repo.default_branch}/model.yml`
    );
    if (!rawRes.ok) continue;

    // Check latest workflow run status; skip failing models
    const runs = await fetchJson(
      `https://api.github.com/repos/${ORG}/${repo.name}/actions/runs?per_page=1`
    );
    const latest = runs?.workflow_runs?.[0];
    if (latest && latest.conclusion && latest.conclusion !== 'success') {
      console.warn(`[sync-models] Excluding ${repo.name}: latest CI conclusion = ${latest.conclusion}`);
      continue;
    }

    const yamlText = await rawRes.text();
    verified.push({
      repo: repo.name,
      url: repo.html_url,
      defaultBranch: repo.default_branch,
      modelYml: yamlText,
    });
  }

  fs.mkdirSync(path.dirname(OUT_FILE), { recursive: true });
  fs.writeFileSync(OUT_FILE, JSON.stringify({ syncedAt: new Date().toISOString(), models: verified }, null, 2));
  console.log(`[sync-models] Synced ${verified.length} verified model repo(s).`);
}

main().catch((err) => {
  console.error('[sync-models] Error:', err);
  process.exit(1);
});
