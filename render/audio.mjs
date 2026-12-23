import fs from 'node:fs';
import path from 'node:path';

const SR = 48000;
const DUR = 26.0;
const N = Math.floor(SR * DUR);

const outL = new Float32Array(N);
const outR = new Float32Array(N);

// Deterministic PRNG
let seed = 71359;
function rand() {
  seed = (seed + 0x6D2B79F5) >>> 0;
  let t = Math.imul(seed ^ (seed >>> 15), 1 | seed);
  t = (t + Math.imul(t ^ (t >>> 7), 61 | t)) ^ t;
  return ((t ^ (t >>> 14)) >>> 0) / 4294967296;
}

// Track 1: Soft Mountain Wind through Pine Needles (dual stereo modulated resonant filters on pink noise)
function addMountainWind() {
  let b0 = 0, b1 = 0, b2 = 0, b3 = 0, b4 = 0, b5 = 0, b6 = 0;
  let lpL1 = 0, bpL1 = 0, lpR1 = 0, bpR1 = 0;
  let lpL2 = 0, bpL2 = 0, lpR2 = 0, bpR2 = 0;

  for (let i = 0; i < N; i++) {
    const t = i / SR;
    const white = rand() * 2 - 1;
    // Paul Kellet pink noise
    b0 = 0.99886 * b0 + white * 0.0555179;
    b1 = 0.99332 * b1 + white * 0.0750759;
    b2 = 0.96900 * b2 + white * 0.1538520;
    b3 = 0.86650 * b3 + white * 0.3104856;
    b4 = 0.55000 * b4 + white * 0.5329522;
    b5 = -0.7616 * b5 - white * 0.0168980;
    const pink = (b0 + b1 + b2 + b3 + b4 + b5 + b6 + white * 0.5362) * 0.08;
    b6 = white * 0.115926;

    // Gentle swell across the 26s arc (fuller in open mountain, hushed in macro moss stillness)
    const fadeIn = Math.min(1, t / 2.2);
    const fadeOut = Math.min(1, (DUR - t) / 2.8);
    const swell = 0.55 + 0.38 * Math.sin(t * 0.34 + 0.4) + 0.18 * Math.sin(t * 0.71 - 0.8);
    const hush = t > 18.0 ? Math.max(0.45, 1.0 - (t - 18.0) * 0.07) : 1.0;
    const env = fadeIn * fadeOut * swell * hush;

    // State-variable bandpass filters sweeping softly like wind through pine boughs
    const fL1 = (240 + 160 * Math.sin(t * 0.27)) / SR * 2 * Math.PI;
    const fR1 = (265 + 175 * Math.sin(t * 0.23 + 1.3)) / SR * 2 * Math.PI;
    const fL2 = (560 + 220 * Math.sin(t * 0.19 + 2.1)) / SR * 2 * Math.PI;
    const fR2 = (610 + 240 * Math.sin(t * 0.21 + 0.6)) / SR * 2 * Math.PI;
    const q = 0.28;

    const hpL1 = pink - lpL1 - q * bpL1; bpL1 += fL1 * hpL1; lpL1 += fL1 * bpL1;
    const hpR1 = pink - lpR1 - q * bpR1; bpR1 += fR1 * hpR1; lpR1 += fR1 * bpR1;
    const hpL2 = pink - lpL2 - q * bpL2; bpL2 += fL2 * hpL2; lpL2 += fL2 * bpL2;
    const hpR2 = pink - lpR2 - q * bpR2; bpR2 += fR2 * hpR2; lpR2 += fR2 * bpR2;

    outL[i] += (bpL1 * 0.55 + bpL2 * 0.22 + lpL1 * 0.16) * env * 0.42;
    outR[i] += (bpR1 * 0.55 + bpR2 * 0.22 + lpR1 * 0.16) * env * 0.42;
  }
}

