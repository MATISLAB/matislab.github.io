import * as THREE from 'three';
import { GLTFLoader } from 'three/examples/jsm/loaders/GLTFLoader.js';
import { upgradeCellMaterials } from './filamentGrowth';
import { CrossbarSNN, SNN_ROWS } from '../snn';
import type { ThemeTokens } from '../tokens';

export interface Act3CrossbarRig {
  group: THREE.Group;
  update: (snn: CrossbarSNN, tokens: ThemeTokens, timeSec: number) => void;
  setTheme: (tokens: ThemeTokens) => void;
  dispose: () => void;
}

/**
 * Act III: 8x8 Memristive Crossbar Array (crossbar-8x8.glb)
 * Gently rotates on its Y-axis with traveling SNN spike pulses along the wordlines.
 */
export async function loadAct3CrossbarRig(
  loader: GLTFLoader,
  tokens: ThemeTokens
): Promise<Act3CrossbarRig> {
  const crossbarGroup = new THREE.Group();
  crossbarGroup.name = 'Crossbar_8x8';

  const gltf = await loader.loadAsync('/models/crossbar-8x8.glb');
  const model = gltf.scene;
  upgradeCellMaterials(model);
  crossbarGroup.add(model);

  // Traveling spike pulse spheres along the active wordlines (aligned to Anchor_Cell_0_0..7_7 [-0.84, 0.84])
  const pulseGeo = new THREE.SphereGeometry(0.055, 10, 10);
  const pulseMat = new THREE.MeshStandardMaterial({
    color: new THREE.Color(tokens.acc),
    emissive: new THREE.Color(tokens.acc),
    emissiveIntensity: 0.55,
    roughness: 0.3,
  });
  const pulses = new THREE.InstancedMesh(pulseGeo, pulseMat, SNN_ROWS);
  crossbarGroup.add(pulses);

  const dummy = new THREE.Matrix4();

  return {
    group: crossbarGroup,
    update(snn: CrossbarSNN, _t: ThemeTokens, timeSec: number) {
      // Gentle continuous rotation around Y-axis so the 3D crossbar feels alive
      crossbarGroup.rotation.y = Math.PI * 0.25 + timeSec * 0.18;

      for (let r = 0; r < SNN_ROWS; r++) {
        const z = -0.78 + (r / Math.max(1, SNN_ROWS - 1)) * 1.56;
        if (snn.rowSpikes[r] === 1) {
          const x = -0.95 + ((timeSec * 0.75 + r * 0.14) % 1) * 1.9;
          dummy.makeScale(1, 1, 1);
          dummy.setPosition(x, 0.41, z);
        } else {
          dummy.makeScale(0.001, 0.001, 0.001);
          dummy.setPosition(0, -200, 0);
        }
        pulses.setMatrixAt(r, dummy);
      }
      pulses.instanceMatrix.needsUpdate = true;
    },
    setTheme(t: ThemeTokens) {
      pulseMat.color.set(t.acc);
      pulseMat.emissive.set(t.acc);
    },
    dispose() {
      pulseGeo.dispose();
      pulseMat.dispose();
    },
  };
}
