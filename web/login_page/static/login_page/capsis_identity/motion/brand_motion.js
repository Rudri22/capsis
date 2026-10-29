// CAP-SIS brand animation: registration day, a flood of requests, the cap from the C, everything resolved.
//
// One rig, always connected: the torso (with the head) moves as a single piece about the waist, both
// shoulders are carried by that same transform, and each arm is a two-bone chain solved from the shoulder
// to the hand every frame, so nothing can separate. Primary motion uses minimum-jerk timing (how people
// reach); secondary motion (body lean, the cap swinging in the hand, paper falling) is a damped-spring and
// gravity simulation that is precomputed once for the whole loop, so every frame is a pure function of time.

export const DURATION = 19;
const STEP = 1 / 120;

const clamp = (x, a = 0, b = 1) => Math.max(a, Math.min(b, x));
const mj = x => { x = clamp(x); return x * x * x * (10 + x * (-15 + 6 * x)); }; // minimum jerk
const between = (t, a, b) => mj((t - a) / (b - a));
const mix = (a, b, p) => a + (b - a) * p;
const lerp2 = (a, b, p) => [mix(a[0], b[0], p), mix(a[1], b[1], p)];
const add = (a, b) => [a[0] + b[0], a[1] + b[1]];
const sub = (a, b) => [a[0] - b[0], a[1] - b[1]];
const dist = (a, b) => Math.hypot(a[0] - b[0], a[1] - b[1]);
const wrap = t => ((t % DURATION) + DURATION) % DURATION;
const rnd = seed => { let s = seed >>> 0; return () => ((s = (s * 1664525 + 1013904223) >>> 0) / 4294967296); };

// ---------- rig geometry (scene units; torso-local = the torso at rest) ----------
const PIVOT = [190, 192];            // waist, where the torso bends over the chair
// The torso art is placed so the shirt hem rests on top of the thighs, not down among them.
export const SEAT_RAISE = 16;
const SHOULDER_L = [147, 136], SHOULDER_R = [215, 140];
const REST = [190, 204];             // near hand resting on the lap (world: the legs do not move)
const KEYS = [305, 161];             // far hand on the keyboard
export const ARM = Object.freeze({ upper: 72, lower: 91, palm: 34 });
export const FAR_ARM = Object.freeze({ upper: 50, lower: 80, palm: 30 });

// Cap art in the atlas. GRIP is where the fingers hold it (top-back of the crown); BAND_* run along the
// bottom of the crown and are used for the hair line under the cap and the contact shadow.
const CAP_ART = { grip: [1240, 640], bandBack: [1288, 810], bandMid: [1170, 806], bandFront: [1062, 790], brimUnder: [990, 772], brimTip: [915, 764] };
// Sizes: on the C the cap matches the letter; on the head it matches the skull. It grows smoothly in hand.
export const CAP_REST_SIZE = 0.17, CAP_WORN_SIZE = 0.25;

function capLinear(angle, yaw, size, squash) {
  const r = angle * Math.PI / 180, c = Math.cos(r), s = Math.sin(r);
  const face = Math.cos(yaw), sx = size * Math.sign(face || 1) * Math.max(0.1, Math.abs(face)), sy = size * squash;
  return [c * sx, s * sx, -s * sy, c * sy];
}
const applyLinear = (L, v) => [L[0] * v[0] + L[2] * v[1], L[1] * v[0] + L[3] * v[1]];
// Scene position of any atlas point of the cap, given where the grip is.
export function capPoint(cap, atlasPoint) {
  return add(cap.pos, applyLinear(capLinear(cap.angle, cap.yaw, cap.size, cap.squash), sub(atlasPoint, CAP_ART.grip)));
}
function gripFor(target, atlasPoint, angle, yaw, size, squash) {
  return sub(target, applyLinear(capLinear(angle, yaw, size, squash), sub(atlasPoint, CAP_ART.grip)));
}
// Resting on the C: brim facing right (the way the word reads), band wrapping the top of the letter.
// The cap faces the same way on the C and on the head, so it never has to be turned over in the hand.
const CAP_ON_C = { angle: -4, yaw: Math.PI, size: CAP_REST_SIZE, squash: 1 };
CAP_ON_C.pos = gripFor([127, 314], CAP_ART.bandBack, CAP_ON_C.angle, Math.PI, CAP_REST_SIZE, 1);
// Worn (torso-local): brim forward over the face, band just above the ear and the hairline.
const CAP_WORN = { angle: -7, yaw: Math.PI, size: CAP_WORN_SIZE, squash: 0.9 };
CAP_WORN.pos = gripFor([161, 73], CAP_ART.bandBack, CAP_WORN.angle, Math.PI, CAP_WORN_SIZE, 0.9);

