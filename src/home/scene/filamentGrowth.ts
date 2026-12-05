/**
 * MATIS Lab — Scroll-Driven 3D Filament Growth & Crossbar Tiling Controller
 * Works directly with hfox-rram.glb and siox-volatile-rram.glb (pitch = 2.40 units).
 *
 * Usage:
 *   const gltf = await gltfLoader.loadAsync('/models/hfox-rram.glb');
 *   upgradeCellMaterials(gltf.scene);
 *   const filament = createFilamentController(gltf.scene, { mode: 'filamentary' });
 *   // In your render/scroll loop (progress in [0, 1]):
 *   filament.update(scrollProgress, elapsedSec);
 */

import * as THREE from 'three';

export interface FilamentOptions {
  /** 'filamentary' = continuous dendritic bridge (HfOx); 'diffusive' = Ag+ nanoparticle chain (SiOx) */
  mode?: 'filamentary' | 'diffusive';
  /** Deterministic RNG seed so each cell in a crossbar can have a unique dendrite shape */
  seed?: number;
  /** Core filament color (default warm electric gold/amber matching V_O / Ag+ vacancies) */
  color?: number;
  /** SET flash / high-conductance emissive color (default MATIS electric cobalt #5B7CFF) */
  setColor?: number;
  /** Radial jitter inside the cube cavity (default 0.14) */
  jitter?: number;
  /** Base filament radius at LRS (default 0.036) */
  radius?: number;
}

export interface FilamentController {
  group: THREE.Group;
  /**
   * @param progress 0.0 = pristine (no filament), 0.0..0.85 = growing TE -> BE, 0.85..1.0 = SET bridged
   * @param time     Elapsed time in seconds (for subtle thermal/ionic shimmer)
   */
  update: (progress: number, time?: number) => void;
  dispose: () => void;
}

/** Seeded mulberry32 PRNG for reproducible dendritic filaments */
function mulberry32(seed: number): () => number {
  let a = seed >>> 0;
  return () => {
    a |= 0;
    a = (a + 0x6d2b79f5) | 0;
    let t = Math.imul(a ^ (a >>> 15), 1 | a);
    t = (t + Math.imul(t ^ (t >>> 7), 61 | t)) ^ t;
    return ((t ^ (t >>> 14)) >>> 0) / 4294967296;
  };
}

/**
 * Upgrades MAT_Glass_* materials in the loaded .glb so the interior filament is
 * crystal-clear and never occluded by depth-buffer sorting.
 */
export function upgradeCellMaterials(root: THREE.Object3D): void {
  root.traverse((obj) => {
    const mesh = obj as THREE.Mesh;
    if (!mesh.isMesh || !mesh.material) return;
    const mat = mesh.material as THREE.MeshStandardMaterial;
    if (mat.name?.startsWith('MAT_Glass_')) {
      const tint = mat.color ? mat.color.clone() : new THREE.Color(0x6ea8ff);
      mesh.material = new THREE.MeshPhysicalMaterial({
        color: tint,
        transparent: true,
        opacity: 0.16,
        roughness: 0.06,
        metalness: 0.02,
        transmission: 0.55,
        ior: 1.45,
        depthWrite: false, // Critical: ensures interior filament always renders cleanly
        side: THREE.DoubleSide,
      });
      mesh.renderOrder = 2;
    }
  });
}

/**
 * Attaches a scroll-driven 3D conductive filament inside a loaded ReRAM cube .glb
 * by reading its embedded Anchor_TE_Interface and Anchor_BE_Interface nodes.
 */
