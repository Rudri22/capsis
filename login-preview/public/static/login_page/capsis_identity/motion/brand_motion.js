// Continuous two-bone rig. Elbow sides change only at full extension.
export const DURATION = 15;
export const ARM = Object.freeze({upper:64,lower:88,palm:30});
const clamp=x=>Math.max(0,Math.min(1,x));
const smooth=x=>{x=clamp(x);return x*x*x*(10+x*(-15+6*x));};
const between=(t,a,b)=>smooth((t-a)/(b-a));
const mix=(a,b,p)=>a+(b-a)*p;
const point=(a,b,p)=>[mix(a[0],b[0],p),mix(a[1],b[1],p)];
const REST=[190,204],CAP=[126,308],HEAD=[194,64],WAIST=[175,190];
export const CAP_SIZE=1.14;
const EXTEND=[299,136];
const PICKUP_LEAN=-26.005949548316273;
function rotated(p,angle){const r=angle*Math.PI/180,x=p[0]-WAIST[0],y=p[1]-WAIST[1];return [WAIST[0]+x*Math.cos(r)-y*Math.sin(r),WAIST[1]+x*Math.sin(r)+y*Math.cos(r)];}
function bezier(a,b,c,d,u){const q=1-u;return [q*q*q*a[0]+3*q*q*u*b[0]+3*q*u*u*c[0]+u*u*u*d[0],q*q*q*a[1]+3*q*q*u*b[1]+3*q*u*u*c[1]+u*u*u*d[1]];}
function curve(p){if(p>=.85)return point([194,50],HEAD,between(p,.85,1));return bezier(CAP,[40,250],[40,20],[194,50],smooth(p/.85));}
// One fixed grip on the crown: no wrist jumping between opposite sides of the hat.
export function capGrip(cap,angle,facing=1){const a=angle*Math.PI/180,x=-20*CAP_SIZE*facing,y=-18*CAP_SIZE;return [cap[0]+x*Math.cos(a)-y*Math.sin(a),cap[1]+x*Math.sin(a)+y*Math.cos(a)];}
function releasePath(start,p){
 if(p<.4)return bezier(start,[247,62],[299,102],EXTEND,smooth(p/.4));
 if(p<.5)return [...EXTEND];
 return bezier(EXTEND,[281,185],[231,210],REST,smooth((p-.5)/.5));
}
export function poseAt(seconds){
 const t=((seconds%DURATION)+DURATION)%DURATION;
 let cap=[...CAP],angle=-32,facing=1,hand=[...REST],lean=0,grasp=0,attached=false,hold=0,bend=1;
 const contact=capGrip(CAP,-32);
 const carry=p=>{cap=curve(p);angle=mix(-32,-4,between(p,.08,.85));facing=Math.cos(Math.PI*between(p,.5,.75));hand=capGrip(cap,angle,facing);lean=PICKUP_LEAN*(1-smooth(p));grasp=1;attached=true;bend=-1;};
 if(t>=2.7&&t<3.8){let p=between(t,2.7,3.8);hand=point(REST,contact,p);lean=PICKUP_LEAN*p;grasp=between(t,3.6,3.8);}
 if(t>=3.8&&t<4.15){hand=contact;lean=PICKUP_LEAN;grasp=1;attached=true;bend=t<3.98?1:-1;}
 if(t>=4.15&&t<6.1)carry(clamp((t-4.15)/1.95));
 if(t>=6.1&&t<10.3){cap=[...HEAD];angle=-4;facing=-1;hold=1;
  let worn=capGrip(cap,angle,facing);
  if(t<7.35){let p=clamp((t-6.1)/1.25);hand=releasePath(worn,p);bend=p<.45?-1:1;grasp=1-between(t,6.1,6.4);}
  if(t>=9){let p=1-clamp((t-9)/1.25);hand=releasePath(worn,p);bend=p<.45?-1:1;grasp=between(t,10,10.25);attached=t>=10.25;}
 }
 if(t>=10.3&&t<12.25)carry(1-clamp((t-10.3)/1.95));
 if(t>=12.25&&t<12.6){hand=contact;lean=PICKUP_LEAN;grasp=1-between(t,12.25,12.6);bend=t<12.43?-1:1;}
 if(t>=12.6&&t<13.7){let p=between(t,12.6,13.7);hand=point(contact,REST,p);lean=PICKUP_LEAN*(1-p);}
 const shoulder=rotated([147,136],lean),rightShoulder=rotated([215,140],lean),rightHand=[305,161];
 const organized=between(t,6.3,6.55)*(1-between(t,8.5,8.75)),success=between(t,8.5,8.75)*(1-between(t,14.7,15));
 return {t,cap,angle,facing,hold,hand,lean,down:0,bend,grasp,attached,shoulder,rightShoulder,rightHand,breathe:0,organized,success,initial:1-between(t,6.3,6.55)+between(t,14.7,15),worry:between(t,1.2,2.2)*(1-between(t,5,6.1))};
}
export function elbowFor(hand,shoulder=[147,136],upper=ARM.upper,lower=ARM.lower,bend=1){
 const dx=hand[0]-shoulder[0],dy=hand[1]-shoulder[1],actual=Math.hypot(dx,dy)||1;
 const d=Math.max(Math.abs(lower-upper)+.001,Math.min(actual,upper+lower));
 const a=(upper*upper-lower*lower+d*d)/(2*d),h=Math.sqrt(Math.max(0,upper*upper-a*a)),ux=dx/actual,uy=dy/actual;
 return [shoulder[0]+a*ux-h*uy*bend,shoulder[1]+a*uy+h*ux*bend];
}
export function partTransform(start,end,sourceStart,sourceEnd,width=1){
 const dx=end[0]-start[0],dy=end[1]-start[1],sx=sourceEnd[0]-sourceStart[0],sy=sourceEnd[1]-sourceStart[1];
 const scale=Math.hypot(dx,dy)/Math.hypot(sx,sy),angle=Math.atan2(dy,dx)*180/Math.PI,sourceAngle=Math.atan2(sy,sx)*180/Math.PI;
 return `translate(${start[0]} ${start[1]}) rotate(${angle}) scale(${scale} ${scale*width}) rotate(${-sourceAngle}) translate(${-sourceStart[0]} ${-sourceStart[1]})`;
}
const unit=(a,b)=>{let d=Math.hypot(b[0]-a[0],b[1]-a[1])||1;return [(b[0]-a[0])/d,(b[1]-a[1])/d];};
const offset=(p,n,d)=>[p[0]+n[0]*d,p[1]+n[1]*d];
const xy=p=>p.join(' ');
function wristAt(hand,elbow,length){return offset(hand,unit(elbow,hand),-length);}
// A single sleeve outline joins both bones, with rounded elbows and a tapered cuff.
export function sleevePath(s,e,w){const a=unit(s,e),b=unit(e,w);return `M${xy(s)}L${xy(offset(e,a,-12))}Q${xy(e)} ${xy(offset(e,b,12))}L${xy(w)}`;}
function folds(s,e,w,width=1){const a=unit(s,e),b=unit(e,w),n=[-a[1],a[0]],m=[-b[1],b[0]];return `M${xy(offset(offset(e,a,-8),n,8*width))} Q${xy(offset(e,a,-1))} ${xy(offset(offset(e,b,8),m,-7*width))} M${xy(offset(offset(e,a,-14),n,7*width))} Q${xy(offset(e,a,-7))} ${xy(offset(offset(e,b,3),m,-6*width))} M${xy(offset(offset(w,b,-5),m,8*width))} Q${xy(offset(w,b,-8))} ${xy(offset(offset(w,b,-5),m,-8*width))}`;}
function shirtPath(lean){const r=p=>xy(rotated(p,lean));return `M${r([164,113])}L${r([158,120])}Q${r([148,122])} ${r([142,132])}L${r([149,158])}L148 190Q179 198 211 190L${r([214,159])}L${r([217,135])}Q${r([207,125])} ${r([197,120])}L${r([193,111])}L${r([181,129])}Z`;}
function shirtFolds(lean){const r=p=>xy(rotated(p,lean));return `M${r([181,129])}Q${r([188,155])} 190 190 M${r([154,159])}Q155 178 164 188M${r([208,162])}Q202 181 205 189M154 189Q170 185 180 190M${r([188,146])}l1 0M${r([189,160])}l1 0M190 178l1 0`;}
export function frameAttributes(seconds){
 const p=poseAt(seconds),e=elbowFor(p.hand,p.shoulder,ARM.upper,ARM.lower,p.bend),w=wristAt(p.hand,e,ARM.palm),re=elbowFor(p.rightHand,p.rightShoulder,50,80),rw=wristAt(p.rightHand,re,24);
 const covered=between(p.t,5.85,6.1)*(1-between(p.t,10.3,10.55));
 const body=`rotate(${p.lean} 175 190)`;
 return {
  cap:{transform:`translate(${p.cap[0]} ${p.cap[1]}) rotate(${p.angle}) scale(${p.facing*CAP_SIZE} ${CAP_SIZE})`},
  body:{d:shirtPath(p.lean)},collar:{transform:body},
  'body-folds':{d:shirtFolds(p.lean)},head:{transform:body},
  sleeve:{d:sleevePath(p.shoulder,e,w)},'sleeve-inner':{d:sleevePath(p.shoulder,e,w)},folds:{d:folds(p.shoulder,e,w)},
  'far-sleeve':{d:sleevePath(p.rightShoulder,re,rw)},'far-sleeve-inner':{d:sleevePath(p.rightShoulder,re,rw)},'far-folds':{d:folds(p.rightShoulder,re,rw,.9)},
  typing:{transform:partTransform(rw,p.rightHand,[1505,740],[1734,786],1.1)},
  'hand-rest':{transform:partTransform(w,p.hand,[184,749],[424,792],1.1),opacity:1-between(p.grasp,.4,.6)},
  'hand-grip':{transform:partTransform(w,p.hand,[641,699],[805,768],1.1),opacity:between(p.grasp,.4,.6)},
  'hair-clip':{d:`M0 0H150V${70*covered}L225 ${62*covered}L250 ${50*covered}V0H520V365H0Z`},
  stress:{opacity:p.worry},'screen-start':{opacity:p.initial},'screen-done':{opacity:p.organized},'screen-success':{opacity:p.success}
 };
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