// ---------- torso: one rigid piece about the waist ----------
function torsoMatrix(state) {
  const r = state.lean * Math.PI / 180, c = Math.cos(r), s = Math.sin(r), b = 1 + state.breath;
  // world = PIVOT + offset + R * S(1, b) * (local - PIVOT)
  const a = c, bb = s, cc = -s * b, d = c * b;
  const e = PIVOT[0] + state.dx - (a * PIVOT[0] + cc * PIVOT[1]);
  const f = PIVOT[1] + state.dy - SEAT_RAISE - (bb * PIVOT[0] + d * PIVOT[1]);
  return [a, bb, cc, d, e, f];
}
const apply = (m, p) => [m[0] * p[0] + m[2] * p[1] + m[4], m[1] * p[0] + m[3] * p[1] + m[5]];
const matrixText = m => `matrix(${m.map(v => +v.toFixed(5)).join(' ')})`;
function torsoCap(m) { // the worn cap carried by the head
  const ang = Math.atan2(m[1], m[0]) * 180 / Math.PI;
  return { ...CAP_WORN, pos: apply(m, CAP_WORN.pos), angle: CAP_WORN.angle + ang };
}

// ---------- story timeline (seconds) ----------
export const T = Object.freeze({
  notify: 1.2, floodStart: 1.8, floodEnd: 5.0,
  reachC: [5.2, 6.15], gripC: [6.02, 6.24], lift: [6.35, 8.25], place: [8.25, 8.8], tug: [8.8, 9.1],
  releaseHead: [9.06, 9.22], handHome: [9.15, 10.95],
  resolve: [9.45, 12.15], success: 12.3,
  reachHead: [13.0, 14.8], gripHead: [14.67, 14.87], unseat: [14.95, 15.4], carryBack: [15.4, 17.2],
  setDown: [17.2, 17.62], releaseC: [17.56, 17.72], handBack: [17.7, 18.5], reset: [18.1, 18.55],
});

// Catmull-Rom through points, evaluated at u in [0,1] with chord-length spacing.
function spline(points, u) {
  const n = points.length - 1, lens = [];
  for (let i = 0; i < n; i++) lens.push(dist(points[i], points[i + 1]) || 1e-6);
  const total = lens.reduce((x, y) => x + y, 0);
  let d = clamp(u) * total, i = 0;
  while (i < n - 1 && d > lens[i]) { d -= lens[i]; i++; }
  const s = d / lens[i], p0 = points[Math.max(0, i - 1)], p1 = points[i], p2 = points[i + 1], p3 = points[Math.min(n, i + 2)];
  const s2 = s * s, s3 = s2 * s;
  return [0, 1].map(k => 0.5 * (2 * p1[k] + (-p0[k] + p2[k]) * s + (2 * p0[k] - 5 * p1[k] + 4 * p2[k] - p3[k]) * s2 + (-p0[k] + 3 * p1[k] - 3 * p2[k] + p3[k]) * s3));
}
// Ease along a path so the hand accelerates and settles like a human reach.
const along = (points, t, [a, b]) => spline(points, between(t, a, b));

// Waypoints. The cap is raised in a wide arc out to the side (a lateral arm raise) and the arm comes
// down the same way; the elbow turns over only where the arm is nearly straight. Paths never cross the torso.
const PATH_TO_C = (c) => [REST, [194, 212], [178, 262], add(c, [4, -22]), c];
const ARC_UP = [[78, 262], [42, 172], [60, 72], [116, 30]];
const PATH_UP = (c, head) => [c, ...ARC_UP, head];
const PATH_HOME = (head) => [head, [108, 28], [58, 92], [50, 190], [92, 262], [150, 242], REST];

// Target body lean (degrees, + toward the desk) and slump (px down). The spring below smooths these.
function leanTarget(t) {
  if (t < T.notify) return [0, 0];
  if (t < T.reachC[0] - 0.15) return [1.6, 0.5];
  if (t < T.lift[0] + 0.25) return [-5, 4];
  if (t < T.handHome[1]) return [-0.6, 0];
  if (t < T.success) return [0.6, 0];
  if (t < T.reachHead[0]) return [-0.9, -0.4];
  if (t < T.carryBack[0] + 0.6) return [-0.5, 0];
  if (t < T.releaseC[1] + 0.1) return [-5, 4];
  return [0, 0];
}

// ---------- precomputed secondary motion ----------
const N = Math.round(DURATION / STEP);
const TABLE = { lean: new Float32Array(N + 1), dy: new Float32Array(N + 1), swing: new Float32Array(N + 1) };
const CARDS = [];
export const CARD_COUNT = 18;
const CARD_W = 46, CARD_H = 14;
const DESK = { y: 165, x0: 256, x1: 436 };
const SCREEN_OUT = [372, 104];

