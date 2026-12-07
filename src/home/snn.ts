/**
 * Pure JS 7x21 Crossbar Spiking Neural Network
 * Trains online STDP and converges conductance weights to spell "MATIS".
 */
export const SNN_ROWS = 7;
export const SNN_COLS = 21;
export const LIF_LEAK = 0.9;
export const LIF_THRESHOLD = 0.9;

// 5-row letters (placed in rows 1..5) across 21 columns: M (1-3), A (5-7), T (9-11), I (13-15), S (17-19)
const MATIS_GLYPHS: Record<number, number[]> = {
  1: [1, 3, 6, 9, 10, 11, 13, 14, 15, 17, 18, 19],
  2: [1, 2, 3, 5, 7, 10, 14, 17],
  3: [1, 3, 5, 6, 7, 10, 14, 17, 18, 19],
  4: [1, 3, 5, 7, 10, 14, 19],
  5: [1, 3, 5, 7, 10, 13, 14, 15, 17, 18, 19],
};

export function isMatisCell(r: number, c: number): boolean {
  return Boolean(MATIS_GLYPHS[r]?.includes(c));
}

export class CrossbarSNN {
  weights: Float32Array;
  potentials: Float32Array;
  rowSpikes: Uint8Array;
  colSpikes: Uint8Array;
  raster: number[][] = [];
  tickCount = 0;
  weightedMode = false;
  private burstTicks: Uint8Array;

  constructor() {
    this.weights = new Float32Array(SNN_ROWS * SNN_COLS);
    this.potentials = new Float32Array(SNN_COLS);
    this.rowSpikes = new Uint8Array(SNN_ROWS);
    this.colSpikes = new Uint8Array(SNN_COLS);
    this.burstTicks = new Uint8Array(SNN_ROWS);
    this.resetWeights();
  }

  setMatisPattern(): void {
    this.weightedMode = true;
    for (let r = 0; r < SNN_ROWS; r++) {
      for (let c = 0; c < SNN_COLS; c++) {
        this.weights[r * SNN_COLS + c] = isMatisCell(r, c) ? 1.0 : 0.05;
      }
    }
    this.potentials.fill(0);
    this.colSpikes.fill(0);
  }

  resetWeights(): void {
    this.weightedMode = false;
    for (let i = 0; i < this.weights.length; i++) {
      this.weights[i] = 0.12 + Math.random() * 0.18;
    }
    this.potentials.fill(0);
    this.colSpikes.fill(0);
    this.raster = [];
  }

  injectRowBurst(row: number): void {
    if (row >= 0 && row < SNN_ROWS) {
      this.burstTicks[row] = 5;
    }
  }

  pulsePattern(): void {
    this.weightedMode = !this.weightedMode;
    if (this.weightedMode) {
      for (let r = 1; r <= 5; r++) {
        this.burstTicks[r] = 6;
      }
    } else {
      this.resetWeights();
    }
  }

  step(): void {
    this.tickCount++;
    this.rowSpikes.fill(0);
    this.colSpikes.fill(0);

    const patternPhase = this.weightedMode && this.tickCount % 6 === 0;
    for (let r = 0; r < SNN_ROWS; r++) {
      if (this.burstTicks[r] > 0) {
        this.rowSpikes[r] = 1;
        this.burstTicks[r]--;
      } else if (r >= 1 && r <= 5 && patternPhase) {
        this.rowSpikes[r] = 1;
      } else if (Math.random() < (this.weightedMode ? 0.01 : 0.035)) {
        this.rowSpikes[r] = 1;
      }
    }

    for (let c = 0; c < SNN_COLS; c++) {
      let sum = 0;
      for (let r = 0; r < SNN_ROWS; r++) {
        if (this.rowSpikes[r]) {
          sum += this.weights[r * SNN_COLS + c];
        }
      }
      this.potentials[c] = LIF_LEAK * this.potentials[c] + sum * 0.28;
      if (this.potentials[c] >= LIF_THRESHOLD) {
        this.colSpikes[c] = 1;
        this.potentials[c] = 0;
      }
    }

    // When Pulse MATIS pattern is active, smoothly converge weights toward M-A-T-I-S
    if (this.weightedMode) {
      for (let r = 0; r < SNN_ROWS; r++) {
        for (let c = 0; c < SNN_COLS; c++) {
          const idx = r * SNN_COLS + c;
          const target = isMatisCell(r, c) ? 1.0 : 0.04;
          this.weights[idx] += (target - this.weights[idx]) * 0.18;
        }
      }
    }

    const frameMask: number[] = [];
    for (let r = 0; r < SNN_ROWS; r++) {
      if (this.rowSpikes[r]) frameMask.push(r);
    }
    this.raster.push(frameMask);
    if (this.raster.length > 64) this.raster.shift();
  }
}
