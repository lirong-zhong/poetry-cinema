import * as THREE from 'three';
import { createRNG, GLSL_NOISE } from './noise.js';
import { getGroundHeight } from './terrain.js';

function createPineTuftTexture() {
  const size = 256;
  const canvas = document.createElement('canvas');
  canvas.width = size;
  canvas.height = size;
  const ctx = canvas.getContext('2d');
  ctx.clearRect(0, 0, size, size);

  const rng = createRNG(8801);
  const cx = size * 0.5, cy = size * 0.52;

  const grad = ctx.createRadialGradient(cx, cy, 8, cx, cy, size * 0.44);
  grad.addColorStop(0.0, 'rgba(195, 220, 180, 0.94)');
  grad.addColorStop(0.55, 'rgba(155, 190, 145, 0.72)');
  grad.addColorStop(1.0, 'rgba(100, 130, 95, 0.0)');
  ctx.fillStyle = grad;
  ctx.beginPath();
  ctx.arc(cx, cy, size * 0.45, 0, Math.PI * 2);
  ctx.fill();

  for (let cluster = 0; cluster < 30; cluster++) {
    const angleC = (cluster / 30) * Math.PI * 2 + (rng() - 0.5) * 0.4;
    const distC = (0.10 + rng() * 0.27) * size;
    const ox = cx + Math.cos(angleC) * distC;
    const oy = cy + Math.sin(angleC) * distC * 0.72;

    const needles = 16 + Math.floor(rng() * 10);
    for (let n = 0; n < needles; n++) {
      const a = angleC + (rng() - 0.5) * 1.45;
      const len = (0.10 + rng() * 0.14) * size;
      const shade = 140 + Math.floor(rng() * 105);
      ctx.strokeStyle = `rgba(${shade - 18}, ${shade}, ${shade - 32}, ${0.78 + rng() * 0.22})`;
      ctx.lineWidth = 1.5 + rng() * 1.4;
      ctx.beginPath();
      ctx.moveTo(ox, oy);
      ctx.lineTo(ox + Math.cos(a) * len, oy + Math.sin(a) * len * 0.85);
      ctx.stroke();
    }
  }

  const tex = new THREE.CanvasTexture(canvas);
  tex.needsUpdate = true;
  return tex;
}

// Delicate botanical pinnate fern frond texture (replaces chunky grass triangles!)
function createFernFrondTexture() {
  const w = 128, h = 256;
  const canvas = document.createElement('canvas');
  canvas.width = w;
  canvas.height = h;
  const ctx = canvas.getContext('2d');
  ctx.clearRect(0, 0, w, h);

  // Central stem (rachis)
  ctx.strokeStyle = 'rgba(130, 170, 95, 0.95)';
  ctx.lineWidth = 2.6;
  ctx.beginPath();
  ctx.moveTo(w * 0.5, h);
  ctx.lineTo(w * 0.5, 10);
  ctx.stroke();

  // 18 pairs of delicate curved pinnae (leaflets) tapering smoothly to the tip
  const pairs = 18;
  for (let i = 0; i < pairs; i++) {
    const t = i / (pairs - 1); // 0 = base, 1 = tip
    const y = h * (0.90 - t * 0.82);
    const span = Math.sin(Math.pow(t, 0.65) * Math.PI * 0.92) * (w * 0.43);
    const leafW = Math.max(2.2, (1.0 - t * 0.55) * 6.5);

    for (const side of [-1, 1]) {
      ctx.fillStyle = `rgba(${125 + Math.floor(t * 55)}, ${175 + Math.floor(t * 45)}, ${85 + Math.floor(t * 30)}, 0.96)`;
      ctx.beginPath();
      ctx.moveTo(w * 0.5, y);
      ctx.quadraticCurveTo(w * 0.5 + side * span * 0.55, y - leafW * 1.1, w * 0.5 + side * span, y - leafW * 0.6);
      ctx.quadraticCurveTo(w * 0.5 + side * span * 0.55, y + leafW * 0.4, w * 0.5, y + leafW * 0.25);
      ctx.closePath();
      ctx.fill();
    }
  }

  const tex = new THREE.CanvasTexture(canvas);
  tex.needsUpdate = true;
  return tex;
}