function primaryHand(t, torsoM) {
  // near hand position and grasp, ignoring secondary motion (used for the cap swing simulation)
  const head = torsoCap(torsoM).pos, c = CAP_ON_C.pos;
  if (t < T.reachC[0]) return REST;
  if (t < T.reachC[1]) return along(PATH_TO_C(c), t, T.reachC);
  if (t < T.lift[0]) return c;
  if (t < T.lift[1]) return along(PATH_UP(c, head), t, T.lift).slice(0, 2);
  return null;
}

(function simulate() {
  // Body: damped spring toward the lean target. Two loops so the state at the seam is periodic.
  let lean = 0, lv = 0, dy = 0, dv = 0; const w = 6.5, z = 0.92;
  for (let pass = 0; pass < 2; pass++) for (let i = 0; i <= N; i++) {
    const t = i * STEP, [lt, dt] = leanTarget(t);
    lv += (w * w * (lt - lean) - 2 * z * w * lv) * STEP; lean += lv * STEP;
    dv += (w * w * (dt - dy) - 2 * z * w * dv) * STEP; dy += dv * STEP;
    if (pass) { TABLE.lean[i] = lean; TABLE.dy[i] = dy; }
  }
  // Cap swing while carried: a pendulum about the fingers driven by the hand's acceleration.
  let th = 0, om = 0, prev = null, prevV = [0, 0];
  for (let i = 0; i <= N; i++) {
    const t = i * STEP, carried = (t > T.lift[0] && t < T.place[1]) || (t > T.unseat[0] && t < T.setDown[1]);
    const h = handAt(t, { lean: TABLE.lean[i], dy: TABLE.dy[i] }, true).hand;
    const v = prev ? [(h[0] - prev[0]) / STEP, (h[1] - prev[1]) / STEP] : [0, 0];
    const acc = [(v[0] - prevV[0]) / STEP, (v[1] - prevV[1]) / STEP];
    prev = h; prevV = v;
    const k = 60, c = 9, drive = carried ? -acc[0] * 0.0009 : 0;
    om += (-k * th - c * om + drive) * STEP; th += om * STEP;
    if (!carried) { th *= 0.9; om *= 0.9; }
    TABLE.swing[i] = clamp(th, -0.12, 0.12) * 180 / Math.PI;
  }
  // Request cards: launched from the screen, falling with gravity and air drag, landing on the pile.
  const R = rnd(7), heights = new Float32Array(Math.ceil(DESK.x1 - DESK.x0) + 1).fill(DESK.y);
  for (let i = 0; i < CARD_COUNT; i++) {
    const birth = T.floodStart + (T.floodEnd - T.floodStart) * Math.pow(i / (CARD_COUNT - 1), 0.72);
    const leave = T.resolve[0] + (CARD_COUNT - 1 - i) * ((T.resolve[1] - T.resolve[0] - 0.55) / (CARD_COUNT - 1));
    const side = i % 2 ? 1 : -1;
    let x = SCREEN_OUT[0] + (R() - 0.5) * 18, y = SCREEN_OUT[1] + (R() - 0.5) * 10;
    let vx = side * (25 + R() * 55), vy = -(70 + R() * 70), a = (R() - 0.5) * 30, va = (R() - 0.5) * 220;
    const restAngle = (R() - 0.5) * 26;
    const frames = []; let landed = false, settleT = 0;
    for (let tt = birth; tt <= leave + 1e-9; tt += STEP) {
      if (!landed) {
        const sp = Math.hypot(vx, vy), drag = 0.018;
        vx += (-drag * sp * vx) * STEP; vy += (420 - drag * sp * vy) * STEP;
        vx += Math.sin(tt * 9 + i) * 18 * STEP; // flutter of thin paper
        x += vx * STEP; y += vy * STEP; a += va * STEP; va *= 0.985;
        x = clamp(x, DESK.x0 + CARD_W / 2, DESK.x1 - CARD_W / 2);
        const i0 = Math.round(x - CARD_W / 2 - DESK.x0), i1 = Math.round(x + CARD_W / 2 - DESK.x0);
        let top = DESK.y; for (let k = i0; k <= i1; k++) top = Math.min(top, heights[k]);
        if (vy > 0 && y + CARD_H / 2 >= top) {
          y = top - CARD_H / 2;
          if (Math.abs(vy) > 60) { vy *= -0.18; vx *= 0.5; } else { landed = true; settleT = tt; vx = vy = 0;
            const lift = CARD_H * 0.62; for (let k = i0; k <= i1; k++) heights[k] = Math.min(heights[k], y + CARD_H / 2 - lift);
          }
        }
      }
      let ang = a;
      if (landed) { const s = tt - settleT, e = Math.exp(-7 * s); ang = restAngle + (a - restAngle) * e * Math.cos(14 * s); }
      frames.push([x, y, ang]);
    }
    CARDS.push({ birth, leave, frames, word: i % 4 === 0 ? '+1 seat requested' : i % 4 === 2 ? 'Section full' : 'Capacity request' });
  }
})();

