import * as THREE from 'three';
import { createSkySystem } from './sky.js';
import { createTerrainAndMist } from './terrain.js';
import { createAncientForest } from './forest.js';
import { createHeroMossRock } from './mossRock.js';
import { createAtmosphereSystem } from './atmosphere.js';

function evalTrack(track, t) {
  if (!track || track.length === 0) return 0;
  if (t <= track[0].t) return track[0].value;
  if (t >= track[track.length - 1].t) return track[track.length - 1].value;
  for (let i = 0; i < track.length - 1; i++) {
    const a = track[i], b = track[i + 1];
    if (t >= a.t && t <= b.t) {
      const u = (t - a.t) / Math.max(1e-6, b.t - a.t);
      const s = u * u * (3 - 2 * u);
      return a.value + (b.value - a.value) * s;
    }
  }
  return track[track.length - 1].value;
}

function applyEasing(name, u) {
  const x = Math.max(0, Math.min(1, u));
  if (name === 'easeInOutSine') return -(Math.cos(Math.PI * x) - 1) / 2;
  if (name === 'easeOutSine') return Math.sin((x * Math.PI) / 2);
  if (name === 'easeInOutCubic') return x < 0.5 ? 4 * x * x * x : 1 - Math.pow(-2 * x + 2, 3) / 2;
  return x * x * (3 - 2 * x); // smoothstep default
}

function evalQuadBezier(p0, p1, p2, u, out) {
  const inv = 1 - u;
  out.set(
    inv * inv * p0[0] + 2 * inv * u * p1[0] + u * u * p2[0],
    inv * inv * p0[1] + 2 * inv * u * p1[1] + u * u * p2[1],
    inv * inv * p0[2] + 2 * inv * u * p1[2] + u * u * p2[2]
  );
  return out;
}

function smoothEnvelope(t, start, fadeIn, holdEnd, end) {
  if (t < start || t > end) return 0;
  let a = 1;
  if (t < fadeIn) {
    const u = (t - start) / Math.max(1e-4, fadeIn - start);
    a = u * u * (3 - 2 * u);
  } else if (t > holdEnd) {
    const u = (end - t) / Math.max(1e-4, end - holdEnd);
    a = u * u * (3 - 2 * u);
  }
  return Math.max(0, Math.min(1, a));
}

