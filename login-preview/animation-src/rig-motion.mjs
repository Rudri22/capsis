import {Vector3,Quaternion,Euler} from 'three';
export const DURATION=18;
export const LIMBS={upper:.555,forearm:.54};
const v=a=>new Vector3(...a),q=(x,y,z)=>new Quaternion().setFromEuler(new Euler(x,y,z));
const clamp=x=>Math.max(0,Math.min(1,x));
export const smooth=x=>{x=clamp(x);return x*x*x*(10+x*(-15+6*x));};
const phase=(t,a,b)=>smooth((t-a)/(b-a));
const lerp=(a,b,p)=>a.clone().lerp(b,p);
export const HIP=v([-.55,1.55,0]),BASE=q(0,.9,0),LEAN=q(.65,0,.4);
export const CAP_CONTACT=v([-.27,.055,.055]);
export const CAP_WRIST=v([-.43,.025,.055]);
export const REST_CAP_Q=q(.6,-Math.PI/2,0);
export const C_SUPPORT=v([.5-1.06*Math.cos(.38),.645,1.35+1.06*Math.sin(.38)]);
export const REST_CAP=C_SUPPORT.clone().sub(v([.275,0,0]).applyQuaternion(REST_CAP_Q));
export const REST_WRIST=v([-.44,.17,.19]).applyQuaternion(BASE).add(HIP);
export const RIGHT_WRIST=v([.12,1.92,.55]);
const point=(local,torso)=>v(local).applyQuaternion(torso).add(HIP);
export function torsoAt(amount){return new Quaternion().identity().slerp(LEAN,amount).multiply(BASE);}
function headCap(torso){return {position:point([0,1.38,.015],torso),quaternion:torso.clone()};}
const shoulder=torso=>point([-.36,.68,0],torso);
const capWrist=(c,cq)=>CAP_WRIST.clone().applyQuaternion(cq).add(c);
function carry(p){
 const torso=torsoAt(1-smooth(p)),s=shoulder(torso),endTorso=torsoAt(0),endCap=headCap(endTorso);
 const a=capWrist(REST_CAP,REST_CAP_Q).sub(shoulder(torsoAt(1)));
 const b=capWrist(endCap.position,endCap.quaternion).sub(shoulder(endTorso));
 const dir=a.clone().normalize().lerp(b.clone().normalize(),smooth(p)).normalize();
 const radius=a.length()+(b.length()-a.length())*smooth(p),wrist=s.clone().addScaledVector(dir,radius);
 const cq=REST_CAP_Q.clone().slerp(endCap.quaternion,smooth(p));
 return {torso,wrist,cap:wrist.clone().sub(CAP_WRIST.clone().applyQuaternion(cq)),capQ:cq};
}
function relaxHand(worn,p){const s=shoulder(torsoAt(0)),a=worn.clone().sub(s),b=REST_WRIST.clone().sub(s),dir=a.clone().normalize().lerp(b.clone().normalize(),p).add(new Vector3(-.9*Math.sin(Math.PI*p),0,.25*Math.sin(Math.PI*p))).normalize();return s.addScaledVector(dir,a.length()+(b.length()-a.length())*p);}
export function motionAt(seconds){
 const t=((seconds%DURATION)+DURATION)%DURATION;
 let torso=torsoAt(0),cap=REST_CAP.clone(),capQ=REST_CAP_Q.clone(),wrist=REST_WRIST.clone(),grip=0,held=false,capSupport='C';
 const restingWrist=capWrist(REST_CAP,REST_CAP_Q);
 if(t>=3&&t<4.8){const p=phase(t,3,4.8);torso=torsoAt(p);wrist=lerp(REST_WRIST,restingWrist,p);grip=phase(t,4.5,4.8);}
 if(t>=4.8&&t<5.3){torso=torsoAt(1);wrist=restingWrist.clone();grip=1;held=true;}
 if(t>=5.3&&t<7.8){const pose=carry((t-5.3)/2.5);({torso,wrist,cap,capQ}=pose);grip=1;held=true;capSupport='hand';}
 if(t>=7.8&&t<13.4){const hc=headCap(torso);cap=hc.position;capQ=hc.quaternion;capSupport='head';const worn=capWrist(cap,capQ);
  if(t<9.3){wrist=relaxHand(worn,phase(t,7.8,9.3));grip=1-phase(t,7.8,8.3);}
  if(t>=12.1){wrist=relaxHand(worn,1-phase(t,12.1,13.2));grip=phase(t,12.9,13.2);held=t>=13.2;}
 }
 if(t>=13.4&&t<15.9){const pose=carry(1-(t-13.4)/2.5);({torso,wrist,cap,capQ}=pose);grip=1;held=true;capSupport='hand';}
 if(t>=15.9&&t<16.3){torso=torsoAt(1);wrist=restingWrist.clone();grip=1-phase(t,15.9,16.3);capSupport='C';}
 if(t>=16.3&&t<17.5){const p=phase(t,16.3,17.5);torso=torsoAt(1-p);wrist=lerp(restingWrist,REST_WRIST,p);}
 const worry=phase(t,1.2,2.2)*(1-phase(t,8.1,9.2));
 const satisfied=phase(t,8.4,9.4)*(1-phase(t,17.35,18));
 return {t,torso,cap,capQ,wrist,grip,held,capSupport,worry,satisfied,organized:phase(t,8.1,9.4),success:phase(t,9.4,10)*(1-phase(t,17.6,18)),fitted:phase(t,7.35,7.8)*(1-phase(t,13.4,13.85)),shoulder:shoulder(torso),rightShoulder:point([.36,.68,0],torso),rightWrist:RIGHT_WRIST.clone()};
}
export function solveArm(s,w,pole,upper=LIMBS.upper,lower=LIMBS.forearm){
 const delta=w.clone().sub(s),distance=delta.length(),u=delta.clone().normalize();
 const d=Math.min(upper+lower-.00001,Math.max(Math.abs(upper-lower)+.00001,distance));
 const a=(upper*upper-lower*lower+d*d)/(2*d),h=Math.sqrt(Math.max(0,upper*upper-a*a));
 let n=pole.clone().sub(u.clone().multiplyScalar(pole.dot(u)));if(n.length()<.001)n=new Vector3(0,0,1).cross(u);n.normalize();
 const elbow=s.clone().addScaledVector(u,a).addScaledVector(n,h);
 return {elbow,reach:distance,flexion:180-Math.acos(Math.max(-1,Math.min(1,(upper*upper+lower*lower-d*d)/(2*upper*lower))))*180/Math.PI};
}