function sample(arr, t) { const f = wrap(t) / STEP, i = Math.floor(f), u = f - i; return mix(arr[i], arr[Math.min(N, i + 1)], u); }

// ---------- the near hand and the cap ----------
function handAt(t, body, primaryOnly = false) {
  const m = torsoMatrix({ lean: body.lean, dy: body.dy, dx: 0, breath: body.breath || 0 });
  const head = torsoCap(m), c = CAP_ON_C.pos;
  let hand = REST, grasp = 0, attached = false, cap = { ...CAP_ON_C }, onHead = false;
  const carryPose = p => ({ angle: mix(CAP_ON_C.angle, head.angle, mj(p)), yaw: Math.PI,
    size: mix(CAP_REST_SIZE, CAP_WORN_SIZE, between(p, 0.1, 0.8)), squash: mix(1, CAP_WORN.squash, between(p, 0.5, 0.9)) });
  if (t >= T.reachC[0] && t < T.reachC[1]) hand = along(PATH_TO_C(c), t, T.reachC);
  if (t >= T.reachC[1] && t < T.lift[0]) hand = c;
  if (t >= T.gripC[0] && t < T.lift[0]) grasp = between(t, ...T.gripC);
  if (t >= T.lift[0] && t < T.place[1]) {
    const hover = add(head.pos, [-8, -24]);
    if (t < T.lift[1]) { const p = (t - T.lift[0]) / (T.lift[1] - T.lift[0]); hand = along(PATH_UP(c, hover).slice(0, -1).concat([hover]), t, T.lift); cap = { ...carryPose(clamp(p * 1.08)), pos: hand }; }
    else { hand = lerp2(hover, head.pos, between(t, ...T.place)); cap = { ...head, pos: hand }; }
    grasp = 1; attached = true;
  }
  if (t >= T.place[1] && t < T.handHome[0]) { // seat it with a short tug, then let go
    const tug = Math.sin(clamp((t - T.tug[0]) / (T.tug[1] - T.tug[0])) * Math.PI) * 1.6;
    cap = { ...head, pos: add(head.pos, [0.3 * tug, tug]) }; hand = cap.pos; attached = t < T.releaseHead[0];
    grasp = 1 - between(t, ...T.releaseHead); onHead = true;
  }
  if (t >= T.handHome[0] && t < T.reachHead[0]) { cap = head; onHead = true; if (t < T.handHome[1]) hand = along(PATH_HOME(head.pos), t, T.handHome); }
  if (t >= T.reachHead[0] && t < T.unseat[0]) {
    cap = head; onHead = true; hand = t < T.reachHead[1] ? along(PATH_HOME(head.pos).slice().reverse(), t, T.reachHead) : head.pos;
    grasp = t >= T.gripHead[0] ? between(t, ...T.gripHead) : 0; attached = t >= T.reachHead[1];
  }
  if (t >= T.unseat[0] && t < T.setDown[1]) {
    const hover = add(head.pos, [-8, -24]), cHover = add(c, [4, -14]);
    if (t < T.unseat[1]) { hand = lerp2(head.pos, hover, between(t, ...T.unseat)); cap = { ...head, pos: hand }; }
    else if (t < T.carryBack[1]) { const p = 1 - (t - T.carryBack[0]) / (T.carryBack[1] - T.carryBack[0]);
      hand = along([hover, ...ARC_UP.slice().reverse(), cHover], t, T.carryBack);
      cap = { ...carryPose(clamp(p * 1.08 - 0.08)), pos: hand }; }
    else { hand = lerp2(cHover, c, between(t, ...T.setDown)); cap = { ...CAP_ON_C, pos: hand }; }
    grasp = 1; attached = true;
  }
  if (t >= T.setDown[1] && t < T.handBack[1]) {
    if (t < T.handBack[0]) { hand = c; grasp = 1 - between(t, ...T.releaseC); attached = t < T.releaseC[0]; }
    else hand = along(PATH_TO_C(c).slice().reverse(), t, T.handBack);
    // the cap settles on the letter with a small, damped rock
    const s = t - T.releaseC[0];
    if (s > 0) cap = { ...CAP_ON_C, angle: CAP_ON_C.angle + 1.6 * Math.exp(-5 * s) * Math.sin(11 * s) };
  }
  if (!primaryOnly && attached && !onHead) cap = { ...cap, angle: cap.angle + sample(TABLE.swing, t) * Math.sin(Math.PI * clamp(swingWindow(t))) };
  return { hand, grasp, attached, cap, onHead, m };
}
// Elbow swivel (radians) about the shoulder-hand axis. 0: elbow out and down (resting, reaching down);
// PI: elbow raised out to the side (hands at the head). In between the elbow turns toward the viewer, so
// the arm is seen foreshortened instead of folding through the body. Bone lengths stay fixed in 3D.
export function swivelAt(t) {
  // timed on the same eased path parameter as the hand, so the turn happens at the straight-arm point
  const u = ([a, b]) => mj((t - a) / (b - a)), turn = (x, a, b) => Math.PI * mj((x - a) / (b - a));
  const L = T.lift, H = T.handHome, R = T.reachHead, C = T.carryBack;
  if (t >= L[0] && t < L[1]) return turn(u(L), 0.02, 0.22);
  if (t >= L[1] && t < H[0]) return Math.PI;
  if (t >= H[0] && t < H[1]) return Math.PI - turn(u(H), 0.6, 0.84);
  if (t >= R[0] && t < R[1]) return turn(u(R), 0.16, 0.4);
  if (t >= R[1] && t < C[0]) return Math.PI;
  if (t >= C[0] && t < C[1]) return Math.PI - turn(u(C), 0.74, 0.96);
  return 0;
}
function swingWindow(t) {
  if (t > T.lift[0] && t < T.place[1]) return (t - T.lift[0]) / (T.place[1] - T.lift[0]);
  if (t > T.unseat[0] && t < T.setDown[1]) return (t - T.unseat[0]) / (T.setDown[1] - T.unseat[0]);
  return 0;
}

