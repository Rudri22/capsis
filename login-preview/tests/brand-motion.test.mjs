import test from 'node:test';
import assert from 'node:assert/strict';
import {poseAt,elbowFor,capGrip,DURATION} from '../public/static/login_page/capsis_identity/motion/brand_motion.js';

const distance=(a,b)=>Math.hypot(a[0]-b[0],a[1]-b[1]);
test('the one cap returns to its exact leaning position while the final screen changes',()=>{
 const first=poseAt(0),last=poseAt(12.2);
 assert.deepEqual(last.cap,first.cap);assert.equal(last.angle,first.angle);
 assert.deepEqual(last.hand,first.hand);assert.equal(first.initial,1);assert.equal(last.success,1);
 assert.deepEqual(poseAt(DURATION).cap,first.cap);
});
test('cap and wrist move continuously through pickup, wearing and replacement',()=>{
 assert.ok(Math.abs(poseAt(6).cap[1]-64)<1);assert.ok(poseAt(4.4).cap[1]>60);
 for(let t=0;t<DURATION;t+=0.01){
  const a=poseAt(t),b=poseAt(t+0.01);
  assert.ok(distance(a.cap,b.cap)<8,`cap jump at ${t}`);
  assert.ok(distance(a.hand,b.hand)<12,`wrist jump at ${t}`);
  assert.ok(elbowFor(a.hand,a.shoulder,60,80,a.bend).every(Number.isFinite));
 }
});
test('the computer organizes requests before the final success message',()=>{
 assert.equal(poseAt(7.5).organized,1);assert.equal(poseAt(7.5).success,0);
 assert.equal(poseAt(10.5).success,1);assert.equal(poseAt(10.5).initial,0);
 assert.equal(poseAt(0).success,0);
});


test('fingers meet the brim before pickup and stay on the same contact point',()=>{
 for(const t of [3.8,4.5,5.2,9.3,9.8,10.6]){
  const p=poseAt(t);assert.ok(p.attached);assert.ok(distance(p.hand,capGrip(p.cap,p.angle,p.facing,p.hold))<0.001);
 }
 const reaching=poseAt(3.4),contact=poseAt(3.8);
 assert.deepEqual(reaching.cap,poseAt(0).cap);assert.deepEqual(contact.cap,poseAt(0).cap);
 assert.ok(poseAt(4.5).cap[1]<contact.cap[1]);
});


test('the cap band contacts the C and fits the forehead when worn',()=>{
 function band(p,x0=32.8,y0=13.6){const r=p.angle*Math.PI/180,size=1+.24*p.hold,x=x0*p.facing*size,y=y0*size;return [p.cap[0]+x*Math.cos(r)-y*Math.sin(r),p.cap[1]+x*Math.sin(r)+y*Math.cos(r)];}
 assert.ok(distance(band(poseAt(0),28,8),[167,305])<1);
 assert.ok(distance(band(poseAt(6.8)),[156.6,83.7])<1);
});


test('joint motion remains bounded through the entire loop',()=>{
 for(let t=0;t<13;t+=.01){
  const a=poseAt(t),b=poseAt(t+.01),reach=distance(a.hand,a.shoulder);
  assert.ok(reach<142 && reach>18,`unreachable wrist at ${t}`);
  assert.ok(distance(elbowFor(a.hand,a.shoulder,60,80,a.bend),elbowFor(b.hand,b.shoulder,60,80,b.bend))<10,`elbow jump at ${t}`);
 }
});
