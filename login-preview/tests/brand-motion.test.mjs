import test from 'node:test';
import assert from 'node:assert/strict';
import {poseAt,elbowFor,capGrip,ARM,CAP_REST_SIZE,CAP_WORN_SIZE,DURATION} from '../public/static/login_page/capsis_identity/motion/brand_motion.js';
const distance=(a,b)=>Math.hypot(a[0]-b[0],a[1]-b[1]);

test('the cap returns to its exact hanging position before a seamless loop',()=>{
 const first=poseAt(0),last=poseAt(14.1);
 assert.deepEqual(last.cap,first.cap);assert.equal(last.angle,first.angle);
 assert.deepEqual(last.hand,first.hand);assert.equal(first.initial,1);assert.equal(last.success,1);
 assert.deepEqual(poseAt(DURATION),first);
});
test('both arms retain fixed bone lengths and change bend only at full extension',()=>{
 for(let t=0;t<DURATION;t+=.01){
  const p=poseAt(t),e=elbowFor(p.hand,p.shoulder,ARM.upper,ARM.lower,p.bend),reach=distance(p.hand,p.shoulder);
  assert.ok(Math.abs(distance(e,p.shoulder)-ARM.upper)<.001,`upper arm stretched at ${t}`);
  assert.ok(Math.abs(distance(e,p.hand)-ARM.lower)<.001,`forearm stretched at ${t}`);
  const flex=180-Math.acos(Math.max(-1,Math.min(1,(ARM.upper**2+ARM.lower**2-reach**2)/(2*ARM.upper*ARM.lower))))*180/Math.PI;
  assert.ok(flex>=-.001 && flex<=135,`elbow outside anatomical limits at ${t}: ${flex}`);
  const cross=(e[0]-p.shoulder[0])*(p.hand[1]-e[1])-(e[1]-p.shoulder[1])*(p.hand[0]-e[0]);
  assert.ok(cross*p.bend<.001,`elbow inverted at ${t}`);
  const next=poseAt(t+.01);if(next.bend!==p.bend)assert.ok(Math.abs(reach-ARM.upper-ARM.lower)<.001,`elbow side changed while bent at ${t}`);
  const re=elbowFor(p.rightHand,p.rightShoulder,50,80);assert.ok(Math.abs(distance(re,p.rightShoulder)-50)<.001);assert.ok(Math.abs(distance(re,p.rightHand)-80)<.001);
  assert.equal(p.down,0);assert.deepEqual(p.rightHand,[305,161]);
 }
});
test('joints and cap remain continuous through all motion boundaries',()=>{
 for(let t=0;t<DURATION;t+=.005){
  const a=poseAt(t),b=poseAt(t+.005);
  assert.ok(distance(a.cap,b.cap)<4,`cap jump at ${t}`);
  assert.ok(distance(a.hand,b.hand)<4,`hand jump at ${t}`);
  assert.ok(distance(elbowFor(a.hand,a.shoulder,ARM.upper,ARM.lower,a.bend),elbowFor(b.hand,b.shoulder,ARM.upper,ARM.lower,b.bend))<2.5,`elbow jump at ${t}`);
 }
});
test('fingers contact the same part of the cap throughout pickup and replacement',()=>{
 for(const t of [3.9,4.8,6,10.27,11.4,12.2]){
  const p=poseAt(t);assert.ok(p.attached,`not attached at ${t}`);
  assert.ok(distance(p.hand,capGrip(p.cap,p.angle,p.facing,p.size))<.001);
 }
 assert.deepEqual(poseAt(3.4).cap,poseAt(0).cap);
});
test('a smaller cap hangs on C and its worn band meets the forehead',()=>{
 assert.equal(CAP_REST_SIZE,.62);assert.equal(CAP_WORN_SIZE,1);
 const band=(p,x0,y0)=>{let r=p.angle*Math.PI/180,x=-x0*p.facing*p.size*1.16,y=y0*p.size*.94;return [p.cap[0]+x*Math.cos(r)-y*Math.sin(r),p.cap[1]+x*Math.sin(r)+y*Math.cos(r)];};
 assert.ok(distance(band(poseAt(0),33,14),[161,299.4])<1);
 assert.ok(distance(band(poseAt(8),32.8,13.6),[158,76.8])<1);
});
test('the screen organizes requests then shows success without three states overlapping',()=>{
 assert.equal(poseAt(8).organized,1);assert.equal(poseAt(8).success,0);
 assert.equal(poseAt(12).success,1);assert.equal(poseAt(12).initial,0);
 for(let t=0;t<DURATION;t+=.01){let p=poseAt(t);assert.ok(Math.abs(p.initial+p.organized+p.success-1)<.0001);assert.ok([p.initial,p.organized,p.success].filter(x=>x>.001).length<=2);}
});

import {readFileSync} from 'node:fs';
test('sleeve interiors have a stable solid fill at every angle',()=>{
 const svg=readFileSync(new URL('../public/static/login_page/capsis_identity/motion/scene.svg',import.meta.url),'utf8');
 for(const part of ['sleeve-inner','far-sleeve-inner']){const tag=svg.match(new RegExp('<path[^>]*data-motion-'+part+'=""[^>]*>'))?.[0];assert.ok(tag);assert.ok(tag.includes('stroke="#f8f1e9"'));assert.ok(!tag.includes('url('));}
});