// Typing: light taps while calm, frantic during the flood, still while he works the cap.
function typingOffset(t) {
  const calm = 1 - between(t, T.floodStart, T.floodStart + 0.8), rush = between(t, T.floodStart, T.floodStart + 0.8) * (1 - between(t, T.reachC[0] - 0.3, T.reachC[0]));
  const back = between(t, T.handHome[1], T.handHome[1] + 0.6) * (1 - between(t, T.reachHead[0] - 0.4, T.reachHead[0])) + between(t, T.handBack[0], T.handBack[1]);
  const tap = (f, a) => -a * Math.pow(Math.max(0, Math.sin(t * f * 2 * Math.PI)), 3);
  return [Math.sin(t * 1.3) * 2 * (calm + back) + Math.sin(t * 3.1) * 3 * rush, tap(3, 1.1) * (calm + back) + tap(6.5, 1.7) * rush];
}

export function poseAt(seconds) {
  const t = wrap(seconds);
  const breath = 0.006 * Math.sin(2 * Math.PI * t * 4 / DURATION); // 4 slow breaths per loop
  const body = { lean: sample(TABLE.lean, t), dy: sample(TABLE.dy, t), breath };
  const { hand, grasp, attached, cap, onHead, m } = handAt(t, body);
  const shoulder = apply(m, SHOULDER_L), rightShoulder = apply(m, SHOULDER_R);
  const rightHand = add(KEYS, typingOffset(t));
  const worry = between(t, 2.9, 3.8) * (1 - between(t, T.lift[1] - 0.75, T.lift[1] - 0.2));
  const organized = between(t, T.resolve[0], T.resolve[0] + 0.3) * (1 - between(t, T.success, T.success + 0.3));
  const success = between(t, T.success, T.success + 0.3) * (1 - between(t, ...T.reset));
  const swivel = swivelAt(t);
  return { t, torso: m, body, hand, grasp, attached, cap, onHead, swivel, bend: Math.cos(swivel), shoulder, rightShoulder, rightHand,
    worry, notify: between(t, T.notify, T.notify + 0.01) * (1 - between(t, T.resolve[0] - 0.1, T.resolve[0] + 0.25)),
    initial: 1 - organized - success, organized, success };
}

