// One-piece upper body; constrained arms; articulated fingers and a fitted cap.
export const DURATION=15;
const clamp=x=>Math.max(0,Math.min(1,x));
const smooth=x=>{x=clamp(x);return x*x*x*(10+x*(-15+6*x));};
const between=(t,a,b)=>smooth((t-a)/(b-a));
const mix=(a,b,p)=>a+(b-a)*p;
const point=(a,b,p)=>[mix(a[0],b[0],p),mix(a[1],b[1],p)];
const CAP=[136,302],HEAD=[196,64],REST=[190,204],SHOULDER=[147,136];
export const CAP_REST_SIZE=.62,CAP_WORN_SIZE=1;
export function capGrip(cap,angle,facing=1,size=CAP_WORN_SIZE){const a=angle*Math.PI/180,x=20*size*facing*1.16,y=-18*size*.94;return [cap[0]+x*Math.cos(a)-y*Math.sin(a),cap[1]+x*Math.sin(a)+y*Math.cos(a)];}
const CONTACT=capGrip(CAP,-25,-1,CAP_REST_SIZE);
// The two elbow solutions meet at the stationary pickup contact.
export const ARM=Object.freeze({upper:72,lower:Math.hypot(CONTACT[0]-147,CONTACT[1]-136)-72,palm:34});
const EXTEND=[147+ARM.upper+ARM.lower,136];
function bezier(a,b,c,d,u){const q=1-u;return [q*q*q*a[0]+3*q*q*u*b[0]+3*q*u*u*c[0]+u*u*u*d[0],q*q*q*a[1]+3*q*q*u*b[1]+3*q*u*u*c[1]+u*u*u*d[1]];}
function curve(p){if(p>=.85)return point([196,48],HEAD,between(p,.85,1));return bezier(CAP,[35,240],[45,20],[196,48],smooth(p/.85));}
function releasePath(start,p){if(p<.4)return bezier(start,[252,62],[EXTEND[0],102],EXTEND,smooth(p/.4));if(p<.5)return [...EXTEND];return bezier(EXTEND,[281,185],[231,210],REST,smooth((p-.5)/.5));}
export function poseAt(seconds){
 const t=((seconds%DURATION)+DURATION)%DURATION;
 let cap=[...CAP],angle=-25,facing=-1,size=CAP_REST_SIZE,hand=[...REST],grasp=0,attached=false,bend=1;
 const carry=p=>{cap=curve(p);angle=mix(-25,0,between(p,.08,.85));facing=mix(-1,1,between(p,.45,.75));size=mix(CAP_REST_SIZE,CAP_WORN_SIZE,smooth(p));hand=capGrip(cap,angle,facing,size);grasp=1;attached=true;bend=-1;};
 if(t>=2.7&&t<3.8){const p=between(t,2.7,3.8);hand=point(REST,CONTACT,p);grasp=between(t,3.5,3.8);}
 if(t>=3.8&&t<4.15){hand=[...CONTACT];grasp=1;attached=true;bend=t<3.98?1:-1;}
 if(t>=4.15&&t<6.1)carry(clamp((t-4.15)/1.95));
 if(t>=6.1&&t<10.3){cap=[...HEAD];angle=0;facing=1;size=CAP_WORN_SIZE;
  const worn=capGrip(cap,angle,facing,size);
  if(t<7.65){const p=clamp((t-6.1)/1.55);hand=releasePath(worn,p);bend=p<.45?-1:1;grasp=1-between(t,6.1,6.4);}
  if(t>=8.7){const p=1-clamp((t-8.7)/1.55);hand=releasePath(worn,p);bend=p<.45?-1:1;grasp=between(t,10,10.25);attached=t>=10.25;}
 }
 if(t>=10.3&&t<12.25)carry(1-clamp((t-10.3)/1.95));
 if(t>=12.25&&t<12.6){hand=[...CONTACT];grasp=1-between(t,12.25,12.6);bend=t<12.43?-1:1;}
 if(t>=12.6&&t<13.7)hand=point(CONTACT,REST,between(t,12.6,13.7));
 const organized=between(t,6.3,6.55)*(1-between(t,8.5,8.75)),success=between(t,8.5,8.75)*(1-between(t,14.7,15));
 return {t,cap,angle,facing,size,hand,grasp,attached,bend,shoulder:[...SHOULDER],rightShoulder:[215,140],rightHand:[305,161],lean:0,down:0,organized,success,initial:1-between(t,6.3,6.55)+between(t,14.7,15),worry:between(t,1.2,2.2)*(1-between(t,5,6.1))};
}
export function elbowFor(hand,shoulder=SHOULDER,upper=ARM.upper,lower=ARM.lower,bend=1){const dx=hand[0]-shoulder[0],dy=hand[1]-shoulder[1],actual=Math.hypot(dx,dy)||1,d=Math.max(Math.abs(lower-upper)+.001,Math.min(actual,upper+lower)),a=(upper*upper-lower*lower+d*d)/(2*d),h=Math.sqrt(Math.max(0,upper*upper-a*a)),ux=dx/actual,uy=dy/actual;return [shoulder[0]+a*ux-h*uy*bend,shoulder[1]+a*uy+h*ux*bend];}
export function partTransform(start,end,sourceStart,sourceEnd,width=1){const dx=end[0]-start[0],dy=end[1]-start[1],sx=sourceEnd[0]-sourceStart[0],sy=sourceEnd[1]-sourceStart[1],scale=Math.hypot(dx,dy)/Math.hypot(sx,sy),angle=Math.atan2(dy,dx)*180/Math.PI,sourceAngle=Math.atan2(sy,sx)*180/Math.PI;return `translate(${start[0]} ${start[1]}) rotate(${angle}) scale(${scale} ${scale*width}) rotate(${-sourceAngle}) translate(${-sourceStart[0]} ${-sourceStart[1]})`;}
const unit=(a,b)=>{const d=Math.hypot(b[0]-a[0],b[1]-a[1])||1;return [(b[0]-a[0])/d,(b[1]-a[1])/d];};
const offset=(p,n,d)=>[p[0]+n[0]*d,p[1]+n[1]*d];
const xy=p=>p.join(' ');
function wristAt(hand,elbow,length){return offset(hand,unit(elbow,hand),-length);}
export function sleevePath(s,e,w){const a=unit(s,e),b=unit(e,w);return `M${xy(s)}L${xy(offset(e,a,-12))}Q${xy(e)} ${xy(offset(e,b,12))}L${xy(w)}`;}
function folds(s,e,w,width=1){const a=unit(s,e),b=unit(e,w),n=[-a[1],a[0]],m=[-b[1],b[0]];return `M${xy(offset(offset(e,a,-8),n,8*width))}Q${xy(offset(e,a,-1))} ${xy(offset(offset(e,b,8),m,-7*width))}M${xy(offset(offset(w,b,-5),m,9*width))}Q${xy(offset(w,b,-8))} ${xy(offset(offset(w,b,-5),m,-9*width))}`;}
export function frameAttributes(seconds){
 const covered=between(poseAt(seconds).t,5.85,6.1)*(1-between(poseAt(seconds).t,10.3,10.55));
 const p=poseAt(seconds),e=elbowFor(p.hand,p.shoulder,ARM.upper,ARM.lower,p.bend),w=wristAt(p.hand,e,ARM.palm),re=elbowFor(p.rightHand,p.rightShoulder,50,80),rw=wristAt(p.rightHand,re,30),s=sleevePath(p.shoulder,e,w),f=sleevePath(p.rightShoulder,re,rw);
 const attrs={'cap-shadow':{opacity:covered*.18},cap:{transform:`translate(${p.cap[0]} ${p.cap[1]}) rotate(${p.angle}) scale(${-p.facing*p.size*1.16} ${p.size*.94})`},
 sleeve:{d:s},'sleeve-inner':{d:s},folds:{d:folds(p.shoulder,e,w)},'far-sleeve':{d:f},'far-sleeve-inner':{d:f},'far-folds':{d:folds(p.rightShoulder,re,rw,.9)},
 'hand-rest':{transform:partTransform(w,p.hand,[184,749],[424,792],1),opacity:1-between(p.grasp,.4,.6)},'hand-grip':{transform:partTransform(w,p.hand,[641,699],[805,768],1),opacity:between(p.grasp,.4,.6)},typing:{transform:partTransform(rw,p.rightHand,[1505,740],[1734,786],1.1)},'hair-clip':{d:`M0 0H150V${70*covered}L235 ${60*covered}L250 ${58*covered}V0H520V365H0Z`},
 stress:{opacity:p.worry},'screen-start':{opacity:p.initial},'screen-done':{opacity:p.organized},'screen-success':{opacity:p.success}};
 return attrs;
}
function setup(scene) {
  if(scene.dataset.motionReady) return;
  scene.dataset.motionReady='true';
  const get = part => scene.querySelector('[data-motion-'+part+']');
  const refs=Object.fromEntries([...Object.keys(frameAttributes(0)),'cards'].map(k=>[k,get(k)]));
  if(Object.values(refs).some(x=>!x)) return;
  const ns='http://www.w3.org/2000/svg';
  const cards=Array.from({length:8},(_,i)=>{
    const group=document.createElementNS(ns,'g');
    group.innerHTML='<rect width="107" height="33" rx="3" fill="#fff" stroke="#840034" stroke-width="1.5"/><path d="M7 11l5-3 5 3-5 3z" fill="#840034"/><text x="22" y="13" fill="#5c2739" font-family="Arial,sans-serif" font-size="7.8" font-weight="700">'+(i%3===0?'+1 seat requested':'Capacity request')+'</text><path d="M22 21h70m-70 5h48" stroke="#ccd0d7" stroke-width="2"/>';
    group.setAttribute('opacity','0');refs.cards.appendChild(group);return group;
  });
  const reduce=window.matchMedia('(prefers-reduced-motion: reduce)');
  const toggle=scene.closest('.cl-brand-motion').querySelector('[data-motion-toggle]');
  let elapsed=0,last=null,raf=null,paused=false;
  function paint(seconds) {
    const p=poseAt(seconds),attributes=frameAttributes(seconds);
    for(const [part,values] of Object.entries(attributes))for(const [key,value] of Object.entries(values))refs[part].setAttribute(key,String(value));
    cards.forEach((card,i)=>{
      const start=1.25+i*0.17,travel=between(p.t,start,start+0.7),collect=between(p.t,6.1+i*0.08,7.2+i*0.08);
      const x=mix(mix(357,347+(i%3)*24,travel),365,collect),y=mix(mix(93,8+(i*19)%132,travel),96,collect);
      const opacity=travel*(1-collect),scale=(0.4+travel*0.6)*(1-collect*0.65);
      card.setAttribute('transform',`translate(${x} ${y}) rotate(${mix((i%2?1:-1)*9,0,collect)}) scale(${scale})`);
      card.setAttribute('opacity',String(opacity));
    });
  }
  function label() {
    if(!toggle) return;
    toggle.hidden=reduce.matches;
    toggle.textContent=paused?'Play animation':'Pause animation';
    toggle.setAttribute('aria-pressed',String(paused));
  }
  function stop() { if(raf!==null)cancelAnimationFrame(raf);raf=null;last=null; }
  function tick(now) { if(last!==null)elapsed+=(now-last)/1000;last=now;paint(elapsed);raf=requestAnimationFrame(tick); }
  function run() { stop();label();if(reduce.matches){paint(0);return;}if(!paused&&!document.hidden)raf=requestAnimationFrame(tick); }
  if(toggle)toggle.addEventListener('click',()=>{paused=!paused;run();});
  reduce.addEventListener('change',run);document.addEventListener('visibilitychange',run);
  paint(0);
  const atlas=scene.querySelector('[data-motion-atlas]');
  if(atlas){const image=new Image();image.src=atlas.getAttribute('href');image.decode().then(run).catch(run);}else run();
}
if(typeof document!=='undefined') document.querySelectorAll('[data-brand-motion]').forEach(setup);
