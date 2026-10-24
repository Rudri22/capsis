import {Matrix4,Matrix3,Vector3} from 'three';
// CPU depth-buffer fallback for browsers without WebGL. Uses the same 3D meshes.
export class SoftwareRenderer {
 constructor({canvas}){this.domElement=canvas;this.ctx=canvas.getContext('2d',{alpha:true});this.isSoftwareRenderer=true;this.shadowMap={};this.ratio=1;this.textures=new WeakMap();this.light=new Vector3(-3,7,6).normalize();this.gamma=Uint8Array.from({length:1024},(_,i)=>Math.round(255*Math.pow(i/1023,1/2.2)));}
 setPixelRatio(n){this.ratio=Math.min(n,1.25);}
 setSize(w,h){this.w=Math.max(1,Math.round(w*this.ratio));this.h=Math.max(1,Math.round(h*this.ratio));this.domElement.width=this.w;this.domElement.height=this.h;this.img=this.ctx.createImageData(this.w,this.h);this.depth=new Float32Array(this.w*this.h);}
 texture(tex){let c=this.textures.get(tex);if(c?.version===tex.version)return c;const image=tex.image;if(!image)return null;const canvas=document.createElement('canvas');canvas.width=image.width;canvas.height=image.height;const ctx=canvas.getContext('2d');ctx.drawImage(image,0,0);c={version:tex.version,w:canvas.width,h:canvas.height,data:ctx.getImageData(0,0,canvas.width,canvas.height).data};this.textures.set(tex,c);return c;}
 render(scene,camera){
 if(!this.img)return;scene.updateMatrixWorld();camera.updateMatrixWorld();const W=this.w,H=this.h,pixels=this.img.data;pixels.fill(0);this.depth.fill(Infinity);
 const view=new Matrix4().multiplyMatrices(camera.projectionMatrix,camera.matrixWorldInverse),items=[];scene.traverseVisible(o=>{if(o.isMesh&&!o.material.isShadowMaterial)items.push(o);});items.sort((a,b)=>(!!a.material.transparent)-(!!b.material.transparent));
 const v=new Vector3(),n=new Vector3();
 for(const o of items){const m=o.material;if(Array.isArray(m)||m.opacity<=.001)continue;const geo=o.geometry,pa=geo.attributes.position,na=geo.attributes.normal,uv=geo.attributes.uv;if(!pa)continue;const matrix=new Matrix4().multiplyMatrices(view,o.matrixWorld),normal=new Matrix3().getNormalMatrix(o.matrixWorld),p=new Float32Array(pa.count*4);
 for(let i=0;i<pa.count;i++){v.fromBufferAttribute(pa,i).applyMatrix4(matrix);p[i*4]=(v.x*.5+.5)*W;p[i*4+1]=(.5-v.y*.5)*H;p[i*4+2]=v.z;if(na){n.fromBufferAttribute(na,i).applyMatrix3(normal).normalize();p[i*4+3]=m.isMeshBasicMaterial?1:.48+.53*Math.max(0,n.dot(this.light));}else p[i*4+3]=1;}
 const indices=geo.index?.array,count=indices?indices.length:pa.count,tex=m.map?this.texture(m.map):null,color=m.color||{r:1,g:1,b:1};
 for(let k=0;k<count;k+=3){const a=indices?indices[k]:k,b=indices?indices[k+1]:k+1,c=indices?indices[k+2]:k+2,ax=p[a*4],ay=p[a*4+1],bx=p[b*4],by=p[b*4+1],cx=p[c*4],cy=p[c*4+1];
 const den=(by-cy)*(ax-cx)+(cx-bx)*(ay-cy);if(Math.abs(den)<.06)continue;
 const minX=Math.max(0,Math.floor(Math.min(ax,bx,cx))),maxX=Math.min(W-1,Math.ceil(Math.max(ax,bx,cx))),minY=Math.max(0,Math.floor(Math.min(ay,by,cy))),maxY=Math.min(H-1,Math.ceil(Math.max(ay,by,cy)));if(maxX<minX||maxY<minY)continue;
 const az=p[a*4+2],bz=p[b*4+2],cz=p[c*4+2],as=p[a*4+3],bs=p[b*4+3],cs=p[c*4+3];
 for(let y=minY;y<=maxY;y++)for(let x=minX;x<=maxX;x++){const wa=((by-cy)*(x+.5-cx)+(cx-bx)*(y+.5-cy))/den,wb=((cy-ay)*(x+.5-cx)+(ax-cx)*(y+.5-cy))/den,wc=1-wa-wb;if(wa<-.0001||wb<-.0001||wc<-.0001)continue;const z=wa*az+wb*bz+wc*cz,idx=y*W+x;if(z>this.depth[idx]||z< -1||z>1)continue;const shade=wa*as+wb*bs+wc*cs;let r=color.r*shade,g=color.g*shade,bl=color.b*shade,alpha=m.opacity;
 if(tex&&uv){let u=wa*uv.getX(a)+wb*uv.getX(b)+wc*uv.getX(c),vv=wa*uv.getY(a)+wb*uv.getY(b)+wc*uv.getY(c);const ti=(Math.min(tex.h-1,Math.max(0,Math.floor((1-vv)*tex.h)))*tex.w+Math.min(tex.w-1,Math.max(0,Math.floor(u*tex.w))))*4;r=(tex.data[ti]/255)**2.2;g=(tex.data[ti+1]/255)**2.2;bl=(tex.data[ti+2]/255)**2.2;alpha*=tex.data[ti+3]/255;}
 const pi=idx*4,rr=this.gamma[Math.min(1023,Math.max(0,Math.round(r*1023)))],gg=this.gamma[Math.min(1023,Math.max(0,Math.round(g*1023)))],bb=this.gamma[Math.min(1023,Math.max(0,Math.round(bl*1023)))];if(alpha<.999&&pixels[pi+3]){pixels[pi]=pixels[pi]*(1-alpha)+rr*alpha;pixels[pi+1]=pixels[pi+1]*(1-alpha)+gg*alpha;pixels[pi+2]=pixels[pi+2]*(1-alpha)+bb*alpha;pixels[pi+3]=Math.min(255,pixels[pi+3]+255*alpha);}else{pixels[pi]=rr;pixels[pi+1]=gg;pixels[pi+2]=bb;pixels[pi+3]=255*alpha;}if(m.depthWrite!==false)this.depth[idx]=z;
 }
 }
 }
 this.ctx.putImageData(this.img,0,0);
 }
}