export function createFilamentController(
  cellRoot: THREE.Object3D,
  options: FilamentOptions = {}
): FilamentController {
  const {
    mode = 'filamentary',
    seed = 1337,
    color = 0xf4c44e,
    setColor = 0x5b7cff,
    jitter = 0.13,
    radius = 0.036,
  } = options;

  const rng = mulberry32(seed);
  const group = new THREE.Group();
  group.name = 'Live_Conductive_Filament';

  // Read exact electrode interface coordinates from the .glb anchors
  const teNode = cellRoot.getObjectByName('Anchor_TE_Interface');
  const beNode = cellRoot.getObjectByName('Anchor_BE_Interface');
  const yTop = teNode ? teNode.position.y : 1.46;
  const yBot = beNode ? beNode.position.y : 0.34;

  // Build jagged dendritic spine from TE (t = 0) down to BE (t = 1)
  const steps = 18;
  const mainPts: THREE.Vector3[] = [];
  let px = (rng() - 0.5) * 0.06;
  let pz = (rng() - 0.5) * 0.06;

  for (let i = 0; i <= steps; i++) {
    const t = i / steps;
    const y = THREE.MathUtils.lerp(yTop, yBot, t);
    // Taper lateral wander near the electrodes so it anchors cleanly
    const env = Math.sin(Math.PI * t);
    px += (rng() - 0.5) * jitter * 0.75;
    pz += (rng() - 0.5) * jitter * 0.75;
    px = THREE.MathUtils.clamp(px, -0.26, 0.26);
    pz = THREE.MathUtils.clamp(pz, -0.26, 0.26);
    mainPts.push(new THREE.Vector3(px * env, y, pz * env));
  }

  const mainCurve = new THREE.CatmullRomCurve3(mainPts);
  const baseColor = new THREE.Color(color);
  const flashColor = new THREE.Color(setColor);

  // 1. Main Filament Tube (drawn progressively via geometry.setDrawRange)
  const tubularSegs = 64;
  const radialSegs = 8;
  const mainGeo = new THREE.TubeGeometry(mainCurve, tubularSegs, radius, radialSegs, false);
  const mainTotalIndices = mainGeo.index ? mainGeo.index.count : 0;
  mainGeo.setDrawRange(0, 0);

  const mainMat = new THREE.MeshStandardMaterial({
    color: baseColor,
    emissive: baseColor,
    emissiveIntensity: 1.6,
    roughness: 0.22,
    metalness: 0.55,
  });
  const mainMesh = new THREE.Mesh(mainGeo, mainMat);
  mainMesh.visible = mode === 'filamentary';
  group.add(mainMesh);

  // 2. Two Short Dendritic Side Branches (for realistic filamentary look)
  const branchMeshes: { mesh: THREE.Mesh; startT: number; totalIdx: number }[] = [];
  if (mode === 'filamentary') {
    for (const startT of [0.28, 0.56]) {
      const origin = mainCurve.getPoint(startT);
      const bPts = [origin.clone()];
      const dirX = (rng() > 0.5 ? 1 : -1) * (0.12 + rng() * 0.12);
      const dirZ = (rng() - 0.5) * 0.22;
      for (let k = 1; k <= 4; k++) {
        const f = k / 4;
        bPts.push(
          new THREE.Vector3(
            origin.x + dirX * f + (rng() - 0.5) * 0.04,
            origin.y - 0.18 * f,
            origin.z + dirZ * f + (rng() - 0.5) * 0.04
          )
        );
      }
      const bGeo = new THREE.TubeGeometry(new THREE.CatmullRomCurve3(bPts), 16, radius * 0.55, 6, false);
      const totalIdx = bGeo.index ? bGeo.index.count : 0;
      bGeo.setDrawRange(0, 0);
      const bMesh = new THREE.Mesh(bGeo, mainMat);
      group.add(bMesh);
      branchMeshes.push({ mesh: bMesh, startT, totalIdx });
    }
  }

  // 3. Oxygen-Vacancy / Ag+ Nanoparticle Nodes (InstancedMesh along & around the filament)
  const ionCount = mode === 'diffusive' ? 28 : 16;
  const ionGeo = new THREE.IcosahedronGeometry(mode === 'diffusive' ? 0.052 : 0.036, 1);
  const ionMat = new THREE.MeshStandardMaterial({
    color: baseColor,
    emissive: baseColor,
    emissiveIntensity: 2.0,
    roughness: 0.18,
    metalness: 0.7,
  });
  const ionInst = new THREE.InstancedMesh(ionGeo, ionMat, ionCount);
  group.add(ionInst);

  // Precompute random dispersed positions (used when progress = 0 in diffusive mode)
  const ionSeeds = Array.from({ length: ionCount }, (_, i) => ({
    t: i / Math.max(ionCount - 1, 1),
    scatter: new THREE.Vector3(
      (rng() - 0.5) * 0.54,
      THREE.MathUtils.lerp(yTop - 0.06, yBot + 0.06, rng()),
      (rng() - 0.5) * 0.54
    ),
    phase: rng() * Math.PI * 2,
    scale: 0.75 + rng() * 0.55,
  }));

  // 4. Advancing Growth-Tip Spark
  const tipGeo = new THREE.SphereGeometry(radius * 1.9, 12, 12);
  const tipMat = new THREE.MeshBasicMaterial({ color: flashColor });
  const tipMesh = new THREE.Mesh(tipGeo, tipMat);
  tipMesh.visible = false;
  group.add(tipMesh);

  cellRoot.add(group);

  const dummy = new THREE.Object3D();
  const tmpPos = new THREE.Vector3();

  function update(progress: number, time = 0): void {
    const p = THREE.MathUtils.clamp(progress, 0, 1);
    // 0.0 -> 0.85: filament grows from TE to BE; 0.85 -> 1.0: SET bridge + LRS flash
    const growT = THREE.MathUtils.clamp(p / 0.85, 0, 1);
    const setT = THREE.MathUtils.clamp((p - 0.85) / 0.15, 0, 1);

    // Blend color from warm vacancy gold -> electric cobalt on SET
    const curCol = baseColor.clone().lerp(flashColor, setT * 0.75);
    mainMat.color.copy(curCol);
    mainMat.emissive.copy(curCol);
    mainMat.emissiveIntensity = 0.75 + setT * 0.9 + Math.sin(time * 6) * 0.08 * growT;

    ionMat.color.copy(curCol);
    ionMat.emissive.copy(curCol);
    ionMat.emissiveIntensity = 0.85 + setT * 1.1;

    if (mode === 'filamentary') {
      // Progressive tube draw range (snapped to triangle multiples of 3)
      const drawCount = Math.floor((mainTotalIndices * growT) / 3) * 3;
      mainGeo.setDrawRange(0, drawCount);
      mainMesh.visible = p > 0.005;

      // Side branches sprout once the main tip passes their startT
      for (const br of branchMeshes) {
        const bt = THREE.MathUtils.clamp((growT - br.startT) / 0.25, 0, 1);
        const bCount = Math.floor((br.totalIdx * bt) / 3) * 3;
        br.mesh.geometry.setDrawRange(0, bCount);
        br.mesh.visible = bt > 0.01;
      }

      // Vacancy cluster spheres trail along the formed section
      for (let i = 0; i < ionCount; i++) {
        const s = ionSeeds[i];
        const visible = s.t <= growT && p > 0.01;
        if (!visible) {
          dummy.scale.setScalar(0);
        } else {
          mainCurve.getPoint(s.t, tmpPos);
          const wobble = 0.012 * Math.sin(time * 4 + s.phase);
          dummy.position.set(tmpPos.x + wobble, tmpPos.y, tmpPos.z - wobble);
          dummy.scale.setScalar(s.scale * (0.85 + 0.35 * setT));
        }
        dummy.updateMatrix();
        ionInst.setMatrixAt(i, dummy.matrix);
      }
      ionInst.instanceMatrix.needsUpdate = true;

      // Tip spark at the leading edge while growing
      if (growT > 0.02 && growT < 0.99) {
        mainCurve.getPoint(growT, tipMesh.position);
        tipMesh.scale.setScalar(0.85 + 0.25 * Math.sin(time * 18));
        tipMesh.visible = true;
      } else {
        tipMesh.visible = false;
      }
    } else {
      // Diffusive mode: Ag+ nanoparticles migrate from scattered positions into a bridging chain
      for (let i = 0; i < ionCount; i++) {
        const s = ionSeeds[i];
        mainCurve.getPoint(s.t, tmpPos);
        // Smooth ease-in-out migration from scattered cloud to conductive chain
        const ease = growT * growT * (3 - 2 * growT);
        dummy.position.lerpVectors(s.scatter, tmpPos, ease);
        // Subtle Brownian jitter inversely proportional to alignment
        const brownian = (1 - ease * 0.75) * 0.02;
        dummy.position.x += Math.sin(time * 3.1 + s.phase) * brownian;
        dummy.position.z += Math.cos(time * 2.7 + s.phase) * brownian;
        dummy.scale.setScalar(s.scale * (0.75 + 0.35 * setT));
        dummy.updateMatrix();
        ionInst.setMatrixAt(i, dummy.matrix);
      }
      ionInst.instanceMatrix.needsUpdate = true;
      tipMesh.visible = false;
    }
  }

  function dispose(): void {
    mainGeo.dispose();
    mainMat.dispose();
    ionGeo.dispose();
    ionMat.dispose();
    tipGeo.dispose();
    tipMat.dispose();
    for (const br of branchMeshes) br.mesh.geometry.dispose();
    cellRoot.remove(group);
  }

  return { group, update, dispose };
}

