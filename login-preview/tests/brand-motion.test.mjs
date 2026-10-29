import test from 'node:test';
import assert from 'node:assert/strict';
import { readFileSync } from 'node:fs';
import { poseAt, elbowFor, frameAttributes, swivelAt, capPoint, headCap, torsoPoint, requestCards, ARM, FAR_ARM, RIG, T,
  CAP_REST_SIZE, CAP_WORN_SIZE, CARD_COUNT, DURATION, SEAT_RAISE } from '../public/static/login_page/capsis_identity/motion/brand_motion.js';

const distance = (a, b) => Math.hypot(a[0] - b[0], a[1] - b[1]);
const STEP = 0.005;

test('the loop is seamless: the last frame flows into the first', () => {
  assert.deepEqual(poseAt(DURATION), poseAt(0));
  const end = poseAt(DURATION - 1e-4), start = poseAt(0);
  assert.ok(distance(end.hand, start.hand) < 0.05);
  assert.ok(distance(end.cap.pos, start.cap.pos) < 0.05);
  assert.ok(Math.abs(end.body.lean - start.body.lean) < 0.05);
  assert.equal(start.initial, 1);
  assert.deepEqual(start.cap.pos, RIG.CAP_ON_C.pos);
});

test('the near arm keeps fixed bone lengths in 3D and stays within human elbow range', () => {
  for (let t = 0; t < DURATION; t += 0.01) {
    const p = poseAt(t), reach = distance(p.hand, p.shoulder);
    assert.ok(reach >= Math.abs(ARM.upper - ARM.lower) && reach <= ARM.upper + ARM.lower + 1e-6, `unreachable at ${t}`);
    const e = elbowFor(p.hand, p.shoulder, ARM.upper, ARM.lower, p.bend);
    // the projected elbow plus the depth from the swivel gives the true 3D bone lengths
    const a = (ARM.upper ** 2 - ARM.lower ** 2 + reach ** 2) / (2 * reach), h = Math.sqrt(ARM.upper ** 2 - a * a), depth = h * Math.sin(p.swivel);
    assert.ok(Math.abs(Math.hypot(distance(e, p.shoulder), depth) - ARM.upper) < 1e-6, `upper arm stretched at ${t}`);
    assert.ok(Math.abs(Math.hypot(distance(e, p.hand), depth) - ARM.lower) < 1e-6, `forearm stretched at ${t}`);
    const flex = 180 - Math.acos((ARM.upper ** 2 + ARM.lower ** 2 - reach ** 2) / (2 * ARM.upper * ARM.lower)) * 180 / Math.PI;
    assert.ok(flex >= 0 && flex <= 145, `elbow outside anatomical range at ${t}: ${flex}`);
    assert.ok(Math.abs(p.bend - Math.cos(swivelAt(t))) < 1e-12);
  }
});

test('the elbow turns over only when the arm is nearly straight', () => {
  for (let t = 0; t < DURATION; t += 1 / 240) {
    const a = poseAt(t), b = poseAt(t + 1 / 240);
    if ((a.swivel - Math.PI / 2) * (b.swivel - Math.PI / 2) < 0) assert.ok(distance(a.hand, a.shoulder) > 110, `elbow turned while folded at ${t}`);
  }
});

test('the far arm stays on the keyboard with fixed bones', () => {
  for (let t = 0; t < DURATION; t += 0.01) {
    const p = poseAt(t), e = elbowFor(p.rightHand, p.rightShoulder, FAR_ARM.upper, FAR_ARM.lower);
    assert.ok(Math.abs(distance(e, p.rightShoulder) - FAR_ARM.upper) < 1e-6);
    assert.ok(Math.abs(distance(e, p.rightHand) - FAR_ARM.lower) < 1e-6);
    assert.ok(distance(p.rightHand, RIG.KEYS) < 5, `far hand left the keyboard at ${t}`);
  }
});

test('the body is one connected piece: shoulders and the worn cap ride on the torso', () => {
  for (let t = 0; t < DURATION; t += 0.05) {
    const p = poseAt(t);
    assert.deepEqual(p.shoulder, torsoPoint(p.torso, RIG.SHOULDER_L));
    assert.deepEqual(p.rightShoulder, torsoPoint(p.torso, RIG.SHOULDER_R));
    assert.ok(Math.abs(p.body.lean) < 6, `leaning too far at ${t}`);
    if (p.onHead && !p.attached) assert.ok(distance(p.cap.pos, headCap(p.torso).pos) < 1e-9, `cap slid on the head at ${t}`);
  }
  assert.ok(SEAT_RAISE > 0);
  assert.ok(poseAt(0).shoulder[1] < 125, 'the torso sits on the seat, not down among the legs');
});

