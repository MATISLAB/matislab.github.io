export type QualityTier = 'T3' | 'T2' | 'T1' | 'T0';

const STORAGE_KEY = 'matis-tier-cap';

export function detectInitialTier(): QualityTier {
  const params = new URLSearchParams(window.location.search);
  const forced = params.get('tier');
  if (forced === 'T0' || forced === 'T1' || forced === 'T2' || forced === 'T3') {
    return forced;
  }

  const reduced = window.matchMedia('(prefers-reduced-motion: reduce)').matches;
  const conn = (navigator as Navigator & { connection?: { saveData?: boolean } }).connection;
  if (reduced || conn?.saveData) {
    return 'T0';
  }

  // Respect prior governor downgrade to T2 in this session (never lock WebGL out to T1/T0)
  const stored = sessionStorage.getItem(STORAGE_KEY) as QualityTier | null;
  if (stored === 'T2') {
    return stored;
  }

  // Check WebGL2 availability
  let hasWebGL2 = false;
  try {
    const c = document.createElement('canvas');
    hasWebGL2 = Boolean(c.getContext('webgl2'));
  } catch {
    hasWebGL2 = false;
  }
  if (!hasWebGL2) return 'T1';

  const coarse = window.matchMedia('(pointer: coarse)').matches;
  const mem = (navigator as Navigator & { deviceMemory?: number }).deviceMemory ?? 4;
  const cores = navigator.hardwareConcurrency ?? 4;

  if (coarse || mem < 4 || cores < 4) {
    return 'T2';
  }
  return 'T3';
}

export function stepDownTier(current: QualityTier): QualityTier {
  const next: QualityTier =
    current === 'T3' ? 'T2' : current === 'T2' ? 'T1' : 'T0';
  sessionStorage.setItem(STORAGE_KEY, next);
  return next;
}

export class FpsGovernor {
  private frames = 0;
  private windowStart = 0;
  private initialDone = false;
  private lastFps = 60;

  constructor(
    private getTier: () => QualityTier,
    private onDowngrade: (next: QualityTier) => void
  ) {}

  reset(): void {
    this.frames = 0;
    this.windowStart = 0;
  }

  tick(now: number): number {
    if (document.hidden) {
      this.reset();
      return this.lastFps;
    }
    if (this.windowStart === 0) {
      this.windowStart = now;
      return this.lastFps;
    }
    this.frames++;
    const elapsed = now - this.windowStart;
    // Ignore stale windows after tab sleep / idle
    if (elapsed > 15000) {
      this.reset();
      return this.lastFps;
    }
    const thresholdMs = this.initialDone ? 5000 : 1500;
    const minFrames = this.initialDone ? 30 : 90;

    if (elapsed >= thresholdMs && this.frames >= minFrames) {
      this.lastFps = (this.frames * 1000) / elapsed;
      this.frames = 0;
      this.windowStart = now;
      this.initialDone = true;

      const current = this.getTier();
      // Only step down T3 -> T2 under sustained load; never kill WebGL into T1/T0 on idle
      if (this.lastFps < 28 && current === 'T3') {
        this.onDowngrade(stepDownTier(current));
      }
    }
    return this.lastFps;
  }

  get fps(): number {
    return this.lastFps;
  }
}