// Track 2: Subtle Distant Mountain Forest Bird Calls (spacious valley stillness)
function addBirdChirp(startSec, baseFreq, notes, pan, amp) {
  let offset = startSec;
  for (const n of notes) {
    const startIdx = Math.floor(offset * SR);
    const len = Math.floor(n.dur * SR);
    let phase = 0;
    const gainL = amp * Math.cos((pan * 0.5 + 0.5) * Math.PI * 0.5);
    const gainR = amp * Math.sin((pan * 0.5 + 0.5) * Math.PI * 0.5);

    for (let k = 0; k < len; k++) {
      const idx = startIdx + k;
      if (idx >= N) break;
      const u = k / len;
      const env = Math.sin(Math.pow(u, 0.7) * Math.PI) * Math.exp(-u * 1.4);
      const freq = baseFreq * (n.f0 + (n.f1 - n.f0) * u + Math.sin(u * Math.PI * 4) * (n.vib || 0));
      phase += (2 * Math.PI * freq) / SR;
      const s = (Math.sin(phase) * 0.85 + Math.sin(phase * 2.0) * 0.15) * env;
      outL[idx] += s * gainL;
      outR[idx] += s * gainR;
    }
    offset += n.dur + (n.gap || 0.08);
  }
}

// Track 3: Expressive Guqin (古琴) plucked silk-string & crystalline harmonic (泛音) synthesis
function addGuqinNote({ startSec, freq, durSec, amp, pan = 0, harmonic = false, slideSemi = 0 }) {
  const startIdx = Math.floor(startSec * SR);
  const len = Math.floor(durSec * SR);
  const gainL = amp * Math.cos((pan * 0.5 + 0.5) * Math.PI * 0.5);
  const gainR = amp * Math.sin((pan * 0.5 + 0.5) * Math.PI * 0.5);

  if (harmonic) {
    // 泛音 (Fanyin - bell-like crystalline silk-string overtone)
    let ph1 = 0, ph2 = 0, ph3 = 0;
    for (let k = 0; k < len; k++) {
      const idx = startIdx + k;
      if (idx >= N) break;
      const t = k / SR;
      const attack = Math.min(1, t / 0.014);
      const decay1 = Math.exp(-t * 0.72);
      const decay2 = Math.exp(-t * 1.65);
      const decay3 = Math.exp(-t * 3.10);
      ph1 += (2 * Math.PI * freq) / SR;
      ph2 += (2 * Math.PI * freq * 2.001) / SR;
      ph3 += (2 * Math.PI * freq * 3.003) / SR;
      const pluckNoise = t < 0.015 ? (rand() * 2 - 1) * (1 - t / 0.015) * 0.08 : 0;
      const s = attack * (Math.sin(ph1) * 0.78 * decay1 + Math.sin(ph2) * 0.22 * decay2 + Math.sin(ph3) * 0.08 * decay3 + pluckNoise);
      outL[idx] += s * gainL;
      outR[idx] += s * gainR;
    }
    return;
  }

  // 散音 / 按音 (Karplus-Strong plucked silk string + warm wood resonance + subtle 吟 pitch glide!)
  const basePeriod = SR / freq;
  const maxDelay = Math.ceil(basePeriod * 1.5) + 4;
  const buf = new Float32Array(maxDelay);
  const initLen = Math.max(4, Math.floor(basePeriod));

  // Soft fingertip pluck excitation (low-passed noise burst for warm silk string attack)
  let prev = 0;
  for (let i = 0; i < initLen; i++) {
    const w = (rand() * 2 - 1) * Math.sin((i / initLen) * Math.PI);
    prev = 0.65 * prev + 0.35 * w;
    buf[i] = prev;
  }

  let writePtr = 0;
  let bodyLP = 0;
  for (let k = 0; k < len; k++) {
    const idx = startIdx + k;
    if (idx >= N) break;
    const t = k / SR;

    // Subtle expressive Guqin pitch glide (滑音/吟)
    const glide = slideSemi !== 0 ? Math.pow(2, (slideSemi * Math.min(1, t / 0.45)) / 12) : 1.0;
    const vibrato = 1.0 + 0.0022 * Math.sin(t * 14.0) * Math.min(1, t / 0.6) * Math.exp(-t * 0.5);
    const delay = basePeriod / (glide * vibrato);

    let readPos = writePtr - delay;
    while (readPos < 0) readPos += maxDelay;
    const i0 = Math.floor(readPos) % maxDelay;
    const i1 = (i0 + 1) % maxDelay;
    const frac = readPos - Math.floor(readPos);
    const s0 = buf[i0] * (1 - frac) + buf[i1] * frac;

    const prevIdx = (i0 - 1 + maxDelay) % maxDelay;
    const filtered = (s0 * 0.56 + buf[prevIdx] * 0.44) * 0.9968;
    buf[writePtr] = filtered;
    writePtr = (writePtr + 1) % maxDelay;

    // Warm paulownia soundboard resonance
    bodyLP = bodyLP * 0.88 + s0 * 0.12;
    const env = Math.min(1, t / 0.008) * Math.exp(-t * 0.42);
    const s = (s0 * 0.62 + bodyLP * 0.58) * env;
    outL[idx] += s * gainL;
    outR[idx] += s * gainR;
  }
}