/**
 * Tiles any loaded ReRAM cube unit cell (.glb, pitch = 2.40) into an R x C 3D crossbar array,
 * returning the group and per-cell filament controllers for SNN weight visualization.
 */
export function buildCrossbarFromUnitCell(
  unitCellScene: THREE.Object3D,
  rows: number,
  cols: number,
  pitch = 3.2,
  mode: 'filamentary' | 'diffusive' = 'filamentary'
): { crossbarGroup: THREE.Group; cells: FilamentController[][] } {
  const crossbarGroup = new THREE.Group();
  crossbarGroup.name = `Crossbar_${rows}x${cols}`;
  const cells: FilamentController[][] = [];

  const xOff = ((cols - 1) * pitch) * 0.5;
  const zOff = ((rows - 1) * pitch) * 0.5;

  // Continuous horizontal Bitline rails (along X, flush with BE slab y = 0.00..0.34)
  const blLen = cols * pitch + 0.6;
  const blGeo = new THREE.BoxGeometry(blLen, 0.22, 0.72);
  const blMat = new THREE.MeshStandardMaterial({ color: 0x1a244d, metalness: 0.86, roughness: 0.24 });
  for (let r = 0; r < rows; r++) {
    const rail = new THREE.Mesh(blGeo, blMat);
    rail.position.set(0, 0.14, r * pitch - zOff);
    crossbarGroup.add(rail);
  }

  // Continuous orthogonal Wordline rails (along Z, flush with TE slab y = 1.46..1.80)
  const wlLen = rows * pitch + 0.6;
  const wlGeo = new THREE.BoxGeometry(0.72, 0.22, wlLen);
  const wlMat = new THREE.MeshStandardMaterial({
    color: mode === 'diffusive' ? 0xd6dbe3 : 0x8a1c24,
    metalness: 0.9,
    roughness: 0.2,
  });
  for (let c = 0; c < cols; c++) {
    const rail = new THREE.Mesh(wlGeo, wlMat);
    rail.position.set(c * pitch - xOff, 1.66, 0);
    crossbarGroup.add(rail);
  }

  // Place 3-layer MIM cube unit cells at every (row, col) intersection
  for (let r = 0; r < rows; r++) {
    const rowCtrls: FilamentController[] = [];
    for (let c = 0; c < cols; c++) {
      const cell = unitCellScene.clone(true);
      upgradeCellMaterials(cell);
      cell.position.set(c * pitch - xOff, 0, r * pitch - zOff);
      const ctrl = createFilamentController(cell, {
        mode,
        seed: 1000 + r * 31 + c * 17,
      });
      crossbarGroup.add(cell);
      rowCtrls.push(ctrl);
    }
    cells.push(rowCtrls);
  }

  return { crossbarGroup, cells };
}
