import * as THREE from 'three';
import { GLTFLoader } from 'three/examples/jsm/loaders/GLTFLoader.js';
import { upgradeCellMaterials } from './filamentGrowth';
import type { ThemeTokens } from '../tokens';

export interface Act4BenchRig {
  group: THREE.Group;
  toolX: [number, number, number];
  update: (timeSec: number) => void;
  setTheme: (tokens: ThemeTokens) => void;
  dispose: () => void;
}

/**
 * Act IV: 3-Tool Cleanroom Bay (.glb assets spaced along +X):
 *  x =  0 -> Cascade MicroChamber 4-Probe Station (probe-station-4p.glb)
 *  x =  8 -> Moorfield nanoPVD-S10A Sputterer (moorfield-nanopvd-sputter.glb + Ar+ plasma torus)
 *  x = 16 -> Moorfield MiniLab 060 E-Beam Evaporator (moorfield-ebeam.glb + 270 deg e-beam arc + rising vapor)
 */
export async function loadAct4BenchRig(
  loader: GLTFLoader,
  tokens: ThemeTokens
): Promise<Act4BenchRig> {
  const group = new THREE.Group();
  const toolX: [number, number, number] = [0, 8, 16];
  const geos: THREE.BufferGeometry[] = [];
  const mats: THREE.Material[] = [];

  const [probeGltf, sputterGltf, ebeamGltf] = await Promise.all([
    loader.loadAsync('/models/summit-probe-station.glb'),
    loader.loadAsync('/models/moorfield-nanopvd-sputter.glb'),
    loader.loadAsync('/models/moorfield-ebeam.glb'),
  ]);

  const fxMat = new THREE.MeshStandardMaterial({
    color: new THREE.Color(tokens.acc),
    emissive: new THREE.Color(tokens.acc),
    emissiveIntensity: 1.15,
    roughness: 0.25,
  });
  const plasmaMat = new THREE.MeshStandardMaterial({
    color: new THREE.Color(tokens.acc),
    emissive: new THREE.Color(tokens.acc),
    emissiveIntensity: 0.72,
    roughness: 0.3,
  });
  const plumeMat = new THREE.MeshPhysicalMaterial({
    color: new THREE.Color(tokens.acc),
    emissive: new THREE.Color(tokens.acc),
    emissiveIntensity: 0.55,
    transparent: true,
    opacity: 0.26,
    depthWrite: false,
    side: THREE.DoubleSide,
  });
  mats.push(fxMat, plasmaMat, plumeMat);

  // 1. Cascade 4-Probe Station (x = 0)
  const probeRoot = probeGltf.scene;
  upgradeCellMaterials(probeRoot);
  probeRoot.traverse((obj) => {
    const mesh = obj as THREE.Mesh;
    if (!mesh.isMesh || !mesh.material) return;
    const m = mesh.material as THREE.MeshStandardMaterial;
    if (m.color) {
      const lum = 0.2126 * m.color.r + 0.7152 * m.color.g + 0.0722 * m.color.b;
      if (lum < 0.08) {
        // Lift near-black cabinet/frame albedo so edges separate cleanly from #07080A background
        m.color.setRGB(
          Math.max(m.color.r, 0.14),
          Math.max(m.color.g, 0.15),
          Math.max(m.color.b, 0.18)
        );
        m.roughness = Math.min(m.roughness ?? 0.5, 0.42);
        m.metalness = Math.max(m.metalness ?? 0.3, 0.45);
      }
    }
    if (m.isMeshStandardMaterial) {
      m.envMapIntensity = Math.max(m.envMapIntensity ?? 0.65, 1.05);
    }
  });
  const probeRim = new THREE.DirectionalLight(0xcbd8f0, 0.95);
  probeRim.position.set(-4.5, 5.0, -3.5);
  const probeFill = new THREE.DirectionalLight(0xfff5e8, 0.75);
  probeFill.position.set(4.0, 3.0, 5.0);
  group.add(probeRim, probeFill);
  const landing = probeRoot.getObjectByName('Anchor_Crossbar_Landing');
  if (landing) {
    const landingPos = new THREE.Vector3();
    landing.getWorldPosition(landingPos);
    probeRoot.position.set(-landingPos.x, -landingPos.y, -landingPos.z);
  } else {
    const box = new THREE.Box3().setFromObject(probeRoot);
    const size = box.getSize(new THREE.Vector3());
    const center = box.getCenter(new THREE.Vector3());
    const targetHeight = 5.2;
    const s = size.y > 0 ? targetHeight / size.y : 4.1;
    probeRoot.scale.setScalar(s);
    probeRoot.position.set(-center.x * s, -center.y * s + 0.85, -center.z * s);
    const microChamber = probeRoot.getObjectByName('MicroChamber');
    if (microChamber) microChamber.position.y -= 0.25;
  }
  group.add(probeRoot);

  // 2. Moorfield nanoPVD-S10A Sputterer (x = 8) + Ar+ plasma torus
  const sputterRoot = sputterGltf.scene;
  upgradeCellMaterials(sputterRoot);
  // Tone down bright white chassis & reflections on nanoPVD so it doesn't blow out
  sputterRoot.traverse((obj) => {
    const mesh = obj as THREE.Mesh;
    if (!mesh.isMesh || !mesh.material) return;
    const m = mesh.material as THREE.MeshStandardMaterial;
    if (m.name === 'MAT_Chassis_White' || (m.color && m.color.r > 0.75 && m.color.g > 0.75 && m.color.b > 0.75)) {
      m.color.multiplyScalar(0.68);
      m.roughness = Math.max(m.roughness ?? 0.4, 0.58);
      m.envMapIntensity = 0.4;
    } else if (m.isMeshStandardMaterial) {
      m.envMapIntensity = Math.min(m.envMapIntensity ?? 1, 0.55);
    }
    if (m.emissiveIntensity !== undefined && m.emissiveIntensity > 0.45) {
      m.emissiveIntensity = 0.45;
    }
  });
  sputterRoot.position.set(toolX[1], 0, 0);
  const plasmaAnchor = sputterRoot.getObjectByName('Anchor_Plasma_Core');
  const plasmaGeo = new THREE.TorusGeometry(0.42, 0.055, 12, 32);
  geos.push(plasmaGeo);
  const plasmaRing = new THREE.Mesh(plasmaGeo, plasmaMat);
  plasmaRing.rotation.x = Math.PI / 2;
  if (plasmaAnchor) {
    plasmaAnchor.add(plasmaRing);
  } else {
    plasmaRing.position.set(0, 1.35, 0);
    sputterRoot.add(plasmaRing);
  }
  group.add(sputterRoot);

  // 3. Moorfield MiniLab 060 E-Beam Evaporator (x = 16) + 270 deg arc, vapor plume & rising vapor particles
  const ebeamRoot = ebeamGltf.scene;
  upgradeCellMaterials(ebeamRoot);
  ebeamRoot.position.set(toolX[2], 0, 0);
  const ebOrig = ebeamRoot.getObjectByName('Anchor_EBeam_Origin');
  const ebStage = ebeamRoot.getObjectByName('Anchor_Substrate_Stage');
  const p0 = ebOrig ? ebOrig.position.clone() : new THREE.Vector3(0, 0.72, 0);
  const p1 = ebStage ? ebStage.position.clone() : new THREE.Vector3(0, 1.85, 0);

  const arcCurve = new THREE.CatmullRomCurve3([
    p0.clone().add(new THREE.Vector3(-0.42, -0.18, 0.12)),
    p0.clone().add(new THREE.Vector3(-0.28, 0.25, 0.08)),
    p0.clone().add(new THREE.Vector3(-0.08, 0.18, 0)),
    p0.clone(),
  ]);
  const arcGeo = new THREE.TubeGeometry(arcCurve, 24, 0.045, 8, false);
  const plumeH = Math.max(0.65, p1.y - p0.y);
  const plumeGeo = new THREE.ConeGeometry(0.62, plumeH, 24, 1, true);
  const vaporGeo = new THREE.SphereGeometry(0.045, 8, 8);
  geos.push(arcGeo, plumeGeo, vaporGeo);

  const arcMesh = new THREE.Mesh(arcGeo, fxMat);
  const plumeMesh = new THREE.Mesh(plumeGeo, plumeMat);
  plumeMesh.rotation.x = Math.PI;
  plumeMesh.position.set(p0.x, p0.y + plumeH * 0.5, p0.z);

  const vaporCount = 28;
  const vaporInst = new THREE.InstancedMesh(vaporGeo, fxMat, vaporCount);
  ebeamRoot.add(arcMesh, plumeMesh, vaporInst);
  group.add(ebeamRoot);

  const dummy = new THREE.Matrix4();

  return {
    group,
    toolX,
    update(timeSec: number) {
      // Gentle Y-axis rotation on equipment tools so they don't feel static
      probeRoot.rotation.y = Math.sin(timeSec * 0.35) * 0.22;
      sputterRoot.rotation.y = Math.sin(timeSec * 0.35 + 1.0) * 0.22;
      ebeamRoot.rotation.y = Math.sin(timeSec * 0.35 + 2.0) * 0.22;

      plasmaRing.scale.setScalar(0.92 + 0.1 * Math.sin(timeSec * 6.5));
      plumeMesh.scale.set(
        0.95 + 0.06 * Math.sin(timeSec * 4.2),
        1,
        0.95 + 0.06 * Math.cos(timeSec * 4.2)
      );

      // Rising evaporated vapor particles from hearth (p0) to substrate stage (p1)
      for (let i = 0; i < vaporCount; i++) {
        const u = (timeSec * 0.65 + i / vaporCount) % 1;
        const spread = u * 0.52;
        const ang = i * 2.3 + timeSec * 0.8;
        dummy.makeScale(1 - u * 0.4, 1 - u * 0.4, 1 - u * 0.4);
        dummy.setPosition(
          p0.x + Math.cos(ang) * spread,
          p0.y + u * plumeH,
          p0.z + Math.sin(ang) * spread
        );
        vaporInst.setMatrixAt(i, dummy);
      }
      vaporInst.instanceMatrix.needsUpdate = true;
    },
    setTheme(t: ThemeTokens) {
      fxMat.color.set(t.acc);
      fxMat.emissive.set(t.acc);
      plasmaMat.color.set(t.acc);
      plasmaMat.emissive.set(t.acc);
      plumeMat.color.set(t.acc);
      plumeMat.emissive.set(t.acc);
    },
    dispose() {
      geos.forEach((g) => g.dispose());
      mats.forEach((m) => m.dispose());
    },
  };
}