// Build a tapered curved tube with guaranteed OUTWARD normals!
function buildTaperedBranchGeo(points, rStart, rEnd, tubularSegs = 12, radialSegs = 8) {
  const curve = new THREE.CatmullRomCurve3(points);
  const frames = curve.computeFrenetFrames(tubularSegs, false);
  const positions = [];
  const normals = [];
  const uvs = [];
  const indices = [];

  for (let i = 0; i <= tubularSegs; i++) {
    const t = i / tubularSegs;
    const p = curve.getPointAt(t);
    const N = frames.normals[i];
    const B = frames.binormals[i];
    const radius = rStart * Math.pow(1 - t, 0.78) + rEnd * t;

    for (let j = 0; j <= radialSegs; j++) {
      const v = (j / radialSegs) * Math.PI * 2;
      const sin = Math.sin(v), cos = Math.cos(v);
      const nx = cos * N.x + sin * B.x;
      const ny = cos * N.y + sin * B.y;
      const nz = cos * N.z + sin * B.z;
      positions.push(p.x + radius * nx, p.y + radius * ny, p.z + radius * nz);
      normals.push(nx, ny, nz);
      uvs.push(j / radialSegs, t * 4.5);
    }
  }

  const stride = radialSegs + 1;
  for (let i = 0; i < tubularSegs; i++) {
    for (let j = 0; j < radialSegs; j++) {
      const a = i * stride + j;
      const b = (i + 1) * stride + j;
      const c = (i + 1) * stride + (j + 1);
      const d = i * stride + (j + 1);
      // Outward CCW winding
      indices.push(a, d, b, b, d, c);
    }
  }

  const geo = new THREE.BufferGeometry();
  geo.setAttribute('position', new THREE.Float32BufferAttribute(positions, 3));
  geo.setAttribute('normal', new THREE.Float32BufferAttribute(normals, 3));
  geo.setAttribute('uv', new THREE.Float32BufferAttribute(uvs, 2));
  geo.setIndex(indices);
  return geo;
}

function mergeBufferGeometries(geos) {
  let totalVerts = 0, totalIdx = 0;
  for (const g of geos) {
    totalVerts += g.attributes.position.count;
    totalIdx += g.index.count;
  }
  const pos = new Float32Array(totalVerts * 3);
  const norm = new Float32Array(totalVerts * 3);
  const uv = new Float32Array(totalVerts * 2);
  const idx = new Uint32Array(totalIdx);

  let vOff = 0, iOff = 0;
  for (const g of geos) {
    pos.set(g.attributes.position.array, vOff * 3);
    norm.set(g.attributes.normal.array, vOff * 3);
    uv.set(g.attributes.uv.array, vOff * 2);
    const gi = g.index.array;
    for (let k = 0; k < gi.length; k++) idx[iOff + k] = gi[k] + vOff;
    vOff += g.attributes.position.count;
    iOff += gi.length;
    g.dispose();
  }

  const merged = new THREE.BufferGeometry();
  merged.setAttribute('position', new THREE.BufferAttribute(pos, 3));
  merged.setAttribute('normal', new THREE.BufferAttribute(norm, 3));
  merged.setAttribute('uv', new THREE.BufferAttribute(uv, 2));
  merged.setIndex(new THREE.BufferAttribute(idx, 1));
  return merged;
}

function isInCameraCorridor(x, z) {
  if (Math.hypot(x, z) < 4.2) return true;
  if (z > 0 && z < 26) {
    const camX = z * 0.34;
    if (Math.abs(x - camX) < 3.4) return true;
  }
  if (z < 0 && z > -10 && Math.abs(x - z * 0.38) < 2.6) return true;
  return false;
}

