import { onThemeTokensChange, readThemeTokens } from './tokens';

export interface BranchSegment {
  points: Array<[number, number]>;
  isTrunk: boolean;
}

/**
 * Generates a stochastic branching dendritic filament (main trunk + secondary dendrites).
 */
export function createDendriticFilament(depth = 5, roughness = 0.16): BranchSegment[] {
  function sub(
    x0: number,
    y0: number,
    x1: number,
    y1: number,
    d: number,
    r: number
  ): Array<[number, number]> {
    if (d === 0) return [[x0, y0], [x1, y1]];
    const mx = (x0 + x1) * 0.5;
    const my = (y0 + y1) * 0.5 + (Math.random() - 0.5) * r;
    return sub(x0, y0, mx, my, d - 1, r * 0.55).concat(
      sub(mx, my, x1, y1, d - 1, r * 0.55).slice(1)
    );
  }

  const trunk = sub(0, 0, 1, 0, depth, roughness);
  const branches: BranchSegment[] = [{ points: trunk, isTrunk: true }];

  // Add 6 stochastic secondary dendrite forks off the main trunk
  for (let b = 0; b < 6; b++) {
    const startIdx = Math.floor(((b + 1) / 7) * (trunk.length - 4)) + 2;
    const [sx, sy] = trunk[startIdx];
    const dir = b % 2 === 0 ? 1 : -1;
    const ex = Math.min(0.96, sx + 0.08 + Math.random() * 0.1);
    const ey = sy + dir * (0.14 + Math.random() * 0.18);
    branches.push({
      points: sub(sx, sy, ex, ey, 3, roughness * 0.45),
      isTrunk: false,
    });
  }

  return branches;
}

/**
 * Act I Hero Live Filament Baseline (positioned directly below MATIS Lab):
 * Renders the stochastic branching filament with subtle breathing and moving electrons.
 */
export function mountHeroBaseline(
  canvas: HTMLCanvasElement,
  branches: BranchSegment[]
): () => void {
  const ctx = canvas.getContext('2d');
  if (!ctx) return () => {};

  const reduced = window.matchMedia('(prefers-reduced-motion: reduce)').matches;
  let tokens = readThemeTokens();
  let disposed = false;
  let isVisible = true;
  let rafId = 0;

  const trunk = branches.find((b) => b.isTrunk)?.points ?? [[0, 0], [1, 0]];
  const electrons = [0.05, 0.28, 0.52, 0.77];

  const unsub = onThemeTokensChange((t) => {
    tokens = t;
    if (reduced) draw(0);
  });

  const observer = new IntersectionObserver(
    (entries) => {
      isVisible = entries.some((e) => e.isIntersecting);
      if (isVisible && !reduced && !rafId && !disposed) {
        rafId = requestAnimationFrame(loop);
      }
    },
    { threshold: 0.01 }
  );
  observer.observe(canvas);

  function draw(now: number) {
    const dpr = Math.min(window.devicePixelRatio || 1, 2);
    const w = canvas.clientWidth || 640;
    const h = canvas.clientHeight || 64;
    if (canvas.width !== Math.floor(w * dpr) || canvas.height !== Math.floor(h * dpr)) {
      canvas.width = Math.floor(w * dpr);
      canvas.height = Math.floor(h * dpr);
    }

    ctx!.save();
    ctx!.scale(dpr, dpr);
    ctx!.clearRect(0, 0, w, h);

    const breath = reduced ? 0 : Math.sin(now * 0.0022) * 3.0;
    const ampY = 48 + breath;

    // Draw secondary dendrites first
    for (const seg of branches) {
      if (seg.isTrunk) continue;
      ctx!.strokeStyle = tokens.acc;
      ctx!.globalAlpha = 0.35;
      ctx!.lineWidth = 1;
      ctx!.beginPath();
      for (let i = 0; i < seg.points.length; i++) {
        const [px, py] = seg.points[i];
        const x = px * w;
        const y = h * 0.5 + py * ampY;
        if (i === 0) ctx!.moveTo(x, y);
        else ctx!.lineTo(x, y);
      }
      ctx!.stroke();
    }

    // Draw main conductive filament trunk
    ctx!.globalAlpha = 0.85;
    ctx!.strokeStyle = tokens.ink;
    ctx!.lineWidth = 1.6;
    ctx!.beginPath();
    for (let i = 0; i < trunk.length; i++) {
      const [px, py] = trunk[i];
      const x = px * w;
      const y = h * 0.5 + py * ampY;
      if (i === 0) ctx!.moveTo(x, y);
      else ctx!.lineTo(x, y);
    }
    ctx!.stroke();
    ctx!.globalAlpha = 1;

    // Moving electrons along the filament
    if (!reduced) {
      for (const offset of electrons) {
        const t = (now * 0.00028 + offset) % 1;
        const idx = Math.min(trunk.length - 1, Math.floor(t * trunk.length));
        const [px, py] = trunk[idx];
        const ex = px * w;
        const ey = h * 0.5 + py * ampY;

        ctx!.fillStyle = tokens.acc;
        ctx!.globalAlpha = 0.25;
        ctx!.beginPath();
        ctx!.arc(ex, ey, 7, 0, Math.PI * 2);
        ctx!.fill();

        ctx!.globalAlpha = 1;
        ctx!.beginPath();
        ctx!.arc(ex, ey, 2.8, 0, Math.PI * 2);
        ctx!.fill();
      }
    }

    ctx!.restore();
  }

  function loop(now: number) {
    if (disposed || !isVisible) {
      rafId = 0;
      return;
    }
    draw(now);
    rafId = requestAnimationFrame(loop);
  }

  if (reduced) {
    draw(0);
  } else {
    rafId = requestAnimationFrame(loop);
  }

  return () => {
    disposed = true;
    if (rafId) cancelAnimationFrame(rafId);
    observer.disconnect();
    unsub();
  };
}
