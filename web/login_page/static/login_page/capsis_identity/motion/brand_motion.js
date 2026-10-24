// One continuous articulated scene: no slide swaps, sprite frames or image cross-fades.
export const DURATION = 13;
const clamp = x => Math.max(0, Math.min(1, x));
const smooth = x => { x = clamp(x); return x*x*(3-2*x); };
const between = (t,a,b) => smooth((t-a)/(b-a));
const mix = (a,b,p) => a+(b-a)*p;
const point = (a,b,p) => [mix(a[0],b[0],p),mix(a[1],b[1],p)];
const REST=[275,183], CAP=[166,289], HEAD=[207,48], WAIST=[175,190];
function rotated(p,angle) { const r=angle*Math.PI/180,x=p[0]-WAIST[0],y=p[1]-WAIST[1];return [WAIST[0]+x*Math.cos(r)-y*Math.sin(r),WAIST[1]+x*Math.sin(r)+y*Math.cos(r)]; }
function curve(p) {const q=1-p;return [q*q*q*CAP[0]+3*q*q*p*8+3*q*p*p*47+p*p*p*HEAD[0],q*q*q*CAP[1]+3*q*q*p*244-3*q*p*p*15+p*p*p*HEAD[1]];}
export function capGrip(cap,angle,facing=1) {const a=angle*Math.PI/180,x=-32*facing,y=-2;return [cap[0]+x*Math.cos(a)-y*Math.sin(a),cap[1]+x*Math.sin(a)+y*Math.cos(a)];}
export function poseAt(seconds) {
 const t=((seconds%DURATION)+DURATION)%DURATION,breathe=Math.sin(t*Math.PI*2/3)*0.45;
 let cap=[...CAP],angle=-25,facing=1,hand=[...REST],lean=0,grasp=0,attached=false;
 const carry=p=>{cap=curve(p);angle=mix(-25,-4,p);facing=Math.cos(Math.PI*between(p,.62,.94));hand=capGrip(cap,angle,facing);lean=mix(-28,0,p);grasp=1;attached=true;};
 if(t>=3 && t<3.7){const p=between(t,3,3.7);hand=point(REST,capGrip(CAP,-25),p);lean=-28*p;grasp=between(t,3.5,3.7);}
 if(t>=3.7 && t<4.1){hand=capGrip(CAP,-25);lean=-28;grasp=1;attached=true;}
 if(t>=4.1 && t<5.5)carry(between(t,4.1,5.5));
 if(t>=5.5 && t<9.4){cap=[HEAD[0],HEAD[1]+breathe];angle=-4;facing=-1;
  if(t<6){const p=between(t,5.5,6);hand=point(capGrip(cap,angle,facing),REST,p);grasp=1-p;}
  if(t>=8.8){const p=between(t,8.8,9.25);hand=point(REST,capGrip(cap,angle,facing),p);grasp=p;attached=t>=9.25;}
 }
 if(t>=9.4 && t<10.9)carry(1-between(t,9.4,10.9));
 if(t>=10.9 && t<11.15){hand=capGrip(CAP,-25);lean=-28;grasp=1-between(t,10.9,11.15);}
 if(t>=11.15 && t<11.7){const p=between(t,11.15,11.7);hand=point(capGrip(CAP,-25),REST,p);lean=-28*(1-p);}
 const shoulder=rotated([147,136],lean),rightShoulder=rotated([217,132],lean);
 shoulder[1]+=breathe;rightShoulder[1]+=breathe;
 const organized=between(t,5.7,7.4)*(1-between(t,8,8.4)),success=between(t,8,8.4)*(1-between(t,12.65,13));
 return {t,cap,angle,facing,hand,lean,grasp,attached,shoulder,rightShoulder,breathe,organized,success,initial:1-Math.max(organized,success),worry:between(t,1.2,2.2)*(1-between(t,4.4,5.5))};
}
export function elbowFor(hand,shoulder=[147,136]) {
 const dx=hand[0]-shoulder[0],dy=hand[1]-shoulder[1],actual=Math.hypot(dx,dy)||1;
 const upper=72,lower=86,d=Math.max(lower-upper+.01,Math.min(actual,upper+lower-.01));
 const a=(upper*upper-lower*lower+d*d)/(2*d),h=Math.sqrt(Math.max(0,upper*upper-a*a)),ux=dx/actual,uy=dy/actual;
 return [shoulder[0]+a*ux-h*uy,shoulder[1]+a*uy+h*ux];
}
export function partTransform(start,end,sourceStart,sourceEnd,width=1) {
 const dx=end[0]-start[0],dy=end[1]-start[1],sx=sourceEnd[0]-sourceStart[0],sy=sourceEnd[1]-sourceStart[1];
 const scale=Math.hypot(dx,dy)/Math.hypot(sx,sy),angle=Math.atan2(dy,dx)*180/Math.PI,sourceAngle=Math.atan2(sy,sx)*180/Math.PI;
 return `translate(${start[0]} ${start[1]}) rotate(${angle}) scale(${scale} ${scale*width}) rotate(${-sourceAngle}) translate(${-sourceStart[0]} ${-sourceStart[1]})`;
}
function setup(scene) {
  if(scene.dataset.motionReady) return;
  scene.dataset.motionReady='true';
  const get = part => scene.querySelector('[data-motion-'+part+']');
  const refs=Object.fromEntries(['cap','body','typing','upper','forearm','hand-rest','hand-grip','stress','screen-start','screen-done','screen-success','cards'].map(k=>[k,get(k)]));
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
    const p=poseAt(seconds),e=elbowFor(p.hand,p.shoulder);
    refs.cap.setAttribute('transform',`translate(${p.cap[0]} ${p.cap[1]}) rotate(${p.angle}) scale(${p.facing} 1)`);
    refs.body.setAttribute('transform',`translate(0 ${p.breathe}) rotate(${p.lean} 175 190)`);
    refs.upper.setAttribute('transform',partTransform(p.shoulder,e,[1555,95],[1623,424],.7));
    const direction=[p.hand[0]-e[0],p.hand[1]-e[1]], length=Math.hypot(...direction)||1;
    const wrist=[p.hand[0]-direction[0]/length*32,p.hand[1]-direction[1]/length*32];
    refs.forearm.setAttribute('transform',partTransform(e,wrist,[555,548],[655,710],.9));
    refs['hand-rest'].setAttribute('transform',partTransform(wrist,p.hand,[190,749],[383,789],1));
    refs['hand-grip'].setAttribute('transform',partTransform(wrist,p.hand,[655,710],[794,760],1));
    refs['hand-rest'].setAttribute('opacity',String(1-p.grasp));refs['hand-grip'].setAttribute('opacity',String(p.grasp));
    refs.typing.setAttribute('transform',partTransform(p.rightShoulder,[305,181+Math.sin(seconds*12)*.5],[1385,545],[1685,774],.9));
    refs.stress.setAttribute('opacity',String(p.worry));
    refs['screen-start'].setAttribute('opacity',String(p.initial));refs['screen-done'].setAttribute('opacity',String(p.organized));refs['screen-success'].setAttribute('opacity',String(p.success));
    cards.forEach((card,i)=>{
      const start=1.25+i*0.17,travel=between(p.t,start,start+0.7),collect=between(p.t,5.35+i*0.08,6.4+i*0.08);
      const x=mix(mix(332,322+(i%3)*24,travel),340,collect),y=mix(mix(108,8+(i*19)%132,travel),111,collect);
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
