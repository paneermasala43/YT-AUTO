// Pure helpers for time-based animation. No dependencies, so they can be unit-tested in Node.
//
// Rule of thumb: every animated value in a scene is a pure function of time t (seconds).
// That is what makes frame-by-frame rendering deterministic.

export const clamp = (x, min, max) => (min <= max ? Math.min(max, Math.max(min, x)) : Math.min(min, Math.max(max, x)));
export const clamp01 = (x) => clamp(x, 0, 1);
export const lerp = (a, b, t) => a + (b - a) * t;

/** Linearly maps x from [inMin, inMax] to [outMin, outMax], clamped to the target range. */
export const remap = (x, inMin, inMax, outMin, outMax) =>
  (inMax === inMin ? outMin : lerp(outMin, outMax, clamp01((x - inMin) / (inMax - inMin))));

/** Hermite smoothstep from edge0 to edge1, clamped to 0..1. */
export const smoothstep = (edge0, edge1, x) => {
  if (edge1 === edge0) return x >= edge0 ? 1 : 0;
  const t = clamp01((x - edge0) / (edge1 - edge0));
  return t * t * (3 - 2 * t);
};

/** Easing functions: take progress 0..1, return eased progress 0..1 (outBack/outElastic overshoot on purpose). */
export const ease = {
  linear: (t) => t,
  inOutSine: (t) => -(Math.cos(Math.PI * t) - 1) / 2,
  inOutCubic: (t) => (t < 0.5 ? 4 * t * t * t : 1 - Math.pow(-2 * t + 2, 3) / 2),
  outCubic: (t) => 1 - Math.pow(1 - t, 3),
  inCubic: (t) => t * t * t,
  outExpo: (t) => (t >= 1 ? 1 : 1 - Math.pow(2, -10 * t)),
  inOutExpo: (t) => (t <= 0 ? 0 : t >= 1 ? 1 : t < 0.5 ? Math.pow(2, 20 * t - 10) / 2 : (2 - Math.pow(2, -20 * t + 10)) / 2),
  outBack: (t) => { const c1 = 1.70158, c3 = c1 + 1; return 1 + c3 * Math.pow(t - 1, 3) + c1 * Math.pow(t - 1, 2); },
  outElastic: (t) => (t <= 0 ? 0 : t >= 1 ? 1 : Math.pow(2, -10 * t) * Math.sin((t * 10 - 0.75) * ((2 * Math.PI) / 3)) + 1),
};

/**
 * Eased progress of a segment: 0 before `start`, 1 after `start + dur`, eased in between.
 *   scale.setScalar(seg(t, 0.5, 1.2, ease.outBack))   // pops in between 0.5s and 1.7s
 */
export const seg = (t, start, dur, fn = ease.inOutCubic) =>
  fn(dur <= 0 ? (t >= start ? 1 : 0) : clamp01((t - start) / dur));

const cloneValue = (v) => (Array.isArray(v) ? [...v] : v);

/**
 * Value at time t from keyframes [[time, value], ...] (times ascending), eased between neighbours.
 * `value` is a number or an array of numbers (e.g. a position [x, y, z]); arrays return a new array.
 * Holds the first/last value outside the range.
 */
export function keys(frames, t, fn = ease.inOutCubic) {
  if (!Array.isArray(frames) || frames.length === 0) {
    throw new Error('keys() requires at least one keyframe');
  }
  if (t <= frames[0][0]) return cloneValue(frames[0][1]);
  const last = frames[frames.length - 1];
  if (t >= last[0]) return cloneValue(last[1]);
  let i = 0;
  while (i < frames.length - 2 && t > frames[i + 1][0]) i++;
  const [t0, v0] = frames[i], [t1, v1] = frames[i + 1];
  const span = t1 - t0;
  const k = span <= 0 ? 1 : fn((t - t0) / span);
  return Array.isArray(v0) ? v0.map((a, j) => lerp(a, v1[j], k)) : lerp(v0, v1, k);
}

/**
 * Staggered segment: item i starts `gap` seconds after item i-1 (letters of a word, cards, a row of objects).
 *   letters.forEach((el, i) => { el.style.opacity = stagger(t, i, 1.0, 0.05, 0.4); });
 */
export const stagger = (t, i, start, gap, dur, fn = ease.outCubic) => seg(t, start + i * gap, dur, fn);

/**
 * Damped spring from 0 to 1 starting at `start`: overshoots, wobbles and settles, like something with weight
 * landing. freq is in wobbles per second, damping 0..1 (lower wobbles longer). 0 before start.
 *   mesh.scale.setScalar(spring(t, 0.5));
 */
