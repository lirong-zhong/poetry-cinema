import * as THREE from 'three';
import { fbm2D, GLSL_NOISE, createRNG } from './noise.js';

export function getGroundHeight(x, z) {
  const distFromCenter = Math.hypot(x, z);
  const clearingMask = Math.min(1.0, Math.max(0.0, (distFromCenter - 2.2) / 5.5));
  const smoothClearing = clearingMask * clearingMask * (3.0 - 2.0 * clearingMask);

  const pathCenterX = Math.sin(z * 0.08) * 2.2 + z * 0.12;
  const pathDist = Math.abs(x - pathCenterX);
  const pathIndent = Math.exp(-(pathDist * pathDist) / 4.5) * 0.28;

  const sideRise = Math.pow(Math.max(0, Math.abs(x) - 8.0), 1.35) * 0.12;
  const backDrop = z < -18 ? (z + 18) * 0.18 : 0.0;
  const n1 = (fbm2D(x * 0.055 + 11.3, z * 0.055 - 7.1, 4) - 0.5) * 2.6;
  const n2 = (fbm2D(x * 0.22 - 4.7, z * 0.22 + 19.2, 3) - 0.5) * 0.35;

  return (n1 + n2 + sideRise) * smoothClearing + backDrop - pathIndent * smoothClearing;
}

