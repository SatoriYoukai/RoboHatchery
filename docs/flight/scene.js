// Preserve MuJoCo's right-handed Z-up frame throughout.
window.buildScene = async function (canvas) {
  "use strict";
  const T=THREE, V=T.Vector3, Q=T.Quaternion, clamp=T.MathUtils.clamp;
  const touch=matchMedia("(pointer:coarse)").matches;
  const renderer=new T.WebGLRenderer({canvas,antialias:true,powerPreference:"high-performance"});
  const scene=new T.Scene(), camera=new T.PerspectiveCamera(39,1,.008,35);
  camera.up.set(0,0,1);
  renderer.toneMapping=T.NeutralToneMapping;
  renderer.toneMappingExposure=1.03;
  renderer.shadowMap.enabled=true;
  renderer.shadowMap.type=T.PCFSoftShadowMap;
  scene.background=new T.Color(0x627682);
  scene.fog=new T.FogExp2(0xacbdc8,.055);
  const pmrem=new T.PMREMGenerator(renderer), room=new T.RoomEnvironment();
  scene.environment=pmrem.fromScene(room,.04).texture;
  scene.environmentIntensity=.36;
  room.dispose(); pmrem.dispose();
  const sky=new T.HemisphereLight(0xe9f4ff,0x928875,1.65);
  sky.position.set(0,0,1);
  const key=new T.DirectionalLight(0xffefd8,2.15);
  key.position.set(2.65,-3.1,5.9);
  key.castShadow=true;
  key.shadow.mapSize.setScalar(touch?1024:2048);
  Object.assign(key.shadow.camera,{left:-3.9,right:3.9,top:3.6,bottom:-3.6,near:1,far:13});
  key.shadow.normalBias=.0028;
  key.shadow.bias=-.00018;
  const fill=new T.DirectionalLight(0xb6e4ff,.62);
  fill.position.set(-2,1.7,2.4);
  scene.add(sky,key,fill);
  const maps={}, loader=new T.TextureLoader();
  await Promise.all(Object.entries(PLANT.images).map(async ([name,url])=>{
    const map=maps[name]=await loader.loadAsync(url);
    map.colorSpace=T.SRGBColorSpace;
    map.anisotropy=Math.min(8,renderer.capabilities.getMaxAnisotropy());
  }));
  const groups={}, batch=new Map();
  const grain=new Uint8Array(128*128);
  let seed=17;
  for(let j=0;j<grain.length;j++){
    seed=(Math.imul(seed,1664525)+1013904223)>>>0;
    grain[j]=seed>>>24;
  }
  const noise=new T.DataTexture(grain,128,128,T.RedFormat);
  noise.wrapS=noise.wrapT=T.RepeatWrapping;
  noise.magFilter=T.LinearFilter;
  noise.minFilter=T.LinearMipmapLinearFilter;
  noise.generateMipmaps=true;
  noise.repeat.set(3,3);
  noise.needsUpdate=true;
  function material(kind) {
    const options={vertexColors:true,roughness:.55,metalness:.15};
    if(maps[kind]) Object.assign(options,{map:maps[kind],metalness:.03,roughness:.72});
    if(kind==="steel") Object.assign(options,{roughness:.28,metalness:.58});
    if(kind==="paper") Object.assign(options,{roughness:.87,metalness:0,bumpMap:noise,bumpScale:.0005});
    if(kind==="glow") Object.assign(options,{emissive:0xc7fff4,emissiveIntensity:1.5});
    if(kind==="floor") Object.assign(options,{roughness:.51,metalness:.1,bumpMap:noise,bumpScale:.0015});
    return new T.MeshStandardMaterial(options);
  }
  const obstacles=[];
  for(const [shape,name,p,s,q,id] of PLANT.geoms) {
    const [x,y,z]=p, [a,b,c]=s;
    let region="base";
    if(x>4) region="east";
    else if(y< -3.6) region="south";
    else if(x < -3.3) region="west";
    else if(y>1.42) region="north";
    else if(Math.abs(x)>1.8) region=x<0?"load":"drop";
    else if(z>0&&Math.abs(y)<.4) region="rack";
    else if(z>0) region="pallet";
    const isPaper=["card","kraft","sand","wood","pine"].includes(name);
    const kind=maps[name] ? name : isPaper ? "paper" :
      ["steel","silver","pipe"].includes(name) ? "steel" :
      ["led","lamp"].includes(name) ? "glow" : "enamel";
    const key=region+"/"+kind;
    if(!batch.has(key)) batch.set(key,{region,kind,list:[]});
    let g;
    if(shape==="plane") g=new T.PlaneGeometry(2*a,2*b);
    else if(shape==="sphere") g=new T.SphereGeometry(a,12,8);
    else if(shape==="cylinder") g=new T.CylinderGeometry(a,a,b*2,16).rotateX(Math.PI/2);
    else if(isPaper || (Math.min(a,b,c)>.015 && z>0 && region!=="north" && region!=="west"))
      g=new T.RoundedBoxGeometry(2*a,2*b,2*c,1,isPaper?.004:.002);
    else g=new T.BoxGeometry(2*a,2*b,2*c);
    if(g.index) g=g.toNonIndexed();
    g.clearGroups();
    g.applyQuaternion(new Q(q[1],q[2],q[3],q[0]).normalize());
    g.translate(x,y,z);
    const color=new T.Color("#"+(PLANT.colors[name]||"ffffff"));
    const pos=g.attributes.position, normal=g.attributes.normal;
    const colors=new Float32Array(3*pos.count);
    for(let i=0;i<pos.count;i++) {
      const h=pos.getZ(i);
      let ao=name==="floor" ? 1 : .77+.23*clamp(h*6,0,1);
      if(region==="north"&&h<1.8&&Math.abs(pos.getY(i)-1.92)<.29) ao*=.86;
      if(isPaper && normal.getZ(i)<.2 && h<z) ao*=.8;
      colors[3*i]=color.r*ao; colors[3*i+1]=color.g*ao; colors[3*i+2]=color.b*ao;
    }
    g.setAttribute("color",new T.BufferAttribute(colors,3));
    batch.get(key).list.push(g);
    if(id && shape==="box" && !id.includes("detail"))
      obstacles.push({region,bounds:new T.Box3().setFromBufferAttribute(pos)});
  }
  for(const {region,kind,list} of batch.values()) {
    if(!groups[region]) { groups[region]=new T.Group(); scene.add(groups[region]); }
    const mesh=new T.Mesh(T.mergeGeometries(list),material(kind));
    mesh.receiveShadow=true;
    mesh.castShadow=region!=="base" && kind!=="label";
    groups[region].add(mesh);
    list.forEach(g=>g.dispose());
  }
  batch.clear();

  // Soft footprint shadows under the rack, pallet, storage bays and moving cart.
  function shade(x,y,w,d,strength) {
    const node=document.createElement("canvas");
    node.width=256; node.height=128;
    const ctx=node.getContext("2d");
    ctx.filter="blur(11px)"; ctx.fillStyle="#101e29";
    ctx.fillRect(26,21,204,86);
    const tex=new T.CanvasTexture(node);
    const mesh=new T.Mesh(new T.PlaneGeometry(w*1.28,d*1.52),
      new T.MeshBasicMaterial({map:tex,transparent:true,opacity:strength,depthWrite:false}));
    mesh.position.set(x,y,.001);
    scene.add(mesh);
    return mesh;
  }
  shade(0,0,2.12,.58,.5);
  shade(0,.7,.44,.55,.46);
  shade(-1.38,1.9,4,.86,.35);
  shade(2.72,1.9,1.24,.83,.35);
  for(const x of [-2.36,2.36]) shade(x,0,1.12,.82,.3);
  const shadow=shade(0,0,.287,.29,.65);
  const drone=makeDrone(), cart=makeCart();
  scene.add(drone.group,cart.group,cart.bin);
  const tags=["flyTag","cartTag","obstacleTag"].map(id=>document.getElementById(id));
  // Reduced resolution planar reflection for polished floors in HD mode.
  const mirrorCamera=camera.clone();
  const floorTarget=new T.WebGLRenderTarget(360,216);
  const reflection=new T.Mesh(new T.PlaneGeometry(8,6),new T.ShaderMaterial({
    transparent:true,depthWrite:false,
    uniforms:{image:{value:floorTarget.texture}},
    vertexShader:`
      varying vec4 clip;
      varying vec3 point;
      void main(){
        point=(modelMatrix*vec4(position,1.)).xyz;
        clip=projectionMatrix*viewMatrix*vec4(point,1.);
        gl_Position=clip;
      }`,
    fragmentShader:`
      uniform sampler2D image;
      varying vec4 clip;
      varying vec3 point;
      void main(){
        vec2 xy=clip.xy/clip.w*vec2(-.5,.5)+.5;
        vec2 d=vec2(.002,.006);
        vec3 c=texture2D(image,xy).rgb*2.;
        c+=texture2D(image,xy+d).rgb+texture2D(image,xy-d).rgb;
        c+=texture2D(image,xy+vec2(d.x,-d.y)).rgb+texture2D(image,xy+vec2(-d.x,d.y)).rgb;
        float incidence=max(0.,normalize(cameraPosition-point).z);
        gl_FragColor=vec4(c/6.,.028+.19*pow(1.-incidence,2.));
        #include <colorspace_fragment>
      }`
  }));
  reflection.renderOrder=-2;
  reflection.position.z=.0003;
  scene.add(reflection);
  function reflect() {
    reflection.visible=false;
    if(!quality||view==="map")return;
    mirrorCamera.position.copy(camera.position);mirrorCamera.position.z*=-1;
    mirrorCamera.up.set(0,0,-1);
    mirrorCamera.lookAt(target.x,target.y,-target.z);
    mirrorCamera.projectionMatrix.copy(camera.projectionMatrix);
    groups.base.visible=false;
    aids.visible=false;
    renderer.shadowMap.autoUpdate=false;
    renderer.setRenderTarget(floorTarget);
    renderer.render(scene,mirrorCamera);
    renderer.setRenderTarget(null);
    renderer.shadowMap.autoUpdate=true;
    groups.base.visible=true;
    aids.visible=show;
    reflection.visible=true;
  }
  const aids=new T.Group();
  scene.add(aids);
  function setPose(obj,a,b,u){
    obj.position.fromArray(a).lerp(new V().fromArray(b),u);
    obj.quaternion.set(a[4],a[5],a[6],a[3]).slerp(new Q(b[4],b[5],b[6],b[3]),u);
  }
  function beam(start,end,color){
    const mat=new T.MeshBasicMaterial({color,toneMapped:false});
    const line=new T.Mesh(new T.CylinderGeometry(.0035,.0035,start.distanceTo(end),8),mat);
    line.position.copy(start).lerp(end,.5);
    line.quaternion.setFromUnitVectors(new V(0,1,0),end.clone().sub(start).normalize());
    const hit=new T.Mesh(new T.SphereGeometry(.032,16,8),mat);
    hit.position.copy(end);
    const group=new T.Group();
    group.add(line,hit);
    aids.add(group);
    return group;
  }
  // One segment per pair of recorded samples. Never draw future segments.
  function path(frames,body,color) {
    const pos=[],idx=[];
    let j=0;
    for(const frame of frames) {
      const [x,y,z]=frame[body];
      const h=body==="cart"?.005:z;
      const radius=body==="cart"?.009:.0028;
      const [nx,ny]=frames[Math.min(j+1,frames.length-1)][body];
      const dx=nx-x,dy=ny-y;
      const inv=radius/(Math.hypot(dx,dy)||1);
      pos.push(x-dy*inv,y+dx*inv,h,x+dy*inv,y-dx*inv,h);
      if(j) idx.push(j*2-2,j*2-1,j*2,j*2,j*2-1,j*2+1);
      j++;
    }
    const geo=new T.BufferGeometry();
    geo.setAttribute("position",new T.Float32BufferAttribute(pos,3)); geo.setIndex(idx);
    const mesh=new T.Mesh(geo,new T.MeshBasicMaterial({color,side:T.DoubleSide,toneMapped:false}));
    aids.add(mesh);
    return geo;
  }
  let record,frames,survey,detour,laser,obstruction,groundPath,airPath;
  const yawOf=pose=>Math.atan2(2*(pose[3]*pose[6]+pose[4]*pose[5]),1-2*(pose[5]**2+pose[6]**2));
  function load(recordIn) {
    aids.traverse(node=>{node.geometry?.dispose();node.material?.dispose();});
    aids.clear();
    record=recordIn; frames=record.frames;
    survey=frames.find(f=>Math.abs(f.t-record.sample_s)<.0001);
    const [x,y,z,w,qx,qy,qz]=survey.cf2;
    const start=new V(0,0,-.02).applyQuaternion(new Q(qx,qy,qz,w)).add(new V(x,y,z));
    laser=record.drone.map(({side,range_m})=>{
      const end=new V(0,.7*side,0).sub(start).setLength(range_m).add(start);
      return beam(start,end,side===1?0xff5d37:0x00ffc0);
    });
    detour=record.events.find(e=>e.event==="detour");
    if(detour) {
      const f=frames.find(f=>Math.abs(f.t-detour.t)<.0001);
      const yaw=yawOf(f.cart), dir=new V(Math.cos(yaw),Math.sin(yaw),0);
      const start=new V(f.cart[0],f.cart[1],.1).addScaledVector(dir,.161);
      obstruction=beam(start,start.clone().addScaledVector(dir,detour.distance_m),0xff5d37);
    }
    groundPath=path(frames,"cart",0xffb217);
    airPath=path(frames,"cf2",0x00fbd8);
  }
  let width,height,angle,tilt,zoom,view,show=true,quality=!touch;
  const target=new V(),pan=new V();
  function reset(next) {
    view=next||view;
    [angle,tilt]=({scene:[-.36,.74],drone:[-1.0,.48],cart:[.74,.46],map:[0,Math.PI/2-.0001]})[view];
    zoom=1; pan.set(0,0,0);
  }
  function resize(){
    width=canvas.clientWidth; height=canvas.clientHeight;
    if(!width||!height)return;
    const scale=Math.min(devicePixelRatio,quality?1.65:1.1,
      Math.sqrt((quality?2600000:940000)/(width*height)));
    renderer.setPixelRatio(scale);
    renderer.setSize(width,height,false);
    camera.aspect=width/height;
    camera.updateProjectionMatrix();
  }
  function position(time){
    const isDrone=view==="drone", isCart=view==="cart", follow=isCart||isDrone;
    const aspect=camera.aspect;
    let distance;
    const pullback=detour ? 1-T.MathUtils.smoothstep(Math.abs(time-detour.t),.75,2.95) : 0;
    const pitch=clamp(tilt+pullback*(isCart?.28:view==="scene"?.31:0),.08,Math.PI/2-.0001);
    const yaw=angle-(isCart?1.71*pullback:0);
    if(follow) {
      target.copy(isDrone?drone.group.position:cart.group.position);
      target.z+=isDrone?0:.053;
      distance=(isDrone?.42:1.02)*Math.max(1,.87/aspect);
      if(isCart){
        distance*=1+.48*pullback;
        target.x+=.29*pullback;
      }
    } else {
      target.set(0,0,view==="map"?.05:.42).add(pan);
      distance=view==="map"?Math.max(4.1,5.88/aspect):Math.max(4.89,6.45/aspect);
    }
    distance*=zoom;
    camera.position.set(Math.sin(yaw)*Math.cos(pitch),-Math.cos(yaw)*Math.cos(pitch),Math.sin(pitch));
    camera.position.multiplyScalar(distance).add(target);
    camera.lookAt(target);
    camera.updateMatrixWorld();
    groups.south.visible=camera.position.y> -3.55;
    groups.east.visible=camera.position.x<4;
    groups.north.visible=camera.position.y<1.5;
    groups.west.visible=camera.position.x> -3.22;
    for(const region of ["rack","pallet","load","drop"]) groups[region].visible=true;
    if(follow) {
      const dir=camera.position.clone().sub(target).normalize();
      const ray=new T.Ray(target,dir);
      for(const {bounds,region} of obstacles) {
        const hit=ray.intersectBox(bounds,new V());
        if(hit && hit.distanceTo(target)<distance) groups[region].visible=false;
      }
      if(camera.position.z<.84&&Math.abs(camera.position.y)<.68) {
        if(camera.position.x< -1.82) groups.load.visible=false;
        if(camera.position.x>1.82) groups.drop.visible=false;
      }
    }
  }
  function label(tag,p,dz=0){
    const pos=p.clone(); pos.z+=dz; pos.project(camera);
    const x=(1+pos.x)*width/2;
    const offset=view==="map" ? (tag===tags[1]?.15:tag===tags[0]?.06:.25) : (tag===tags[1]?.06:.025);
    const y=(1-pos.y)*height/2-offset*height/(Math.max(.01,p.distanceTo(camera.position))*.71);
    const close=view==="drone"||view==="cart";
    tag.hidden=!show||close||pos.z>1||pos.z< -1||x<30||x>width-30||y<48||y>height-6;
    if(!tag.hidden) tag.style.transform="translate("+Math.round(x)+"px,"+Math.round(y)+"px) translate(-50%,-100%)";
    return [x,y];
  }
  function render(t) {
    let i=0,hi=frames.length-1;
    while(hi-i>1) {
      const j=(i+hi)>>1;
      if(frames[j].t>t) hi=j; else i=j;
    }
    const a=frames[i], b=frames[i+1], dt=b.t-a.t, u=clamp((t-a.t)/dt,0,1);
    setPose(drone.group,a.cf2,b.cf2,u); drone.spin(t);
    setPose(cart.group,a.cart,b.cart,u);
    setPose(cart.bin,a.bin,b.bin,u);
    cart.roll(...a.wheels.map((r,j)=>r+(b.wheels[j]-r)*u));
    shadow.position.x=cart.group.position.x;shadow.position.y=cart.group.position.y;
    shadow.rotation.z=yawOf(a.cart);
    for(const l of laser) l.visible=t>=record.sample_s&&t<record.sample_s+.8;
    if(detour) obstruction.visible=t>=detour.t&&t<detour.t+.9;
    groundPath.setDrawRange(0,6*i);
    const closeFlight=view==="drone"&&zoom<2;
    airPath.setDrawRange(0,closeFlight?0:6*i);

    aids.visible=show;
    position(t);
    reflect();
    renderer.render(scene,camera);
    const [x,y]=label(tags[0],drone.group.position,.046);
    const [px,py]=label(tags[1],cart.bin.position,.061);
    const [bx,by]=label(tags[2],new V(0,.7,.4));
    if(Math.abs(x-px)<68&&Math.abs(y-py)<34&&!tags[0].hidden&&!tags[1].hidden) {
      const oy=Math.max(45,y-34);
      tags[0].style.transform="translate("+Math.round(x)+"px,"+Math.round(oy)+"px) translate(-50%,-100%)";
    }
    if(Math.abs(x-bx)<87&&Math.abs(y-by)<42 || Math.abs(px-bx)<87&&Math.abs(py-by)<42) tags[2].hidden=true;
    return {z:drone.group.position.z,v:Math.hypot(b.cart[0]-a.cart[0],b.cart[1]-a.cart[1])/dt};
  }
  return {
    load, reset, resize, render,
    rotate(dx,dy){ angle-=dx*.007; tilt=clamp(tilt+dy*.006,.08,Math.PI/2-.0001); },
    pan(dx,dy){
      const scale=camera.position.distanceTo(target)*.72/height;
      pan.x=clamp(pan.x+scale*(-dx*Math.cos(angle)-dy*Math.sin(angle)),-3,3);
      pan.y=clamp(pan.y+scale*(-dx*Math.sin(angle)+dy*Math.cos(angle)),-2,2);
    },
    zoom(f){ zoom=clamp(zoom*f,view==="scene"||view==="map"?.12:.48,view==="scene"||view==="map"?2:5); },
    toggle(){return show=!show;},
    get high(){return quality;},
    quality(high) {
      quality=high;
      const resolution=high?2048:1024;
      key.shadow.mapSize.setScalar(resolution);
      key.shadow.map?.dispose();
      key.shadow.map=null;
      resize();
    }
  };
};
