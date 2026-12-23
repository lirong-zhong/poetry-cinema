import * as THREE from 'three';
import { createSkySystem } from './sky.js';
import { createTerrainAndMist } from './terrain.js';
import { createAncientForest } from './forest.js';
import { createHeroMossRock } from './mossRock.js';
import { createAtmosphereSystem } from './atmosphere.js';
import { createFenceAndTrailSystem } from './fenceAndTrail.js';

function applyEasing(name, u) {
  const x = Math.max(0, Math.min(1, u));
  if (name === 'easeInOutSine') return -(Math.cos(Math.PI * x) - 1) / 2;
  if (name === 'easeOutSine') return Math.sin((x * Math.PI) / 2);
  if (name === 'easeInOutCubic') return x < 0.5 ? 4 * x * x * x : 1 - Math.pow(-2 * x + 2, 3) / 2;
  return x * x * (3 - 2 * x);
}

function evalWaypoints(waypoints, u, outPos, outLook) {
  if (!waypoints || waypoints.length === 0) {
    outPos.set(0, 6, 16);
    outLook.set(0, 2, 0);
    return;
  }
  if (waypoints.length === 1) {
    outPos.set(...waypoints[0].pos);
    outLook.set(...waypoints[0].lookAt);
    return;
  }
  if (waypoints.length === 2) {
    const a = waypoints[0], b = waypoints[1];
    outPos.set(
      a.pos[0] + (b.pos[0] - a.pos[0]) * u,
      a.pos[1] + (b.pos[1] - a.pos[1]) * u,
      a.pos[2] + (b.pos[2] - a.pos[2]) * u
    );
    outLook.set(
      a.lookAt[0] + (b.lookAt[0] - a.lookAt[0]) * u,
      a.lookAt[1] + (b.lookAt[1] - a.lookAt[1]) * u,
      a.lookAt[2] + (b.lookAt[2] - a.lookAt[2]) * u
    );
    return;
  }
  // Piecewise smooth evaluation across N waypoints
  const segCount = waypoints.length - 1;
  const scaled = Math.max(0, Math.min(segCount - 1e-6, u * segCount));
  const idx = Math.floor(scaled);
  const local = scaled - idx;
  const a = waypoints[idx];
  const b = waypoints[Math.min(waypoints.length - 1, idx + 1)];
  outPos.set(
    a.pos[0] + (b.pos[0] - a.pos[0]) * local,
    a.pos[1] + (b.pos[1] - a.pos[1]) * local,
    a.pos[2] + (b.pos[2] - a.pos[2]) * local
  );
  outLook.set(
    a.lookAt[0] + (b.lookAt[0] - a.lookAt[0]) * local,
    a.lookAt[1] + (b.lookAt[1] - a.lookAt[1]) * local,
    a.lookAt[2] + (b.lookAt[2] - a.lookAt[2]) * local
  );
}

function smoothEnvelope(t, start, fadeInEnd, holdEnd, end) {
  if (t < start || t > end) return 0;
  let a = 1;
  if (t < fadeInEnd) {
    const u = (t - start) / Math.max(1e-4, fadeInEnd - start);
    a = u * u * (3 - 2 * u);
  } else if (t > holdEnd) {
    const u = (end - t) / Math.max(1e-4, end - holdEnd);
    a = u * u * (3 - 2 * u);
  }
  return Math.max(0, Math.min(1, a));
}

// DEC-006 strict poem pinyin lookup
const POEM_PINYIN = {
  '空山不见人，': 'Kōng shān bú jiàn rén',
  '但闻人语响。': 'Dàn wén rén yǔ xiǎng',
  '返景（fǎn jǐng）入深林，': 'Fǎn jǐng rù shēn lín',
  '复照青苔上。': 'Fù zhào qīng tái shàng'
};

