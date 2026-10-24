import test from 'node:test';
import assert from 'node:assert/strict';
import {poseAt,elbowFor,DURATION} from '../public/static/login_page/capsis_identity/motion/brand_motion.js';

const distance=(a,b)=>Math.hypot(a[0]-b[0],a[1]-b[1]);
test('the one cap returns to its exact leaning position while the final screen changes',()=>{
 const first=poseAt(0),last=poseAt(11.2);
 assert.deepEqual(last.cap,first.cap);assert.equal(last.angle,first.angle);
 assert.deepEqual(last.hand,first.hand);assert.equal(first.initial,1);assert.equal(last.success,1);
 assert.deepEqual(poseAt(DURATION).cap,first.cap);
});
test('cap and wrist move continuously through pickup, wearing and replacement',()=>{
 assert.ok(poseAt(6).cap[1]<60);assert.ok(poseAt(4.4).cap[1]>60);
 for(let t=0;t<DURATION;t+=0.01){
  const a=poseAt(t),b=poseAt(t+0.01);
  assert.ok(distance(a.cap,b.cap)<8,`cap jump at ${t}`);
  assert.ok(distance(a.hand,b.hand)<12,`wrist jump at ${t}`);
  assert.ok(elbowFor(a.hand).every(Number.isFinite));
 }
});
test('the computer organizes requests before the final success message',()=>{
 assert.equal(poseAt(7.5).organized,1);assert.equal(poseAt(7.5).success,0);
 assert.equal(poseAt(10.5).success,1);assert.equal(poseAt(10.5).initial,0);
 assert.equal(poseAt(0).success,0);
});
