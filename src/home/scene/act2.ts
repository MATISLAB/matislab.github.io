import * as THREE from 'three';
import { GLTFLoader } from 'three/examples/jsm/loaders/GLTFLoader.js';
import {
  createFilamentController,
  upgradeCellMaterials,
  type FilamentController,
} from './filamentGrowth';
import type { ThemeTokens } from '../tokens';

export interface Act2DeviceRig {
  group: THREE.Group;
  chapterX: [number, number, number, number];
  sioxUnitCell: THREE.Object3D;
  update: (act2Progress: number, timeSec: number) => number;
  setTheme: (tokens: ThemeTokens) => void;
  dispose: () => void;
}

interface Act2PhysicsJson {
  hfox_rram?: {
    params?: { tox_nm?: number };
    iv?: { gap_nm: number[]; T_K: number[]; fill: number[] };
  };
  siox_diffusive?: {
    iv?: { fill: number[] };
  };
  fefet_hzo?: {
    cycle?: { Id: number[]; cells: number[][] };
  };
  aos_tft?: {
    transfer?: { Id: number[]; sheet_cm2: number[] };
  };
}

/**
 * Scroll-synchronized SET / RESET drive fallback when physics JSON is unavailable.
 */
export function computeSetResetDrive(localPhase: number): number {
  const t = THREE.MathUtils.clamp(localPhase, 0, 1);
  if (t < 0.45) return t / 0.45;
  if (t < 0.55) return 1.0;
  if (t < 0.90) return 1.0 - ((t - 0.55) / 0.35) * 0.95;
  return 0.05;
}

function setNodeOpacityAndEmissive(
  node: THREE.Object3D | undefined,
  opacity: number,
  emissiveIntensity: number
) {
  if (!node) return;
  node.visible = opacity > 0.02;
  node.traverse((obj) => {
    const mesh = obj as THREE.Mesh;
    if (!mesh.isMesh || !mesh.material) return;
    const mats = Array.isArray(mesh.material) ? mesh.material : [mesh.material];
    for (const m of mats) {
      const std = m as THREE.MeshStandardMaterial;
      std.transparent = true;
      std.opacity = THREE.MathUtils.clamp(opacity, 0, 1);
      if (std.emissiveIntensity !== undefined) {
        std.emissiveIntensity = emissiveIntensity;
      }
    }
  });
}

