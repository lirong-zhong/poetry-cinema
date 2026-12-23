import * as THREE from 'three';
import { createRNG, GLSL_NOISE } from './noise.js';

export function createAtmosphereSystem() {
  const group = new THREE.Group();
  const sharedUniforms = {
    uTime: { value: 0 },
    uSunDir: { value: new THREE.Vector3(-0.37, 0.145, -0.92).normalize() },
    uGodRayIntensity: { value: 1.0 }
  };

  const rayMat = new THREE.ShaderMaterial({
    transparent: true,
    depthWrite: false,
    blending: THREE.AdditiveBlending,
    side: THREE.DoubleSide,
    uniforms: sharedUniforms,
    vertexShader: `
      varying vec2 vUv;
      varying vec3 vWorldPos;
      varying vec3 vNormal;
      void main() {
        vUv = uv;
        vec4 wp = modelMatrix * vec4(position, 1.0);
        vWorldPos = wp.xyz;
        vNormal = normalize(mat3(modelMatrix) * normal);
        gl_Position = projectionMatrix * viewMatrix * wp;
      }
    `,
    fragmentShader: `
      uniform float uTime;
      uniform float uGodRayIntensity;
      varying vec2 vUv;
      varying vec3 vWorldPos;
      varying vec3 vNormal;
      ${GLSL_NOISE}

      void main() {
        // Multi-shaft striated cathedral sunbeam profile (looks like real light breaking through pine needles!)
        float across = 1.0 - abs(vUv.x * 2.0 - 1.0);
        float beamEnv = pow(smoothstep(0.0, 1.0, across), 1.85);
        float striations = 0.55 + 0.45 * sin(vUv.x * 18.0 + 1.2) * cos(vUv.x * 9.0 - 0.5);

        float along = smoothstep(0.0, 0.18, vUv.y) * smoothstep(1.0, 0.55, vUv.y);

        float streak1 = fbm2(vec2(vUv.x * 5.0 + sin(uTime * 0.14) * 0.15, vUv.y * 1.3 - uTime * 0.04));
        float streak2 = fbm2(vec2(vUv.x * 10.5 - uTime * 0.03, vUv.y * 2.4 + uTime * 0.02));
        float wisps = 0.45 + 0.55 * smoothstep(0.24, 0.78, streak1 * 0.65 + streak2 * 0.35);

        vec3 V = normalize(cameraPosition - vWorldPos);
        float facing = pow(abs(dot(normalize(vNormal), V)), 0.55);
        float camFade = smoothstep(0.7, 2.4, length(cameraPosition - vWorldPos));

        float alpha = beamEnv * striations * along * wisps * facing * camFade * uGodRayIntensity * 0.48;
        if (alpha < 0.002) discard;

        vec3 col = mix(vec3(1.0, 0.58, 0.22), vec3(1.0, 0.88, 0.54), beamEnv * 0.68 + vUv.y * 0.22);
        gl_FragColor = vec4(col * alpha, alpha);
      }
    `
  });

  const rayTargets = [
    // Primary blazing cathedral light shaft pouring right onto the hero mossy boulder
    { tx: -0.1, ty: 0.7, tz: 0.0,  w: 3.4, h: 17.5, yaw: 0.0 },
    { tx: -0.1, ty: 0.7, tz: 0.0,  w: 3.4, h: 17.5, yaw: Math.PI / 3 },
    { tx: -0.1, ty: 0.7, tz: 0.0,  w: 3.4, h: 17.5, yaw: (2 * Math.PI) / 3 },
    { tx: 0.65, ty: 0.8, tz: -0.5, w: 2.2, h: 16.5, yaw: 0.35 },
    { tx: -0.85, ty: 0.9, tz: 0.35, w: 2.1, h: 16.0, yaw: -0.55 },
    // Flanking shafts visible in Shot 2 & Shot 3
    { tx: -2.8, ty: 1.2, tz: 5.5,  w: 2.8, h: 16.5, yaw: 0.2 },
    { tx: -2.8, ty: 1.2, tz: 5.5,  w: 2.8, h: 16.5, yaw: 1.6 },
    { tx: 3.0,  ty: 1.3, tz: 10.5, w: 3.0, h: 16.5, yaw: -0.3 },
    { tx: 3.0,  ty: 1.3, tz: 10.5, w: 3.0, h: 16.5, yaw: 1.2 },
    { tx: -2.2, ty: 1.4, tz: -5.2, w: 3.4, h: 17.5, yaw: 0.1 }
  ];

  // Angled diagonally from upper-left-back (sun side) down into the clearing
  const shaftDir = new THREE.Vector3(-0.38, 0.74, -0.55).normalize();
  const upVec = new THREE.Vector3(0, 1, 0);
  const tiltQuat = new THREE.Quaternion().setFromUnitVectors(upVec, shaftDir);

  for (const rt of rayTargets) {
    const geo = new THREE.PlaneGeometry(rt.w, rt.h, 1, 1);
    const mesh = new THREE.Mesh(geo, rayMat);
    const center = new THREE.Vector3(rt.tx, rt.ty, rt.tz).addScaledVector(shaftDir, rt.h * 0.44);
    mesh.position.copy(center);
    const spin = new THREE.Quaternion().setFromAxisAngle(upVec, rt.yaw);
    mesh.quaternion.copy(tiltQuat).multiply(spin);
    mesh.renderOrder = 4;
    group.add(mesh);
  }

  // 2. Floating Golden Sunlit Dust Motes / Pollen
  const rng = createRNG(7755);
  const moteCount = 720;
  const motePos = new Float32Array(moteCount * 3);
  const moteSeed = new Float32Array(moteCount * 3);

  for (let i = 0; i < moteCount; i++) {
    if (i < moteCount * 0.65) {
      const ang = rng() * Math.PI * 2;
      const rad = Math.pow(rng(), 0.7) * 4.2;
      motePos[i * 3 + 0] = Math.cos(ang) * rad;
      motePos[i * 3 + 1] = 0.75 + rng() * 4.8;
      motePos[i * 3 + 2] = Math.sin(ang) * rad;
    } else {
      motePos[i * 3 + 0] = (rng() - 0.5) * 14.0;
      motePos[i * 3 + 1] = 0.8 + rng() * 6.5;
      motePos[i * 3 + 2] = -4.0 + rng() * 24.0;
    }
    moteSeed[i * 3 + 0] = rng() * 100.0;
    moteSeed[i * 3 + 1] = 0.5 + rng() * 1.3;
    moteSeed[i * 3 + 2] = 0.7 + rng() * 1.8;
  }

  const moteGeo = new THREE.BufferGeometry();
  moteGeo.setAttribute('position', new THREE.BufferAttribute(motePos, 3));
  moteGeo.setAttribute('aSeed', new THREE.BufferAttribute(moteSeed, 3));

  const moteMat = new THREE.ShaderMaterial({
    transparent: true,
    depthWrite: false,
    blending: THREE.AdditiveBlending,
    uniforms: sharedUniforms,
    vertexShader: `
      attribute vec3 aSeed;
      uniform float uTime;
      uniform float uGodRayIntensity;
      varying float vAlpha;
      void main() {
        vec3 p = position;
        float ph = aSeed.x;
        p.x += sin(uTime * 0.35 + ph) * 0.32 + cos(uTime * 0.18 + ph * 1.3) * 0.15;
        p.y += sin(uTime * 0.28 + ph * 0.7) * 0.22 + uTime * 0.028;
        p.z += cos(uTime * 0.31 + ph * 1.1) * 0.28;

        vec4 mv = modelViewMatrix * vec4(p, 1.0);
        gl_Position = projectionMatrix * mv;

        float dist = max(-mv.z, 0.5);
        gl_PointSize = clamp((32.0 * aSeed.z) / dist, 2.0, 20.0);

        float beamProx = exp(-dot(p.xz, p.xz) / 9.0);
        float twinkle = 0.55 + 0.45 * sin(uTime * 1.8 * aSeed.y + ph);
        vAlpha = (0.20 + 0.80 * beamProx) * twinkle * (0.40 + 0.60 * uGodRayIntensity);
      }
    `,
    fragmentShader: `
      varying float vAlpha;
      void main() {
        float d = length(gl_PointCoord - vec2(0.5));
        if (d > 0.5) discard;
        float glow = pow(1.0 - d * 2.0, 2.0);
        vec3 col = mix(vec3(1.0, 0.68, 0.28), vec3(1.0, 0.96, 0.76), glow);
        gl_FragColor = vec4(col * glow * vAlpha * 1.15, glow * vAlpha);
      }
    `
  });

  const motes = new THREE.Points(moteGeo, moteMat);
  motes.renderOrder = 5;
  group.add(motes);

  // 3. Gliding Mountain Birds
  const birdWingGeo = new THREE.BufferGeometry();
  const bVerts = new Float32Array([
    0.0, 0.0, 0.35,   -1.2, 0.0, -0.15,   0.0, 0.0, -0.25,
    0.0, 0.0, 0.35,    0.0, 0.0, -0.25,   1.2, 0.0, -0.15
  ]);
  birdWingGeo.setAttribute('position', new THREE.BufferAttribute(bVerts, 3));

  const birdGroup = new THREE.Group();
  const birds = [];
  const birdConfigs = [
    { x: -12, y: 21, z: -28, vx: 1.4, vz: -0.35, phase: 0.0, scale: 0.85 },
    { x: -15, y: 22.5, z: -34, vx: 1.35, vz: -0.3, phase: 1.2, scale: 0.78 },
    { x: -9,  y: 19.8, z: -32, vx: 1.45, vz: -0.4, phase: 2.5, scale: 0.72 },
    { x: 4,   y: 25.0, z: -52, vx: 1.2, vz: -0.25, phase: 0.7, scale: 0.95 },
    { x: 8,   y: 26.2, z: -58, vx: 1.15, vz: -0.2, phase: 1.9, scale: 0.88 },
    { x: -24, y: 27.5, z: -65, vx: 1.5, vz: -0.3, phase: 3.4, scale: 1.05 },
    { x: -28, y: 28.6, z: -72, vx: 1.4, vz: -0.25, phase: 4.1, scale: 0.92 }
  ];

  for (const bc of birdConfigs) {
    const bMat = new THREE.ShaderMaterial({
      side: THREE.DoubleSide,
      uniforms: { uTime: sharedUniforms.uTime, uPhase: { value: bc.phase } },
      vertexShader: `
        uniform float uTime;
        uniform float uPhase;
        void main() {
          vec3 p = position;
          p.y += abs(p.x) * sin(uTime * 5.2 + uPhase) * 0.42;
          gl_Position = projectionMatrix * modelViewMatrix * vec4(p, 1.0);
        }
      `,
      fragmentShader: `
        void main() { gl_FragColor = vec4(0.05, 0.08, 0.11, 1.0); }
      `
    });
    const bm = new THREE.Mesh(birdWingGeo, bMat);
    bm.scale.setScalar(bc.scale);
    bm.rotation.y = Math.atan2(bc.vx, bc.vz);
    birdGroup.add(bm);
    birds.push({ mesh: bm, cfg: bc });
  }
  group.add(birdGroup);

  return {
    group,
    update(time, sunDir, godRayIntensity) {
      sharedUniforms.uTime.value = time;
      sharedUniforms.uSunDir.value.copy(sunDir);
      sharedUniforms.uGodRayIntensity.value = godRayIntensity;
      for (const b of birds) {
        b.mesh.position.set(
          b.cfg.x + b.cfg.vx * time,
          b.cfg.y + Math.sin(time * 0.8 + b.cfg.phase) * 0.55,
          b.cfg.z + b.cfg.vz * time
        );
      }
    }
  };
}
