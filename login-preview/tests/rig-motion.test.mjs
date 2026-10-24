import test from 'node:test';
import assert from 'node:assert/strict';
import {Vector3} from 'three';
import {motionAt,solveArm,HIP,LIMBS,C_SUPPORT,REST_CAP,REST_CAP_Q,CAP_WRIST,DURATION} from '../animation-src/rig-motion.mjs';
const nearPole=new Vector3(-1,-.4,.1),farPole=new Vector3(1,-.4,.1);
test('both 3D arm chains retain bone lengths and stay within joint limits',()=>{
 for(let t=0;t<DURATION;t+=.01){const p=motionAt(t);for(const [s,w,pole]of[[p.shoulder,p.wrist,nearPole],[p.rightShoulder,p.rightWrist,farPole]]){const a=solveArm(s,w,pole);assert.ok(a.reach<LIMBS.upper+LIMBS.forearm,`unreachable at ${t}`);assert.ok(a.flexion<135,`overfold at ${t}`);assert.ok(Math.abs(a.elbow.distanceTo(s)-LIMBS.upper)<1e-6);assert.ok(Math.abs(a.elbow.distanceTo(w)-LIMBS.forearm)<1e-6);}}
});
test('cap and hand move continuously with bounded elbow speed',()=>{
 for(let t=0;t<DURATION;t+=.005){const p=motionAt(t),n=motionAt(t+.005),a=solveArm(p.shoulder,p.wrist,nearPole),b=solveArm(n.shoulder,n.wrist,nearPole);assert.ok(p.cap.distanceTo(n.cap)<.02,`cap jump ${t}`);assert.ok(p.wrist.distanceTo(n.wrist)<.02,`wrist jump ${t}`);assert.ok(a.elbow.distanceTo(b.elbow)<.017,`elbow jump ${t}`);assert.ok(p.capQ.angleTo(n.capQ)<.035,`rotation jump ${t}`);}
});
test('the cap is supported by C, hand, or head and returns to the same contact',()=>{
 const first=motionAt(0),end=motionAt(17.9);assert.deepEqual(end.cap.toArray(),first.cap.toArray());assert.deepEqual(end.capQ.toArray(),first.capQ.toArray());assert.deepEqual(motionAt(DURATION).cap.toArray(),first.cap.toArray());
 const band=new Vector3(.275,0,0).applyQuaternion(REST_CAP_Q).add(REST_CAP);assert.ok(band.distanceTo(C_SUPPORT)<1e-8);
 for(const t of[5,6,7.5,13.3,14,15.8]){const p=motionAt(t);assert.ok(p.held);assert.ok(CAP_WRIST.clone().applyQuaternion(p.capQ).add(p.cap).distanceTo(p.wrist)<1e-6);}
 for(const t of[8,10,12]){const p=motionAt(t);const seat=new Vector3(0,1.38,.015).applyQuaternion(p.torso).add(HIP);assert.equal(p.capSupport,'head');assert.ok(seat.distanceTo(p.cap)<1e-8);}
});
test('the forearm stays outside the head and wrist bends remain bounded during grasp',()=>{
 for(let t=0;t<DURATION;t+=.02){const p=motionAt(t),a=solveArm(p.shoulder,p.wrist,nearPole),head=new Vector3(0,1.15,0).applyQuaternion(p.torso).add(HIP);for(let j=0;j<=12;j++){const v=a.elbow.clone().lerp(p.wrist,j/12).sub(head).applyQuaternion(p.torso.clone().invert());const d=Math.sqrt((v.x/.265)**2+(v.y/.335)**2+(v.z/.235)**2);assert.ok(d>1.25,`forearm entered head at ${t}`);}if(p.held){const fingerDirection=new Vector3(1,0,0).applyQuaternion(p.capQ),fore=p.wrist.clone().sub(a.elbow).normalize();assert.ok(fingerDirection.angleTo(fore)<75*Math.PI/180,`wrist overfold at ${t}`);}}
});
test('the keyboard hand stays above its support while the hips remain anchored',()=>{
 const fixed=motionAt(0).rightWrist.toArray();assert.deepEqual(HIP.toArray(),[-.55,1.55,0]);for(let t=0;t<DURATION;t+=.02){const p=motionAt(t);assert.deepEqual(p.rightWrist.toArray(),fixed);const a=solveArm(p.rightShoulder,p.rightWrist,farPole);assert.ok(Math.min(p.rightShoulder.y,p.rightWrist.y,a.elbow.y)>1.82);}
});
test('worried expression resolves into satisfaction and fitted hair changes smoothly',()=>{
 assert.ok(motionAt(2.5).worry>.9);assert.ok(motionAt(10.5).satisfied>.9);assert.equal(motionAt(10.5).worry,0);assert.equal(motionAt(10.5).success,1);assert.equal(motionAt(0).fitted,0);assert.equal(motionAt(10).fitted,1);for(let t=0;t<DURATION;t+=.01){const a=motionAt(t),b=motionAt(t+.01);assert.ok(Math.abs(a.fitted-b.fitted)<.06);}
});