export function spring(t, start, { freq = 2, damping = 0.35 } = {}) {
  const x = t - start;
  if (x <= 0) return 0;
  const w = 2 * Math.PI * freq, z = clamp01(damping);
  if (z >= 1) return 1 - Math.exp(-w * x) * (1 + w * x); // critically damped: no overshoot
  const wd = w * Math.sqrt(1 - z * z);
  return 1 - Math.exp(-z * w * x) * (Math.cos(wd * x) + (z * w / wd) * Math.sin(wd * x));
}

/**
 * Angle for a motion that repeats k times over `duration` seconds: seamless when the video loops
 * (seek(duration) looks like seek(0)). Check with render.mjs --qa --qa-loop.
 *   ring.rotation.z = cycle(t, 8);  orbit.position.x = Math.cos(cycle(t, 8, 2)) * 3;
 */
export const cycle = (t, duration, k = 1) => (2 * Math.PI * k * t) / duration;

// Value at integer lattice point i for a seed: a hash, so the same inputs give the same value on every machine.
const lattice = (i, seed) => {
  let h = Math.imul(i | 0, 0x27d4eb2d) ^ Math.imul(seed | 0, 0x165667b1);
  h = Math.imul(h ^ (h >>> 15), 0x85ebca6b);
  h = Math.imul(h ^ (h >>> 13), 0xc2b2ae35);
  return (((h ^ (h >>> 16)) >>> 0) / 4294967296) * 2 - 1;
};

/**
 * Smooth 1D noise in -1..1: random-looking but continuous, so it drifts instead of jittering (camera drift, a
 * flickering candle, floating objects). Pure function of x and seed; about one bump per unit of x. With a whole
 * number `period`, it repeats every `period` units of x (for loops).
 *   light.intensity = 3 + noise(t * 2, 7) * 0.4;
 */
export function noise(x, seed = 1, period = 0) {
  const i = Math.floor(x), f = x - i, u = f * f * f * (f * (f * 6 - 15) + 10); // smootherstep: no kinks
  const p = Math.round(period), at = (k) => lattice(p >= 1 ? ((k % p) + p) % p : k, seed);
  return lerp(at(i), at(i + 1), u);
}

/**
 * Handheld camera: an [x, y, z] offset that drifts smoothly, `amount` units at most, `speed` bumps per second.
 * `loop: duration` makes it repeat every `duration` seconds (speed is rounded to whole bumps per loop).
 *   const [dx, dy] = shake(t, { amount: 0.04 });  camera.position.set(x + dx, y + dy, z);
 */
export function shake(t, { amount = 0.05, speed = 0.7, seed = 1, loop = 0 } = {}) {
  const bumps = loop > 0 ? Math.max(1, Math.round(speed * loop)) : 0;
  const x = loop > 0 ? (t * bumps) / loop : t * speed;
  return [0, 1, 2].map((k) => noise(x, seed * 3 + k, bumps) * amount);
}

/** Seeded random generator (mulberry32): same seed, same sequence, on every machine. Never use Math.random() in a scene. */
export function rng(seed = 1) {
  let a = seed >>> 0;
  return () => {
    a = (a + 0x6d2b79f5) | 0;
    let t = Math.imul(a ^ (a >>> 15), 1 | a);
    t = (t + Math.imul(t ^ (t >>> 7), 61 | t)) ^ t;
    return ((t ^ (t >>> 14)) >>> 0) / 4294967296;
  };
}

/**
 * Loudness of the soundtrack at time t, when the video is rendered with `--audio track.mp3`.
 * render.mjs injects window.__audio = { rate, rms, low, mid, high } (60 samples/s, each 0..1) before the page loads.
 * Returns zeros without audio and after the track ends, so the same scene still renders silently. Pure function of t.
 *   const { low } = audio(t);  mesh.scale.setScalar(1 + low * 0.25);   // pulse on the bass
 */
export function audio(t) {
  const A = typeof window !== 'undefined' ? window.__audio : null;
  const silence = { rms: 0, low: 0, mid: 0, high: 0 };
  if (!A || !A.rms.length) return silence;
  const x = Math.max(0, t) * A.rate;
  if (x >= A.rms.length) return silence; // the track has ended
  const i =Math.min(A.rms.length - 1, Math.floor(x)), j = Math.min(A.rms.length - 1, i + 1), f = x - Math.floor(x);
  const at = (k) => lerp(A[k][i], A[k][j], f);
  return { rms: at('rms'), low: at('low'), mid: at('mid'), high: at('high') };
}