// ---------- drawing helpers ----------
export function elbowFor(hand, shoulder, upper = ARM.upper, lower = ARM.lower, bend = 1) {
  const dx = hand[0] - shoulder[0], dy = hand[1] - shoulder[1], actual = Math.hypot(dx, dy) || 1;
  const d = Math.max(Math.abs(lower - upper) + 0.001, Math.min(actual, upper + lower)), a = (upper * upper - lower * lower + d * d) / (2 * d);
  const h = Math.sqrt(Math.max(0, upper * upper - a * a)), ux = dx / actual, uy = dy / actual;
  return [shoulder[0] + a * ux - h * uy * bend, shoulder[1] + a * uy + h * ux * bend];
}
export function partTransform(start, end, sourceStart, sourceEnd, width = 1) {
  const dx = end[0] - start[0], dy = end[1] - start[1], sx = sourceEnd[0] - sourceStart[0], sy = sourceEnd[1] - sourceStart[1];
  const scale = Math.hypot(dx, dy) / Math.hypot(sx, sy), angle = Math.atan2(dy, dx) * 180 / Math.PI, sourceAngle = Math.atan2(sy, sx) * 180 / Math.PI;
  return `translate(${start[0]} ${start[1]}) rotate(${angle}) scale(${scale} ${scale * width}) rotate(${-sourceAngle}) translate(${-sourceStart[0]} ${-sourceStart[1]})`;
}
const unit = (a, b) => { const d = dist(a, b) || 1; return [(b[0] - a[0]) / d, (b[1] - a[1]) / d]; };
const offset = (p, n, d) => [p[0] + n[0] * d, p[1] + n[1] * d];
const xy = p => p.map(v => +v.toFixed(3)).join(' ');
const wristAt = (hand, elbow, length) => offset(hand, unit(elbow, hand), -length);
export function sleevePath(s, e, w) { const a = unit(s, e), b = unit(e, w); return `M${xy(s)}L${xy(offset(e, a, -12))}Q${xy(e)} ${xy(offset(e, b, 12))}L${xy(w)}`; }
function folds(s, e, w, width = 1) {
  const a = unit(s, e), b = unit(e, w), n = [-a[1], a[0]], m = [-b[1], b[0]];
  return `M${xy(offset(offset(e, a, -8), n, 8 * width))}Q${xy(offset(e, a, -1))} ${xy(offset(offset(e, b, 8), m, -7 * width))}M${xy(offset(offset(w, b, -5), m, 9 * width))}Q${xy(offset(w, b, -8))} ${xy(offset(offset(w, b, -5), m, -9 * width))}`;
}
// The cap element contains <g translate(-48 -33) scale(.212)><use translate(-910 -596)>; undo that inner
// placement so the outer matrix maps atlas pixels straight to the scene.
function capMatrix(cap) {
  const L = capLinear(cap.angle, cap.yaw, cap.size, cap.squash), k = 1 / 0.212;
  const base = sub(add([48 * k, 33 * k], [910, 596]), CAP_ART.grip), o = add(cap.pos, applyLinear(L, base));
  return [L[0] * k, L[1] * k, L[2] * k, L[3] * k, o[0], o[1]];
}
// Hair is pressed flat under the cap: everything above the band line, between the back and the brim,
// is hidden, so the cap reads as worn rather than pasted on top. Computed in torso-local coordinates.
function hairClip(p) {
  const none = 'M0 0H520V365H0Z';
  const inv = invert(p.torso), head = torsoCap(p.torso).pos, near = 1 - clamp((dist(p.cap.pos, head) - 4) / 30);
  if (near <= 0) return none;
  const at = k => apply(inv, capPoint(p.cap, CAP_ART[k]));
  // The line runs a little inside the cap's edge so the hair tucks under it: along the band at the back and
  // sides, then along the underside of the brim at the front, where the fringe stays visible in its shadow.
  const lift = (1 - near) * 40 + 3, pts = ['bandBack', 'bandMid', 'bandFront', 'brimUnder', 'brimTip'].map(k => { const q = at(k); return [q[0], q[1] - lift]; });
  pts[3][1] += 1; pts[4][1] += 2;
  const x0 = Math.min(pts[0][0], pts[4][0]) - 6, x1 = Math.max(pts[0][0], pts[4][0]);
  return `M0 0H${xy([x0, 0])}V${pts[0][1] + 1}L${xy(pts[0])}Q${xy(pts[1])} ${xy(pts[2])}L${xy(pts[3])}L${xy(pts[4])}L${xy([x1, 0])}H520V365H0Z`;
}
function invert(m) {
  const det = m[0] * m[3] - m[1] * m[2], a = m[3] / det, b = -m[1] / det, c = -m[2] / det, d = m[0] / det;
  return [a, b, c, d, -(a * m[4] + c * m[5]), -(b * m[4] + d * m[5])];
}
function capShadow(p) {
  const back = capPoint(p.cap, CAP_ART.bandBack), mid = capPoint(p.cap, CAP_ART.bandMid), front = capPoint(p.cap, CAP_ART.bandFront);
  const on = p.onHead ? 1 : 1 - clamp(dist(p.cap.pos, torsoCap(p.torso).pos) / 6);
  const onC = 1 - clamp(dist(p.cap.pos, CAP_ON_C.pos) / 4);
  const under = capPoint(p.cap, CAP_ART.brimUnder);
  return { d: `M${xy(add(back, [0, 1.5]))}Q${xy(add(mid, [0, 2.8]))} ${xy(add(front, [0, 1.8]))}L${xy(add(under, [0, 2.2]))}`, opacity: +Math.max(0.3 * on, 0.2 * onC).toFixed(3) };
}