// Lush Stereo Valley Schroeder Reverb (4 combs + 2 allpass per channel)
function applyValleyReverb(wetMix = 0.36) {
  const combDelaysL = [1557, 1617, 1491, 1422].map(d => Math.round(d * SR / 44100));
  const combDelaysR = [1580, 1640, 1514, 1445].map(d => Math.round(d * SR / 44100));
  const apDelays = [225, 556].map(d => Math.round(d * SR / 44100));

  function processChannel(dry, cDelays) {
    const wet = new Float32Array(N);
    const combs = cDelays.map(d => ({ buf: new Float32Array(d), idx: 0, lp: 0, fb: 0.84 }));
    const aps = apDelays.map(d => ({ buf: new Float32Array(d), idx: 0, g: 0.5 }));

    for (let i = 0; i < N; i++) {
      const inp = dry[i];
      let sum = 0;
      for (const c of combs) {
        const out = c.buf[c.idx];
        c.lp = out * 0.72 + c.lp * 0.28; // warm air absorption
        c.buf[c.idx] = inp + c.lp * c.fb;
        c.idx = (c.idx + 1) % c.buf.length;
        sum += out;
      }
      let sig = sum * 0.25;
      for (const a of aps) {
        const bufOut = a.buf[a.idx];
        const v = sig + bufOut * a.g;
        a.buf[a.idx] = v;
        sig = bufOut - v * a.g;
        a.idx = (a.idx + 1) % a.buf.length;
      }
      wet[i] = dry[i] * (1 - wetMix) + sig * wetMix;
    }
    return wet;
  }

  const revL = processChannel(outL, combDelaysL);
  const revR = processChannel(outR, combDelaysR);
  outL.set(revL);
  outR.set(revR);
}

// Compose the 26-second《鹿柴》soundscape!
addMountainWind();

// Sparse distant valley birds in Act 1 & Act 2 ("空山不见人，但闻人语响")
addBirdChirp(2.4, 2400, [{ dur: 0.14, f0: 1.0, f1: 1.24, gap: 0.06 }, { dur: 0.18, f0: 1.18, f1: 0.96 }], -0.45, 0.028);
addBirdChirp(5.6, 2850, [{ dur: 0.11, f0: 1.0, f1: 1.15, gap: 0.09 }, { dur: 0.12, f0: 1.05, f1: 1.22, gap: 0.07 }, { dur: 0.20, f0: 1.16, f1: 0.92 }], 0.50, 0.022);
addBirdChirp(9.2, 2150, [{ dur: 0.19, f0: 0.95, f1: 1.18, vib: 0.03, gap: 0.12 }, { dur: 0.24, f0: 1.10, f1: 0.88 }], -0.35, 0.020);