export async function initPoetryCinema() {
  const [sbResp, poemResp] = await Promise.all([
    fetch('/episodes/wang-wei-lu-zhai/storyboard.json'),
    fetch('/episodes/wang-wei-lu-zhai/poem.json')
  ]);
  const storyboard = await sbResp.json();
  const poem = await poemResp.json();

  const W = storyboard.video.width;
  const H = storyboard.video.height;
  const FPS = storyboard.video.fps;

  const glCanvas = document.getElementById('gl-canvas');
  glCanvas.width = W;
  glCanvas.height = H;
  const hudCanvas = document.getElementById('hud-canvas');
  hudCanvas.width = W;
  hudCanvas.height = H;
  const hudCtx = hudCanvas.getContext('2d');

  const renderer = new THREE.WebGLRenderer({
    canvas: glCanvas,
    antialias: true,
    powerPreference: 'high-performance',
    preserveDrawingBuffer: true
  });
  renderer.setSize(W, H, false);
  renderer.setPixelRatio(1);
  renderer.outputColorSpace = THREE.SRGBColorSpace;
  renderer.toneMapping = THREE.NoToneMapping; // Handled in our custom filmic post-pass!

  const scene = new THREE.Scene();
  const camera = new THREE.PerspectiveCamera(42, W / H, 0.1, 600);

  // Build modular 3D Poetry Cinema world
  const sky = createSkySystem();
  scene.add(sky.mesh);

  const terrain = createTerrainAndMist();
  scene.add(terrain.group);

  const forest = createAncientForest();
  scene.add(forest.group);

  const mossRock = createHeroMossRock();
  scene.add(mossRock.group);

  const atmosphere = createAtmosphereSystem();
  scene.add(atmosphere.group);

  // Offscreen HDR-like render target for filmic bloom, ACES tone mapping, split-tone grading & vignette
  const rt = new THREE.WebGLRenderTarget(W, H, {
    type: THREE.HalfFloatType,
    minFilter: THREE.LinearFilter,
    magFilter: THREE.LinearFilter,
    depthBuffer: true
  });

  const postUniforms = {
    tDiffuse: { value: rt.texture },
    uResolution: { value: new THREE.Vector2(W, H) },
    uExposure: { value: 1.08 },
    uTime: { value: 0 },
    uFade: { value: 1.0 }
  };

  const postScene = new THREE.Scene();
  const postCam = new THREE.OrthographicCamera(-1, 1, 1, -1, 0, 1);
  const postMat = new THREE.ShaderMaterial({
    uniforms: postUniforms,
    vertexShader: `
      varying vec2 vUv;
      void main() {
        vUv = uv;
        gl_Position = vec4(position.xy, 0.0, 1.0);
      }
    `,
    fragmentShader: `
      uniform sampler2D tDiffuse;
      uniform vec2 uResolution;
      uniform float uExposure;
      uniform float uTime;
      uniform float uFade;
      varying vec2 vUv;

      vec3 acesFilm(vec3 x) {
        const float a = 2.51;
        const float b = 0.03;
        const float c = 2.43;
        const float d = 0.59;
        const float e = 0.14;
        return clamp((x * (a * x + b)) / (x * (c * x + d) + e), 0.0, 1.0);
      }

      float hash12(vec2 p) {
        vec3 p3 = fract(vec3(p.xyx) * 0.1031);
        p3 += dot(p3, p3.yzx + 33.33);
        return fract((p3.x + p3.y) * p3.z);
      }

      void main() {
        vec2 texel = 1.0 / uResolution;
        vec3 col = texture2D(tDiffuse, vUv).rgb;

        // Soft 9-tap cinematic highlight bloom (gives sunset & god-rays true optical halation!)
        vec3 bloom = vec3(0.0);
        float wSum = 0.0;
        for (int dx = -2; dx <= 2; dx++) {
          for (int dy = -2; dy <= 2; dy++) {
            vec2 off = vec2(float(dx), float(dy)) * texel * 4.5;
            vec3 s = texture2D(tDiffuse, vUv + off).rgb;
            float luma = dot(s, vec3(0.2126, 0.7152, 0.0722));
            vec3 bright = max(s - vec3(0.55), vec3(0.0)) * smoothstep(0.48, 1.2, luma);
            float w = exp(-float(dx*dx + dy*dy) * 0.25);
            bloom += bright * w;
            wSum += w;
          }
        }
        bloom /= wSum;
        col += bloom * 0.42;

        // Exposure + ACES filmic tone mapping
        col *= uExposure;
        col = acesFilm(col);

        // Subtle Tang cinema split-toning: cool celadon-teal shadows, warm 3800K golden highlights
        float lum = dot(col, vec3(0.299, 0.587, 0.114));
        vec3 shadowTint = vec3(0.92, 0.99, 1.04);
        vec3 highTint = vec3(1.04, 1.00, 0.94);
        col *= mix(shadowTint, highTint, smoothstep(0.15, 0.85, lum));

        // Subtle cinema vignette
        vec2 q = vUv - 0.5;
        float vig = 1.0 - dot(q * vec2(1.15, 1.0), q * vec2(1.15, 1.0)) * 0.72;
        col *= clamp(vig, 0.42, 1.0);

        // Ultra-subtle organic 35mm film grain (deterministic per frame)
        float grain = (hash12(vUv * uResolution + fract(uTime * 17.31) * 100.0) - 0.5) * 0.018;
        col += grain;

        // Linear -> sRGB gamma
        col = pow(max(col, vec3(0.0)), vec3(1.0 / 2.2));
        col *= uFade;

        gl_FragColor = vec4(col, 1.0);
      }
    `
  });
  postScene.add(new THREE.Mesh(new THREE.PlaneGeometry(2, 2), postMat));

  const sunDir = new THREE.Vector3();
  const camPos = new THREE.Vector3();
  const camLook = new THREE.Vector3();

  function drawCalligraphyOverlay(t) {
    hudCtx.clearRect(0, 0, W, H);

    // Subtle cinema letterbox bars (4.8% top and bottom) for prestige film framing
    const barH = Math.round(H * 0.058);
    hudCtx.fillStyle = '#05080a';
    hudCtx.fillRect(0, 0, W, barH);
    hudCtx.fillRect(0, H - barH, W, barH);

    // Subtle warm-gold hairline divider on cinema bars
    hudCtx.fillStyle = 'rgba(232, 194, 134, 0.14)';
    hudCtx.fillRect(0, barH, W, 1);
    hudCtx.fillRect(0, H - barH - 1, W, 1);

    // 1. Opening Title Card ("鹿 柴" + vermilion seal "诗境" + "唐 · 王维")
    const ot = storyboard.overlays.openingTitle;
    const titleAlpha = smoothEnvelope(t, ot.startTime, ot.fadeIn, ot.holdEnd, ot.fadeOut);
    if (titleAlpha > 0.005) {
      hudCtx.save();
      hudCtx.globalAlpha = titleAlpha;

      // Classical right-aligned vertical Chinese title composition (like Tang scroll painting!)
      const tx = W * 0.84;
      const ty = H * 0.24;

      hudCtx.textAlign = 'center';
      hudCtx.textBaseline = 'middle';
      hudCtx.shadowColor = 'rgba(4, 10, 14, 0.82)';
      hudCtx.shadowBlur = 18;
      hudCtx.fillStyle = '#f6efe2';
      hudCtx.font = '400 56px "Noto Serif CJK SC", "Noto Serif CJK TC", serif';
      hudCtx.fillText('鹿', tx, ty);
      hudCtx.fillText('柴', tx, ty + 72);

      // Vermilion seal stamp (印章) beneath the title
      const sealSize = 26;
      const sx = tx - sealSize / 2;
      const sy = ty + 124;
      hudCtx.shadowBlur = 6;
      hudCtx.fillStyle = 'rgba(176, 46, 38, 0.92)';
      hudCtx.fillRect(sx, sy, sealSize, sealSize);
      hudCtx.strokeStyle = 'rgba(246, 239, 226, 0.35)';
      hudCtx.lineWidth = 1;
      hudCtx.strokeRect(sx + 1.5, sy + 1.5, sealSize - 3, sealSize - 3);
      hudCtx.shadowBlur = 0;
      hudCtx.fillStyle = '#f7efe3';
      hudCtx.font = '600 11px "Noto Serif CJK SC", serif';
      hudCtx.fillText('诗', tx, sy + 9);
      hudCtx.fillText('境', tx, sy + 20);

      // Author vertical line beside title
      hudCtx.shadowColor = 'rgba(4, 10, 14, 0.85)';
      hudCtx.shadowBlur = 10;
      hudCtx.fillStyle = 'rgba(238, 224, 198, 0.88)';
      hudCtx.font = '400 18px "Noto Serif CJK SC", serif';
      const authorChars = ['唐', '·', '王', '维'];
      for (let i = 0; i < authorChars.length; i++) {
        hudCtx.fillText(authorChars[i], tx - 46, ty + 10 + i * 24);
      }

      hudCtx.restore();
    }

    // 2. Poetic Verse Subtitles (placed gracefully above bottom cinema bar)
    for (const sub of storyboard.overlays.subtitles) {
      const a = smoothEnvelope(t, sub.startTime, sub.startTime + 0.65, sub.endTime - 0.65, sub.endTime);
      if (a > 0.005) {
        hudCtx.save();
        hudCtx.globalAlpha = a;
        hudCtx.textAlign = 'center';
        hudCtx.textBaseline = 'middle';

        // Soft readability gradient band
        const cy = H - barH - 46;
        hudCtx.shadowColor = 'rgba(4, 10, 14, 0.90)';
        hudCtx.shadowBlur = 14;
        hudCtx.fillStyle = '#f7f1e6';
        hudCtx.font = '400 30px "Noto Serif CJK SC", serif';

        // Wide classical letter-spacing
        const chars = sub.line.split('');
        const spacing = 42;
        const startX = W * 0.5 - ((chars.length - 1) * spacing) / 2;
        for (let i = 0; i < chars.length; i++) {
          hudCtx.fillText(chars[i], startX + i * spacing, cy);
        }

        // Subtle muted pinyin annotation below verse
        hudCtx.shadowBlur = 8;
        hudCtx.fillStyle = 'rgba(232, 215, 186, 0.62)';
        hudCtx.font = 'italic 300 13px Georgia, "Noto Serif CJK SC", serif';
        hudCtx.fillText(sub.pinyin, W * 0.5, cy + 26);

        hudCtx.restore();
      }
    }

    // 3. Closing Credit Card ("唐 · 王维《辋川集》第五首" / "诗境 · POETRY CINEMA")
    const cc = storyboard.overlays.closingCard;
    const closeAlpha = smoothEnvelope(t, cc.startTime, cc.startTime + 0.7, cc.endTime - 0.35, cc.endTime);
    if (closeAlpha > 0.005) {
      hudCtx.save();
      hudCtx.globalAlpha = closeAlpha;
      hudCtx.textAlign = 'center';
      hudCtx.textBaseline = 'middle';
      hudCtx.fillStyle = '#f2e8d8';
      hudCtx.font = '400 22px "Noto Serif CJK SC", serif';
      hudCtx.fillText(cc.line1, W * 0.5, H * 0.47);

      hudCtx.fillStyle = 'rgba(226, 186, 128, 0.78)';
      hudCtx.font = '400 15px Georgia, "Noto Serif CJK SC", serif';
      hudCtx.fillText(cc.line2, W * 0.5, H * 0.54);
      hudCtx.restore();
    }
  }

  // Deterministic frame renderer exposed to Playwright capture harness
  window.__storyboard = storyboard;
  window.__poem = poem;
  window.__renderFrame = function renderFrame(frameIndex) {
    const t = frameIndex / FPS;
    const env = storyboard.environment;

    // 1. Evaluate sun position & atmosphere tracks
    const elevDeg = evalTrack(env.sunElevationTrack, t);
    const elevRad = THREE.MathUtils.degToRad(elevDeg);
    const azimRad = THREE.MathUtils.degToRad(env.sunAzimuthDeg);
    sunDir.set(
      Math.cos(elevRad) * Math.sin(azimRad),
      Math.sin(elevRad),
      -Math.cos(elevRad) * Math.cos(azimRad)
    ).normalize();

    const fogDensity = evalTrack(env.fogDensityTrack, t);
    const godRayIntensity = evalTrack(env.godRayIntensityTrack, t);
    const exposure = evalTrack(env.exposureTrack, t);

    // 2. Evaluate active shot camera rig
    let activeShot = storyboard.shots[storyboard.shots.length - 1];
    for (const s of storyboard.shots) {
      if (t >= s.startTime && t < s.endTime) {
        activeShot = s;
        break;
      }
    }
    const localU = (t - activeShot.startTime) / Math.max(1e-5, activeShot.endTime - activeShot.startTime);
    const easedU = applyEasing(activeShot.easing, localU);

    evalQuadBezier(activeShot.cameraPosStart, activeShot.cameraPosMid, activeShot.cameraPosEnd, easedU, camPos);
    evalQuadBezier(activeShot.lookAtStart, activeShot.lookAtMid, activeShot.lookAtEnd, easedU, camLook);

    // Subtle organic handheld/cinema breathing
    const bAmp = activeShot.breathingAmp || 0.03;
    camPos.x += Math.sin(t * 0.72) * bAmp;
    camPos.y += Math.cos(t * 0.55) * bAmp * 0.65;

    camera.fov = activeShot.fovStart + (activeShot.fovEnd - activeShot.fovStart) * easedU;
    camera.position.copy(camPos);
    camera.lookAt(camLook);
    camera.updateProjectionMatrix();

    // 3. Update all scene modules deterministically
    sky.update(t, sunDir);
    terrain.update(t, sunDir, fogDensity);
    forest.update(t, sunDir, fogDensity);
    mossRock.update(t, sunDir, fogDensity, Math.max(0.45, godRayIntensity));
    atmosphere.update(t, sunDir, godRayIntensity);

    // 4. Gentle fade-in from black at t=0..0.9s and serene fade-to-black at t=23.6..25.0s
    let fade = 1.0;
    if (t < 0.9) {
      const u = t / 0.9;
      fade = u * u * (3 - 2 * u);
    } else if (t > 23.6) {
      const u = Math.max(0, Math.min(1, (24.8 - t) / 1.2));
      fade = u * u * (3 - 2 * u);
    }

    // 5. Render 3D scene -> HDR RT -> Filmic Post-Process -> Screen
    renderer.setRenderTarget(rt);
    renderer.render(scene, camera);

    postUniforms.uExposure.value = exposure;
    postUniforms.uTime.value = t;
    postUniforms.uFade.value = fade;
    renderer.setRenderTarget(null);
    renderer.render(postScene, postCam);

    // Flush WebGL pipeline deterministically
    const gl = renderer.getContext();
    gl.finish();

    // 6. Draw calligraphy & cinema overlay
    drawCalligraphyOverlay(t);

    return { frameIndex, t, shot: activeShot.id };
  };

  // Render initial frame 0 so interactive browser preview works too
  window.__renderFrame(0);
  window.__ready = true;
}
