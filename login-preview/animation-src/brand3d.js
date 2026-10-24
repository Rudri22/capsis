import * as T from 'three';
import {SoftwareRenderer} from './software-renderer.mjs';
let software=false;
import {RoundedBoxGeometry} from 'three/addons/geometries/RoundedBoxGeometry.js';
import {SVGLoader} from 'three/addons/loaders/SVGLoader.js';
import wordmark from './wordmark.svg';
import {motionAt,solveArm,DURATION,LIMBS,HIP,BASE,REST_WRIST,REST_CAP,C_SUPPORT} from './rig-motion.mjs';
const C={skin:0xe8a171,skinDark:0xc57e55,hair:0x211710,cloth:0xf8f1e8,pants:0x353c47,shoe:0x22252c,burgundy:0x840034,gold:0xf2b740,wood:0xb77c46,ink:0x25282a};
const V=(x=0,y=0,z=0)=>new T.Vector3(x,y,z),Q=(x=0,y=0,z=0)=>new T.Quaternion().setFromEuler(new T.Euler(x,y,z));
const mat=(c,roughness=.7,extra={})=>new T.MeshStandardMaterial({color:c,roughness,...extra});
const M={skin:mat(C.skin,.63),skinDark:mat(C.skinDark),cloth:mat(C.cloth,.87),pants:mat(C.pants,.9),hair:mat(C.hair,.78),shoe:mat(C.shoe,.5),burgundy:mat(C.burgundy,.68),gold:mat(C.gold,.55),goldDark:mat(0xc38d2c,.6),wood:mat(C.wood,.65),metal:mat(0x34383f,.35,{metalness:.38}),black:mat(0x151b21,.55),white:mat(0xffffff,.5),iris:mat(0x50301c,.45),pupil:mat(0x121114,.3)};
function mesh(geo,m,parent,pos=[0,0,0]){const o=new T.Mesh(geo,m);o.position.set(...pos);o.castShadow=true;o.receiveShadow=true;if(parent)parent.add(o);return o;}
function sphere(parent,pos,scale,m){const o=mesh(new T.SphereGeometry(1,software?12:24,software?8:18),m,parent,pos);o.scale.set(...scale);return o;}
function box(parent,pos,size,m,r=.04){return mesh(new RoundedBoxGeometry(...size,3,r),m,parent,pos);}
function rod(parent,a,b,r,m){const o=mesh(new T.CylinderGeometry(1,1,1,software?8:12),m,parent);setRod(o,a,b,r);return o;}
function setRod(o,a,b,r){const d=b.clone().sub(a);o.position.copy(a).add(b).multiplyScalar(.5);o.quaternion.setFromUnitVectors(V(0,1,0),d.clone().normalize());o.scale.set(r,d.length(),r);}
function curveTube(parent,points,r,m){const path=new T.CatmullRomCurve3(points.map(p=>V(...p)));return mesh(new T.TubeGeometry(path,software?12:24,r,software?4:7,false),m,parent);}
function localPoint(a){return V(...a).applyQuaternion(BASE).add(HIP);}
function makeChair(scene){
 const g=new T.Group();g.position.copy(HIP);g.quaternion.copy(BASE);scene.add(g);
 box(g,[0,-.2,.06],[.76,.13,.7],M.burgundy,.08);
 const back=box(g,[0,.33,-.27],[.73,.83,.13],M.burgundy,.12);back.rotation.x=-.08;
 box(g,[0,.33,-.35],[.76,.85,.08],M.metal,.1);
 rod(scene,V(-.55,HIP.y-.73,.05),V(-.55,HIP.y-.21,.05),.045,M.metal);
 const hub=V(-.55,HIP.y-.73,.05);
 for(let i=0;i<5;i++){const a=i*Math.PI*2/5,b=hub.clone().add(V(Math.sin(a)*.46,-.05,Math.cos(a)*.46));rod(scene,hub,b,.025,M.metal);sphere(scene,b.clone().add(V(0,-.04,0)).toArray(),[.06,.055,.045],M.shoe);}
 for(const side of [-1,1]){const c=localPoint([side*.43,.12,.2]);const arm=box(scene,c.toArray(),[.13,.065,.48],M.metal,.035);arm.quaternion.copy(BASE);const base=localPoint([side*.40,-.17,.05]);rod(scene,base,c.clone().add(V(0,-.04,-.04)),.025,M.metal);}
 return g;
}
function makeLegs(scene){
 sphere(scene,HIP.toArray(),[.32,.18,.27],M.pants);
 for(const s of [-1,1]){
  const h=localPoint([s*.17,-.04,.09]),k=localPoint([s*.18,-.12,.6]),a=localPoint([s*.18,-.72,.6]);
  rod(scene,h,k,.123,M.pants);sphere(scene,k.toArray(),[.12,.12,.12],M.pants);rod(scene,k,a,.105,M.pants);
  const shoe=sphere(scene,localPoint([s*.18,-.8,.74]).toArray(),[.125,.075,.22],M.shoe);shoe.quaternion.copy(BASE);
  const sole=box(scene,localPoint([s*.18,-.845,.74]).toArray(),[.255,.025,.42],M.black,.04);sole.quaternion.copy(BASE);
 }
}
function makeTorso(scene){
 const rings=[[0,.285,.19],[.13,.29,.2],[.38,.31,.205],[.62,.37,.20],[.73,.30,.17],[.82,.125,.115]],verts=[],indices=[],seg=40;
 rings.forEach(([y,rx,rz])=>{for(let i=0;i<=seg;i++){const a=i/seg*Math.PI*2;verts.push(Math.cos(a)*rx,y,Math.sin(a)*rz);}});
 for(let j=0;j<rings.length-1;j++)for(let i=0;i<seg;i++){const a=j*(seg+1)+i,b=a+seg+1;indices.push(a,b,a+1,b,b+1,a+1);}
 const geo=new T.BufferGeometry();geo.setAttribute('position',new T.Float32BufferAttribute(verts,3));geo.setIndex(indices);geo.computeVertexNormals();const torso=mesh(geo,M.cloth,scene);const original=new Float32Array(verts);
 const upper=new T.Group();scene.add(upper);
 sphere(upper,[0,.85,0],[.115,.19,.105],M.skin);
 // Open collar, with its points sitting directly on the shirt.
 for(const side of [-1,1]){
  const sh=new T.Shape();sh.moveTo(side*.10,.82);sh.lineTo(side*.25,.68);sh.lineTo(side*.105,.52);sh.lineTo(0,.71);sh.closePath();
  const collar=mesh(new T.ShapeGeometry(sh),new T.MeshStandardMaterial({color:C.cloth,roughness:.8,side:T.DoubleSide}),upper,[0,0,.191]);collar.rotation.x=-.08;
 }
 for(const y of [.2,.35,.5])sphere(upper,[.015,y,.212],[.012,.012,.008],mat(0xb2a294));
 const seam=rod(upper,V(0,.1,.205),V(0,.62,.205),.004,mat(0xddd1c5));
 return {upper,update(q){const pos=geo.attributes.position;const local=BASE.clone().invert().multiply(q),p=new T.Vector3(),bend=new T.Quaternion();for(let i=0;i<pos.count;i++){p.fromArray(original,i*3);const w=T.MathUtils.smoothstep(p.y,0,.38);bend.identity().slerp(local,w);p.applyQuaternion(bend).applyQuaternion(BASE).add(HIP);pos.setXYZ(i,p.x,p.y,p.z);}pos.needsUpdate=true;geo.computeVertexNormals();upper.position.copy(HIP);upper.quaternion.copy(q);}};
}
function makeHead(parent){
 const g=new T.Group();g.position.set(0,1.15,0);parent.add(g);
 sphere(g,[0,0,0],[.265,.335,.235],M.skin);sphere(g,[0,-.18,.025],[.215,.155,.195],M.skin);
 for(const side of [-1,1]){sphere(g,[side*.268,-.012,0],[.057,.083,.038],M.skin);sphere(g,[side*.283,-.012,.025],[.027,.049,.013],M.skinDark);}
 sphere(g,[0,-.002,.225],[.043,.10,.055],M.skin);sphere(g,[0,-.052,.286],[.064,.045,.052],M.skin);
 const eyes=[],brows=[];
 for(const side of [-1,1]){
  const e=new T.Group();e.position.set(side*.106,.061,.211);g.add(e);sphere(e,[0,0,0],[.071,.041,.026],M.white);sphere(e,[.009,0,.024],[.026,.029,.012],M.iris);sphere(e,[.011,0,.034],[.013,.018,.005],M.pupil);sphere(e,[.004,.010,.039],[.006,.007,.003],M.white);eyes.push(e);
  const brow=new T.Group();brow.position.set(side*.105,.145,.214);g.add(brow);const b=sphere(brow,[0,0,0],[.076,.017,.018],M.hair);b.rotation.z=side*.03;brows.push({group:brow,side});
  const m=sphere(g,[side*.037,-.123,.235],[.047,.012,.013],M.hair);m.rotation.z=side*.16;
 }
 sphere(g,[0,-.274,.177],[.036,.012,.012],M.hair);
 const mouth=[];for(let i=0;i<8;i++)mouth.push(rod(g,V(-.08,-.195,.207),V(.08,-.195,.207),.006,mat(0x7e4432)));
 const teeth=sphere(g,[0,-.18,.213],[.065,.013,.009],M.white);teeth.visible=false;
 const hair=new T.Group();g.add(hair);const cap=mesh(new T.SphereGeometry(1,software?16:32,software?10:20,0,Math.PI*2,0,Math.PI/2),M.hair,hair,[0,.105,-.005]);cap.scale.set(.279,.27,.252);
 for(const side of [-1,1])sphere(hair,[side*.245,.015,-.012],[.034,.105,.06],M.hair);
 // Sculpted swept curls, deterministic and attached to the same scalp.
 for(let i=0;i<14;i++){const x=-.23+i*.034,y=.23+.045*Math.sin(i*.7),z=.14+.02*Math.cos(i);const tuft=sphere(hair,[x,y,z],[.055,.105,.065],M.hair);tuft.rotation.z=-.35+(i/13)*.4;tuft.rotation.x=.3;}
 for(let i=0;i<8;i++){const tuft=sphere(hair,[-.18+i*.052,.32,.04],[.06,.075,.07],M.hair);tuft.rotation.z=-.5;}
 return {g,hair,update(p){const smile=p.satisfied-.45*p.worry;for(const {group,side} of brows){group.rotation.z=-side*(p.worry*.3-p.satisfied*.06);group.position.y=.145+p.worry*.015;}eyes.forEach(e=>e.scale.y=1-p.satisfied*.12);for(let i=0;i<8;i++){const xa=-.08+i*.02,xb=xa+.02;setRod(mouth[i],V(xa,-.195+smile*.06*(xa/.08)**2,.211),V(xb,-.195+smile*.06*(xb/.08)**2,.211),.006);}teeth.visible=p.satisfied>.6;hair.scale.set(1-.2*p.fitted,1-.35*p.fitted,1-.2*p.fitted);}};
}
function makeHand(scene){
 const g=new T.Group();scene.add(g);box(g,[0,.055,0],[.15,.12,.065],M.skin,.034);sphere(g,[0,.0,0],[.063,.046,.035],M.skin);
 const fingers=[];
 const lengths=[.10,.125,.115,.09];
 for(let i=0;i<4;i++){
  const base=new T.Group();base.position.set((i-1.5)*.037,.103,0);g.add(base);const ls=[lengths[i]*.46,lengths[i]*.31,lengths[i]*.23];let par=base;const joints=[];
  ls.forEach((l,j)=>{const joint=new T.Group();par.add(joint);if(j>0)joint.position.y=ls[j-1];rod(joint,V(),V(0,l,0),.015,M.skin);sphere(joint,[0,l,0],[.015,.015,.015],M.skin);joints.push(joint);par=joint;});
  fingers.push({base,joints});
 }
 const thumb=new T.Group();thumb.position.set(-.076,.026,.025);g.add(thumb);const thumbTip=new T.Group();thumb.add(thumbTip);rod(thumbTip,V(),V(0,.075,0),.021,M.skin);sphere(thumbTip,[0,.075,0],[.021,.021,.021],M.skin);const th2=new T.Group();th2.position.y=.075;thumbTip.add(th2);rod(th2,V(),V(0,.055,0),.018,M.skin);sphere(th2,[0,.055,0],[.018,.018,.018],M.skin);
 return {g,pose(grip){fingers.forEach(({base,joints},i)=>{base.rotation.z=(i-1.5)*.035*(1-grip);joints[0].rotation.x=.08+grip*.70;joints[1].rotation.x=.12+grip*1.05;joints[2].rotation.x=.05+grip*.65;});thumb.rotation.z=.7-grip*1.25;thumb.rotation.x=.25+grip*.25;th2.rotation.x=grip*.65;}};
}
function makeArm(scene,side){const upper=rod(scene,V(),V(0,1,0),.09,M.cloth),fore=rod(scene,V(),V(0,1,0),.075,M.cloth),shoulder=sphere(scene,[0,0,0],[.122,.12,.12],M.cloth),elbow=sphere(scene,[0,0,0],[.09,.09,.09],M.cloth),cuff=rod(scene,V(),V(0,.05,0),.082,M.cloth),hand=makeHand(scene);return {hand,update(s,w,q,grip){const a=solveArm(s,w,V(side===-1?-1:1,-.4,.1));setRod(upper,s,a.elbow,.09);setRod(fore,a.elbow,w,.075);shoulder.position.copy(s);elbow.position.copy(a.elbow);const unit=w.clone().sub(a.elbow).normalize();setRod(cuff,w.clone().addScaledVector(unit,-.05),w,.082);hand.g.position.copy(w);hand.g.quaternion.copy(q);hand.pose(grip);return a;}};}
function makeCap(scene){
 const g=new T.Group();scene.add(g);
 const crown=mesh(new T.SphereGeometry(1,software?18:36,software?10:20,0,Math.PI*2,0,Math.PI/2),M.gold,g);crown.scale.set(.30,.22,.265);
 const band=mesh(new T.TorusGeometry(.282,.016,8,40),M.goldDark,g,[0,.005,0]);band.rotation.x=Math.PI/2;band.scale.y=.91;
 const button=sphere(g,[0,.225,0],[.025,.012,.025],M.goldDark);
 const shape=new T.Shape();shape.moveTo(-.24,.14);shape.bezierCurveTo(-.30,.32,-.21,.54,0,.55);shape.bezierCurveTo(.21,.54,.30,.32,.24,.14);shape.quadraticCurveTo(0,.20,-.24,.14);
 const geo=new T.ExtrudeGeometry(shape,{depth:.018,bevelEnabled:true,bevelThickness:.006,bevelSize:.009,bevelSegments:2,steps:1,curveSegments:20});geo.rotateX(Math.PI/2);const a=geo.attributes.position;for(let i=0;i<a.count;i++)a.setY(i,a.getY(i)-Math.max(0,a.getZ(i)-.16)*.12);geo.computeVertexNormals();mesh(geo,M.gold,g);
 for(let i=0;i<6;i++){const ang=i*Math.PI/3,pts=[];for(let j=0;j<=10;j++){const theta=j/10*Math.PI/2;pts.push([.301*Math.sin(theta)*Math.cos(ang),.222*Math.cos(theta),.266*Math.sin(theta)*Math.sin(ang)]);}curveTube(g,pts,.0024,M.goldDark);}
 return g;
}
function textureCanvas(w=512,h=384){const canvas=document.createElement('canvas');canvas.width=w;canvas.height=h;return {canvas,ctx:canvas.getContext('2d')};}
function makeDesk(scene){
 const g=new T.Group();g.position.y=.65;scene.add(g);box(g,[.77,1.12,.54],[1.6,.10,.95],M.wood,.04);
 for(const x of [.05,1.48])for(const z of [.18,.88])box(g,[x,.58,z],[.055,1.03,.055],M.metal,.012);
 const drawer=box(g,[1.24,.91,.55],[.44,.32,.75],M.wood,.035);box(g,[1.24,.92,.94],[.18,.025,.035],M.metal,.012);
 const keyboard=box(g,[.26,1.196,.81],[.62,.045,.23],M.black,.025);keyboard.rotation.y=-.1;
 for(let r=0;r<4;r++)for(let c=0;c<11;c++)box(g,[-.015+c*.051,1.225,.725+r*.048],[.039,.009,.032],M.metal,.004);
 const mon=new T.Group();mon.position.set(1.02,1.55,.28);mon.rotation.y=-.35;g.add(mon);
 box(mon,[0,0,0],[.91,.66,.065],M.black,.045);box(mon,[0,-.47,0],[.055,.31,.055],M.metal,.015);box(mon,[0,-.55,.08],[.36,.025,.24],M.metal,.035);
 const {canvas,ctx}=textureCanvas();const texture=new T.CanvasTexture(canvas);texture.colorSpace=T.SRGBColorSpace;const screen=mesh(new T.PlaneGeometry(.83,.57),new T.MeshBasicMaterial({map:texture}),mon,[0,0,.036]);
 let last='';function paint(p){const state=p.success>.5?'success':p.organized>.5?'organized':'incoming';if(last===state)return;last=state;ctx.fillStyle='#eef3f4';ctx.fillRect(0,0,512,384);ctx.fillStyle='#840034';ctx.fillRect(0,0,512,62);ctx.fillStyle='#fff';ctx.font='bold 32px Arial';ctx.fillText('CAP-SIS',24,43);ctx.fillStyle='#4a5159';ctx.font='22px Arial';
 if(state==='incoming'){ctx.fillText('Incoming requests',25,102);for(let i=0;i<3;i++){ctx.fillStyle='#fff';ctx.fillRect(22,126+i*75,468,61);ctx.fillStyle='#840034';ctx.font='bold 20px Arial';ctx.fillText('Capacity request',40,164+i*75);}}
 if(state==='organized'){ctx.fillText('Organizing requests',25,102);for(let i=0;i<3;i++){ctx.fillStyle='#fff';ctx.fillRect(22,126+i*75,468,61);ctx.fillStyle='#608570';ctx.font='bold 28px Arial';ctx.fillText('✓',444,167+i*75);ctx.fillStyle='#c8d0d5';ctx.fillRect(41,149+i*75,300,9);}}
 if(state==='success'){ctx.fillStyle='#508362';ctx.beginPath();ctx.arc(256,160,42,0,Math.PI*2);ctx.fill();ctx.fillStyle='#fff';ctx.font='bold 50px Arial';ctx.textAlign='center';ctx.fillText('✓',256,178);ctx.fillStyle='#840034';ctx.font='bold 32px Arial';ctx.fillText('Mission successful!',256,254);ctx.fillStyle='#5b6f65';ctx.font='22px Arial';ctx.fillText('All requests resolved',256,292);ctx.textAlign='left';}
 texture.needsUpdate=true;}
 return {g,screen,paint};
}
function makeWordmark(scene){const group=new T.Group(),data=new SVGLoader().parse(wordmark);for(const p of data.paths)for(const shape of SVGLoader.createShapes(p)){const geo=new T.ExtrudeGeometry(shape,{depth:5,bevelEnabled:true,bevelThickness:.6,bevelSize:.4,bevelSegments:1,curveSegments:10});const o=mesh(geo,mat(p.color,.7),group);o.scale.set(.0095,-.0095,.0095);}const bounds=new T.Box3().setFromObject(group);group.position.set(.5-(bounds.min.x+bounds.max.x)/2,.13-bounds.min.y,1.35);group.rotation.y=.38;scene.add(group);return group;}
function makeCards(scene){const cards=[];for(let i=0;i<7;i++){const {canvas,ctx}=textureCanvas(384,108);ctx.fillStyle='#fff';ctx.fillRect(0,0,384,108);ctx.strokeStyle='#840034';ctx.lineWidth=5;ctx.strokeRect(3,3,378,102);ctx.fillStyle='#840034';ctx.font='bold 24px Arial';ctx.fillText(i%3? 'Capacity request':'+1 seat requested',20,44);ctx.fillStyle='#c3cbd0';ctx.fillRect(20,64,320,7);const tx=new T.CanvasTexture(canvas);tx.colorSpace=T.SRGBColorSpace;const material=new T.MeshBasicMaterial({map:tx,transparent:true,side:T.DoubleSide,depthWrite:false});const m=mesh(new T.PlaneGeometry(.6,.17),material,scene);m.castShadow=false;cards.push(m);}return cards;}
function setup(container){
 let canvas=container.querySelector('canvas');if(!canvas)return;let renderer;try{const context=canvas.getContext('webgl2',{alpha:true,antialias:true,powerPreference:'low-power'});if(!context)throw new Error('GPU unavailable');renderer=new T.WebGLRenderer({canvas,context,alpha:true,antialias:true,powerPreference:'low-power'});}catch{const replacement=canvas.cloneNode(false);canvas.replaceWith(replacement);canvas=replacement;software=true;renderer=new SoftwareRenderer({canvas});if(!renderer.ctx)return;}
 renderer.setPixelRatio(Math.min(devicePixelRatio,2));renderer.outputColorSpace=T.SRGBColorSpace;renderer.toneMapping=T.ACESFilmicToneMapping;renderer.toneMappingExposure=1.12;renderer.shadowMap.enabled=true;renderer.shadowMap.type=T.PCFSoftShadowMap;
 const scene=new T.Scene();const camera=new T.OrthographicCamera(-2.47,2.47,1.85,-1.85,.1,50);camera.position.set(3.2,4.2,8);camera.lookAt(0,1.40,.35);
 scene.add(new T.HemisphereLight(0xfff7ec,0xd7dce7,3));const key=new T.DirectionalLight(0xfff2df,4);key.position.set(-3,7,6);key.castShadow=true;key.shadow.mapSize.set(1024,1024);key.shadow.camera.left=-3;key.shadow.camera.right=3;key.shadow.camera.top=4;key.shadow.camera.bottom=-3;key.shadow.bias=-.0005;key.shadow.normalBias=.02;scene.add(key);const fill=new T.DirectionalLight(0xffffff,1.5);fill.position.set(4,4,-3);scene.add(fill);
 const floor=mesh(new T.PlaneGeometry(3.8,2.4),new T.ShadowMaterial({opacity:.10}),scene,[.2,.665,.1]);floor.rotation.x=-Math.PI/2;floor.castShadow=false;
 makeChair(scene);makeLegs(scene);const torso=makeTorso(scene),head=makeHead(torso.upper),near=makeArm(scene,-1),far=makeArm(scene,1),cap=makeCap(scene),desk=makeDesk(scene);makeWordmark(scene);const cards=makeCards(scene);
 const handRest=BASE.clone().multiply(Q(Math.PI/2,0,0)),gripLocal=Q(0,0,-Math.PI/2);
 const toggle=container.closest('.cl-brand-motion').querySelector('[data-motion-toggle]'),reduce=matchMedia('(prefers-reduced-motion: reduce)');const frameArg=location.hostname==='terminal.local'?new URL(location.href).searchParams.get('rig-frame'):null;let elapsed=frameArg===null?0:Number(frameArg)||0,last=null,raf=null,paused=frameArg!==null;
 function paint(t){const p=motionAt(t);torso.update(p.torso);head.update(p);cap.position.copy(p.cap);cap.quaternion.copy(p.capQ);
 const handQ=handRest.clone().slerp(p.capQ.clone().multiply(gripLocal),p.grip);const n=near.update(p.shoulder,p.wrist,handQ,p.grip);far.update(p.rightShoulder,p.rightWrist,handRest,.15);desk.paint(p);
 cards.forEach((m,i)=>{const a=T.MathUtils.smoothstep(p.t,1.4+i*.18,2.2+i*.18),b=T.MathUtils.smoothstep(p.t,8.05+i*.09,9.0+i*.09);m.position.set(1.25+(i%3)*.12,2.45+i*.13,.5+i*.02);m.rotation.copy(camera.rotation);m.rotation.z=(i%2?1:-1)*.08;m.material.opacity=a*(1-b);m.scale.setScalar(1-.5*b);m.visible=m.material.opacity>.001;});
 const renderStart=performance.now();renderer.render(scene,camera);canvas.dataset.rigRenderMs=(performance.now()-renderStart).toFixed(1);canvas.dataset.rigState=p.capSupport;canvas.dataset.rigExpression=p.satisfied>.6?'satisfied':p.worry>.5?'worried':'neutral';canvas.dataset.rigFlexion=n.flexion.toFixed(2);
 }
 function size(){const w=container.clientWidth,h=container.clientHeight;renderer.setSize(w,h,false);const aspect=w/h;camera.left=-1.85*aspect;camera.right=1.85*aspect;camera.updateProjectionMatrix();paint(elapsed);}
 function label(){if(toggle){toggle.hidden=reduce.matches;toggle.textContent=paused?'Play animation':'Pause animation';toggle.setAttribute('aria-pressed',String(paused));}}
 function stop(){if(raf!==null)cancelAnimationFrame(raf);raf=null;last=null;}
 function tick(now){if(last===null)last=now;if(!software||now-last>=32){elapsed+=(now-last)/1000;last=now;paint(elapsed);}raf=requestAnimationFrame(tick);}
 function run(){stop();label();if(reduce.matches){paint(0);return;}if(!paused&&!document.hidden)raf=requestAnimationFrame(tick);}
 toggle?.addEventListener('click',()=>{paused=!paused;run();});reduce.addEventListener('change',run);document.addEventListener('visibilitychange',run);new ResizeObserver(size).observe(container);size();container.classList.add('is-ready');canvas.dataset.rigStatus='ready';run();
}
document.querySelectorAll('[data-rig-viewport]').forEach(setup);