// Expressive D-pentatonic Guqin (古琴) score
// D2=73.42, A2=110.0, D3=146.83, E3=164.81, F#3=185.00, A3=220.00, B3=246.94, D4=293.66, E4=329.63, F#4=369.99, A4=440.00
const guqinNotes = [
  // Act 1 opening single deep resonant drone pluck (空山)
  { startSec: 1.2,  freq: 146.83, durSec: 6.5, amp: 0.34, pan: -0.15, harmonic: false },
  { startSec: 4.8,  freq: 220.00, durSec: 5.0, amp: 0.22, pan:  0.18, harmonic: true },

  // Act 2 quiet meditative motif entering the deep woods (但闻人语响)
  { startSec: 8.6,  freq: 185.00, durSec: 5.2, amp: 0.30, pan: -0.10, harmonic: false, slideSemi: 2 }, // F#3 -> G#3/A3
  { startSec: 10.6, freq: 220.00, durSec: 4.8, amp: 0.28, pan:  0.12, harmonic: false },
  { startSec: 12.1, freq: 293.66, durSec: 4.2, amp: 0.20, pan:  0.22, harmonic: true },

  // Act 3 luminous golden sunbeam climax (返景入深林)
  { startSec: 13.5, freq: 146.83, durSec: 6.8, amp: 0.38, pan: -0.20, harmonic: false },
  { startSec: 13.7, freq: 293.66, durSec: 5.5, amp: 0.32, pan:  0.10, harmonic: false, slideSemi: 2 }, // D4 -> E4
  { startSec: 15.6, freq: 369.99, durSec: 5.0, amp: 0.26, pan:  0.20, harmonic: true },               // F#4 crystalline overtone
  { startSec: 16.9, freq: 329.63, durSec: 4.8, amp: 0.28, pan: -0.05, harmonic: false },
  { startSec: 18.2, freq: 220.00, durSec: 5.5, amp: 0.32, pan: -0.12, harmonic: false },

  // Act 4 serene moss stillness & zen resolution (复照青苔上)
  { startSec: 19.8, freq: 146.83, durSec: 6.0, amp: 0.36, pan: -0.15, harmonic: false },
  { startSec: 20.4, freq: 440.00, durSec: 5.4, amp: 0.24, pan:  0.18, harmonic: true },               // A4 bell harmonic
  { startSec: 22.0, freq: 293.66, durSec: 4.0, amp: 0.26, pan:  0.00, harmonic: true }                // D4 final zen stillness
];

for (const n of guqinNotes) addGuqinNote(n);

// Apply lush mountain valley reverb
applyValleyReverb(0.38);

// Soft-limit & normalize peak to -1.5 dBFS before FFmpeg LUFS normalization
let peak = 1e-6;
for (let i = 0; i < N; i++) {
  outL[i] = Math.tanh(outL[i] * 1.15);
  outR[i] = Math.tanh(outR[i] * 1.15);
  peak = Math.max(peak, Math.abs(outL[i]), Math.abs(outR[i]));
}
const norm = 0.84 / peak;

// Write 48kHz 16-bit Stereo WAV
const outPath = '/workspace/poetry-cinema-demo/episodes/wang-wei-lu-zhai/output/soundtrack-raw.wav';
const dataBytes = N * 4;
const buf = Buffer.alloc(44 + dataBytes);
buf.write('RIFF', 0);
buf.writeUInt32LE(36 + dataBytes, 4);
buf.write('WAVE', 8);
buf.write('fmt ', 12);
buf.writeUInt32LE(16, 16);
buf.writeUInt16LE(1, 20); // PCM
buf.writeUInt16LE(2, 22); // Stereo
buf.writeUInt32LE(SR, 24);
buf.writeUInt32LE(SR * 4, 28);
buf.writeUInt16LE(4, 32);
buf.writeUInt16LE(16, 34);
buf.write('data', 36);
buf.writeUInt32LE(dataBytes, 40);

let off = 44;
for (let i = 0; i < N; i++) {
  const sL = Math.max(-32767, Math.min(32767, Math.round(outL[i] * norm * 32767)));
  const sR = Math.max(-32767, Math.min(32767, Math.round(outR[i] * norm * 32767)));
  buf.writeInt16LE(sL, off);
  buf.writeInt16LE(sR, off + 2);
  off += 4;
}

fs.mkdirSync(path.dirname(outPath), { recursive: true });
fs.writeFileSync(outPath, buf);
console.log(`Synthesized 48kHz stereo soundtrack: ${outPath} (${(buf.length / 1024 / 1024).toFixed(2)} MB)`);