export function frameAttributes(seconds) {
  const p = poseAt(seconds);
  const e = elbowFor(p.hand, p.shoulder, ARM.upper, ARM.lower, p.bend), w = wristAt(p.hand, e, ARM.palm);
  const re = elbowFor(p.rightHand, p.rightShoulder, FAR_ARM.upper, FAR_ARM.lower), rw = wristAt(p.rightHand, re, FAR_ARM.palm);
  const s = sleevePath(p.shoulder, e, w), f = sleevePath(p.rightShoulder, re, rw), torso = matrixText(p.torso);
  const shadow = capShadow(p);
  return {
    'upper-body': { transform: torso }, 'face-copy': { transform: torso }, stress: { transform: torso, opacity: p.worry },
    'hair-clip': { d: hairClip(p) }, 'cap-shadow': shadow, cap: { transform: matrixText(capMatrix(p.cap)) },
    sleeve: { d: s }, 'sleeve-inner': { d: s }, folds: { d: folds(p.shoulder, e, w) },
    'far-sleeve': { d: f }, 'far-sleeve-inner': { d: f }, 'far-folds': { d: folds(p.rightShoulder, re, rw, 0.9) },
    'hand-rest': { transform: partTransform(w, p.hand, [184, 749], [424, 792], 1), opacity: 1 - between(p.grasp, 0.35, 0.65) },
    'hand-grip': { transform: partTransform(w, p.hand, [641, 699], [805, 768], 1), opacity: between(p.grasp, 0.35, 0.65) },
    typing: { transform: partTransform(rw, p.rightHand, [1505, 740], [1734, 786], 1.1) },
    'screen-start': { opacity: p.initial }, 'screen-done': { opacity: p.organized }, 'screen-success': { opacity: p.success },
  };
}

// Damped "pop" used for UI arrivals (notification).
const pop = s => s <= 0 ? 0 : 1 - Math.exp(-9 * s) * Math.cos(15 * s);

function cardState(card, t) {
  if (t < card.birth) return null;
  const leaveDur = 0.55;
  if (t <= card.leave) { const f = card.frames[Math.min(card.frames.length - 1, Math.round((t - card.birth) / STEP))]; return { x: f[0], y: f[1], a: f[2], s: Math.min(1, 0.45 + (t - card.birth) * 3), o: clamp((t - card.birth) * 8) }; }
  const end = card.frames[card.frames.length - 1], u = (t - card.leave) / leaveDur;
  if (u >= 1) return null;
  const e = mj(u), arc = Math.sin(Math.PI * e) * -34, target = [SCREEN_OUT[0] - 4, SCREEN_OUT[1] + 6];
  return { x: mix(end[0], target[0], e), y: mix(end[1], target[1], e) + arc, a: end[2] * (1 - e), s: 1 - 0.75 * e, o: 1 - between(u, 0.75, 1) };
}

export function paintScene(scene, seconds) { if (scene.__paint) scene.__paint(seconds); }

// Read-only views for tests and tooling.
export const RIG = Object.freeze({ PIVOT, SHOULDER_L, SHOULDER_R, REST, KEYS, CAP_ON_C: Object.freeze({ ...CAP_ON_C }), CAP_WORN: Object.freeze({ ...CAP_WORN }) });
export const headCap = torso => torsoCap(torso);
export const torsoPoint = (torso, p) => apply(torso, p);
export function requestCards(seconds) { const t = wrap(seconds); return CARDS.map(c => ({ birth: c.birth, leave: c.leave, state: cardState(c, t) })); }

