// Four landmarks per 30 Hz frame, in capture coordinates.
async function load(name) {
  const response = await fetch('../Assets/Resources/'+name+'.bytes');
  if (!response.ok) throw Error('Missing anatomy data: '+name);
  return new Float32Array(await response.arrayBuffer());
}
const sub=(a,b)=>a.map((v,i)=>v-b[i]);
const unit=a=>a.map(v=>v/Math.max(1e-8,Math.hypot(...a)));
const cross=([x,y,z],[a,b,c])=>[y*c-z*b,z*a-x*c,x*b-y*a];
export async function loadAnatomy() {
  const [atlas,track,jaw]=await Promise.all(['Atlas','Track','Jaw'].map(load));
  if (atlas.length%4 || track.length!==1800 || jaw.length!==150) throw Error('Invalid anatomy data');
  return {atlas,pose(time) {
    const t=time*30,i=Math.floor(t)%150,j=(i+1)%150,k=t%1;
    const sample=(a,stride,index)=>a[i*stride+index]*(1-k)+a[j*stride+index]*k;
    const pt=n=>[0,1,2].map(c=>sample(track,12,n*3+c));
    const left=pt(0),right=pt(1),side=unit(sub(right,left));
    const eyes=left.map((x,c)=>(x+right[c])/2);
    const front=unit(cross(side,sub(eyes,pt(3)))), up=unit(cross(front,side));
    const center=sub(eyes,[.044,1.32,-.096]).map((x,c)=>x+.014*up[c]-.088*front[c]);
    return [...center,sample(jaw,1,0),...side,0,...up,0,...front,0];
  }};
}
