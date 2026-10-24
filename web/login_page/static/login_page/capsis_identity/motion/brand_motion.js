// One continuous articulated scene: no slide swaps, sprite frames or image cross-fades.
export const DURATION = 13;
const clamp = x => Math.max(0, Math.min(1, x));
const smooth = x => { x = clamp(x); return x*x*(3-2*x); };
const between = (t,a,b) => smooth((t-a)/(b-a));
const mix = (a,b,p) => a+(b-a)*p;
const point = (a,b,p) => [mix(a[0],b[0],p),mix(a[1],b[1],p)];
const REST=[275,163], CAP=[139,313], HEAD=[196,64], WAIST=[175,190];
function rotated(p,angle) { const r=angle*Math.PI/180,x=p[0]-WAIST[0],y=p[1]-WAIST[1];return [WAIST[0]+x*Math.cos(r)-y*Math.sin(r),WAIST[1]+x*Math.sin(r)+y*Math.cos(r)]; }
function curve(p) {
 if(p>=.8)return point([190,38],HEAD,between(p,.8,1));
 const u=smooth(p/.8),q=1-u;
 return [q*q*q*CAP[0]+3*q*q*u*60+3*q*u*u*80+u*u*u*190,q*q*q*CAP[1]+3*q*q*u*230+3*q*u*u*30+u*u*u*38];
}
export function capGrip(cap,angle,facing=1,hold=0) {const a=angle*Math.PI/180,size=1+.24*hold,x=mix(-32,32.8,hold)*facing*size,y=mix(-2,13.6,hold)*size;return [cap[0]+x*Math.cos(a)-y*Math.sin(a),cap[1]+x*Math.sin(a)+y*Math.cos(a)];}
function releasePath(start,p) {
 if(p<.5)return point(start,[65,160],smooth(p/.5));
 const u=smooth((p-.5)/.5),q=1-u;
 return [q*q*q*65+3*q*q*u*100+3*q*u*u*225+u*u*u*REST[0],q*q*q*160+3*q*q*u*210+3*q*u*u*205+u*u*u*REST[1]];
}
export function poseAt(seconds) {
 const t=((seconds%DURATION)+DURATION)%DURATION,breathe=Math.sin(t*Math.PI*2/3)*0.45;
 let cap=[...CAP],angle=-32,facing=1,hand=[...REST],lean=0,grasp=0,attached=false,bend=1,hold=0;
 const carry=p=>{cap=curve(p);angle=mix(-32,-4,between(p,0,.8));facing=Math.cos(Math.PI*between(p,.58,.78));hold=between(p,.58,.8);hand=capGrip(cap,angle,facing,hold);lean=mix(-28,0,smooth(p));grasp=1;attached=true;bend=-1;};
 if(t>=3 && t<3.7){const p=between(t,3,3.7);hand=point(REST,capGrip(CAP,-32),p);lean=-28*p;grasp=between(t,3.5,3.7);}
 if(t>=3.7 && t<4.1){hand=capGrip(CAP,-32);lean=-28;grasp=1;attached=true;bend=1-2*between(t,3.7,4.1);}
 if(t>=4.1 && t<5.5)carry(clamp((t-4.1)/1.4));
 if(t>=5.5 && t<9.4){
  if(t<6.6)bend=-1+2*between(t,6.3,6.6);
  if(t>=8)bend=1-2*between(t,8,8.3);
  cap=[HEAD[0],HEAD[1]+breathe];angle=-4;facing=-1;hold=1;
  if(t<6.6){const p=clamp((t-5.5)/1.1);hand=releasePath(capGrip(cap,angle,facing,1),p);grasp=1-between(t,5.5,5.7);}
  if(t>=8){const p=clamp((t-8)/1.25);hand=releasePath(capGrip(cap,angle,facing,1),1-p);grasp=between(t,9,9.25);attached=t>=9.25;}
 }
 if(t>=9.4 && t<10.9)carry(1-clamp((t-9.4)/1.5));
 if(t>=10.9 && t<11.15){hand=capGrip(CAP,-32);lean=-28;grasp=1-between(t,10.9,11.15);bend=-1+2*between(t,10.9,11.15);}
 if(t>=11.15 && t<11.7){const p=between(t,11.15,11.7);hand=point(capGrip(CAP,-32),REST,p);lean=-28*(1-p);}
 const down=-lean/28*35,shoulder=rotated([147,136],lean),rightShoulder=rotated([215,140],lean),rightHand=[305,161];
 shoulder[1]+=breathe+down;rightShoulder[1]+=breathe+down;
 const organized=between(t,5.7,7.4)*(1-between(t,8,8.4)),success=between(t,8,8.4)*(1-between(t,12.65,13));
 return {t,cap,angle,facing,hold,hand,lean,down,bend,grasp,attached,shoulder,rightShoulder,rightHand,breathe,organized,success,initial:1-Math.max(organized,success),worry:between(t,1.2,2.2)*(1-between(t,4.4,5.5))};
}
export function elbowFor(hand,shoulder=[147,136],upper=60,lower=80,bend=1) {
 const dx=hand[0]-shoulder[0],dy=hand[1]-shoulder[1],actual=Math.hypot(dx,dy)||1;
 const d=Math.max(lower-upper+.01,Math.min(actual,upper+lower-.01));
 const a=(upper*upper-lower*lower+d*d)/(2*d),h=Math.sqrt(Math.max(0,upper*upper-a*a)),ux=dx/actual,uy=dy/actual;
 return [shoulder[0]+a*ux-h*uy*bend,shoulder[1]+a*uy+h*ux*bend];
}
export function partTransform(start,end,sourceStart,sourceEnd,width=1) {
 const dx=end[0]-start[0],dy=end[1]-start[1],sx=sourceEnd[0]-sourceStart[0],sy=sourceEnd[1]-sourceStart[1];
 const scale=Math.hypot(dx,dy)/Math.hypot(sx,sy),angle=Math.atan2(dy,dx)*180/Math.PI,sourceAngle=Math.atan2(sy,sx)*180/Math.PI;
 return `translate(${start[0]} ${start[1]}) rotate(${angle}) scale(${scale} ${scale*width}) rotate(${-sourceAngle}) translate(${-sourceStart[0]} ${-sourceStart[1]})`;
}
function wristAt(hand,elbow,length) { const dx=hand[0]-elbow[0],dy=hand[1]-elbow[1],d=Math.hypot(dx,dy)||1;return [hand[0]-dx/d*length,hand[1]-dy/d*length]; }
export function frameAttributes(seconds) {
 const p=poseAt(seconds),e=elbowFor(p.hand,p.shoulder,60,80,p.bend),w=wristAt(p.hand,e,26);
 const covered=between(p.t,5.3,5.5)*(1-between(p.t,9.4,9.6));
 const fore=partTransform(e,w,[555,548],[655,710],.78),front=1;
 return {
  cap:{transform:`translate(${p.cap[0]} ${p.cap[1]}) rotate(${p.angle}) scale(${p.facing*(1+.24*p.hold)} ${1+.24*p.hold})`},
  body:{transform:`translate(0 ${p.breathe+p.down}) rotate(${p.lean} 175 190)`},
  upper:{transform:partTransform(p.shoulder,e,[1555,95],[1623,424],1.05)},
  forearm:{transform:fore,opacity:front},'forearm-back':{transform:fore,opacity:1-front},
  typing:{transform:partTransform(p.rightShoulder,p.rightHand,[1385,545],[1740,794],.95)},
  'hand-rest':{transform:partTransform(w,p.hand,[194,745],[383,789],1),opacity:1-between(p.grasp,.45,.55)},
  'hand-grip':{transform:partTransform(w,p.hand,[650,696],[794,760],1),opacity:between(p.grasp,.45,.55)},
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
      const start=1.25+i*0.17,travel=between(p.t,start,start+0.7),collect=between(p.t,5.35+i*0.08,6.4+i*0.08);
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
