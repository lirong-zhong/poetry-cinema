import * as THREE from 'three';
import { GLSL_NOISE } from './noise.js';

export function createSkySystem() {
  const uniforms = {
    uTime: { value: 0 },
    uSunDir: { value: new THREE.Vector3(-0.37, 0.145, -0.92).normalize() }
  };

  const mat = new THREE.ShaderMaterial({
    side: THREE.BackSide,
    depthWrite: false,
    uniforms,
    vertexShader: `
      varying vec3 vWorldDir;
      void main() {
        vec4 wp = modelMatrix * vec4(position, 1.0);
        vWorldDir = normalize(position);
        gl_Position = projectionMatrix * viewMatrix * wp;
      }
    `,
    fragmentShader: `
      uniform float uTime;
      uniform vec3 uSunDir;
      varying vec3 vWorldDir;
      ${GLSL_NOISE}

      void main() {
        vec3 dir = normalize(vWorldDir);
        float elev = clamp(dir.y, -0.15, 1.0);
        float sunDot = max(dot(dir, normalize(uSunDir)), 0.0);

        // Rich cinematic Tang sunset: deep twilight Prussian-celadon zenith -> dusk slate -> molten amber horizon
        vec3 zenithCol = vec3(0.025, 0.068, 0.125);
        vec3 midSkyCol = vec3(0.095, 0.185, 0.255);
        vec3 horizonCool = vec3(0.26, 0.33, 0.38);
        vec3 horizonWarm = vec3(0.98, 0.46, 0.18);

        float hFactor = pow(1.0 - clamp(elev, 0.0, 1.0), 3.6);
        vec3 sky = mix(midSkyCol, zenithCol, smoothstep(0.06, 0.58, elev));
        vec3 horCol = mix(horizonCool, horizonWarm, pow(sunDot, 1.4) * 0.88 + 0.12);
        sky = mix(sky, horCol, hFactor);

        // Mie forward scattering sunset halo + radiant 3800K sun disc
        float mieWide = pow(sunDot, 4.5) * 0.55;
        float mieTight = pow(sunDot, 32.0) * 0.95;
        float sunDisc = smoothstep(0.9991, 0.9997, sunDot) * 3.2;
        vec3 sunGlowCol = vec3(1.0, 0.54, 0.20);
        vec3 sunCoreCol = vec3(1.0, 0.92, 0.72);

        sky += sunGlowCol * mieWide * smoothstep(-0.08, 0.25, elev + 0.10);
        sky += mix(sunGlowCol, sunCoreCol, 0.5) * mieTight;
        sky += sunCoreCol * sunDisc;

        // Painterly drifting sunset clouds with dark indigo tops and blazing golden rims
        if (dir.y > 0.015) {
          vec2 cloudUV = dir.xz / (dir.y + 0.16) * 1.1;
          cloudUV += vec2(uTime * 0.008, -uTime * 0.004);
          float c1 = fbm2(cloudUV * 1.7);
          float c2 = fbm2(cloudUV * 3.8 - vec2(uTime * 0.012, 0.0));
          float cloudMask = smoothstep(0.45, 0.78, c1 * 0.70 + c2 * 0.30);
          cloudMask *= smoothstep(0.015, 0.14, dir.y) * smoothstep(0.75, 0.20, dir.y);

          vec3 cloudShadow = vec3(0.10, 0.15, 0.22);
          vec3 cloudLit = mix(vec3(0.92, 0.45, 0.20), vec3(1.0, 0.80, 0.45), pow(sunDot, 2.2));
          float edgeLit = smoothstep(0.42, 0.78, c2) * 0.45 + pow(sunDot, 2.0) * 0.72;
          vec3 cloudCol = mix(cloudShadow, cloudLit, clamp(edgeLit, 0.0, 1.0));
          sky = mix(sky, cloudCol, cloudMask * 0.75);
        }

        if (dir.y < 0.0) {
          sky = mix(sky, vec3(0.05, 0.10, 0.14), smoothstep(0.0, -0.15, dir.y));
        }

        gl_FragColor = vec4(sky, 1.0);
      }
    `
  });

  const mesh = new THREE.Mesh(new THREE.SphereGeometry(460, 48, 32), mat);
  mesh.renderOrder = -10;

  return {
    mesh,
    update(time, sunDir) {
      uniforms.uTime.value = time;
      uniforms.uSunDir.value.copy(sunDir);
    }
  };
}
