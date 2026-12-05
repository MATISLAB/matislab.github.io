import { createDendriticFilament, type BranchSegment } from './hero';
import { readThemeTokens } from './tokens';

export interface LoaderOptions {
  canvas: HTMLCanvasElement;
  root: HTMLElement;
  skipBtn: HTMLButtonElement;
  statusEl: HTMLElement;
  voltageEl: HTMLElement;
  currentEl: HTMLElement;
  waitForChunk: Promise<unknown>;
  onComplete: (branches: BranchSegment[]) => void;
}

export function initElectroformingLoader(opts: LoaderOptions): void {
  const { canvas, root, skipBtn, statusEl, voltageEl, currentEl, waitForChunk, onComplete } = opts;

  const branches = createDendriticFilament(5, 0.16);
  const trunk = branches.find((b) => b.isTrunk)!.points;

  const reduced = window.matchMedia('(prefers-reduced-motion: reduce)').matches;
  const params = new URLSearchParams(window.location.search);
  const forceReplay = params.get('replay') === '1';
  const alreadySeen = sessionStorage.getItem('matis-intro-seen') === '1';

  if (reduced || (alreadySeen && !forceReplay)) {
    root.hidden = true;
    document.body.style.overflow = '';
    onComplete(branches);
    return;
  }

  document.body.style.overflow = 'hidden';
  const ctx = canvas.getContext('2d');
  if (!ctx) {
    root.hidden = true;
    document.body.style.overflow = '';
    onComplete(branches);
    return;
  }

  let finished = false;
  let bridgedAt = 0;
  let realReady = false;
  const startTime = performance.now();
  const MIN_MS = 2300;

  Promise.all([
    document.fonts?.ready ?? Promise.resolve(),
    new Promise<void>((res) => {
      if (document.readyState === 'complete') res();
      else window.addEventListener('load', () => res(), { once: true });
    }),
    waitForChunk.catch(() => undefined),
  ]).then(() => {
    realReady = true;
  });

  function finish() {
    if (finished) return;
    finished = true;
    sessionStorage.setItem('matis-intro-seen', '1');
    root.classList.add('is-bridged');
    onComplete(branches);
    setTimeout(() => {
      root.hidden = true;
      document.body.style.overflow = '';
    }, 360);
  }

  skipBtn.addEventListener('click', finish);

  function frame(now: number) {
    if (finished) return;
    const dpr = Math.min(window.devicePixelRatio || 1, 2);
    const w = canvas.clientWidth;
    const h = canvas.clientHeight;
    if (canvas.width !== Math.floor(w * dpr) || canvas.height !== Math.floor(h * dpr)) {
      canvas.width = Math.floor(w * dpr);
      canvas.height = Math.floor(h * dpr);
    }

    const elapsed = now - startTime;
    const timeFrac = Math.min(1, elapsed / MIN_MS);
    const progress = realReady ? timeFrac : Math.min(0.88, timeFrac * 0.9);

    if (progress >= 1 && realReady && bridgedAt === 0) {
      bridgedAt = now;
      statusEl.textContent = 'SET · FILAMENT BRIDGED';
    }

    const handoffT = bridgedAt > 0 ? Math.min(1, (now - bridgedAt) / 480) : 0;
    const retract = handoffT * 84;

    const tokens = readThemeTokens();
    ctx!.save();
    ctx!.scale(dpr, dpr);
    ctx!.clearRect(0, 0, w, h);

    // Stochastic oxide forming horizontally moving closer; starts slightly blurry and sharpens
    const blurPx = Math.max(0, (1 - progress) * 4.5);
    ctx!.filter = blurPx > 0.2 ? `blur(${blurPx.toFixed(1)}px)` : 'none';

    const padX = Math.max(48, w * 0.14);
    const yMid = h * 0.5;
    const span = w - padX * 2;
    const halfSpan = span * 0.5;

    // Retracting electrodes
    ctx!.strokeStyle = tokens.ink;
    ctx!.globalAlpha = Math.max(0, 1 - handoffT);
    ctx!.lineWidth = 1.6;
    ctx!.beginPath();
    ctx!.moveTo(padX - retract, yMid - 32);
    ctx!.lineTo(padX - retract, yMid + 32);
    ctx!.moveTo(w - padX + retract, yMid - 32);
    ctx!.lineTo(w - padX + retract, yMid + 32);
    ctx!.stroke();
    ctx!.globalAlpha = 1;

    // Horizontal stochastic oxide/filament growth from BOTH sides moving closer
    const reach = progress * 0.52;
    ctx!.strokeStyle = tokens.acc;
    ctx!.lineWidth = 2.0;
    ctx!.beginPath();
    for (let i = 0; i < trunk.length; i++) {
      const [px, py] = trunk[i];
      if (px > reach && px < 1 - reach) continue;
      const x = padX + px * span;
      const y = yMid + py * 110;
      if (i === 0 || (px >= 1 - reach && trunk[i - 1][0] < 1 - reach)) {
        ctx!.moveTo(x, y);
      } else {
        ctx!.lineTo(x, y);
      }
    }
    ctx!.stroke();

    // Secondary dendritic branches
    ctx!.lineWidth = 1.1;
    ctx!.globalAlpha = 0.55;
    for (const seg of branches) {
      if (seg.isTrunk) continue;
      const startX = seg.points[0][0];
      if (startX > reach && startX < 1 - reach) continue;
      ctx!.beginPath();
      for (let i = 0; i < seg.points.length; i++) {
        const [px, py] = seg.points[i];
        const x = padX + px * span;
        const y = yMid + py * 110;
        if (i === 0) ctx!.moveTo(x, y);
        else ctx!.lineTo(x, y);
      }
      ctx!.stroke();
    }
    ctx!.globalAlpha = 1;

    // Moving electrons along the growing segments
    ctx!.filter = 'none';
    for (const eOff of [0.1, 0.35, 0.65, 0.9]) {
      const t = (now * 0.0004 + eOff) % 1;
      const idx = Math.min(trunk.length - 1, Math.floor(t * trunk.length));
      const [px, py] = trunk[idx];
      if (px <= reach || px >= 1 - reach) {
        const ex = padX + px * span;
        const ey = yMid + py * 110;
        ctx!.fillStyle = tokens.ink;
        ctx!.beginPath();
        ctx!.arc(ex, ey, 2.4, 0, Math.PI * 2);
        ctx!.fill();
      }
    }

    void halfSpan;
    ctx!.restore();

    const vForm = (progress * 2.4).toFixed(2);
    const jitter = progress < 0.96 ? (0.4 + Math.random() * 14.2).toFixed(1) : '100.0';
    voltageEl.textContent = `V_FORM +${vForm} V`;
    currentEl.textContent = progress >= 0.96 ? 'I_CC = 100 µA (CLAMP)' : `I_PRE = ${jitter} µA`;

    if (handoffT >= 1) {
      finish();
      return;
    }

    requestAnimationFrame(frame);
  }

  requestAnimationFrame(frame);
}
