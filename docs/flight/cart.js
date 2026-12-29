// Body-local millimetres, baked into SI units at mesh creation. +X forward,
// +Y left, +Z up. The tote never inherits the tug's transform.
window.makeCart = function makeCart() {
  const T = window.THREE, pi = Math.PI, q = pi / 2;
  const group = new T.Group(), bin = new T.Group(), wheel = new T.Group();
  group.name = 'cart'; bin.name = 'bin';
  const P = (roughness, metalness) => new T.MeshStandardMaterial({
    vertexColors: true, roughness, metalness
  });
  const paint = P(.34,.15), rubber = P(.77,.02), metal = P(.28,.72),
        glass = P(.14,.38), light = new T.MeshBasicMaterial({ vertexColors:true, toneMapped:false });
  const graphite = 0x24343f, black = 0x0c171e, steel = 0xc7d4d9, gunmetal = 0x728895,
        teal = 0x078c87, mint = 0x13c6b8, amber = 0xffab26;
  const batches = new Map();
  function put(mat, tint, geo, x=0, y=0, z=0, rx=0, ry=0, rz=0) {
    if (geo.index) geo = geo.toNonIndexed();
    geo.rotateX(rx).rotateY(ry).rotateZ(rz).translate(x, y, z);
    const c = new T.Color(tint);
    const colors = new Float32Array(3 * geo.attributes.position.count);
    for (let i=0; i<colors.length; i+=3) c.toArray(colors,i);
    geo.setAttribute('color',new T.BufferAttribute(colors,3));
    if (!mat.map) geo.deleteAttribute('uv');
    if (!batches.has(mat)) batches.set(mat,[]);
    batches.get(mat).push(geo);
  }
  function bake(target) {
    for (const [mat, parts] of batches) {
      const geo = T.mergeGeometries(parts,false);
      geo.scale(.001,.001,.001);
      const mesh = new T.Mesh(geo,mat);
      mesh.castShadow = !mat.map && mat!==light;
      mesh.receiveShadow = true;
      target.add(mesh);
    }
    batches.clear();
  }
  function box(mat,c,x,y,z,w,d,h,b=0,rx=0,ry=0,rz=0) {
    put(mat,c,b ? new T.RoundedBoxGeometry(w,d,h,b>2 ? 2:1,b) :
        new T.BoxGeometry(w,d,h),x,y,z,rx,ry,rz);
  }
  function cyl(mat,c,x,y,z,r,h,axis='z',n=32) {
    put(mat,c,new T.CylinderGeometry(r,r,h,n),x,y,z,axis==='z'?q:0,0,axis==='x'?-q:0);
  }
  function spin(mat,c,x,y,z,path,axis='z',n=40) {
    // Radii and axial offsets, in meridian order from bottom to top.
    put(mat,c,new T.LatheGeometry(path.map(a=>new T.Vector2(...a)),n),
        x,y,z,axis==='z'?q:0,0,axis==='x'?-q:0);
  }
  function ring(mat,c,x,y,z,r,wire,axis='z',n=40) {
    put(mat,c,new T.TorusGeometry(r,wire,6,n),x,y,z,axis==='y'?q:0,axis==='x'?q:0);
  }

  // Same rounded section profiles as the simulation's visual hulls.
  function shell(mat,c,sections) {
    const v=[], idx=[], N=28;
    for (const [z,x,y,r] of sections) {
      for (let k=0; k<4; k++) for (let j=0; j<=6; j++) {
        const a=(k+j/6)*q;
        v.push((k===0||k===3 ? x-r:r-x)+Math.cos(a)*r,
               (k<2 ? y-r:r-y)+Math.sin(a)*r, z);
      }
    }
    const last=(sections.length-1)*N;
    for (let k=0;k<last;k+=N) for (let j=0;j<N;j++) {
      const a=k+j,b=k+(j+1)%N;
      idx.push(a,b,b+N,a,b+N,a+N);
    }
    for (const offset of [0,last]) {
      const base=v.length/3;
      v.push(...v.slice(3*offset,3*(offset+N)));
      for (let j=1;j<N-1;j++) idx.push(base,base+j+(offset?0:1),base+j+(offset?1:0));
    }
    const g=new T.BufferGeometry();
    g.setAttribute('position',new T.Float32BufferAttribute(v,3));
    g.setIndex(idx);
    g.computeVertexNormals();
    put(mat,c,g);
  }

  // The three rows of tread crown at exactly 55 mm. Each lug follows the
  // cylinder instead of using a flat box which would strike below the floor.
  spin(rubber,0x19212a,0,0,0,[[0,-16],[42,-16],[46,-19],[49,-19],[52,-18],[53.5,-15],[53.5,-7],
    [52,-6],[53.5,-5],[53.5,5],[52,6],[53.5,7],[53.5,15],[52,18],[49,19],[46,19],[42,16],[0,16]],'y',64);
  const v=[], idx=[];
  for (let k=0;k<36;k++) {
    for (const [lo,hi,skew] of [[-16,-7,.043],[-5,5,0],[7,16,-.043]]) {
      const mid=k*pi/18+(skew?0:.066);
      const base=v.length/3;
      for (const r of [52.7,55]) for (const y of [lo,hi]) for(let j=-1;j<=1;j++) {
        const a=mid+(y===lo?-1:1)*skew/2+j*(r===55?.066:.078);
        v.push(r*Math.sin(a), y, r*Math.cos(a));
      }
      const quad=(a,b,c,d)=>idx.push(base+a,base+b,base+c,base+a,base+c,base+d);
      quad(6,7,10,9); quad(7,8,11,10);
      quad(0,1,7,6); quad(1,2,8,7);
      quad(5,4,10,11); quad(4,3,9,10);
      quad(0,6,9,3); quad(2,5,11,8);
    }
  }
  const lugs=new T.BufferGeometry();
  lugs.setAttribute('position',new T.Float32BufferAttribute(v,3));
  lugs.setIndex(idx);
  const flatLugs=lugs.toNonIndexed();
  flatLugs.computeVertexNormals();
  put(rubber,0x29323b,flatLugs);
  for (const [mat,c,r,y] of [[paint,graphite,42,16.15],[metal,steel,36,16.5],
      [metal,gunmetal,32,16.8],[paint,black,29,17.1],[metal,steel,17,17.5],
      [paint,graphite,11,18],[paint,mint,6,18.5]]) {
    cyl(mat,c,0,y,0,r,.9,'y',r>17?48:32);
  }
  ring(rubber,0x29323b,0,18.58,0,46,.38,'y',48);
  ring(metal,0xeff6fc,0,17,0,33,.45,'y',48);
  for(let i=0;i<6;i++) {
    const a=i*pi/3, x=Math.cos(a), z=Math.sin(a);
    box(metal,gunmetal,22*x,17.65,22*z,18,1,8.4,.45,0,-a);
    cyl(metal,0xe0edf5,14*x,18.2,14*z,1.8,1.2,'y',12);
    cyl(paint,graphite,14*x,18.81,14*z,.84,.2,'y',6);
  }
  // The index tab also gives a readable zero for the hinge angle.
  box(paint,0xffac19,37,17.6,0,14,1.3,7,.52);
  for(const i of [33.5,35]) box(paint,graphite,i,18.27,0,.52,.1,5);
  for(let i=1;i<24;i++) {
    const a=i*pi/12;
    box(paint,0x586b74,39*Math.cos(a),16.62,39*Math.sin(a),i%3?1.4:3,.2,.6,0,0,-a);
  }
  ring(metal,0xa7b8c2,0,18.47,0,7.85,.24,'y',32);
  bake(wheel);
  const left=wheel, right=wheel.clone();
  left.name='left'; right.name='right';
  left.position.y=.115; right.position.y=-.115;
  right.scale.y=-1;
  group.add(left,right);

  // Lower bumper, enamel shell, deck and non-slip pad. The mating faces of
  // the pad and bin are at +61 and -35 mm from the respective body origins.
  shell(rubber,graphite,[[15,135,89,16],[18,139.6,94,17],[26,139.6,94,17],[28,137,91,16]]);
  shell(paint,teal,[[27,135,89,15],[31,138.5,93,18],[50,138.5,93,18],[57,133,87,14]]);
  shell(paint,mint,[[56,131,85,12],[60,127,81,10]]);
  shell(rubber,black,[[59,83,67,8],[61,83,67,8]]);
  box(paint,graphite,0,0,7,198,140,24,5);
  cyl(metal,gunmetal,0,0,0,14,194,'y');
  for (const s of [-1,1]) {
    const x=s*115;
    // Free-running ball supports and retaining cups.
    cyl(paint,graphite,x,0,-1,21,34);
    cyl(metal,gunmetal,x,0,-20,18,12);
    cyl(metal,steel,x,0,-24.7,18.2,1.8);
    cyl(rubber,black,x,0,-21.3,18.1,1);
    put(rubber,0x202731,new T.SphereGeometry(18,32,16),x,0,-37);
    cyl(metal,gunmetal,0,s*78,0,20,15,'y');
    cyl(paint,graphite,0,s*88,0,19,7,'y');
    box(glass,black,s*138.7,0,41,1.1,144,20,.53);
    for (const t of [-1,1]) {
      box(paint,s>0?0x4a8c9e:0x742522,s*139.29,t*54,41,.19,30,10);
      box(light,s>0?0xdcffff:0xff4231,s*139.55,t*54,41,.66,28,8,.18);
      box(metal,steel,s*139.6,t*40,41,.8,2,10);
      for(let k=-2;k<=2;k++) box(paint,s>0?0x95cfce:0xc62325,
          s*139.91,t*54+5*k,41,.16,.38,7);
      box(rubber,black,s*89,t*93,40,52,1,14,.47);
      for (let k=0;k<5;k++) box(metal,gunmetal,s*(72+8*k),t*93.65,40,3.2,.7,10,.32);
      cyl(metal,steel,s*110,t*71,60,3,1.2,'z',20);
      cyl(paint,black,s*110,t*71,60.63,1.47,.12,'z',6);
    }
    for (let k=0;k<3;k++) box(paint,amber,s*139.8,s*(40+k*9),22,.4,5,6);
    // Two compact objective lenses flank the front range window.
    const y=s*21;
    cyl(metal,gunmetal,139,y,42,7.6,1,'x');
    cyl(paint,black,139.5,y,42,6.4,.17,'x');
    cyl(light,0x1ddde9,139.5,y,42,5.3,.5,'x');
    cyl(glass,0x0a233f,139.75,y,42,3.3,.27,'x');
    cyl(glass,black,139.87,y,42,2.35,.14,'x',20);
    cyl(light,0xb9ffff,139.95,y+1.3,43.6,.64,.1,'x',12);
    for (let k=0;k<2;k++) box(paint,0xf2fcf8,96+16*k,s*13,60.4,5.2,32,1,.25,0,0,s*.5);
    box(paint,0xf2fcf8,0,s*74,60.2,158,3,.9);
  }
  box(light,0x21e7ff,139.6,0,44,.8,16,4);
  box(paint,graphite,-139.5,0,41,.6,60,14);
  for (let i=-3;i<=3;i++) box(rubber,black,-139.85,i*8,41,.3,5,10);
  box(glass,graphite,-105,16,60.2,26,64,1,.45);
  for (let i=0;i<5;i++) box(i<4?light:metal,i<4?0x46f68a:gunmetal,-105,-5+10*i,60.8,14,6.6,.4);
  cyl(paint,0xffcb2f,-105,-42,60.2,13,.9);
  cyl(paint,0x931c13,-105,-42,60.71,9.6,.2);
  cyl(paint,0xff2912,-105,-42,60.8,9,.4);

  // Self-contained decals. The short bar pattern is a visual inventory label.
  function label(w,h,draw) {
    const canvas=document.createElement('canvas');
    canvas.width=w; canvas.height=h;
    draw(canvas.getContext('2d'));
    const map=new T.CanvasTexture(canvas);
    map.colorSpace=T.SRGBColorSpace;
    map.anisotropy=4;
    return new T.MeshStandardMaterial({map,roughness:.63,metalness:.05});
  }
  const plate=label(420,180,ctx=>{
    ctx.fillStyle='#07353c'; ctx.fillRect(0,0,420,180);
    ctx.fillStyle='#edfffe'; ctx.font='bold 119px Arial';
    ctx.fillText('RH 01',32,132);
    ctx.fillStyle='#fcb736'; ctx.fillRect(374,45,16,87);
  });
  for (const s of [-1,1]) {
    put(plate,0xffffff,new T.PlaneGeometry(32.2,13.8),105,s*48,60.18,0,0,s*q);
  }
  bake(group);

  // Raised ribs, open handles and stacked retaining lips of the tote.
  const ochre=0xca590b, yellow=0xffc736;
  shell(paint,ochre,[[-35,67,51,8],[-32,70,54,9],[-29,70,54,9]]);
  const stock=label(576,336,ctx=>{
    ctx.fillStyle='#fafaf1'; ctx.fillRect(0,0,576,336);
    ctx.fillStyle='#101d23'; ctx.font='bold 52px Arial';
    ctx.fillText('RH   06',36,64);
    ctx.font='bold 32px Arial'; ctx.fillText('BEARINGS',364,60);
    for (let i=0,x=36;x<532;i++) {
      const w=5+(i*7%19)%5*3;
      ctx.fillRect(x,86,w,149); x+=w+5+(i*11%17)%5;
    }
    ctx.font='bold 48px Consolas, monospace'; ctx.fillText('0 218 040  06',36,303);
    ctx.fillStyle='#056f6b'; ctx.fillRect(448,262,94,39);
  });
  for(const s of [-1,1]) {
    box(paint,amber,0,s*52.1,0,138,3.8,62,1.1);
    box(paint,amber,s*67,0,-6,4,100,50,1);
    for(const t of [-1,1]) box(paint,amber,s*67,t*36,24,4,28,12,.9);
    for(const [z,h,c] of [[-27,6,ochre],[27.5,3,ochre],[32,6,yellow]]) {
      box(paint,c,0,s*54,z,148,8,h,.75);
      box(paint,c,s*70,0,z,8,100,h,.85);
    }
    for(const x of [-66,-37,37,66]) box(paint,yellow,x,s*55,0,4.4,4.4,56,.7);
    for(const y of [-46,-26,26,46]) box(paint,yellow,s*70,y,0,4,4,56,.7);
    box(paint,0xf8f7eb,0,s*54.5,0,48,1,28,.42);
    put(stock,0xffffff,new T.PlaneGeometry(47.7,27.7),0,s*55.22,0,q,0,s>0?pi:0);
  }
  box(rubber,graphite,0,0,-14,130,100,32,1.5);

  // The two turquoise sleeves sit 5 mm lower. Each race has an open bore,
  // machined flanges, a recessed dark seal and a raised steel inner ring.
  for(const x of [-41,0,41]) for(const y of [-24,24]) {
    const h=x===0?22:27;
    spin(metal,gunmetal,x,y,h,[[17,-h],[17,-1.8]],'z',44);
    spin(x===0?paint:metal,x===0?teal:steel,x,y,h,
      [[16.9,-2],[18.5,-2],[19,-1.5],[19,1.4],[18.4,2],[12.4,2],[12,1.6]],'z',44);
    ring(x===0?paint:metal,x===0?0x086f69:gunmetal,x,y,h+1.98,13.4,.17,'z',36);
    spin(rubber,graphite,x,y,h,[[12,1],[12,2.6],[11.7,3],[8.75,3]],'z',44);
    spin(metal,gunmetal,x,y,h,[[9,2.7],[9,3.6],[8.55,4],[6.45,4],[6,3.65]],'z',40);
    spin(paint,black,x,y,h,[[6.1,3.6],[6.1,4.4],[5.65,4.4],[5.65,-h]],'z',32);
    cyl(rubber,black,x,y,2.1,6,.22,'z',24);
  }
  bake(bin);

  return {group,bin,roll(leftAngle,rightAngle) {
    left.rotation.y=leftAngle;
    right.rotation.y=rightAngle;
  }};
};
