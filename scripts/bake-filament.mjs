#!/usr/bin/env node
/**
 * Build-time Dielectric Breakdown Model (DBM) SVG Filament Baker (Section 6, Act 0)
 * Solves the 120x48 lattice once at build time and writes 3 deterministic SVG path variants
 * into src/home/baked-filament.json so Act 0 needs zero runtime solver.
 */

import fs from 'node:fs';
import path from 'node:path';

function mulberry32(seed) {
  return function () {
    let t = (seed += 0x6d2b79f5);
    t = Math.imul(t ^ (t >>> 15), t | 1);
    t ^= t + Math.imul(t ^ (t >>> 7), t | 61);
    return ((t ^ (t >>> 14)) >>> 0) / 4294967296;
  };
}

function solveDbmSvg(seed) {
  const W = 120;
  const H = 48;
  const rand = mulberry32(seed);
  const phi = new Float32Array(W * H);
  const cluster = new Uint8Array(W * H);
  const parent = new Int32Array(W * H).fill(-1);
  const cells = [];

  for (let y = 0; y < H; y++) {
    cluster[y * W + 0] = 1;
    cluster[y * W + (W - 1)] = 2;
    phi[y * W + (W - 1)] = 1.0;
  }
  for (let y = 0; y < H; y++) {
    for (let x = 1; x < W - 1; x++) phi[y * W + x] = x / (W - 1);
  }

  const dirs = [
    [1, 0],
    [-1, 0],
    [0, 1],
    [0, -1],
  ];
  const midY = Math.floor(H / 2);
  cluster[midY * W + 1] = 1;
  cluster[midY * W + (W - 2)] = 2;
  cells.push({ idx: midY * W + 1, x: 1, y: midY });
  cells.push({ idx: midY * W + (W - 2), x: W - 2, y: midY });

  let bridgeLeft = -1;
  let bridgeRight = -1;

  for (let iter = 2; iter < 2500 && bridgeLeft === -1; iter++) {
    for (let s = 0; s < 10; s++) {
      for (let y = 1; y < H - 1; y++) {
        for (let x = 1; x < W - 1; x++) {
          const idx = y * W + x;
          if (!cluster[idx]) {
            phi[idx] = 0.25 * (phi[idx - 1] + phi[idx + 1] + phi[idx - W] + phi[idx + W]);
          }
        }
      }
    }

    const candidates = [];
    let totalW = 0;
    for (let y = 3; y < H - 3; y++) {
      for (let x = 1; x < W - 1; x++) {
        const idx = y * W + x;
        if (cluster[idx]) continue;
        let pL = -1;
        let pR = -1;
        for (const [dx, dy] of dirs) {
          const n = (y + dy) * W + (x + dx);
          if (cluster[n] === 1 && pL === -1) pL = n;
          if (cluster[n] === 2 && pR === -1) pR = n;
        }
        if (pL === -1 && pR === -1) continue;
        if (pL !== -1 && pR !== -1) {
          cluster[idx] = 1;
          parent[idx] = pL;
          bridgeLeft = idx;
          bridgeRight = pR;
          cells.push({ idx, x, y });
          break;
        }
        const side = pL !== -1 ? 1 : 2;
        const pIdx = pL !== -1 ? pL : pR;
        const p = side === 1 ? phi[idx] : 1 - phi[idx];
        const w = Math.pow(Math.max(0.005, p), 1.25);
        candidates.push({ idx, x, y, w, side, pIdx });
        totalW += w;
      }
      if (bridgeLeft !== -1) break;
    }
    if (bridgeLeft !== -1 || candidates.length === 0) break;

    let r = rand() * totalW;
    let chosen = candidates[candidates.length - 1];
    for (const c of candidates) {
      r -= c.w;
      if (r <= 0) {
        chosen = c;
        break;
      }
    }
    cluster[chosen.idx] = chosen.side;
    parent[chosen.idx] = chosen.pIdx;
    phi[chosen.idx] = chosen.side === 1 ? 0 : 1;
    cells.push({ idx: chosen.idx, x: chosen.x, y: chosen.y });
  }

  const trunkSet = new Set();
  for (const start of [bridgeLeft, bridgeRight]) {
    let cur = start;
    let g = 0;
    while (cur !== -1 && g++ < W * H) {
      trunkSet.add(cur);
      cur = parent[cur];
    }
  }

  const trunkPts = cells
    .filter((c) => trunkSet.has(c.idx))
    .sort((a, b) => a.x - b.x)
    .map((c) => [Number(((c.x / (W - 1)) * 600).toFixed(1)), Number((60 + (c.y - midY) * 2.2).toFixed(1))]);

  const d = trunkPts.map(([x, y], i) => `${i === 0 ? 'M' : 'L'}${x},${y}`).join(' ');
  return { d, points: trunkPts };
}

const variants = [solveDbmSvg(4219), solveDbmSvg(7331), solveDbmSvg(9001)];
const outPath = path.join(process.cwd(), 'src/home/baked-filament.json');
fs.writeFileSync(outPath, JSON.stringify({ viewBox: '0 0 600 120', variants }, null, 2));
console.log(`[bake-filament] Wrote 3 DBM SVG variants to ${outPath}`);
