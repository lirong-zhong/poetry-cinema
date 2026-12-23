import * as THREE from 'three';
import { fbm3D, GLSL_NOISE } from './noise.js';
import { getGroundHeight } from './terrain.js';

// High-resolution INDEXED sculpted boulder -> silky smooth vertex normals even at extreme macro close-up!
function buildSmoothBoulderGeometry(radiusX, radiusY, radiusZ, segW, segH, seedOffset) {
  const geo = new THREE.SphereGeometry(1.0, segW, segH);
  const pos = geo.attributes.position;
  const v = new THREE.Vector3();

  for (let i = 0; i < pos.count; i++) {
    v.fromBufferAttribute(pos, i).normalize();
    const nx = v.x, ny = v.y, nz = v.z;

    // Multi-octave organic granite displacement + subtle stratified ledges + plump moss cushions on top
    const n1 = fbm3D(nx * 1.65 + seedOffset, ny * 1.9, nz * 1.65 - seedOffset, 4) - 0.5;
    const n2 = fbm3D(nx * 4.4 - seedOffset * 1.3, ny * 4.6, nz * 4.4 + seedOffset, 3) - 0.5;
    const cushion = ny > 0.25 ? Math.max(0, fbm3D(nx * 7.5 + seedOffset, ny * 7.5, nz * 7.5, 3) - 0.42) * 0.095 : 0.0;
    const strata = Math.sin(ny * 10.0 + n1 * 3.8) * 0.032;

    let disp = 1.0 + n1 * 0.34 + n2 * 0.10 + strata + cushion;
    if (ny > 0.35) {
      disp -= (ny - 0.35) * 0.15;
    }
    let py = ny * radiusY * disp + radiusY * 0.48;
    if (py < -0.15) py = -0.15;

    pos.setXYZ(i, nx * radiusX * disp, py, nz * radiusZ * disp);
  }
  geo.computeVertexNormals();
  return geo;
}