export function createTerrainAndMist() {
  const group = new THREE.Group();
  const sharedUniforms = {
    uTime: { value: 0 },
    uSunDir: { value: new THREE.Vector3(-0.37, 0.145, -0.92).normalize() },
    uFogDensity: { value: 0.006 }
  };

  // 1. Foreground Forest Floor (rich deep shaded forest soil + mossy patches + golden sunbeam pool)
  const groundGeo = new THREE.PlaneGeometry(140, 140, 150, 150);
  groundGeo.rotateX(-Math.PI / 2);
  const gPos = groundGeo.attributes.position;
  for (let i = 0; i < gPos.count; i++) {
    const x = gPos.getX(i);
    const z = gPos.getZ(i);
    gPos.setY(i, getGroundHeight(x, z));
  }
  groundGeo.computeVertexNormals();

  const groundMat = new THREE.ShaderMaterial({
    uniforms: sharedUniforms,
    vertexShader: `
      varying vec3 vWorldPos;
      varying vec3 vNormal;
      void main() {
        vec4 wp = modelMatrix * vec4(position, 1.0);
        vWorldPos = wp.xyz;
        vNormal = normalize(mat3(modelMatrix) * normal);
        gl_Position = projectionMatrix * viewMatrix * wp;
      }
    `,
    fragmentShader: `
      uniform float uTime;
      uniform vec3 uSunDir;
      uniform float uFogDensity;
      varying vec3 vWorldPos;
      varying vec3 vNormal;
      ${GLSL_NOISE}

      void main() {
        vec3 N = normalize(vNormal);
        vec3 V = normalize(cameraPosition - vWorldPos);
        vec3 L = normalize(uSunDir);

        float nFine = fbm2(vWorldPos.xz * 2.2);
        float nBroad = fbm2(vWorldPos.xz * 0.25 + vec2(5.1, -3.2));

        float pathCenter = sin(vWorldPos.z * 0.08) * 2.2 + vWorldPos.z * 0.12;
        float pathMask = exp(-pow(abs(vWorldPos.x - pathCenter), 2.0) / 3.2) * smoothstep(2.0, 5.0, length(vWorldPos.xz));

        vec3 soilCol = vec3(0.032, 0.025, 0.018);
        vec3 pineLitter = vec3(0.048, 0.034, 0.020);
        vec3 mossCol = mix(vec3(0.022, 0.075, 0.035), vec3(0.068, 0.155, 0.052), nFine);

        vec3 albedo = mix(pineLitter, mossCol, smoothstep(0.32, 0.68, nBroad));
        albedo = mix(albedo, soilCol, pathMask * 0.72);

        // Focused sunlit clearing pool around hero boulder with drifting leaf dapple
        float clearingDist = length(vWorldPos.xz - vec2(0.0, 0.1));
        float sunPool = exp(-(clearingDist * clearingDist) / 9.5);
        float dapple = fbm2(vWorldPos.xz * 1.1 + vec2(uTime * 0.05, uTime * 0.025));
        float dappleMask = smoothstep(0.34, 0.68, dapple);

        // Subtle ambient occlusion near the base of the hero boulder
        float boulderAO = smoothstep(1.15, 2.2, length(vWorldPos.xz));

        float NdotL = max(dot(N, L), 0.0);
        vec3 ambient = albedo * mix(vec3(0.10, 0.19, 0.24), vec3(0.16, 0.24, 0.26), N.y * 0.5 + 0.5);
        vec3 sunLight = vec3(1.0, 0.62, 0.26) * (0.12 + 1.85 * sunPool * (0.30 + 0.90 * dappleMask)) * (0.35 + 0.65 * NdotL);

        vec3 col = (ambient + albedo * sunLight) * (0.45 + 0.55 * boulderAO);

        float dist = length(cameraPosition - vWorldPos);
        float fogFactor = 1.0 - exp(-pow(dist * uFogDensity, 1.5));
        float sunAlign = pow(max(dot(-V, L), 0.0), 2.8);
        vec3 fogCol = mix(vec3(0.07, 0.15, 0.20), vec3(0.68, 0.40, 0.20), sunAlign * 0.75);
        col = mix(col, fogCol, clamp(fogFactor, 0.0, 0.92));

        gl_FragColor = vec4(col, 1.0);
      }
    `
  });
  group.add(new THREE.Mesh(groundGeo, groundMat));

  // 2. Layered Tang/Song Celadon-Indigo Mountain Ranges (distinct atmospheric depth planes!)
  const ridgeConfigs = [
    { z: -62,  width: 260, depth: 36, baseH: -8,  peakH: 36, freq: 0.024, seed: 1.3,  tint: new THREE.Color(0.032, 0.092, 0.125) },
    { z: -105, width: 340, depth: 48, baseH: -10, peakH: 54, freq: 0.019, seed: 4.7,  tint: new THREE.Color(0.055, 0.135, 0.185) },
    { z: -158, width: 420, depth: 60, baseH: -12, peakH: 74, freq: 0.014, seed: 9.2,  tint: new THREE.Color(0.090, 0.185, 0.245) },
    { z: -220, width: 520, depth: 75, baseH: -14, peakH: 94, freq: 0.011, seed: 15.8, tint: new THREE.Color(0.145, 0.235, 0.300) },
    { z: -295, width: 640, depth: 90, baseH: -16, peakH: 114, freq: 0.0085, seed: 23.4, tint: new THREE.Color(0.210, 0.290, 0.350) }
  ];

  for (const cfg of ridgeConfigs) {
    const geo = new THREE.PlaneGeometry(cfg.width, cfg.depth, 160, 28);
    geo.rotateX(-Math.PI / 2);
    const pos = geo.attributes.position;
    for (let i = 0; i < pos.count; i++) {
      const lx = pos.getX(i);
      const lz = pos.getZ(i);
      const zNorm = lz / (cfg.depth * 0.5);
      const ridgeEnv = Math.max(0, 1.0 - zNorm * zNorm);

      const n1 = 1.0 - Math.abs(fbm2D(lx * cfg.freq + cfg.seed, lz * cfg.freq * 1.4, 5) * 2.0 - 1.0);
      const n2 = fbm2D(lx * cfg.freq * 2.6 - cfg.seed * 1.7, lz * cfg.freq * 2.0, 4);
      const passDip = 1.0 - 0.42 * Math.exp(-Math.pow((lx + 24) / 55, 2.0));
      const h = cfg.baseH + (Math.pow(n1, 1.45) * 0.72 + n2 * 0.28) * cfg.peakH * ridgeEnv * passDip;
      pos.setY(i, h);
    }
    geo.computeVertexNormals();

    const mat = new THREE.ShaderMaterial({
      uniforms: {
        ...sharedUniforms,
        uBaseTint: { value: cfg.tint }
      },
      vertexShader: `
        varying vec3 vWorldPos;
        varying vec3 vNormal;
        void main() {
          vec4 wp = modelMatrix * vec4(position, 1.0);
          vWorldPos = wp.xyz;
          vNormal = normalize(mat3(modelMatrix) * normal);
          gl_Position = projectionMatrix * viewMatrix * wp;
        }
      `,
      fragmentShader: `
        uniform vec3 uSunDir;
        uniform vec3 uBaseTint;
        varying vec3 vWorldPos;
        varying vec3 vNormal;
        ${GLSL_NOISE}

        void main() {
          vec3 N = normalize(vNormal);
          vec3 V = normalize(cameraPosition - vWorldPos);
          vec3 L = normalize(uSunDir);

          float NdotL = max(dot(N, L), 0.0);
          float detail = fbm2(vWorldPos.xz * 0.06);
          vec3 rockCol = uBaseTint * (0.68 + 0.52 * detail);

          // Golden-ochre backlit rim on high shanshui crests
          float crest = smoothstep(14.0, 58.0, vWorldPos.y);
          float rim = pow(1.0 - max(dot(N, V), 0.0), 3.0) * pow(max(dot(-V, L), 0.0), 1.8);
          vec3 col = rockCol + vec3(0.95, 0.56, 0.22) * (NdotL * 0.18 + rim * 0.78 * crest);

          // Delicate valley mist hugging the base of each mountain layer
          float baseMist = 1.0 - smoothstep(-6.0, 22.0, vWorldPos.y);
          float dist = length(cameraPosition - vWorldPos);
          float aerial = 1.0 - exp(-dist * 0.0038);
          float sunAlign = pow(max(dot(-V, L), 0.0), 2.2);
          vec3 mistCol = mix(vec3(0.12, 0.23, 0.30), vec3(0.88, 0.52, 0.28), sunAlign * 0.80);

          col = mix(col, mistCol, clamp(aerial * 0.65 + baseMist * 0.42, 0.0, 0.88));
          gl_FragColor = vec4(col, 1.0);
        }
      `
    });

    const m = new THREE.Mesh(geo, mat);
    m.position.set(0, 0, cfg.z);
    group.add(m);
  }

  // 3. Drifting Valley Mist Ribbons
  const rng = createRNG(4096);
  const mistConfigs = [
    { x: -18, y: 9,  z: -42, w: 120, h: 22, speed: 0.018, opacity: 0.34 },
    { x: 24,  y: 12, z: -68, w: 150, h: 26, speed: -0.014, opacity: 0.38 },
    { x: -10, y: 15, z: -96, w: 190, h: 30, speed: 0.012, opacity: 0.36 },
    { x: 15,  y: 18, z: -135, w: 230, h: 34, speed: -0.010, opacity: 0.32 },
    { x: -25, y: 21, z: -185, w: 280, h: 40, speed: 0.009, opacity: 0.28 },
    { x: -3,  y: 1.8, z: -9,  w: 36, h: 7, speed: 0.024, opacity: 0.16 },
    { x: 4,   y: 2.2, z: -20, w: 48, h: 9, speed: -0.020, opacity: 0.22 }
  ];

  for (const mc of mistConfigs) {
    const mistMat = new THREE.ShaderMaterial({
      transparent: true,
      depthWrite: false,
      side: THREE.DoubleSide,
      uniforms: {
        uTime: sharedUniforms.uTime,
        uSunDir: sharedUniforms.uSunDir,
        uSeed: { value: rng() * 100 },
        uSpeed: { value: mc.speed },
        uOpacity: { value: mc.opacity }
      },
      vertexShader: `
        varying vec2 vUv;
        varying vec3 vWorldPos;
        void main() {
          vUv = uv;
          vec4 wp = modelMatrix * vec4(position, 1.0);
          vWorldPos = wp.xyz;
          gl_Position = projectionMatrix * viewMatrix * wp;
        }
      `,
      fragmentShader: `
        uniform float uTime;
        uniform vec3 uSunDir;
        uniform float uSeed;
        uniform float uSpeed;
        uniform float uOpacity;
        varying vec2 vUv;
        varying vec3 vWorldPos;
        ${GLSL_NOISE}

        void main() {
          vec2 uv = vUv;
          float n1 = fbm2(vec2(uv.x * 3.8 + uTime * uSpeed + uSeed, uv.y * 2.2));
          float n2 = fbm2(vec2(uv.x * 7.2 - uTime * uSpeed * 0.6, uv.y * 4.0 + uSeed));
          float wisp = smoothstep(0.32, 0.78, n1 * 0.68 + n2 * 0.32);

          float edgeX = smoothstep(0.0, 0.25, uv.x) * smoothstep(1.0, 0.75, uv.x);
          float edgeY = smoothstep(0.0, 0.32, uv.y) * smoothstep(1.0, 0.55, uv.y);

          float camDist = length(cameraPosition - vWorldPos);
          float nearFade = smoothstep(4.0, 12.0, camDist);

          float alpha = wisp * edgeX * edgeY * nearFade * uOpacity;
          if (alpha < 0.004) discard;

          vec3 V = normalize(vWorldPos - cameraPosition);
          float sunAlign = pow(max(dot(V, normalize(uSunDir)), 0.0), 2.5);
          vec3 col = mix(vec3(0.22, 0.35, 0.42), vec3(0.95, 0.64, 0.36), sunAlign * 0.82);

          gl_FragColor = vec4(col, alpha);
        }
      `
    });

    const plane = new THREE.Mesh(new THREE.PlaneGeometry(mc.w, mc.h), mistMat);
    plane.position.set(mc.x, mc.y, mc.z);
    plane.renderOrder = 2;
    group.add(plane);
  }

  return {
    group,
    update(time, sunDir, fogDensity) {
      sharedUniforms.uTime.value = time;
      sharedUniforms.uSunDir.value.copy(sunDir);
      sharedUniforms.uFogDensity.value = fogDensity;
    }
  };
}
