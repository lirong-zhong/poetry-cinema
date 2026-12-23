import * as THREE from 'three';
import { createRNG, GLSL_NOISE } from './noise.js';
import { getGroundHeight } from './terrain.js';

function trailCenterX(z) {
  return Math.sin(z * 0.08) * 2.2 + z * 0.12;
}

export function createFenceAndTrailSystem() {
  const group = new THREE.Group();
  const rng = createRNG(202607);

  const sharedUniforms = {
    uTime: { value: 0 },
    uSunDir: { value: new THREE.Vector3(-0.37, 0.145, -0.92).normalize() },
    uFogDensity: { value: 0.012 },
    uGodRayIntensity: { value: 0.7 }
  };

  // --- 1. AST-LZ-07: Tang Dynasty Rustic Wooden Fence (鹿柴) ---
  const woodMat = new THREE.ShaderMaterial({
    uniforms: sharedUniforms,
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
        vec3 L = normalize(uSunDir);

        float grain = fbm2(vec2(vUv.x * 16.0, vUv.y * 5.0 + vWorldPos.z * 0.4));
        float crack = smoothstep(0.32, 0.78, fbm2(vec2(vUv.x * 34.0, vUv.y * 8.0)));
        float mossMask = smoothstep(0.45, 0.0, vUv.y) * smoothstep(0.38, 0.75, fbm2(vWorldPos.xz * 2.8));

        vec3 barkDark = vec3(0.09, 0.068, 0.048);
        vec3 barkWarm = vec3(0.24, 0.175, 0.115);
        vec3 baseCol = mix(barkDark, barkWarm, grain * 0.65 + crack * 0.35);
        vec3 mossCol = vec3(0.11, 0.22, 0.08);
        baseCol = mix(baseCol, mossCol, mossMask * 0.75);

        float ndl = max(dot(N, L), 0.0);
        float rim = pow(1.0 - max(dot(N, V), 0.0), 3.0) * max(dot(-V, L) * 0.5 + 0.5, 0.2);

        vec3 col = baseCol * (0.28 + 1.35 * ndl * vec3(1.05, 0.82, 0.55));
        col += vec3(0.95, 0.68, 0.34) * rim * 0.32;
        col += vec3(0.06, 0.11, 0.13) * (0.4 + 0.6 * max(N.y, 0.0)) * 0.35;

        float dist = length(cameraPosition - vWorldPos);
        float fogFactor = 1.0 - exp(-pow(dist * uFogDensity, 1.5));
        vec3 fogCol = mix(vec3(0.07, 0.14, 0.19), vec3(0.68, 0.42, 0.22), pow(max(dot(-V, L), 0.0), 2.8) * 0.7);
        col = mix(col, fogCol, clamp(fogFactor, 0.0, 0.90));
        gl_FragColor = vec4(col, 1.0);
      }
    `
  });

  const ropeMat = new THREE.ShaderMaterial({
    uniforms: sharedUniforms,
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
      void main() {
        vec3 N = normalize(vNormal);
        vec3 V = normalize(cameraPosition - vWorldPos);
        vec3 L = normalize(uSunDir);
        float twist = 0.75 + 0.25 * sin(vUv.x * 48.0 + vUv.y * 12.0);
        vec3 hemp = vec3(0.36, 0.28, 0.17) * twist;
        float ndl = max(dot(N, L), 0.0);
        float rim = pow(1.0 - max(dot(N, V), 0.0), 2.6);
        vec3 col = hemp * (0.35 + 1.35 * ndl * vec3(1.05, 0.85, 0.58)) + vec3(0.95, 0.72, 0.36) * rim * 0.25;
        float dist = length(cameraPosition - vWorldPos);
        float fogFactor = 1.0 - exp(-pow(dist * uFogDensity, 1.5));
        vec3 fogCol = mix(vec3(0.07, 0.14, 0.19), vec3(0.68, 0.42, 0.22), pow(max(dot(-V, L), 0.0), 2.8) * 0.7);
        col = mix(col, fogCol, clamp(fogFactor, 0.0, 0.90));
        gl_FragColor = vec4(col, 1.0);
      }
    `
  });

  // Place rustic wooden fence along the trail: visible clearly in SHOT-03, SHOT-04, SHOT-19
  const postCoords = [];
  for (let i = 0; i < 8; i++) {
    const z = 1.8 + i * 1.35;
    const x = -0.95 - i * 0.14 + Math.sin(i * 0.7) * 0.08;
    const y = getGroundHeight(x, z);
    const h = 1.08 + (rng() - 0.5) * 0.14;
    postCoords.push({ x, y, z, h });

    const postGeo = new THREE.CylinderGeometry(0.068, 0.088, h, 9, 5);
    const posAttr = postGeo.attributes.position;
    for (let k = 0; k < posAttr.count; k++) {
      const py = posAttr.getY(k);
      const bend = Math.sin(py * 2.5 + i) * 0.015;
      posAttr.setX(k, posAttr.getX(k) + bend);
    }
    postGeo.computeVertexNormals();
    const post = new THREE.Mesh(postGeo, woodMat);
    post.position.set(x, y + h * 0.46, z);
    post.rotation.z = (rng() - 0.5) * 0.07;
    post.rotation.x = (rng() - 0.5) * 0.05;
    group.add(post);

    // Cross-lashed hemp rope bindings at top & lower rail heights
    for (const ry of [0.38, 0.78]) {
      for (const tilt of [0.45, -0.45]) {
        const ropeGeo = new THREE.TorusGeometry(0.095, 0.019, 6, 14);
        const rope = new THREE.Mesh(ropeGeo, ropeMat);
        rope.position.set(x, y + ry, z);
        rope.rotation.x = Math.PI * 0.5 + tilt;
        rope.rotation.y = tilt * 0.8;
        group.add(rope);
      }
    }
  }

  // Horizontal timber rails connecting posts
  for (let i = 0; i < postCoords.length - 1; i++) {
    const a = postCoords[i];
    const b = postCoords[i + 1];
    for (const ry of [0.38, 0.78]) {
      const pA = new THREE.Vector3(a.x + 0.05, a.y + ry, a.z);
      const pB = new THREE.Vector3(b.x + 0.05, b.y + ry + (rng() - 0.5) * 0.04, b.z);
      const dir = new THREE.Vector3().subVectors(pB, pA);
      const len = dir.length() + 0.16;
      const railGeo = new THREE.CylinderGeometry(0.042, 0.048, len, 8, 4);
      const rail = new THREE.Mesh(railGeo, woodMat);
      rail.position.copy(pA).addScaledVector(dir, 0.5);
      rail.quaternion.setFromUnitVectors(new THREE.Vector3(0, 1, 0), dir.clone().normalize());
      group.add(rail);
    }
  }

  // --- 2. AST-LZ-02: Wangchuan Valley Bamboo Grove (辋川竹林) ---
  const bambooMat = new THREE.ShaderMaterial({
    uniforms: sharedUniforms,
    vertexShader: `
      uniform float uTime;
      varying vec3 vWorldPos;
      varying vec3 vNormal;
      varying float vH;
      void main() {
        vec4 wp = modelMatrix * instanceMatrix * vec4(position, 1.0);
        vH = clamp(position.y / 6.5, 0.0, 1.0);
        float sway = sin(uTime * 1.15 + wp.x * 0.65 + wp.z * 0.55) * 0.16 * vH * vH;
        wp.x += sway;
        wp.z += sway * 0.45;
        vWorldPos = wp.xyz;
        vNormal = normalize(mat3(modelMatrix) * mat3(instanceMatrix) * normal);
        gl_Position = projectionMatrix * viewMatrix * wp;
      }
    `,
    fragmentShader: `
      uniform vec3 uSunDir;
      uniform float uFogDensity;
      varying vec3 vWorldPos;
      varying vec3 vNormal;
      varying float vH;
      void main() {
        vec3 N = normalize(vNormal);
        vec3 V = normalize(cameraPosition - vWorldPos);
        vec3 L = normalize(uSunDir);
        float nodeRing = smoothstep(0.92, 0.99, abs(sin(vH * 36.0)));
        vec3 culmCol = mix(vec3(0.09, 0.19, 0.11), vec3(0.18, 0.28, 0.14), vH);
        culmCol = mix(culmCol, vec3(0.28, 0.30, 0.18), nodeRing * 0.55);
        float ndl = max(dot(N, L), 0.0);
        float rim = pow(1.0 - max(dot(N, V), 0.0), 2.5);
        vec3 col = culmCol * (0.35 + 1.25 * ndl) + vec3(0.88, 0.78, 0.42) * rim * 0.24;
        float dist = length(cameraPosition - vWorldPos);
        float fogFactor = 1.0 - exp(-pow(dist * uFogDensity, 1.5));
        vec3 fogCol = mix(vec3(0.07, 0.14, 0.19), vec3(0.68, 0.42, 0.22), pow(max(dot(-V, L), 0.0), 2.8) * 0.7);
        col = mix(col, fogCol, clamp(fogFactor, 0.0, 0.90));
        gl_FragColor = vec4(col, 1.0);
      }
    `
  });

  const culmGeo = new THREE.CylinderGeometry(0.026, 0.038, 6.8, 6, 6);
  culmGeo.translate(0, 3.4, 0);
  const bambooPositions = [];
  for (let i = 0; i < 64; i++) {
    const side = i < 40 ? -1 : 1;
    const x = side < 0 ? (-2.2 - rng() * 3.8) : (2.6 + rng() * 4.2);
    const z = 1.2 + rng() * 14.5;
    if (Math.hypot(x, z) < 3.4) continue;
    bambooPositions.push({ x, z, y: getGroundHeight(x, z) - 0.1, s: 0.75 + rng() * 0.55, lean: (rng() - 0.5) * 0.14 });
  }
  const bambooInst = new THREE.InstancedMesh(culmGeo, bambooMat, bambooPositions.length);
  const dummy = new THREE.Object3D();
  bambooPositions.forEach((b, idx) => {
    dummy.position.set(b.x, b.y, b.z);
    dummy.rotation.set(b.lean * 0.5, rng() * Math.PI * 2, b.lean);
    dummy.scale.set(1, b.s, 1);
    dummy.updateMatrix();
    bambooInst.setMatrixAt(idx, dummy.matrix);
  });
  bambooInst.instanceMatrix.needsUpdate = true;
  group.add(bambooInst);

  // --- 3. AST-LZ-05: Damp Forest Trail & Delicate Deer Hoofprints (鹿蹄印) ---
  const trailGeo = new THREE.PlaneGeometry(1.75, 13.5, 18, 64);
  trailGeo.rotateX(-Math.PI / 2);
  const tPos = trailGeo.attributes.position;
  for (let i = 0; i < tPos.count; i++) {
    const lx = tPos.getX(i);
    const lz = tPos.getZ(i) + 6.4;
    const wx = lx + Math.sin(lz * 0.25) * 0.35 + 0.15;
    const wy = getGroundHeight(wx, lz) + 0.025;
    tPos.setXYZ(i, wx, wy, lz);
  }
  trailGeo.computeVertexNormals();

  const trailMat = new THREE.ShaderMaterial({
    transparent: true,
    depthWrite: false,
    uniforms: sharedUniforms,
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
      uniform float uGodRayIntensity;
      varying vec3 vWorldPos;
      varying vec3 vNormal;
      varying vec2 vUv;
      ${GLSL_NOISE}

      // Cloven deer hoofprint SDF in trail-space
      float hoofSDF(vec2 p, vec2 c, float ang) {
        vec2 d = p - c;
        float ca = cos(ang), sa = sin(ang);
        d = mat2(ca, -sa, sa, ca) * d;
        // Two slender teardrop lobes
        vec2 l1 = (d - vec2(-0.022, 0.0)) / vec2(0.018, 0.048);
        vec2 l2 = (d - vec2( 0.022, 0.0)) / vec2(0.018, 0.048);
        float s1 = length(l1);
        float s2 = length(l2);
        return min(s1, s2);
      }

      void main() {
        float edge = 1.0 - abs(vUv.x * 2.0 - 1.0);
        float alpha = smoothstep(0.0, 0.38, edge) * smoothstep(0.0, 0.12, vUv.y) * smoothstep(1.0, 0.88, vUv.y);
        if (alpha < 0.01) discard;

        vec3 N = normalize(vNormal);
        vec3 V = normalize(cameraPosition - vWorldPos);
        vec3 L = normalize(uSunDir);

        float mudNoise = fbm2(vWorldPos.xz * 3.8);
        float puddle = smoothstep(0.42, 0.72, fbm2(vWorldPos.xz * 1.9 + vec2(3.1, -1.7))) * smoothstep(0.25, 0.7, edge);

        // Place 6 delicate cloven deer hoofprints along z=0.6..2.4 (right in SHOT-16 focus!)
        float hoof = 10.0;
        hoof = min(hoof, hoofSDF(vWorldPos.xz, vec2(0.10, 0.82),  0.18));
        hoof = min(hoof, hoofSDF(vWorldPos.xz, vec2(0.24, 1.18), -0.10));
        hoof = min(hoof, hoofSDF(vWorldPos.xz, vec2(0.04, 1.56),  0.12));
        hoof = min(hoof, hoofSDF(vWorldPos.xz, vec2(0.20, 1.95), -0.08));
        hoof = min(hoof, hoofSDF(vWorldPos.xz, vec2(0.08, 2.38),  0.15));
        hoof = min(hoof, hoofSDF(vWorldPos.xz, vec2(0.28, 0.45), -0.14));

        float hoofIndent = 1.0 - smoothstep(0.65, 1.05, hoof);
        float hoofRim = smoothstep(0.88, 1.08, hoof) * (1.0 - smoothstep(1.08, 1.45, hoof));

        vec3 soilCol = mix(vec3(0.075, 0.058, 0.040), vec3(0.15, 0.11, 0.072), mudNoise);
        soilCol = mix(soilCol, vec3(0.025, 0.020, 0.015), hoofIndent * 0.82);

        // Specular sheen from sunset grazing damp soil & hoofprint rims
        vec3 H = normalize(L + V);
        float spec = pow(max(dot(N, H), 0.0), mix(18.0, 96.0, puddle + hoofIndent * 0.5));
        float sunPool = exp(-dot(vWorldPos.xz - vec2(0.15, 1.2), vWorldPos.xz - vec2(0.15, 1.2)) / 3.8) * uGodRayIntensity;

        vec3 col = soilCol * (0.42 + 1.1 * max(dot(N, L), 0.0) + sunPool * vec3(1.15, 0.78, 0.36));
        col += vec3(1.0, 0.76, 0.42) * spec * (0.28 + puddle * 0.85 + hoofIndent * 0.65);
        col += vec3(0.95, 0.68, 0.32) * hoofRim * (0.35 + sunPool * 0.65);

        float dist = length(cameraPosition - vWorldPos);
        float fogFactor = 1.0 - exp(-pow(dist * uFogDensity, 1.5));
        vec3 fogCol = mix(vec3(0.07, 0.14, 0.19), vec3(0.68, 0.42, 0.22), pow(max(dot(-V, L), 0.0), 2.8) * 0.7);
        col = mix(col, fogCol, clamp(fogFactor, 0.0, 0.90));

        gl_FragColor = vec4(col, alpha * 0.88);
      }
    `
  });
  group.add(new THREE.Mesh(trailGeo, trailMat));

  // --- 4. Scattered Fallen Autumn Leaves + Drifting Leaves in Air ---
  const leafCount = 120;
  const leafGeo = new THREE.PlaneGeometry(0.085, 0.12);
  const leafMat = new THREE.ShaderMaterial({
    side: THREE.DoubleSide,
    uniforms: sharedUniforms,
    vertexShader: `
      uniform float uTime;
      attribute vec3 aDrift;
      varying vec3 vWorldPos;
      varying float vPhase;
      void main() {
        vPhase = aDrift.z;
        vec4 wp = modelMatrix * instanceMatrix * vec4(position, 1.0);
        if (aDrift.y > 0.5) {
          // Gentle airborne drifting leaf
          float fallT = fract(uTime * 0.045 + aDrift.z);
          wp.y = mix(6.5, 0.35, fallT);
          wp.x += sin(uTime * 0.9 + aDrift.z * 12.0) * 0.55;
          wp.z += cos(uTime * 0.7 + aDrift.z * 9.0) * 0.45;
        }
        vWorldPos = wp.xyz;
        gl_Position = projectionMatrix * viewMatrix * wp;
      }
    `,
    fragmentShader: `
      uniform vec3 uSunDir;
      uniform float uFogDensity;
      varying vec3 vWorldPos;
      varying float vPhase;
      void main() {
        vec3 col = mix(vec3(0.45, 0.24, 0.07), vec3(0.72, 0.46, 0.14), fract(vPhase * 7.3));
        vec3 V = normalize(cameraPosition - vWorldPos);
        vec3 L = normalize(uSunDir);
        float dist = length(cameraPosition - vWorldPos);
        float fogFactor = 1.0 - exp(-pow(dist * uFogDensity, 1.5));
        vec3 fogCol = mix(vec3(0.07, 0.14, 0.19), vec3(0.68, 0.42, 0.22), pow(max(dot(-V, L), 0.0), 2.8) * 0.7);
        col = mix(col, fogCol, clamp(fogFactor, 0.0, 0.90));
        gl_FragColor = vec4(col, 1.0);
      }
    `
  });
  const driftArr = new Float32Array(leafCount * 3);
  const leafInst = new THREE.InstancedMesh(leafGeo, leafMat, leafCount);
  for (let i = 0; i < leafCount; i++) {
    const airborne = i < 32 ? 1.0 : 0.0;
    const x = airborne ? (rng() - 0.5) * 14.0 : (-1.6 + rng() * 3.4);
    const z = airborne ? (-4.0 + rng() * 18.0) : (0.5 + rng() * 10.5);
    const y = airborne ? 3.0 : (getGroundHeight(x, z) + 0.035);
    dummy.position.set(x, y, z);
    dummy.rotation.set(airborne ? rng() * Math.PI : -Math.PI * 0.5 + (rng() - 0.5) * 0.2, rng() * Math.PI * 2, rng() * 0.5);
    const sc = 0.7 + rng() * 0.7;
    dummy.scale.set(sc, sc, sc);
    dummy.updateMatrix();
    leafInst.setMatrixAt(i, dummy.matrix);
    driftArr[i * 3 + 0] = rng();
    driftArr[i * 3 + 1] = airborne;
    driftArr[i * 3 + 2] = rng();
  }
  leafGeo.setAttribute('aDrift', new THREE.InstancedBufferAttribute(driftArr, 3));
  leafInst.instanceMatrix.needsUpdate = true;
  group.add(leafInst);

  return {
    group,
    update(time, sunDir, fogDensity, godRayIntensity) {
      sharedUniforms.uTime.value = time;
      sharedUniforms.uSunDir.value.copy(sunDir);
      sharedUniforms.uFogDensity.value = fogDensity;
      sharedUniforms.uGodRayIntensity.value = godRayIntensity;
    }
  };
}