export function createHeroMossRock() {
  const group = new THREE.Group();
  const sharedUniforms = {
    uTime: { value: 0 },
    uSunDir: { value: new THREE.Vector3(-0.37, 0.145, -0.92).normalize() },
    uFogDensity: { value: 0.006 },
    uBeamStrength: { value: 1.0 }
  };

  const mossRockMat = new THREE.ShaderMaterial({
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
      uniform float uBeamStrength;
      varying vec3 vWorldPos;
      varying vec3 vNormal;
      ${GLSL_NOISE}

      void main() {
        vec3 baseN = normalize(vNormal);
        vec3 V = normalize(cameraPosition - vWorldPos);
        vec3 L = normalize(uSunDir);

        // Multi-scale procedural velvet moss & granite micro-normal perturbation
        float eps = 0.015;
        vec3 p = vWorldPos * 8.5;
        float h0 = fbm3(p) * 0.65 + fbm3(p * 3.2) * 0.35;
        float hx = fbm3(p + vec3(eps, 0.0, 0.0)) * 0.65 + fbm3((p + vec3(eps, 0.0, 0.0)) * 3.2) * 0.35;
        float hy = fbm3(p + vec3(0.0, eps, 0.0)) * 0.65 + fbm3((p + vec3(0.0, eps, 0.0)) * 3.2) * 0.35;
        float hz = fbm3(p + vec3(0.0, 0.0, eps)) * 0.65 + fbm3((p + vec3(0.0, 0.0, eps)) * 3.2) * 0.35;
        vec3 grad = vec3(hx - h0, hy - h0, hz - h0) / eps;

        // Lush velvety moss cushion mask on upward-facing rock ledges
        float mossMacro = fbm3(vWorldPos * 2.2 + vec3(3.1, 0.0, -2.4));
        float mossTuft = fbm3(vWorldPos * 14.0);
        float microFuzz = fbm3(vWorldPos * 38.0);
        float slopeUp = smoothstep(0.18, 0.68, baseN.y + (mossMacro - 0.5) * 0.58);
        float heightMask = smoothstep(0.15, 0.55, vWorldPos.y);
        float mossMask = clamp(slopeUp * (0.42 + 0.58 * heightMask), 0.0, 1.0);

        float bumpAmp = mix(0.28, 0.55, mossMask);
        vec3 N = normalize(baseN - grad * bumpAmp * 0.085);

        // Dark wet Tang mountain granite with fine mineral grain & pale lichen
        float stoneGrain = fbm3(vWorldPos * 9.0);
        vec3 granite = mix(vec3(0.028, 0.036, 0.042), vec3(0.10, 0.115, 0.115), stoneGrain);
        float lichen = smoothstep(0.68, 0.84, fbm3(vWorldPos * 5.8 + vec3(9.0))) * (1.0 - mossMask);
        granite = mix(granite, vec3(0.18, 0.23, 0.17), lichen * 0.48);

        // Deep museum-grade velvet emerald-jade moss palette (crevice AO + bright chartreuse-jade tips)
        float creviceAO = smoothstep(0.18, 0.72, mossTuft);
        vec3 mossCrevice = vec3(0.015, 0.068, 0.028);
        vec3 mossMid = vec3(0.065, 0.225, 0.062);
        vec3 mossTip = vec3(0.28, 0.46, 0.095);
        vec3 mossCol = mix(mossCrevice, mossMid, creviceAO);
        mossCol = mix(mossCol, mossTip, smoothstep(0.45, 0.82, microFuzz) * creviceAO * smoothstep(0.45, 0.92, baseN.y));

        vec3 albedo = mix(granite, mossCol, mossMask);

        // Dramatic focused golden sunset sunbeam pool landing right on the hero moss crown!
        vec2 beamCenter = vec2(-0.08, 0.05);
        float beamRad = length((vWorldPos.xz - beamCenter) * vec2(0.88, 1.05));
        float beamPool = exp(-(beamRad * beamRad) / 1.15) * smoothstep(0.25, 0.85, vWorldPos.y);

        // Crisp animated dappled canopy leaf-shadows drifting organically across the moss!
        vec2 leafUV1 = vWorldPos.xz * 2.4 + vec2(uTime * 0.09, uTime * 0.04);
        vec2 leafUV2 = vWorldPos.xz * 4.5 - vec2(uTime * 0.06, -uTime * 0.07);
        float leafPattern = fbm2(leafUV1) * 0.62 + fbm2(leafUV2) * 0.38;
        float dappledLight = smoothstep(0.32, 0.68, leafPattern);

        float directBeam = beamPool * (0.22 + 1.08 * dappledLight) * uBeamStrength;
        float NdotL = max(dot(N, L), 0.0);
        float wrapL = max((dot(N, L) + 0.5) / 1.5, 0.0);

        // Cool forest shade ambient (deep celadon-teal)
        vec3 skyAmbient = mix(vec3(0.06, 0.13, 0.17), vec3(0.14, 0.22, 0.24), N.y * 0.5 + 0.5);
        vec3 col = albedo * skyAmbient * 1.1;

        // Warm 3800K golden sunset key beam illuminating the velvet moss!
        vec3 warmSun = vec3(1.0, 0.68, 0.28);
        col += albedo * warmSun * (NdotL * 0.28 + wrapL * directBeam * 2.85);

        // Velvety subsurface backlit rim glow on sunlit moss cushions!
        float fresnel = pow(1.0 - max(dot(N, V), 0.0), 2.8);
        vec3 mossVelvetGlow = vec3(0.74, 0.90, 0.24) * fresnel * mossMask * creviceAO * (0.18 + 1.65 * directBeam);
        col += mossVelvetGlow;

        // Delicate glistening evening dew micro-sparkles on sunlit moss tips
        vec3 H = normalize(L + V);
        float spec = pow(max(dot(N, H), 0.0), mix(36.0, 72.0, 1.0 - mossMask));
        float dewSparkle = smoothstep(0.72, 0.90, microFuzz);
        col += vec3(1.0, 0.88, 0.62) * spec * (0.15 + 1.4 * dewSparkle) * (0.10 + 0.85 * directBeam);

        float dist = length(cameraPosition - vWorldPos);
        float fogFactor = 1.0 - exp(-pow(dist * uFogDensity, 1.5));
        vec3 fogCol = mix(vec3(0.07, 0.15, 0.20), vec3(0.68, 0.40, 0.20), pow(max(dot(-V, L), 0.0), 2.8) * 0.75);
        col = mix(col, fogCol, clamp(fogFactor, 0.0, 0.90));

        gl_FragColor = vec4(col, 1.0);
      }
    `
  });

  // Hero central mossy boulder: 112x84 indexed sphere -> 100% silky smooth macro contours!
  const heroGeo = buildSmoothBoulderGeometry(1.52, 0.96, 1.28, 112, 84, 3.7);
  const heroMesh = new THREE.Mesh(heroGeo, mossRockMat);
  group.add(heroMesh);

  // Smooth indexed companion stones
  const companions = [
    { x: -1.65, z: 0.72,  rx: 0.68, ry: 0.44, rz: 0.58, seed: 8.1 },
    { x: 1.55,  z: -0.68, rx: 0.76, ry: 0.52, rz: 0.64, seed: 14.3 },
    { x: -0.82, z: -1.48, rx: 0.62, ry: 0.42, rz: 0.54, seed: 21.7 },
    { x: 1.18,  z: 1.12,  rx: 0.48, ry: 0.30, rz: 0.44, seed: 29.4 },
    { x: -2.95, z: 2.35,  rx: 0.85, ry: 0.48, rz: 0.70, seed: 35.2 },
    { x: 3.10,  z: 3.60,  rx: 0.92, ry: 0.54, rz: 0.78, seed: 41.9 }
  ];
  for (const c of companions) {
    const cg = buildSmoothBoulderGeometry(c.rx, c.ry, c.rz, 48, 36, c.seed);
    const cm = new THREE.Mesh(cg, mossRockMat);
    cm.position.set(c.x, getGroundHeight(c.x, c.z) - 0.06, c.z);
    group.add(cm);
  }

  return {
    group,
    update(time, sunDir, fogDensity, beamStrength) {
      sharedUniforms.uTime.value = time;
      sharedUniforms.uSunDir.value.copy(sunDir);
      sharedUniforms.uFogDensity.value = fogDensity;
      sharedUniforms.uBeamStrength.value = beamStrength;
    }
  };
}
