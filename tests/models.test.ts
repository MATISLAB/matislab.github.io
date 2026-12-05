import { describe, expect, it } from 'vitest';
import { simulateRramSweep } from '../src/lib/models/hfoxRram';
import fixture from './fixtures/hfox_reference.json';

describe('Compact-model playground parity', () => {
  it('matches reference I-V sweep within normalized RMSE threshold', () => {
    const out = simulateRramSweep(fixture.V, fixture.params);
    const maxI = Math.max(...fixture.expectedI.map(Math.abs));
    let sqErr = 0;
    for (let i = 0; i < fixture.expectedI.length; i++) {
      const diff = (out.I[i] - fixture.expectedI[i]) / maxI;
      sqErr += diff * diff;
    }
    const nrmse = Math.sqrt(sqErr / fixture.expectedI.length);
    expect(nrmse).toBeLessThan(0.01);
  });
});