test('nothing jumps between frames', () => {
  for (let t = 0; t < DURATION; t += STEP) {
    const a = poseAt(t), b = poseAt(t + STEP);
    assert.ok(distance(a.hand, b.hand) < 3, `hand jump at ${t}`);
    assert.ok(distance(a.cap.pos, b.cap.pos) < 3, `cap jump at ${t}`);
    assert.ok(Math.abs(a.cap.angle - b.cap.angle) < 1.5, `cap snap at ${t}`);
    assert.ok(Math.abs(a.cap.size - b.cap.size) < 0.005, `cap resize jump at ${t}`);
    assert.ok(distance(a.shoulder, b.shoulder) < 0.5, `shoulder jump at ${t}`);
    const ea = elbowFor(a.hand, a.shoulder, ARM.upper, ARM.lower, a.bend), eb = elbowFor(b.hand, b.shoulder, ARM.upper, ARM.lower, b.bend);
    assert.ok(distance(ea, eb) < 4, `elbow jump at ${t}`);
  }
});

test('the fingers hold the same point of the cap whenever it is carried', () => {
  let carried = 0;
  for (let t = 0; t < DURATION; t += 0.01) {
    const p = poseAt(t);
    if (p.attached) { carried++; assert.ok(distance(p.hand, p.cap.pos) < 1e-9, `fingers slipped at ${t}`); }
    if (p.grasp > 0.5) assert.ok(distance(p.hand, p.cap.pos) < 0.5, `gripping thin air at ${t}`);
  }
  assert.ok(carried > 300);
  for (const t of [T.lift[0] + 0.5, T.place[0] + 0.2, T.unseat[0] + 0.1, T.carryBack[0] + 0.7]) assert.ok(poseAt(t).attached, `not holding at ${t}`);
});

test('the cap fits the C at rest and the head when worn, facing the same way', () => {
  assert.ok(CAP_REST_SIZE < CAP_WORN_SIZE);
  const onC = poseAt(0).cap, band = capPoint(onC, [1288, 810]);
  assert.ok(distance(band, [127, 314]) < 0.01, 'band wraps the top of the C');
  const worn = poseAt(11).cap;
  assert.equal(worn.yaw, onC.yaw, 'never turned over in the hand');
  assert.ok(Math.abs(worn.size - CAP_WORN_SIZE) < 1e-9);
  const wornBand = capPoint({ ...RIG.CAP_WORN }, [1288, 810]);
  assert.ok(distance(wornBand, [161, 73]) < 0.01, 'band sits above the ear and the hairline');
});

test('the story plays in order: notification, flood, cap, resolved', () => {
  assert.equal(poseAt(T.notify - 0.1).notify, 0);
  assert.equal(poseAt(T.notify + 1).notify, 1);
  const during = requestCards(T.floodEnd + 0.1).filter(c => c.state).length;
  assert.equal(CARD_COUNT, 18); assert.equal(during, CARD_COUNT);
  for (const c of requestCards(0)) { assert.ok(c.birth > T.notify && c.leave > T.place[1], 'cards arrive after the notification and leave after the cap is on'); }
  assert.equal(requestCards(T.success + 0.2).filter(c => c.state).length, 0);
  assert.equal(poseAt(T.success + 1).success, 1);
  for (let t = 0; t < DURATION; t += 0.01) {
    const p = poseAt(t);
    assert.ok(Math.abs(p.initial + p.organized + p.success - 1) < 1e-4);
    assert.ok([p.initial, p.organized, p.success].filter(x => x > 0.001).length <= 2);
    assert.ok(!(p.worry > 0.01 && p.onHead), 'stress marks never overlap the worn cap');
  }
});

test('every frame produces drawable attributes', () => {
  for (let t = 0; t < DURATION; t += 0.25) for (const [part, values] of Object.entries(frameAttributes(t)))
    for (const [key, value] of Object.entries(values)) assert.ok(!String(value).includes('NaN'), `${part}.${key} NaN at ${t}`);
});

test('sleeve interiors have a stable solid fill at every angle', () => {
  const svg = readFileSync(new URL('../public/static/login_page/capsis_identity/motion/scene.svg', import.meta.url), 'utf8');
  for (const part of ['sleeve-inner', 'far-sleeve-inner']) { const tag = svg.match(new RegExp('<path[^>]*data-motion-' + part + '=""[^>]*>'))?.[0]; assert.ok(tag); assert.ok(tag.includes('stroke="#f8f1e9"')); assert.ok(!tag.includes('url(')); }
});
