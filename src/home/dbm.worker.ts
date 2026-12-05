/**
 * Dielectric Breakdown Model (DBM) Web Worker
 * Solves Laplace potential on a 160x60 lattice between two electrodes
 * and reconstructs the exact unbroken bridging trunk (order: 0) via parent pointers.
 */

export interface DbmCell {
  x: number; // normalized [-1, 1] (top/left -> bottom/right)
  y: number; // normalized [-0.45, 0.45]
  order: number; // 0 = unbroken bridging trunk, 1 = side dendrite
  step: number;
}

function mulberry32(seed: number) {
  return function () {
    let t = (seed += 0x6d2b79f5);
    t = Math.imul(t ^ (t >>> 15), t | 1);
    t ^= t + Math.imul(t ^ (t >>> 7), t | 61);
    return ((t ^ (t >>> 14)) >>> 0) / 4294967296;
  };
}

function solveDbm(seed = 4219): DbmCell[] {
  const W = 120;
  const H = 48;
  const rand = mulberry32(seed);
  const phi = new Float32Array(W * H);
  const cluster = new Uint8Array(W * H); // 1 = TE, 2 = BE
  const parent = new Int32Array(W * H).fill(-1);
  const growthOrder: Array<{ idx: number; x: number; y: number; step: number }> = [];

  for (let y = 0; y < H; y++) {
    cluster[y * W + 0] = 1;
    cluster[y * W + (W - 1)] = 2;
    phi[y * W + (W - 1)] = 1.0;
  }

  for (let y = 0; y < H; y++) {
    for (let x = 1; x < W - 1; x++) {
      phi[y * W + x] = x / (W - 1);
    }
  }

  const dirs = [
    [1, 0],
    [-1, 0],
    [0, 1],
    [0, -1],
  ];

  const midY = Math.floor(H / 2);
  const startTE = midY * W + 1;
  cluster[startTE] = 1;
  phi[startTE] = 0;
  growthOrder.push({ idx: startTE, x: 1, y: midY, step: 0 });

  const startBE = midY * W + (W - 2);
  cluster[startBE] = 2;
  phi[startBE] = 1;
  growthOrder.push({ idx: startBE, x: W - 2, y: midY, step: 1 });

  let bridgeLeft = -1;
  let bridgeRight = -1;
  const eta = 1.5;

  for (let iter = 2; iter < 650 && bridgeLeft === -1; iter++) {
    for (let s = 0; s < 14; s++) {
      for (let y = 1; y < H - 1; y++) {
        for (let x = 1; x < W - 1; x++) {
          const idx = y * W + x;
          if (cluster[idx]) continue;
          phi[idx] = 0.25 * (phi[idx - 1] + phi[idx + 1] + phi[idx - W] + phi[idx + W]);
        }
      }
    }

    const candidates: Array<{ idx: number; x: number; y: number; weight: number; side: number; pIdx: number }> = [];
    let totalWeight = 0;

    for (let y = 3; y < H - 3; y++) {
      for (let x = 1; x < W - 1; x++) {
        const idx = y * W + x;
        if (cluster[idx]) continue;

        let pLeft = -1;
        let pRight = -1;
        for (const [dx, dy] of dirs) {
          const nIdx = (y + dy) * W + (x + dx);
          if (cluster[nIdx] === 1 && pLeft === -1) pLeft = nIdx;
          if (cluster[nIdx] === 2 && pRight === -1) pRight = nIdx;
        }
        if (pLeft === -1 && pRight === -1) continue;

        if (pLeft !== -1 && pRight !== -1) {
          cluster[idx] = 1;
          parent[idx] = pLeft;
          bridgeLeft = idx;
          bridgeRight = pRight;
          growthOrder.push({ idx, x, y, step: iter });
          break;
        }

        const side = pLeft !== -1 ? 1 : 2;
        const pIdx = pLeft !== -1 ? pLeft : pRight;
        const p = side === 1 ? phi[idx] : 1 - phi[idx];
        const w = Math.pow(Math.max(0.002, p), eta);
        candidates.push({ idx, x, y, weight: w, side, pIdx });
        totalWeight += w;
      }
      if (bridgeLeft !== -1) break;
    }

    if (bridgeLeft !== -1 || candidates.length === 0) break;

    let r = rand() * totalWeight;
    let chosen = candidates[candidates.length - 1];
    for (const c of candidates) {
      r -= c.weight;
      if (r <= 0) {
        chosen = c;
        break;
      }
    }

    cluster[chosen.idx] = chosen.side;
    parent[chosen.idx] = chosen.pIdx;
    phi[chosen.idx] = chosen.side === 1 ? 0 : 1;
    growthOrder.push({ idx: chosen.idx, x: chosen.x, y: chosen.y, step: iter });
  }

  // Reconstruct the exact unbroken bridging trunk via parent pointers
  const trunkSet = new Set<number>();
  for (const start of [bridgeLeft, bridgeRight]) {
    let cur = start;
    let guard = 0;
    while (cur !== -1 && guard++ < W * H) {
      trunkSet.add(cur);
      cur = parent[cur];
    }
  }

  return growthOrder.map((g) => ({
    x: (g.x / (W - 1)) * 2 - 1,
    y: ((g.y - midY) / H) * 0.9,
    order: trunkSet.has(g.idx) ? 0 : 1,
    step: g.step,
  }));
}

self.onmessage = (e: MessageEvent<{ seed?: number }>) => {
  const cells = solveDbm(e.data?.seed ?? 4219);
  self.postMessage({ cells });
};
