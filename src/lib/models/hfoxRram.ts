/**
 * Reference JS compact-model I-V solver for playground parity testing (Section 8).
 * Models bipolar filamentary switching: I(V, g) = V * g / R_on + (1 - g) * V / R_off.
 */
export interface RramParams {
  rOn: number;
  rOff: number;
  vSet: number;
  vReset: number;
}

export function simulateRramSweep(
  voltages: number[],
  params: RramParams
): { V: number[]; I: number[]; state: number[] } {
  const { rOn, rOff, vSet, vReset } = params;
  const I: number[] = [];
  const state: number[] = [];
  let g = 0.05;

  for (let k = 0; k < voltages.length; k++) {
    const v = voltages[k];
    if (v >= vSet) {
      g = Math.min(1, g + 0.35 * (v - vSet + 0.2));
    } else if (v <= vReset) {
      g = Math.max(0.02, g - 0.35 * (vReset - v + 0.2));
    }
    const r = rOff - g * (rOff - rOn);
    I.push(v / r);
    state.push(g);
  }

  return { V: voltages, I, state };
}
