// One continuous vector scene: no slide swaps, sprite frames or image cross-fades.
export const DURATION = 12;
const clamp = x => Math.max(0, Math.min(1, x));
const smooth = x => { x = clamp(x); return x*x*(3-2*x); };
const between = (t,a,b) => smooth((t-a)/(b-a));
const mix = (a,b,p) => a+(b-a)*p;
const point = (a,b,p) => [mix(a[0],b[0],p), mix(a[1],b[1],p)];
const REST = [235,180], CAP = [132,269], HEAD = [174,54];
function curve(p) {
  const q=1-p;
  return [q*q*q*CAP[0]+3*q*q*p*91+3*q*p*p*109+p*p*p*HEAD[0], q*q*q*CAP[1]+3*q*q*p*192+3*q*p*p*29+p*p*p*HEAD[1]];
}
function grip(cap,angle) {
  const a=angle*Math.PI/180;
  return [cap[0]+5*Math.cos(a)+12*Math.sin(a), cap[1]+5*Math.sin(a)-12*Math.cos(a)];
}
export function poseAt(seconds) {
  const t=((seconds%DURATION)+DURATION)%DURATION;
  const breathe=Math.sin(t*Math.PI*2/3)*0.8;
  let cap=[...CAP], angle=-28, hand=[...REST];
  if(t>=3.1 && t<3.8) hand=point(REST,grip(CAP,-28),between(t,3.1,3.8));
  if(t>=3.8 && t<5) { const p=between(t,3.8,5); cap=curve(p); angle=mix(-28,7,p); hand=grip(cap,angle); }
  if(t>=5 && t<9) {
    cap=[HEAD[0],HEAD[1]+breathe]; angle=7;
    if(t<5.55) hand=point(grip(cap,angle),REST,between(t,5,5.55));
    if(t>=8.5) hand=point(REST,grip(cap,angle),between(t,8.5,9));
  }
  if(t>=9 && t<10.4) { const p=1-between(t,9,10.4); cap=curve(p); angle=mix(-28,7,p); hand=grip(cap,angle); }
  if(t>=10.4 && t<11) hand=point(grip(CAP,-28),REST,between(t,10.4,11));
  const organized=between(t,5.5,7.4)*(1-between(t,8,8.4));
  const success=between(t,8,8.4)*(1-between(t,11.65,12));
  const initial=1-Math.max(organized,success);
  return {t, cap,angle,hand,breathe,organized,success,initial,worry:between(t,1.2,2.2)*(1-between(t,4.4,5.2))};
}
export function elbowFor(hand) {
  // Project the bent arm into the illustration plane, keeping the elbow outside
  // the face throughout the reach instead of flipping its bend at head height.
  return [mix(185,110,clamp((235-hand[0])/95)), Math.max(95,Math.min(195,(hand[1]+131)/2+21.5))];
}

function setup(scene) {
  if(scene.dataset.motionReady) return;
  scene.dataset.motionReady='true';
  const get = part => scene.querySelector('[data-motion-'+part+']');
  const refs=Object.fromEntries(['cap','head','eyes','brow-left','brow-right','mouth','typing','hand','upper','upper-outline','forearm','forearm-outline','screen-start','screen-done','screen-success','cards'].map(k=>[k,get(k)]));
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
    const p=poseAt(seconds), e=elbowFor(p.hand);
    refs.cap.setAttribute('transform',`translate(${p.cap[0]} ${p.cap[1]}) rotate(${p.angle})`);
    refs.head.setAttribute('transform',`translate(${-p.worry*3} ${p.breathe+p.worry*2}) rotate(${-p.worry*4} 174 110)`);
    refs.hand.setAttribute('transform',`translate(${p.hand[0]} ${p.hand[1]})`);
    const upper=`M155 131L${e[0]} ${e[1]}`,forearm=`M${e[0]} ${e[1]}L${p.hand[0]} ${p.hand[1]}`;
    refs.upper.setAttribute('d',upper);refs['upper-outline'].setAttribute('d',upper);
    refs.forearm.setAttribute('d',forearm);refs['forearm-outline'].setAttribute('d',forearm);
    refs.typing.setAttribute('transform',`translate(0 ${Math.sin(seconds*13)*(p.t<8.5?0.7:0.2)})`);
    const blink=(seconds%3.7)>3.55?0.12:1;
    refs.eyes.setAttribute('transform',`translate(0 ${84*(1-blink)}) scale(1 ${blink})`);
    refs['brow-left'].setAttribute('transform',`rotate(${-p.worry*15} 166 79)`);
    refs['brow-right'].setAttribute('transform',`rotate(${p.worry*15} 185 79)`);
    refs.mouth.setAttribute('d',p.worry>0.5?'M173 104Q177 99 182 104Q180 111 175 108Z':'M172 103Q179 107 185 102');
    refs.mouth.setAttribute('fill',p.worry>0.5?'#a96055':'none');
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
  paint(0);run();
}
if(typeof document!=='undefined') document.querySelectorAll('[data-brand-motion]').forEach(setup);