export function createAncientForest() {
  const group = new THREE.Group();
  const rng = createRNG(202605);

  const sharedUniforms = {
    uTime: { value: 0 },
    uSunDir: { value: new THREE.Vector3(-0.37, 0.145, -0.92).normalize() },
    uFogDensity: { value: 0.006 }
  };

  const treeSpecs = [
    { x: -4.6, z: -2.2, h: 15.5, r: 0.44, leanX: 1.4, leanZ: 0.5, hero: true },
    { x: 5.4,  z: -3.0, h: 16.5, r: 0.46, leanX: -1.6, leanZ: 0.4, hero: true },
    { x: -5.2, z: 4.0,  h: 14.5, r: 0.40, leanX: 1.0, leanZ: -0.6, hero: true },
    { x: 7.4,  z: 4.8,  h: 15.0, r: 0.42, leanX: -1.2, leanZ: -0.5, hero: true },
    { x: -1.2, z: -7.5, h: 17.0, r: 0.48, leanX: 0.6, leanZ: 0.8, hero: true },
    { x: 2.2,  z: 13.8, h: 15.5, r: 0.40, leanX: -0.8, leanZ: -0.4, hero: true },
    { x: -4.2, z: 12.2, h: 16.0, r: 0.43, leanX: 0.9, leanZ: 0.3, hero: true },
    { x: 9.8,  z: 16.5, h: 15.5, r: 0.42, leanX: -1.0, leanZ: 0.2, hero: true },
    { x: 0.8,  z: 19.5, h: 14.5, r: 0.38, leanX: 0.6, leanZ: -0.5, hero: true },
    { x: 11.5, z: 22.0, h: 16.0, r: 0.42, leanX: -1.1, leanZ: 0.3, hero: true }
  ];

  for (let attempt = 0; attempt < 260 && treeSpecs.length < 95; attempt++) {
    const x = (rng() - 0.5) * 96;
    const z = (rng() - 0.5) * 86 + 6;
    if (isInCameraCorridor(x, z)) continue;
    let tooClose = false;
    for (const t of treeSpecs) {
      if (Math.hypot(t.x - x, t.z - z) < 4.2) { tooClose = true; break; }
    }
    if (tooClose) continue;
    treeSpecs.push({
      x, z,
      h: 11.5 + rng() * 9.0,
      r: 0.26 + rng() * 0.20,
      leanX: (rng() - 0.5) * 2.2,
      leanZ: (rng() - 0.5) * 2.0,
      hero: false
    });
  }

  const barkGeos = [];
  const foliageTransforms = [];

  for (const t of treeSpecs) {
    const gy = getGroundHeight(t.x, t.z) - 0.35;
    const p0 = new THREE.Vector3(t.x, gy, t.z);
    const p1 = new THREE.Vector3(t.x + t.leanX * 0.25 + (rng() - 0.5) * 0.4, gy + t.h * 0.33, t.z + t.leanZ * 0.25);
    const p2 = new THREE.Vector3(t.x + t.leanX * 0.72 + (rng() - 0.5) * 0.5, gy + t.h * 0.68, t.z + t.leanZ * 0.72);
    const p3 = new THREE.Vector3(t.x + t.leanX, gy + t.h, t.z + t.leanZ);

    barkGeos.push(buildTaperedBranchGeo([p0, p1, p2, p3], t.r, t.r * 0.14, t.hero ? 11 : 7, t.hero ? 8 : 6));

    const trunkCurve = new THREE.CatmullRomCurve3([p0, p1, p2, p3]);
    const branchCount = t.hero ? 6 : 4;

    for (let b = 0; b < branchCount; b++) {
      const frac = 0.44 + (b / branchCount) * 0.50;
      const origin = trunkCurve.getPointAt(frac);
      const angle = (b * 2.39996) + rng() * 0.8;
      const reach = (2.5 + rng() * 2.9) * (1.25 - frac * 0.45);
      const dx = Math.cos(angle) * reach;
      const dz = Math.sin(angle) * reach;

      const mid = new THREE.Vector3(origin.x + dx * 0.52, origin.y + 0.35 + rng() * 0.6, origin.z + dz * 0.52);
      const tip = new THREE.Vector3(origin.x + dx, origin.y + 0.55 + rng() * 0.85, origin.z + dz);

      barkGeos.push(buildTaperedBranchGeo([origin, mid, tip], t.r * (0.40 - frac * 0.16), 0.035, 5, 5));

      const pads = t.hero ? 5 : 3;
      for (let k = 0; k < pads; k++) {
        const u = 0.45 + (k / pads) * 0.65;
        foliageTransforms.push({
          pos: new THREE.Vector3(origin.x + dx * u + (rng() - 0.5) * 1.15, origin.y + 0.55 + (rng() - 0.25) * 0.95, origin.z + dz * u + (rng() - 0.5) * 1.15),
          scale: (2.2 + rng() * 1.8) * (t.hero ? 1.08 : 1.0),
          rotY: rng() * Math.PI * 2,
          tiltX: (rng() - 0.5) * 0.55,
          tiltZ: (rng() - 0.5) * 0.55
        });
      }
    }

    for (let k = 0; k < 4; k++) {
      foliageTransforms.push({
        pos: new THREE.Vector3(p3.x + (rng() - 0.5) * 1.5, p3.y + (rng() - 0.2) * 0.8, p3.z + (rng() - 0.5) * 1.5),
        scale: 2.4 + rng() * 1.4,
        rotY: rng() * Math.PI * 2,
        tiltX: (rng() - 0.5) * 0.4,
        tiltZ: (rng() - 0.5) * 0.4
      });
    }
  }

  // Deep furrowed dark ancient pine bark with razor-thin golden sunset silhouette rim!
  const mergedBark = mergeBufferGeometries(barkGeos);
  const barkMat = new THREE.ShaderMaterial({
    uniforms: sharedUniforms,
    side: THREE.DoubleSide,
    vertexShader: `
      varying vec3 vWorldPos;
      varying vec3 vNormal;
      varying vec2 vUv;
      void main() {
        vUv = uv;
        vec4 wp = modelMatrix * vec4(position, 1.0);
        vWorldPos = wp.xyz;
        vNormal = normalize(mat3(modelMatrix) * normal);
        gl_Position = projectionMatrix * viewMatrix * wp;
      }
    `,
    fragmentShader: `
      uniform vec3 uSunDir;
      uniform float uFogDensity;
      varying vec3 vWorldPos;
      varying vec3 vNormal;
      varying vec2 vUv;
      ${GLSL_NOISE}

      void main() {
        vec3 N = normalize(vNormal);
        vec3 V = normalize(cameraPosition - vWorldPos);
        if (dot(N, V) < 0.0) N = -N; // Guarantee outward facing normal for crisp silhouette rim!
        vec3 L = normalize(uSunDir);

        // Deep furrowed ancient pine bark (rich dark umber-charcoal with subtle moss near roots)
        float furrow = fbm2(vec2(vUv.x * 18.0, vUv.y * 6.0));
        float fineBark = fbm2(vec2(vUv.x * 42.0, vUv.y * 14.0));
        vec3 barkBase = mix(vec3(0.022, 0.017, 0.014), vec3(0.075, 0.052, 0.036), furrow * 0.7 + fineBark * 0.3);

        float mossPatch = smoothstep(0.52, 0.80, fbm2(vWorldPos.xz * 1.1 + vWorldPos.y * 0.4)) * smoothstep(5.0, 0.3, vWorldPos.y);
        barkBase = mix(barkBase, vec3(0.035, 0.095, 0.042), mossPatch * 0.75);

        float NdotL = max(dot(N, L), 0.0);
        // Razor-thin golden sunset edge rim light on backlit trunks!
        float edge = 1.0 - clamp(dot(N, V), 0.0, 1.0);
        float rim = pow(edge, 4.2) * (0.25 + 0.75 * pow(max(dot(-V, L), 0.0), 1.5));

        vec3 ambient = barkBase * vec3(0.22, 0.34, 0.40);
        vec3 sunDiff = barkBase * vec3(1.0, 0.60, 0.28) * NdotL * 1.25;
        vec3 rimGlow = vec3(1.0, 0.64, 0.26) * rim * 0.95;
        vec3 col = ambient + sunDiff + rimGlow;

        float dist = length(cameraPosition - vWorldPos);
        float fogFactor = 1.0 - exp(-pow(dist * uFogDensity, 1.5));
        float sunAlign = pow(max(dot(-V, L), 0.0), 2.8);
        vec3 fogCol = mix(vec3(0.07, 0.15, 0.20), vec3(0.68, 0.40, 0.20), sunAlign * 0.75);
        col = mix(col, fogCol, clamp(fogFactor, 0.0, 0.92));

        gl_FragColor = vec4(col, 1.0);
      }
    `
  });
  group.add(new THREE.Mesh(mergedBark, barkMat));

  // Instanced Pine Foliage Cloud-Pads (deep ink-emerald shadows + warm golden backlit needles)
  const tuftTex = createPineTuftTexture();
  const cardA = new THREE.PlaneGeometry(1, 0.75);
  cardA.rotateX(-Math.PI * 0.36);
  const cardB = new THREE.PlaneGeometry(1, 0.75);
  cardB.rotateY(Math.PI * 0.5);
  cardB.rotateX(-Math.PI * 0.22);
  const foliageGeo = mergeBufferGeometries([cardA, cardB]);

  const foliageMat = new THREE.ShaderMaterial({
    uniforms: { ...sharedUniforms, uMap: { value: tuftTex } },
    side: THREE.DoubleSide,
    alphaTest: 0.28,
    vertexShader: `
      uniform float uTime;
      varying vec2 vUv;
      varying vec3 vWorldPos;
      varying vec3 vNormal;
      void main() {
        vUv = uv;
        vec4 instPos = instanceMatrix * vec4(position, 1.0);
        float phase = instPos.x * 0.35 + instPos.z * 0.27 + instPos.y * 0.15;
        float sway = sin(uTime * 1.15 + phase) * 0.13 + sin(uTime * 2.1 + phase * 1.7) * 0.035;
        instPos.x += sway * smoothstep(2.0, 12.0, instPos.y);
        instPos.z += sway * 0.6 * smoothstep(2.0, 12.0, instPos.y);

        vec4 wp = modelMatrix * instPos;
        vWorldPos = wp.xyz;
        vNormal = normalize(mat3(modelMatrix) * mat3(instanceMatrix) * normal);
        gl_Position = projectionMatrix * viewMatrix * wp;
      }
    `,
    fragmentShader: `
      uniform sampler2D uMap;
      uniform vec3 uSunDir;
      uniform float uFogDensity;
      varying vec2 vUv;
      varying vec3 vWorldPos;
      varying vec3 vNormal;

      void main() {
        vec4 tex = texture2D(uMap, vUv);
        if (tex.a < 0.28) discard;

        vec3 V = normalize(cameraPosition - vWorldPos);
        vec3 L = normalize(uSunDir);
        vec3 N = normalize(vNormal);
        if (!gl_FrontFacing) N = -N;

        float heightGrad = smoothstep(4.0, 18.0, vWorldPos.y);
        vec3 deepPine = vec3(0.010, 0.036, 0.032);
        vec3 midPine = vec3(0.026, 0.075, 0.046);
        vec3 baseCol = mix(deepPine, midPine, heightGrad * 0.60 + tex.g * 0.40);

        float diff = max(dot(N, L), 0.0) * 0.55 + 0.45;
        float backlit = pow(max(dot(-V, L), 0.0), 3.4);
        vec3 sss = vec3(0.98, 0.56, 0.18) * backlit * (0.35 + 0.65 * heightGrad) * tex.a;

        vec3 col = baseCol * (vec3(0.20, 0.32, 0.36) + vec3(0.95, 0.60, 0.28) * diff * 0.48) + sss * 0.34;

        float dist = length(cameraPosition - vWorldPos);
        float fogFactor = 1.0 - exp(-pow(dist * uFogDensity, 1.5));
        float sunAlign = pow(max(dot(-V, L), 0.0), 2.8);
        vec3 fogCol = mix(vec3(0.07, 0.15, 0.20), vec3(0.68, 0.40, 0.20), sunAlign * 0.75);
        col = mix(col, fogCol, clamp(fogFactor, 0.0, 0.92));

        gl_FragColor = vec4(col, 1.0);
      }
    `
  });

  const foliageInst = new THREE.InstancedMesh(foliageGeo, foliageMat, foliageTransforms.length);
  const dummy = new THREE.Object3D();
  for (let i = 0; i < foliageTransforms.length; i++) {
    const f = foliageTransforms[i];
    dummy.position.copy(f.pos);
    dummy.rotation.set(f.tiltX, f.rotY, f.tiltZ);
    dummy.scale.set(f.scale, f.scale * 0.72, f.scale);
    dummy.updateMatrix();
    foliageInst.setMatrixAt(i, dummy.matrix);
  }
  foliageInst.instanceMatrix.needsUpdate = true;
  group.add(foliageInst);

  // 3. Delicate Botanical Arching Fern Fronds (using alpha-tested pinnate frond texture!)
  const fernTex = createFernFrondTexture();
  const frondGeo = new THREE.PlaneGeometry(0.38, 0.82, 1, 6);
  const fPos = frondGeo.attributes.position;
  for (let i = 0; i < fPos.count; i++) {
    const y = fPos.getY(i) + 0.41; // 0..0.82
    const t = y / 0.82;
    fPos.setY(i, y);
    fPos.setZ(i, t * t * 0.36); // graceful botanical arch
  }
  frondGeo.computeVertexNormals();

  const fernMat = new THREE.ShaderMaterial({
    uniforms: { ...sharedUniforms, uMap: { value: fernTex } },
    side: THREE.DoubleSide,
    alphaTest: 0.32,
    vertexShader: `
      uniform float uTime;
      varying vec2 vUv;
      varying float vH;
      varying vec3 vWorldPos;
      void main() {
        vUv = uv;
        vH = clamp(position.y / 0.82, 0.0, 1.0);
        vec3 p = position;
        vec4 o = instanceMatrix * vec4(0.0, 0.0, 0.0, 1.0);
        p.x += sin(uTime * 1.45 + o.x * 0.9 + o.z * 0.7) * 0.055 * vH * vH;
        vec4 wp = modelMatrix * instanceMatrix * vec4(p, 1.0);
        vWorldPos = wp.xyz;
        gl_Position = projectionMatrix * viewMatrix * wp;
      }
    `,
    fragmentShader: `
      uniform sampler2D uMap;
      uniform vec3 uSunDir;
      uniform float uFogDensity;
      varying vec2 vUv;
      varying float vH;
      varying vec3 vWorldPos;
      void main() {
        vec4 tex = texture2D(uMap, vUv);
        if (tex.a < 0.32) discard;

        vec3 V = normalize(cameraPosition - vWorldPos);
        vec3 L = normalize(uSunDir);
        float clearingBoost = exp(-dot(vWorldPos.xz, vWorldPos.xz) / 10.0);
        vec3 base = mix(vec3(0.018, 0.062, 0.028), vec3(0.085, 0.21, 0.065), vH) * tex.rgb;
        float backlit = pow(max(dot(-V, L), 0.0), 2.5);
        vec3 col = base * (0.65 + 0.85 * clearingBoost) + vec3(0.85, 0.65, 0.20) * (0.15 + 0.75 * clearingBoost) * backlit * vH;

        float dist = length(cameraPosition - vWorldPos);
        float fogFactor = 1.0 - exp(-pow(dist * uFogDensity, 1.5));
        vec3 fogCol = mix(vec3(0.07, 0.15, 0.20), vec3(0.68, 0.40, 0.20), pow(max(dot(-V, L), 0.0), 2.8) * 0.75);
        col = mix(col, fogCol, clamp(fogFactor, 0.0, 0.92));
        gl_FragColor = vec4(col, 1.0);
      }
    `
  });

  const fernList = [];
  for (let c = 0; c < 90; c++) {
    let cx, cz;
    if (c < 38) {
      const ang = rng() * Math.PI * 2;
      const rad = 1.65 + rng() * 2.6;
      cx = Math.cos(ang) * rad;
      cz = Math.sin(ang) * rad;
    } else {
      cx = (rng() - 0.5) * 26;
      cz = -6 + rng() * 30;
      if (Math.hypot(cx, cz) < 1.6) continue;
    }
    const cy = getGroundHeight(cx, cz);
    const fronds = 5 + Math.floor(rng() * 3);
    for (let f = 0; f < fronds; f++) {
      fernList.push({
        x: cx + (rng() - 0.5) * 0.18,
        y: cy - 0.04,
        z: cz + (rng() - 0.5) * 0.18,
        rotY: (f / fronds) * Math.PI * 2 + rng() * 0.4,
        tilt: 0.35 + rng() * 0.42,
        scale: 0.65 + rng() * 0.70
      });
    }
  }

  const fernInst = new THREE.InstancedMesh(frondGeo, fernMat, fernList.length);
  for (let i = 0; i < fernList.length; i++) {
    const f = fernList[i];
    dummy.position.set(f.x, f.y, f.z);
    dummy.rotation.set(f.tilt, f.rotY, 0);
    dummy.scale.set(f.scale, f.scale, f.scale);
    dummy.updateMatrix();
    fernInst.setMatrixAt(i, dummy.matrix);
  }
  fernInst.instanceMatrix.needsUpdate = true;
  group.add(fernInst);

  return {
    group,
    update(time, sunDir, fogDensity) {
      sharedUniforms.uTime.value = time;
      sharedUniforms.uSunDir.value.copy(sunDir);
      sharedUniforms.uFogDensity.value = fogDensity;
    }
  };
}
