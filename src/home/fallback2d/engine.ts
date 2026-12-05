import { CrossbarSNN, SNN_COLS, SNN_ROWS } from '../snn';
import { onThemeTokensChange, readThemeTokens } from '../tokens';

export interface Fallback2DController {
  snn: CrossbarSNN;
  dispose: () => void;
}

function smoothstep(e0: number, e1: number, x: number): number {
  const t = Math.min(1, Math.max(0, (x - e0) / (e1 - e0)));
  return t * t * (3 - 2 * t);
}

/**
 * T1 2D Canvas Fallback: one continuous nested pullback (no hard cuts).
 */
export function mountFallback2D(
  canvas: HTMLCanvasElement,
  sceneZone: HTMLElement
): Fallback2DController {
  const ctx = canvas.getContext('2d');
  const snn = new CrossbarSNN();
  if (!ctx) {
    return { snn, dispose: () => {} };
  }

  let disposed = false;
  let isVisible = false;
  let rafId = 0;
  let tokens = readThemeTokens();
  let targetProgress = 0;
  let visualProgress = 0;
  let lastTime = performance.now();
  let snnAccum = 0;
  let activeChapter = -1;

  const scaleEl = document.querySelector('[data-scale-bar]');
  const unsub = onThemeTokensChange((t) => {
    tokens = t;
  });

  function updateScroll() {
    const rect = sceneZone.getBoundingClientRect();
    const total = Math.max(1, rect.height - window.innerHeight);
    targetProgress = Math.min(1, Math.max(0, -rect.top / total));
  }
  window.addEventListener('scroll', updateScroll, { passive: true });
  updateScroll();

  const observer = new IntersectionObserver(
    (entries) => {
      isVisible = entries.some((e) => e.isIntersecting);
      if (isVisible && !rafId && !disposed) {
        lastTime = performance.now();
        rafId = requestAnimationFrame(loop);
      }
    },
    { threshold: 0.01 }
  );
  observer.observe(sceneZone);

  function loop(now: number) {
    if (disposed || !isVisible) {
      rafId = 0;
      return;
    }

    const dt = Math.min(0.1, (now - lastTime) / 1000);
    lastTime = now;
    visualProgress += (targetProgress - visualProgress) * (1 - Math.exp(-dt * 5.7));

    const dpr = Math.min(window.devicePixelRatio || 1, 1.5);
    const w = window.innerWidth;
    const h = window.innerHeight;
    if (canvas.width !== Math.floor(w * dpr) || canvas.height !== Math.floor(h * dpr)) {
      canvas.width = Math.floor(w * dpr);
      canvas.height = Math.floor(h * dpr);
    }

    const pAct2 = Math.min(1, visualProgress / 0.40);
    const chIdx = Math.min(2, Math.floor(pAct2 * 3));
    if (visualProgress < 0.45 && chIdx !== activeChapter) {
      activeChapter = chIdx;
      window.dispatchEvent(new CustomEvent('matis:chapter-change', { detail: { index: chIdx } }));
    }

    snnAccum += dt;
    if (snnAccum >= 0.025) {
      snnAccum = 0;
      snn.step();
      if (visualProgress >= 0.35 && visualProgress <= 0.78) {
        window.dispatchEvent(new CustomEvent('matis:snn-tick', { detail: { snn } }));
      }
    }

    const pullbackT = smoothstep(0.32, 1.0, visualProgress);
    const zoom = Math.exp(-pullbackT * 2.35);

    ctx!.save();
    ctx!.scale(dpr, dpr);
    ctx!.clearRect(0, 0, w, h);

    const cx = w * 0.64;
    const cy = h * 0.5;
    ctx!.translate(cx, cy);
    ctx!.scale(zoom, zoom);

    // 1. Wafer + Die + Probe needles (outermost physical scale, always present)
    ctx!.strokeStyle = tokens.ink;
    ctx!.lineWidth = 1.25 / zoom;
    ctx!.beginPath();
    ctx!.arc(0, 0, 1100, 0, Math.PI * 2);
    ctx!.stroke();
    ctx!.strokeRect(-260, -260, 520, 520);
    ctx!.strokeStyle = tokens.acc;
    ctx!.beginPath();
    ctx!.moveTo(-1250, -320);
    ctx!.lineTo(-220, -80);
    ctx!.moveTo(1250, 320);
    ctx!.lineTo(220, 80);
    ctx!.stroke();

    // 2. 8x5 Crossbar nested inside the die
    const cell = 56;
    const startX = -((SNN_COLS - 1) * cell) / 2;
    const startY = -((SNN_ROWS - 1) * cell) / 2;
    for (let r = 0; r < SNN_ROWS; r++) {
      for (let c = 0; c < SNN_COLS; c++) {
        const wVal = snn.weights[r * SNN_COLS + c];
        ctx!.fillStyle = wVal > 0.55 ? tokens.acc : tokens.mute;
        const rad = 6 + wVal * 10;
        ctx!.beginPath();
        ctx!.arc(startX + c * cell, startY + r * cell, rad, 0, Math.PI * 2);
        ctx!.fill();
      }
    }

    // 3. Device Stack at center (0, 0)
    ctx!.strokeStyle = tokens.ink;
    ctx!.fillStyle = tokens.surface;
    ctx!.lineWidth = 1.25;
    ctx!.fillRect(-90, -50, 180, 26);
    ctx!.strokeRect(-90, -50, 180, 26);
    ctx!.fillStyle = tokens.minor;
    ctx!.fillRect(-90, -24, 180, 48);
    ctx!.strokeRect(-90, -24, 180, 48);
    ctx!.fillStyle = tokens.surface;
    ctx!.fillRect(-90, 24, 180, 26);
    ctx!.strokeRect(-90, 24, 180, 26);
    ctx!.strokeStyle = tokens.acc;
    ctx!.lineWidth = 3;
    ctx!.beginPath();
    ctx!.moveTo(0, -24);
    ctx!.lineTo(0, 24);
    ctx!.stroke();

    ctx!.restore();

    if (scaleEl) {
      if (visualProgress < 0.40) scaleEl.textContent = 'SCALE · 50 NM (2D)';
      else if (visualProgress < 0.72) scaleEl.textContent = 'SCALE · 5 µM (2D)';
      else scaleEl.textContent = 'SCALE · 100 MM WAFER (2D)';
    }

    rafId = requestAnimationFrame(loop);
  }

  return {
    snn,
    dispose() {
      disposed = true;
      if (rafId) cancelAnimationFrame(rafId);
      observer.disconnect();
      window.removeEventListener('scroll', updateScroll);
      unsub();
    },
  };
}