export async function loadAct2DeviceRig(
  loader: GLTFLoader,
  tokens: ThemeTokens
): Promise<Act2DeviceRig> {
  const group = new THREE.Group();
  const chapterX: [number, number, number, number] = [-15, -10, -5, 0];

  // Shared die chuck beneath all 4 devices
  const chuckGeo = new THREE.BoxGeometry(22.0, 0.26, 6.4);
  const chuckMat = new THREE.MeshStandardMaterial({
    color: new THREE.Color(tokens.surface),
    metalness: 0.78,
    roughness: 0.28,
  });
  const chuck = new THREE.Mesh(chuckGeo, chuckMat);
  chuck.position.set(-7.5, -0.14, 0);
  group.add(chuck);

  const [
    hfoxGltf,
    fefetGltf,
    aosGltf,
    sioxGltf,
    sioxFilGltf,
    physicsRes,
  ] = await Promise.all([
    loader.loadAsync('/models/hfox-rram.glb'),
    loader.loadAsync('/models/fefet-hzo.glb'),
    loader.loadAsync('/models/aos-fet.glb'),
    loader.loadAsync('/models/siox-volatile-rram.glb'),
    loader.loadAsync('/models/siox-volatile-rram-filament.glb'),
    fetch('/data/act2_physics.json').then((r) => (r.ok ? r.json() : null)).catch(() => null),
  ]);

  const physics = (physicsRes ?? {}) as Act2PhysicsJson;

  // 1. HfO2-x Filamentary RRAM (x = -15, original v1 .glb + procedural dendrite driven by Stanford-PKU fill)
  const hfoxRoot = hfoxGltf.scene;
  upgradeCellMaterials(hfoxRoot);
  hfoxRoot.position.set(chapterX[0], 0, 0);
  const hfoxFilament: FilamentController = createFilamentController(hfoxRoot, {
    mode: 'filamentary',
    seed: 1337,
  });
  group.add(hfoxRoot);

  // 2. FeFET HZO (x = -10) + 25 built-in Dipole_rXcY nodes + Inversion_Channel
  const fefetRoot = fefetGltf.scene;
  upgradeCellMaterials(fefetRoot);
  fefetRoot.position.set(chapterX[1], 0, 0);
  const feDipoles: THREE.Object3D[] = [];
  const feDipoleMats: THREE.MeshStandardMaterial[] = [];
  for (let r = 0; r < 5; r++) {
    for (let c = 0; c < 5; c++) {
      const d = fefetRoot.getObjectByName(`Dipole_r${r}c${c}`);
      if (d) {
        d.scale.setScalar(0.92);
        // Give each dipole its own material instance so +P (up) and -P (down) domains tint independently
        d.traverse((obj) => {
          const mesh = obj as THREE.Mesh;
          if (mesh.isMesh && mesh.material) {
            const cloned = (mesh.material as THREE.MeshStandardMaterial).clone();
            cloned.roughness = 0.25;
            cloned.metalness = 0.2;
            mesh.material = cloned;
            mesh.renderOrder = 3;
            feDipoleMats.push(cloned);
          }
        });
        feDipoles.push(d);
      }
    }
  }
  const feDownColor = new THREE.Color(0xd95f2b);
  const feUpColor = new THREE.Color(tokens.acc);
  const feTint = new THREE.Color();
  const feInversion = fefetRoot.getObjectByName('Inversion_Channel');
  group.add(fefetRoot);

  // 3. Back-Gated AOS TFT (x = -5) + Accumulation_Layer + 5 Anchor_Electron_Lane_x streams
  const aosRoot = aosGltf.scene;
  upgradeCellMaterials(aosRoot);
  aosRoot.scale.setScalar(0.84);
  aosRoot.position.set(chapterX[2], 0, 0);
  const aosAccum = aosRoot.getObjectByName('Accumulation_Layer');
  const laneAnchors: THREE.Vector3[] = [];
  for (let i = 0; i < 5; i++) {
    const anc = aosRoot.getObjectByName(`Anchor_Electron_Lane_${i}`);
    laneAnchors.push(anc ? anc.position.clone() : new THREE.Vector3(0, 0.72, (i - 2) * 0.32));
  }
  const srcAnchor = aosRoot.getObjectByName('Anchor_Source_Edge');
  const drnAnchor = aosRoot.getObjectByName('Anchor_Drain_Edge');
  const srcX = srcAnchor ? srcAnchor.position.x : -0.9;
  const drnX = drnAnchor ? drnAnchor.position.x : 0.9;

  const carrierGeo = new THREE.SphereGeometry(0.036, 8, 8);
  const carrierMat = new THREE.MeshStandardMaterial({
    color: new THREE.Color(tokens.acc),
    emissive: new THREE.Color(tokens.acc),
    emissiveIntensity: 0.75,
  });
  const carrierCount = 25;
  const carriers = new THREE.InstancedMesh(carrierGeo, carrierMat, carrierCount);
  aosRoot.add(carriers);
  group.add(aosRoot);

  // 4. SiO2-x Volatile / Diffusive RRAM (x = 0) + 12 AgFil_Seg_xx + 12 Ag_Cluster_xx
  const sioxUnitCell = sioxGltf.scene.clone(true);
  const sioxRoot = new THREE.Group();
  sioxRoot.position.set(chapterX[3], 0, 0);
  const sioxBase = sioxGltf.scene;
  const sioxOverlay = sioxFilGltf.scene;
  upgradeCellMaterials(sioxBase);
  upgradeCellMaterials(sioxOverlay);
  sioxRoot.add(sioxBase, sioxOverlay);

  const agSegs: THREE.Object3D[] = [];
  const agClusters: THREE.Object3D[] = [];
  for (let i = 0; i < 12; i++) {
    const idxStr = String(i).padStart(2, '0');
    const seg = sioxOverlay.getObjectByName(`AgFil_Seg_${idxStr}`);
    const clu = sioxOverlay.getObjectByName(`Ag_Cluster_${idxStr}`);
    if (seg) agSegs.push(seg);
    if (clu) agClusters.push(clu);
  }
  group.add(sioxRoot);

  const dummy = new THREE.Matrix4();
  let scopeScrubFrac: number | null = null;
  let scopeScrubAt = 0;
  const onScopeScrub = (e: Event) => {
    const detail = (e as CustomEvent<{ frac: number }>).detail;
    if (detail && typeof detail.frac === 'number') {
      scopeScrubFrac = THREE.MathUtils.clamp(detail.frac, 0, 1);
      scopeScrubAt = performance.now();
    }
  };
  window.addEventListener('matis:scope-scrub', onScopeScrub);
  document.querySelector('[data-scope]')?.addEventListener('matis:scope-scrub', onScopeScrub);

  return {
    group,
    chapterX,
    sioxUnitCell,
    update(act2Progress: number, timeSec: number): number {
      const p = THREE.MathUtils.clamp(act2Progress, 0, 1);
      const beatIdx = Math.min(3, Math.floor(p * 4));
      const useScrub = scopeScrubFrac !== null && performance.now() - scopeScrubAt < 4000;
      // Cycle continuously through the real physics sweep while dwelling on the active device, or follow oscilloscope scrub
      const cyclePhase = (timeSec * 0.22) % 1;
      const activePhase = useScrub ? (scopeScrubFrac as number) : cyclePhase;
      const fallbackDrive = computeSetResetDrive(activePhase);

      // On narrow portrait phones, show only the active device so neighbors never peek in
      const portraitOnly = window.innerWidth < window.innerHeight;
      hfoxRoot.visible = !portraitOnly || beatIdx === 0;
      fefetRoot.visible = !portraitOnly || beatIdx === 1;
      aosRoot.visible = !portraitOnly || beatIdx === 2;
      sioxRoot.visible = !portraitOnly || beatIdx === 3;

      // Gentle Y-axis rotation on all 4 device models so the scene feels alive
      hfoxRoot.rotation.y = Math.sin(timeSec * 0.45) * 0.24;
      fefetRoot.rotation.y = Math.sin(timeSec * 0.45 + 0.8) * 0.24;
      aosRoot.rotation.y = Math.sin(timeSec * 0.45 + 1.6) * 0.24;
      sioxRoot.rotation.y = Math.sin(timeSec * 0.45 + 2.4) * 0.24;

      // 1. HfOx RRAM: permanent filament trunk (~73%) stays formed; only the tunnelling gap conducts (SET) & retracts (RESET)
      const rramPhase = beatIdx === 0 ? activePhase : 0.45;
      const rramIv = physics.hfox_rram?.iv;
      let hfoxFill = beatIdx === 0 ? fallbackDrive : 1.0;
      if (rramIv && rramIv.fill.length > 0) {
        const idx = Math.min(rramIv.fill.length - 1, Math.floor(rramPhase * (rramIv.fill.length - 1)));
        hfoxFill = THREE.MathUtils.clamp(rramIv.fill[idx] ?? 0, 0, 1);
      }
      const gapProgress = 0.62 + hfoxFill * 0.38;
      hfoxFilament.update(gapProgress, timeSec);

      // 2. FeFET HZO: 25 built-in Dipole_rXcY nodes + Inversion_Channel from interpolated KAI cycle frames
      const fePhase = beatIdx === 1 ? activePhase : 0.45;
      const feCycle = physics.fefet_hzo?.cycle;
      if (feCycle && feCycle.cells.length > 0 && feDipoles.length === 25) {
        const fFloat = fePhase * (feCycle.cells.length - 1);
        const f0 = Math.min(feCycle.cells.length - 1, Math.floor(fFloat));
        const f1 = Math.min(feCycle.cells.length - 1, f0 + 1);
        const fFrac = fFloat - f0;
        const cells0 = feCycle.cells[f0];
        const cells1 = feCycle.cells[f1];
        for (let i = 0; i < 25; i++) {
          const rawPol = THREE.MathUtils.lerp(cells0[i] ?? -1, cells1[i] ?? -1, fFrac);
          // Map domain polarization cleanly into [-1, +1] so arrows flip full 180 deg UP <-> DOWN
          const normPol = Math.tanh(rawPol * 4.5);
          feDipoles[i].rotation.z = (Math.PI * (1 - normPol)) * 0.5;
          const mat = feDipoleMats[i];
          if (mat) {
            const tUp = (normPol + 1) * 0.5;
            feTint.lerpColors(feDownColor, feUpColor, tUp);
            mat.color.copy(feTint);
            mat.emissive.copy(feTint);
            mat.emissiveIntensity = 0.28 + Math.abs(normPol) * 0.35;
          }
        }
        const idVal = Math.max(1e-13, THREE.MathUtils.lerp(feCycle.Id[f0] ?? 1e-12, feCycle.Id[f1] ?? 1e-12, fFrac));
        const invAlpha = THREE.MathUtils.clamp((Math.log10(idVal) + 12) / 8, 0.04, 0.92);
        setNodeOpacityAndEmissive(feInversion, invAlpha, invAlpha * 1.1);
      } else {
        const flip = beatIdx === 1 && activePhase > 0.5 ? 0 : Math.PI;
        feDipoles.forEach((d) => {
          d.rotation.z = flip;
        });
      }

      // 3. AOS TFT: Accumulation_Layer + 25 electrons along 5 Anchor_Electron_Lane_x paths
      const aosPhase = beatIdx === 2 ? activePhase : 0.72;
      const aosTr = physics.aos_tft?.transfer;
      let driftSpeed = 0.55;
      let aosAlpha = 0.65;
      if (aosTr && aosTr.sheet_cm2.length > 0) {
        const aIdx = Math.min(aosTr.sheet_cm2.length - 1, Math.floor(aosPhase * (aosTr.sheet_cm2.length - 1)));
        const sheet = Math.max(1e6, aosTr.sheet_cm2[aIdx] ?? 1e11);
        aosAlpha = THREE.MathUtils.clamp((Math.log10(sheet) - 7) / 6.2, 0.08, 0.92);
        driftSpeed = 0.25 + aosAlpha * 0.85;
      }
      setNodeOpacityAndEmissive(aosAccum, aosAlpha, aosAlpha * 1.1);
      for (let i = 0; i < carrierCount; i++) {
        const lane = laneAnchors[i % laneAnchors.length];
        const u = (i / carrierCount + timeSec * driftSpeed) % 1;
        const x = THREE.MathUtils.lerp(srcX, drnX, u);
        const s = 0.5 + aosAlpha * 0.65;
        dummy.makeScale(s, s, s);
        dummy.setPosition(x, lane.y, lane.z);
        carriers.setMatrixAt(i, dummy);
      }
      carriers.instanceMatrix.needsUpdate = true;

      // 4. SiOx/Ag Diffusive: 12 AgFil_Seg_xx + 12 Ag_Cluster_xx from volatile fill
      const sioxPhase = beatIdx === 3 ? activePhase : 0.15;
      const sioxIv = physics.siox_diffusive?.iv;
      let fill = beatIdx === 3 ? fallbackDrive : 0.15;
      if (sioxIv && sioxIv.fill.length > 0) {
        const sIdx = Math.min(sioxIv.fill.length - 1, Math.floor(sioxPhase * (sioxIv.fill.length - 1)));
        fill = THREE.MathUtils.clamp(sioxIv.fill[sIdx] ?? 0, 0, 1);
      }
      const visSegs = Math.round(fill * agSegs.length);
      for (let i = 0; i < agSegs.length; i++) {
        agSegs[i].visible = i < visSegs;
      }
      for (let i = 0; i < agClusters.length; i++) {
        agClusters[i].visible = i < Math.max(1, visSegs);
      }

      return activePhase;
    },
    setTheme(t: ThemeTokens) {
      chuckMat.color.set(t.surface);
      carrierMat.color.set(t.acc);
      carrierMat.emissive.set(t.acc);
      feUpColor.set(t.acc);
    },
    dispose() {
      window.removeEventListener('matis:scope-scrub', onScopeScrub);
      document.querySelector('[data-scope]')?.removeEventListener('matis:scope-scrub', onScopeScrub);
      chuckGeo.dispose();
      chuckMat.dispose();
      carrierGeo.dispose();
      carrierMat.dispose();
      feDipoleMats.forEach((m) => m.dispose());
      hfoxFilament.dispose();
    },
  };
}