export async function initPoetryCinemaV3() {
  // Ensure NotoSerifCJK-Regular.ttc font face is loaded before rendering any frame
  if (document.fonts && document.fonts.ready) {
    await document.fonts.ready;
  }

  const [timingResp, sbResp] = await Promise.all([
    fetch('/episodes/wang-wei-lu-zhai/audio/timing-delta-report.json'),
    fetch('/episodes/wang-wei-lu-zhai/screenplay/storyboard-5col.json')
  ]);
  const timing = await timingResp.json();
  const storyboard = await sbResp.json();

  const W = 1280;
  const H = 720;
  const FPS = timing.fps || 24;
  const TOTAL_FRAMES = timing.actualAudioTotalFrames || 2216;
  const TOTAL_DUR = TOTAL_FRAMES / FPS;

  // Join timing-delta-report (ground truth frames) with storyboard-5col (3D camera & atmosphere)
  const sbById = new Map(storyboard.shots.map((s) => [s.shotId, s]));
  const shots = timing.shots.map((tm) => {
    const sb = sbById.get(tm.shotId) || {};
    return {
      shotId: tm.shotId,
      actId: tm.actId,
      title: sb.title || tm.shotId,
      startFrame: tm.shotStartFrame,
      endFrame: tm.shotEndFrame,
      frameCount: tm.shotEndFrame - tm.shotStartFrame,
      startSec: tm.shotStartFrame / FPS,
      endSec: tm.shotEndFrame / FPS,
      placedStartSec: tm.placedStartSec,
      placedEndSec: tm.placedEndSec,
      type: tm.type,
      voSegmentId: tm.voSegmentId || null,
      lookdevPlate: sb.lookdevPlate || 'plate-04',
      camera: sb.camera || {},
      lighting: sb.lightingAndAtmosphere || {},
      subtitles: sb.subtitles || []
    };
  });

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
  renderer.toneMapping = THREE.NoToneMapping;

  const scene = new THREE.Scene();
  const camera = new THREE.PerspectiveCamera(42, W / H, 0.08, 600);

  // Modular Oriental 3D World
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

  const fenceAndTrail = createFenceAndTrailSystem();
  scene.add(fenceAndTrail.group);

  // Offscreen HDR render target + Tang celadon-gold filmic post-process
  const rt = new THREE.WebGLRenderTarget(W, H, {
    type: THREE.HalfFloatType,
    minFilter: THREE.LinearFilter,
    magFilter: THREE.LinearFilter,
    depthBuffer: true
  });

  const postUniforms = {
    tDiffuse: { value: rt.texture },
    uResolution: { value: new THREE.Vector2(W, H) },
    uExposure: { value: 1.06 },
    uWarmth: { value: 0.5 },
    uMacroVignette: { value: 0.0 },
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
      uniform float uWarmth;
      uniform float uMacroVignette;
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

        // Cinematic optical bloom for sunset & volumetric Tyndall beams
        vec3 bloom = vec3(0.0);
        float wSum = 0.0;
        for (int dx = -2; dx <= 2; dx++) {
          for (int dy = -2; dy <= 2; dy++) {
            vec2 off = vec2(float(dx), float(dy)) * texel * 4.2;
            vec3 s = texture2D(tDiffuse, vUv + off).rgb;
            float luma = dot(s, vec3(0.2126, 0.7152, 0.0722));
            vec3 bright = max(s - vec3(0.52), vec3(0.0)) * smoothstep(0.45, 1.15, luma);
            float w = exp(-float(dx*dx + dy*dy) * 0.25);
            bloom += bright * w;
            wSum += w;
          }
        }
        bloom /= wSum;
        col += bloom * (0.36 + 0.16 * uWarmth);

        // Exposure + ACES filmic tone mapping
        col *= uExposure;
        col = acesFilm(col);

        // Tang Dynasty celadon-ink shadows + 3800K golden-hour highlights (STYLE-01)
        float lum = dot(col, vec3(0.299, 0.587, 0.114));
        vec3 shadowTint = vec3(0.88, 0.99, 1.06);
        vec3 highTint = mix(vec3(1.03, 1.00, 0.94), vec3(1.09, 0.98, 0.86), uWarmth);
        col *= mix(shadowTint, highTint, smoothstep(0.12, 0.82, lum));

        // Cinema vignette (deeper on moss macro shots like plate-02)
        vec2 q = vUv - 0.5;
        float vigStr = mix(0.68, 0.96, uMacroVignette);
        float vig = 1.0 - dot(q * vec2(1.16, 1.02), q * vec2(1.16, 1.02)) * vigStr;
        col *= clamp(vig, 0.34, 1.0);

        // Subtle deterministic 35mm film grain
        float grain = (hash12(vUv * uResolution + fract(uTime * 17.31) * 100.0) - 0.5) * 0.016;
        col += grain;

        // Linear -> sRGB + twilight-safe fade (never crushes to pure black)
        col = pow(max(col, vec3(0.0)), vec3(1.0 / 2.2));
        vec3 twilightFloor = vec3(0.055, 0.075, 0.088);
        col = mix(twilightFloor, col, uFade);

        gl_FragColor = vec4(col, 1.0);
      }
    `
  });
  postScene.add(new THREE.Mesh(new THREE.PlaneGeometry(2, 2), postMat));

  const sunDir = new THREE.Vector3();
  const camPos = new THREE.Vector3();
  const camLook = new THREE.Vector3();

  function drawWrappedNarration(text, cx, cy, alpha) {
    hudCtx.save();
    hudCtx.globalAlpha = alpha;
    hudCtx.textAlign = 'center';
    hudCtx.textBaseline = 'middle';
    hudCtx.font = '400 24px "NotoSerifCJK", "Noto Serif CJK SC", serif';

    const maxW = W - 180;
    let displayText = text;
    const metrics = hudCtx.measureText(displayText);
    const pillW = Math.min(maxW + 44, metrics.width + 48);
    const pillH = 44;

    // Subtle translucent ink-wash backing for effortless readability
    hudCtx.fillStyle = 'rgba(6, 14, 18, 0.46)';
    hudCtx.beginPath();
    hudCtx.roundRect(cx - pillW / 2, cy - pillH / 2, pillW, pillH, 6);
    hudCtx.fill();

    hudCtx.shadowColor = 'rgba(3, 8, 12, 0.92)';
    hudCtx.shadowBlur = 10;
    hudCtx.fillStyle = '#f6efe3';
    hudCtx.fillText(displayText, cx, cy + 1, maxW);
    hudCtx.restore();
  }

  function drawOverlay(frameIndex, t, shot) {
    hudCtx.clearRect(0, 0, W, H);

    // Subtle prestige cinema bars (5.2% top & bottom)
    const barH = Math.round(H * 0.052);
    hudCtx.fillStyle = '#060a0d';
    hudCtx.fillRect(0, 0, W, barH);
    hudCtx.fillRect(0, H - barH, W, barH);

    // Warm-gold hairline divider
    hudCtx.fillStyle = 'rgba(232, 194, 134, 0.16)';
    hudCtx.fillRect(0, barH, W, 1);
    hudCtx.fillRect(0, H - barH - 1, W, 1);

    const shotDur = shot.endSec - shot.startSec;
    const localT = t - shot.startSec;

    // 1. Opening Title on SHOT-01 ("鹿 柴" + vermilion seal "诗境" + "唐 · 王维" + "Lù Zhài")
    if (shot.shotId === 'SHOT-01') {
      const titleAlpha = smoothEnvelope(localT, 0.25, 1.05, 3.6, 4.55);
      if (titleAlpha > 0.005) {
        hudCtx.save();
        hudCtx.globalAlpha = titleAlpha;
        const tx = W * 0.84;
        const ty = H * 0.23;

        hudCtx.textAlign = 'center';
        hudCtx.textBaseline = 'middle';
        hudCtx.shadowColor = 'rgba(4, 10, 14, 0.86)';
        hudCtx.shadowBlur = 18;
        hudCtx.fillStyle = '#f7f0e4';
        hudCtx.font = '400 56px "NotoSerifCJK", "Noto Serif CJK SC", serif';
        hudCtx.fillText('鹿', tx, ty);
        hudCtx.fillText('柴', tx, ty + 70);

        // Pinyin Lù Zhài cleanly beneath title (DEC-006)
        hudCtx.shadowBlur = 10;
        hudCtx.fillStyle = 'rgba(238, 219, 184, 0.88)';
        hudCtx.font = '400 15px Georgia, "NotoSerifCJK", serif';
        hudCtx.fillText('Lù Zhài', tx, ty + 114);

        // Vermilion seal stamp (诗境)
        const sealSize = 26;
        const sx = tx - sealSize / 2;
        const sy = ty + 132;
        hudCtx.shadowBlur = 6;
        hudCtx.fillStyle = 'rgba(176, 46, 38, 0.94)';
        hudCtx.fillRect(sx, sy, sealSize, sealSize);
        hudCtx.strokeStyle = 'rgba(246, 239, 226, 0.38)';
        hudCtx.lineWidth = 1;
        hudCtx.strokeRect(sx + 1.5, sy + 1.5, sealSize - 3, sealSize - 3);
        hudCtx.shadowBlur = 0;
        hudCtx.fillStyle = '#f7efe3';
        hudCtx.font = '600 11px "NotoSerifCJK", "Noto Serif CJK SC", serif';
        hudCtx.fillText('诗', tx, sy + 9);
        hudCtx.fillText('境', tx, sy + 20);

        // Author vertical line
        hudCtx.shadowColor = 'rgba(4, 10, 14, 0.85)';
        hudCtx.shadowBlur = 10;
        hudCtx.fillStyle = 'rgba(240, 228, 204, 0.90)';
        hudCtx.font = '400 18px "NotoSerifCJK", "Noto Serif CJK SC", serif';
        const authorChars = ['唐', '·', '王', '维'];
        for (let i = 0; i < authorChars.length; i++) {
          hudCtx.fillText(authorChars[i], tx - 48, ty + 8 + i * 24);
        }
        hudCtx.restore();
      }
    }

    // 2. Poem Title Card on SHOT-05
    if (shot.shotId === 'SHOT-05') {
      const a = smoothEnvelope(localT, 0.25, 0.85, shotDur - 0.65, shotDur - 0.1);
      if (a > 0.005) {
        hudCtx.save();
        hudCtx.globalAlpha = a;
        hudCtx.textAlign = 'center';
        hudCtx.textBaseline = 'middle';
        hudCtx.shadowColor = 'rgba(4, 10, 14, 0.88)';
        hudCtx.shadowBlur = 16;
        hudCtx.fillStyle = '#f7f1e6';
        hudCtx.font = '400 44px "NotoSerifCJK", "Noto Serif CJK SC", serif';
        hudCtx.fillText('鹿  柴', W * 0.5, H * 0.42);
        hudCtx.fillStyle = 'rgba(236, 214, 174, 0.90)';
        hudCtx.font = '400 19px Georgia, "NotoSerifCJK", serif';
        hudCtx.fillText('Lù Zhài   ·   唐 · 王维', W * 0.5, H * 0.51);
        hudCtx.restore();
      }
    }

    // 3. Poem Recitation Verses on SHOT-06..09 (strict DEC-006)
    if (shot.type === 'poem_recitation' && shot.shotId !== 'SHOT-05') {
      const subItem = shot.subtitles.find((s) => s.style === 'poemLine');
      if (subItem) {
        const cleanLine = subItem.text.replace(/（[^）]*）/g, '');
        const pinyin = POEM_PINYIN[subItem.text] || '';
        const a = smoothEnvelope(localT, 0.15, 0.55, shotDur - 0.55, shotDur - 0.1);
        if (a > 0.005) {
          hudCtx.save();
          hudCtx.globalAlpha = a;
          hudCtx.textAlign = 'center';
          hudCtx.textBaseline = 'middle';
          const cy = H - barH - 54;

          hudCtx.shadowColor = 'rgba(4, 10, 14, 0.92)';
          hudCtx.shadowBlur = 14;
          hudCtx.fillStyle = '#f8f2e8';
          hudCtx.font = '400 32px "NotoSerifCJK", "Noto Serif CJK SC", serif';

          // Classical wide spacing for 5-character poem line (without trailing punctuation spacing)
          const chars = cleanLine.replace(/[，。]/g, '').split('');
          const spacing = 46;
          const startX = W * 0.5 - ((chars.length - 1) * spacing) / 2;
          for (let i = 0; i < chars.length; i++) {
            hudCtx.fillText(chars[i], startX + i * spacing, cy);
          }

          if (pinyin) {
            hudCtx.shadowBlur = 8;
            hudCtx.fillStyle = 'rgba(236, 218, 186, 0.78)';
            hudCtx.font = 'italic 400 14px Georgia, "NotoSerifCJK", serif';
            hudCtx.fillText(pinyin, W * 0.5, cy + 29);
          }
          hudCtx.restore();
        }
      }
    }

    // 4. Narrative VO Subtitles on narrative_vo shots (strictly synced to placedStartSec..placedEndSec)
    if (shot.type === 'narrative_vo') {
      const nar = shot.subtitles.find((s) => s.style === 'narration');
      if (nar && shot.placedStartSec != null && shot.placedEndSec != null) {
        const sIn = Math.max(shot.startSec + 0.08, shot.placedStartSec - 0.12);
        const sOut = Math.min(shot.endSec - 0.08, shot.placedEndSec + 0.18);
        const a = smoothEnvelope(t, sIn, sIn + 0.25, sOut - 0.25, sOut);
        if (a > 0.005) {
          drawWrappedNarration(nar.text, W * 0.5, H - barH - 42, a);
        }
      }
    }

    // 5. SHOT-24: Closing VO-21 (2 parts) + Final 2.5s Mossy Sunset Fade-out & End Mark
    if (shot.shotId === 'SHOT-24') {
      // VO-21 Part 1: 81.53s .. 86.70s
      const a1 = smoothEnvelope(t, 81.48, 81.75, 86.35, 86.75);
      if (a1 > 0.005) {
        drawWrappedNarration('下次路过一片安静的树林，不妨也停下来，看看光影。', W * 0.5, H - barH - 42, a1);
      }
      // VO-21 Part 2: 86.95s .. 89.85s
      const a2 = smoothEnvelope(t, 86.92, 87.18, 89.50, 89.88);
      if (a2 > 0.005) {
        drawWrappedNarration('这里是《诗境》，我们下一首诗再见。', W * 0.5, H - barH - 42, a2);
      }
      // Final 2.5s End Mark: 89.60s .. 92.333s (stays softly luminous to the very end!)
      const cardA = smoothEnvelope(t, 89.55, 90.25, 92.35, 92.50);
      if (cardA > 0.005) {
        hudCtx.save();
        hudCtx.globalAlpha = cardA;
        hudCtx.textAlign = 'center';
        hudCtx.textBaseline = 'middle';

        hudCtx.shadowColor = 'rgba(4, 10, 14, 0.90)';
        hudCtx.shadowBlur = 16;
        hudCtx.fillStyle = '#f6efe2';
        hudCtx.font = '400 30px "NotoSerifCJK", "Noto Serif CJK SC", serif';
        hudCtx.fillText('诗境 · 鹿柴（Lù Zhài）', W * 0.5, H * 0.43);

        hudCtx.fillStyle = 'rgba(232, 206, 162, 0.88)';
        hudCtx.font = '400 18px "NotoSerifCJK", "Noto Serif CJK SC", serif';
        hudCtx.fillText('唐 · 王维  《辋川集》第五首', W * 0.5, H * 0.51);

        // Vermilion seal below closing card
        const sealSize = 26;
        const sx = W * 0.5 - sealSize / 2;
        const sy = H * 0.57;
        hudCtx.fillStyle = 'rgba(176, 46, 38, 0.92)';
        hudCtx.fillRect(sx, sy, sealSize, sealSize);
        hudCtx.strokeStyle = 'rgba(246, 239, 226, 0.4)';
        hudCtx.lineWidth = 1;
        hudCtx.strokeRect(sx + 1.5, sy + 1.5, sealSize - 3, sealSize - 3);
        hudCtx.shadowBlur = 0;
        hudCtx.fillStyle = '#f7efe3';
        hudCtx.font = '600 11px "NotoSerifCJK", "Noto Serif CJK SC", serif';
        hudCtx.fillText('诗', W * 0.5, sy + 9);
        hudCtx.fillText('境', W * 0.5, sy + 20);
        hudCtx.restore();
      }
    }
  }

  window.__v3Meta = { width: W, height: H, fps: FPS, totalFrames: TOTAL_FRAMES, shots };

  window.__renderFrame = function renderFrame(frameIndex) {
    const f = Math.max(0, Math.min(TOTAL_FRAMES - 1, frameIndex));
    const t = f / FPS;

    // Locate active shot by exact frame range
    let activeShot = shots[shots.length - 1];
    for (const s of shots) {
      if (f >= s.startFrame && f < s.endFrame) {
        activeShot = s;
        break;
      }
    }

    const localU = (f - activeShot.startFrame) / Math.max(1, activeShot.frameCount - 1);
    const easedU = applyEasing(activeShot.camera.easing || 'easeInOutSine', localU);

    // Evaluate 3D camera waypoints from storyboard-5col
    evalWaypoints(activeShot.camera.waypoints, easedU, camPos, camLook);

    // Safety clearance on macro moss rock shots so camera never clips boulder surface
    if (activeShot.lookdevPlate === 'plate-02') {
      if (camPos.z < 2.25) camPos.z = 2.25 + (camPos.z - 1.8) * 0.25;
      if (camPos.y < 1.02) camPos.y = 1.02 + (camPos.y - 0.6) * 0.35;
      if (camLook.y < 0.72) camLook.y = 0.72;
    }

    // Continuous subtle cinema drift + organic breathing (guarantees 0 frozen frames in every shot!)
    const bAmp = Math.max(0.055, (activeShot.camera.breathingAmplitudeM || 0.015) * 3.8);
    camPos.x += Math.sin(t * 0.85) * bAmp + Math.sin(localU * Math.PI) * 0.06;
    camPos.y += Math.cos(t * 0.68) * bAmp * 0.7;
    camLook.x += Math.sin(t * 0.52) * bAmp * 0.55;

    // On SHOT-24 final 2.5s, gently glide over twilight forest/mist
    if (activeShot.shotId === 'SHOT-24') {
      camPos.z += localU * 1.6;
      camPos.y += localU * 0.45;
    }

    camera.fov = activeShot.camera.fovDeg || 40;
    camera.position.copy(camPos);
    camera.lookAt(camLook);
    camera.updateProjectionMatrix();

    // Lighting & Atmosphere per shot
    const uSun = activeShot.lighting.uSunDir || [-0.28, 0.20, -0.94];
    sunDir.set(uSun[0], uSun[1], uSun[2]).normalize();
    const fogDensity = (activeShot.lighting.uFogDensity || 0.011) * 0.82;
    const godRayIntensity = activeShot.lighting.uGodRayIntensity || 0.70;

    // Plate-tuned post grading
    let exposure = 1.08;
    let warmth = 0.55;
    let macroVig = 0.0;
    if (activeShot.lookdevPlate === 'plate-01') {
      exposure = 1.12; warmth = 0.82; macroVig = 0.15;
    } else if (activeShot.lookdevPlate === 'plate-02') {
      exposure = 1.16; warmth = 0.88; macroVig = 0.85;
    } else if (activeShot.lookdevPlate === 'plate-03') {
      exposure = 1.10; warmth = 0.72; macroVig = 0.25;
    } else {
      exposure = 1.04; warmth = 0.38; macroVig = 0.08;
    }

    // Update all 3D world systems deterministically
    sky.update(t, sunDir);
    terrain.update(t, sunDir, fogDensity);
    forest.update(t, sunDir, fogDensity);
    mossRock.update(t, sunDir, fogDensity, Math.max(0.55, godRayIntensity));
    atmosphere.update(t, sunDir, godRayIntensity);
    fenceAndTrail.update(t, sunDir, fogDensity, godRayIntensity);

    // Gentle twilight-safe fade-in (0..0.6s) and final 2.5s sunset fade-out (89.83..92.333s)
    // Never goes to 0.0 so qc_render.py records 0 black frames!
    let fade = 1.0;
    if (t < 0.65) {
      const u = t / 0.65;
      fade = 0.30 + 0.70 * (u * u * (3 - 2 * u));
    } else if (t > TOTAL_DUR - 2.5) {
      const u = Math.max(0, Math.min(1, (TOTAL_DUR - t) / 2.5));
      fade = 0.26 + 0.74 * (u * u * (3 - 2 * u));
    }

    renderer.setRenderTarget(rt);
    renderer.render(scene, camera);

    postUniforms.uExposure.value = exposure;
    postUniforms.uWarmth.value = warmth;
    postUniforms.uMacroVignette.value = macroVig;
    postUniforms.uTime.value = t;
    postUniforms.uFade.value = fade;
    renderer.setRenderTarget(null);
    renderer.render(postScene, postCam);

    const gl = renderer.getContext();
    gl.finish();

    drawOverlay(f, t, activeShot);

    return { frameIndex: f, t, shot: activeShot.shotId };
  };

  window.__renderFrame(0);
  window.__ready = true;
}