function setup(scene) {
  if (scene.dataset.motionReady) return;
  scene.dataset.motionReady = 'true';
  const ns = 'http://www.w3.org/2000/svg';
  const get = part => scene.querySelector('[data-motion-' + part + ']');
  const faceCopy = scene.querySelector('g[clip-path="url(#face-occlusion)"]');
  if (faceCopy) faceCopy.setAttribute('data-motion-face-copy', '');
  // Only the face stays in front of the raised arm; the back of the head and the ear can be overlapped.
  const faceRect = scene.querySelector('#face-occlusion rect');
  if (faceRect) { faceRect.setAttribute('x', '186'); faceRect.setAttribute('width', '80'); }
  const upper = get('upper-body') || scene.querySelector('[data-upper-body]');
  if (upper) upper.setAttribute('data-motion-upper-body', '');
  const refs = Object.fromEntries([...Object.keys(frameAttributes(0)), 'cards'].map(k => [k, get(k)]));
  if (Object.values(refs).some(x => !x)) return;
  // Soft blur for the contact shadow under the cap band.
  const defs = scene.querySelector('defs');
  if (defs && !scene.querySelector('#cl-cap-soft')) { const fl = document.createElementNS(ns, 'filter'); fl.id = 'cl-cap-soft'; fl.setAttribute('x', '-20%'); fl.setAttribute('y', '-200%'); fl.setAttribute('width', '140%'); fl.setAttribute('height', '500%'); fl.innerHTML = '<feGaussianBlur stdDeviation="1.1"/>'; defs.appendChild(fl); }
  refs['cap-shadow'].setAttribute('filter', 'url(#cl-cap-soft)'); refs['cap-shadow'].setAttribute('stroke-width', '3');
  // Notification and request counter live on the monitor, inside its perspective transform.
  const screen = refs['screen-start'].parentNode;
  const note = document.createElementNS(ns, 'g');
  note.innerHTML = '<rect x="291" y="104" width="94" height="17" rx="3" fill="#fff" stroke="#840034" stroke-width=".9"/><rect x="291" y="104" width="3" height="17" rx="1.5" fill="#840034"/><g data-bell transform="translate(301 112.5)"><path d="M-3.2 1.8h6.4c-.9-.8-1.3-1.6-1.3-3.4a1.9 1.9 0 0 0-3.8 0c0 1.8-.4 2.6-1.3 3.4zM-.8 2.7a.8.8 0 0 0 1.6 0" fill="#840034"/></g><text x="307" y="111.6" fill="#840034" font-family="Arial,sans-serif" font-size="6.2" font-weight="700">Registration day</text><text x="307" y="118" fill="#5d5458" font-family="Arial,sans-serif" font-size="4.4">Course requests are open</text>';
  note.setAttribute('opacity', '0'); screen.appendChild(note);
  const bell = note.querySelector('[data-bell]');
  const badge = document.createElementNS(ns, 'g');
  badge.innerHTML = '<rect x="356" y="91.2" width="30" height="7.6" rx="3.8" fill="#840034"/><text x="371" y="96.9" text-anchor="middle" fill="#fff" font-family="Arial,sans-serif" font-size="5" font-weight="700">0 new</text>';
  badge.setAttribute('opacity', '0'); screen.appendChild(badge);
  const badgeText = badge.querySelector('text');
  const cards = CARDS.map(c => {
    const g = document.createElementNS(ns, 'g');
    g.innerHTML = `<g transform="translate(${-CARD_W / 2} ${-CARD_H / 2})"><rect width="${CARD_W}" height="${CARD_H}" rx="2" fill="#fff" stroke="#840034" stroke-width=".8"/><path d="M3.5 5l2.4-1.5 2.4 1.5-2.4 1.5z" fill="#840034"/><text x="10.5" y="6.3" fill="#5c2739" font-family="Arial,sans-serif" font-size="4.3" font-weight="700">${c.word}</text><path d="M10.5 9.4h28m-28 2.4h18" stroke="#ccd0d7" stroke-width="1"/></g>`;
    g.setAttribute('opacity', '0'); refs.cards.appendChild(g); return g;
  });
  const reduce = window.matchMedia('(prefers-reduced-motion: reduce)');
  const toggle = scene.closest('.cl-brand-motion')?.querySelector('[data-motion-toggle]');
  let elapsed = 0, last = null, raf = null, paused = false;
  function paint(seconds) {
    const t = wrap(seconds), attrs = frameAttributes(t);
    for (const [part, values] of Object.entries(attrs)) for (const [key, value] of Object.entries(values)) refs[part].setAttribute(key, String(value));
    const p = poseAt(t), s = t - T.notify, shown = p.notify * pop(s);
    note.setAttribute('opacity', String(clamp(p.notify * clamp(s * 6))));
    note.setAttribute('transform', `translate(0 ${(-9 * (1 - shown)).toFixed(3)})`);
    bell.setAttribute('transform', `translate(301 112.5) rotate(${(s > 0 ? 22 * Math.exp(-3.5 * s) * Math.sin(18 * s) : 0).toFixed(2)} 0 -3)`);
    let live = 0;
    cards.forEach((g, i) => {
      const st = cardState(CARDS[i], t);
      if (!st) { g.setAttribute('opacity', '0'); return; }
      if (t <= CARDS[i].leave) live++;
      g.setAttribute('transform', `translate(${st.x.toFixed(2)} ${st.y.toFixed(2)}) rotate(${st.a.toFixed(2)}) scale(${st.s.toFixed(3)})`);
      g.setAttribute('opacity', String(st.o.toFixed(3)));
    });
    badge.setAttribute('opacity', String(clamp(live * 2) * (1 - p.success)));
    badgeText.textContent = `${live * 7} new`;
  }
  scene.__paint = paint;
  function label() { if (!toggle) return; toggle.hidden = reduce.matches; toggle.textContent = paused ? 'Play animation' : 'Pause animation'; toggle.setAttribute('aria-pressed', String(paused)); }
  function stop() { if (raf !== null) cancelAnimationFrame(raf); raf = null; last = null; }
  function tick(now) { if (last !== null) elapsed += Math.min(0.1, (now - last) / 1000); last = now; paint(elapsed); raf = requestAnimationFrame(tick); }
  function run() { stop(); label(); if (reduce.matches) { paint(0); return; } if (!paused && !document.hidden) raf = requestAnimationFrame(tick); }
  if (toggle) toggle.addEventListener('click', () => { paused = !paused; run(); });
  reduce.addEventListener('change', run); document.addEventListener('visibilitychange', run);
  paint(0);
  const atlas = scene.querySelector('[data-motion-atlas]');
  if (atlas) { const image = new Image(); image.src = atlas.getAttribute('href'); image.decode().then(run).catch(run); } else run();
}
if (typeof document !== 'undefined') document.querySelectorAll('[data-brand-motion]').forEach(setup);
