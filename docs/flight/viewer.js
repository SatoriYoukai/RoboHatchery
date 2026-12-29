(async function(){
"use strict";
const $=s=>document.querySelector(s), all=s=>Array.from(document.querySelectorAll(s));
const query=new URLSearchParams(location.search), lang=()=>en?"en":"zh";
let en=query.get("lang")==="en";
const tr=(zh,english)=>en?english:zh;
const icons={
  info:'<circle cx="12" cy="12" r="9"/><path d="M12 11v5m0-9v.5"/>',
  expand:'<path d="M4 9V4h5m6 0h5v5m0 6v5h-5m-6 0H4v-5"/>',
  exit:'<path d="M9 4v5H4m11-5v5h5m0 6h-5v5M4 15h5v5"/>',
  quality:'<rect x="2" y="5" width="20" height="14" rx="3"/><path d="M6 9v6m4-6v6m-4-3h4m4-3h1q3 0 3 3t-3 3h-1z"/>',
  cube:'<path d="m12 2 9 5v10l-9 5-9-5V7zM3 7l9 5 9-5m-9 5v10"/>',
  cart:'<path d="M4 15H2v-5h20v5h-2M8 15h8M7 10V5h10v5"/><circle cx="6" cy="16" r="2.4"/><circle cx="18" cy="16" r="2.4"/>',
  drone:'<path d="M5 5l14 14M5 19 19 5"/>'+[[5,5],[5,19],[19,5],[19,19]].map(([x,y])=>'<circle cx="'+x+'" cy="'+y+'" r="3.4"/>').join(""),
  map:'<rect x="3" y="3" width="18" height="18" rx="3"/><path d="M7 9h10v6H7z"/>',
  move:'<path d="M2 12h20M5 9l-3 3 3 3m14-6 3 3-3 3M12 2v20M9 5l3-3 3 3m-6 14 3 3 3-3"/>',
  plus:'<path d="M4 12h16m-8-8v16"/>', minus:'<path d="M4 12h16"/>',
  reset:'<circle cx="12" cy="12" r="7"/><path d="M2 12h5m10 0h5M12 2v5m0 10v5"/>',
  trace:'<path d="M5 17v-4a4 4 0 0 1 4-4h6a4 4 0 0 0 4-4"/><circle cx="5" cy="19" r="2"/><circle cx="19" cy="4" r="2"/>',
  close:'<path d="M5 5l14 14M19 5 5 19"/>',
  play:'<path d="M7 4 20 12 7 20Z" fill="currentColor"/>',
  pause:'<path d="M8 5v14M16 5v14" stroke-width="4"/>',
  replay:'<path d="M4 10a8 8 0 1 1 2 8M4 4v6h6"/>'
};
function icon(k){return '<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.75" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true">'+icons[k]+'</svg>';}
for(const el of all("[data-icon]")) el.insertAdjacentHTML("afterbegin",icon(el.dataset.icon));
for(const el of all("[data-en]")) el.dataset.zh=el.textContent;
for(const el of all("[data-label]")) el.dataset.zhLabel=el.getAttribute("aria-label");
if(/^https?:/.test(location.protocol)&&/\/flight\//.test(location.pathname)){
  const a=document.createElement("a");a.className="brand";a.id="brand";
  a.innerHTML=$("#brand").innerHTML;$("#brand").replaceWith(a);
}
function localize(){
  document.documentElement.lang=en?"en":"zh-CN";
  document.title=tr("仓库里的空地协作","Warehouse air–ground replay")+" · RoboHatchery";
  for(const el of all("[data-en]")) el.textContent=tr(el.dataset.zh,el.dataset.en);
  for(const el of all("[data-title]")){
    el.title=tr(el.dataset.title,el.dataset.enTitle);
    el.setAttribute("aria-label",el.title);
  }
  for(const el of all("[data-label]")) el.setAttribute("aria-label",tr(el.dataset.zhLabel,el.dataset.label));
  $("#lang").textContent=tr("EN","中");
  if($("a#brand")) $("#brand").href="../?lang="+lang();
}
localize();
const canvas=$("#world"), play=$("#play"), slider=$("#seek"), dialog=$("#details");
let scene;
try{
  scene=await buildScene(canvas);
  if(!window.RECORDS) throw Error("Missing records");
}catch(error){
  console.error(error);
  $("#loading").innerHTML=tr("无法载入三维场景。请确认浏览器已启用 WebGL 2，并保留完整的回放目录。","Unable to load the 3D scene. Check WebGL 2 support and keep the replay folder intact.")+'<br><a href="'+tr("../media/warehouse-zh.mp4","../media/warehouse.mp4")+'">'+tr("观看视频","Watch the video")+'</a>';
  return;
}
const views=["scene","drone","cart","map"];
let playing=!query.has("t")&&!matchMedia("(prefers-reduced-motion: reduce)").matches;
let t=Number(query.get("t"))||0, view=views.includes(query.get("view"))?query.get("view"):"scene";
let record, events=[], speed=1, pending=false, last=0, chapter=-1;
function select(run){
  record=RECORDS[run];scene.load(record);
  for(const b of all("[data-run]")) b.setAttribute("aria-pressed",b.dataset.run===run);
  slider.max=record.total_s;
  $("#time span").textContent=record.total_s.toFixed(2);
  labels();
}
function labels(){
  chapter=-1;
  const local=record.mode==="local";
  const sec=id=>record.events.find(e=>e.event===id).t;
  events=[
    [0,tr("出发","Start"),local?tr("无人车立即驶向北通道，不等空中报告。","The cart heads north without waiting for the scan."):tr("无人机飞向货架上方，车在起点等待。","The cart waits while the drone flies over the rack.")],
    [sec("sample"),tr("空中测距","Scan"),local?tr("无人机测出北侧有障碍，车未采用报告。","The drone sees a blocked north aisle. The cart ignores its report."):tr("北侧射线击中托盘货物，南侧落地。车走南侧。","The north ray hits cargo. The south ray reaches the floor. The cart goes south.")],
    ...(local?[[sec("detour"),tr("改道","Reroute"),tr("车前方约 0.446 米处有障碍，折返改走南侧。","The cart detects cargo 0.446 m ahead and backtracks to the south aisle.")]]:[]),
    [sec("dock"),tr("到站","Dock"),tr("货箱到达对侧站点，随车原箱返回。","The bin reaches the far dock and returns on the cart.")],
    [sec("stop"),tr("回库","Home"),tr("车已停稳。行驶 "+record.distance_m.toFixed(2)+" 米，未碰到货架和托盘。","Stopped after "+record.distance_m.toFixed(2)+" m. No contact with the rack or pallet.")]
  ];
  $("#jumps").replaceChildren();$("#marks").replaceChildren();
  for(const [when,title] of events){
    const b=document.createElement("button");
    b.innerHTML=title+" <small>"+when.toFixed(2)+" s</small>";
    b.onclick=()=>seek(when);
    $("#jumps").append(b);
    if(when>0&&when<record.total_s){
      const mark=document.createElement("i");
      mark.style.left=100*when/record.total_s+"%";$("#marks").append(mark);
    }
  }
  const {fresh:f,local:l}=RECORDS;
  $("#comparison").innerHTML=[[tr("空地协作","Air + ground"),f],[tr("仅用车载测距","Onboard only"),l]].map(([name,r])=>"<div>"+name+"<b>"+r.total_s.toFixed(2)+" s · "+r.distance_m.toFixed(2)+" m</b></div>").join("");
  const delta=(l.total_s-f.total_s).toFixed(2);
  $("#finding").textContent=tr("这次等待空中报告用去 4.20 秒，避开一次折返，总计早 "+delta+" 秒回库。","Waiting 4.20 s for the scan avoided a detour. The cart finished "+delta+" s sooner.");
  playState();
}
function playState(){
  play.innerHTML=icon(playing?"pause":"play");
  play.title=tr(playing?"暂停":"播放",playing?"Pause":"Play");
  play.setAttribute("aria-label",play.title);
}
function request(){ if(!pending){pending=true;requestAnimationFrame(frame);} }
function frame(now){
  pending=false;
  if(playing&&last) t+=speed*Math.min(.25,(now-last)/1000);
  last=now;
  t=Math.max(0,Math.min(t,record.total_s));
  if(t===record.total_s&&playing){playing=false;playState();}
  const {v,z}=scene.render(t);
  $("#velocity").textContent=v.toFixed(2);
  $("#elevation").textContent=z.toFixed(2);
  $("#time b").textContent=t.toFixed(2);
  slider.value=t;
  slider.style.setProperty("--at",100*t/record.total_s+"%");
  let current=0;
  for(let i=1;i<events.length;i++) if(t>=events[i][0]) current=i;
  if(chapter!==current){
    chapter=current;
    $("#chapter").textContent=events[current][1];
    $("#description").textContent=events[current][2];
    all("#jumps button").forEach((b,i)=>b.classList.toggle("active",i===current));
  }
  if(playing) request();
}
function seek(time){t=time;playing=false;playState();request();}
function switchView(v){
  view=v;scene.reset(v);
  for(const b of all("[data-view]")) b.setAttribute("aria-pressed",b.dataset.view===view);
  request();
}
function zoom(f){scene.zoom(f);request();}
play.onclick=()=>{if(t>=record.total_s)t=0;playing=!playing;last=0;playState();request();};
slider.oninput=()=>seek(+slider.value);
$("#rewind").onclick=()=>seek(0);
$("#speed").onclick=()=>{
  speed=({1:2,2:4,4:.5,"0.5":1})[speed];
  $("#speed").textContent=speed+"×";
};
$("#reset").onclick=()=>switchView(view);
$("#zoomIn").onclick=()=>zoom(.81);
$("#zoomOut").onclick=()=>zoom(1.23);
$("#trace").onclick=()=>{$("#trace").setAttribute("aria-pressed",scene.toggle());request();};
$("#quality").setAttribute("aria-pressed",scene.high);
$("#quality").onclick=()=>{
  scene.quality(!scene.high);$("#quality").setAttribute("aria-pressed",scene.high);request();
};
$("#lang").onclick=()=>{en=!en;localize();labels();request();};
$("#about").onclick=()=>{seek(t);dialog.showModal();};
dialog.onclick=e=>{if(e.target===dialog)dialog.close();};
if(!document.fullscreenEnabled) $("#expand").style.display="none";
$("#expand").onclick=async()=>{
  try{if(document.fullscreenElement) await document.exitFullscreen();
  else await document.documentElement.requestFullscreen();}catch{$("#expand").style.display="none";}
};
document.onfullscreenchange=()=>{
  const active=!!document.fullscreenElement;
  $("#expand").innerHTML=icon(active?"exit":"expand");
  $("#expand").setAttribute("aria-pressed",active);
};
for(const b of all("[data-view]")) b.onclick=()=>switchView(b.dataset.view);
for(const b of all("[data-run]")) b.onclick=()=>{if(b.dataset.run!==record.mode){t=0;last=0;select(b.dataset.run);request();}};
document.addEventListener("keydown",e=>{
  if(dialog.open||e.altKey||e.ctrlKey||e.metaKey)return;
  if(e.code==="Space"&&e.target.tagName!=="BUTTON")play.click();
  else if(e.key==="ArrowLeft"||e.key==="ArrowRight") seek(t+(e.key==="ArrowLeft"?-1:1));
  else if("1234".includes(e.key)&&e.key.length===1)switchView(views[Number(e.key)-1]);
  else return;
  e.preventDefault();
});
const pointers=new Map();
const point=e=>({x:e.clientX,y:e.clientY});
const distance=(a,b)=>Math.hypot(a.x-b.x,a.y-b.y);
canvas.oncontextmenu=e=>e.preventDefault();
canvas.onpointerdown=e=>{
  canvas.setPointerCapture(e.pointerId);pointers.set(e.pointerId,point(e));
};
canvas.onpointermove=e=>{
  const old=pointers.get(e.pointerId);
  if(!old)return;
  const p=point(e);
  pointers.set(e.pointerId,p);
  const dx=p.x-old.x,dy=p.y-old.y;
  if(pointers.size>1){
    const second=[...pointers.values()].find(other=>other!==p);
    scene.zoom(distance(old,second)/Math.max(1,distance(p,second)));
    scene.pan(dx*.5,dy*.5);
  }else if(e.buttons===2||e.shiftKey) scene.pan(dx,dy);
  else scene.rotate(dx,dy);
  request();
};
canvas.onpointerup=canvas.onpointercancel=canvas.onlostpointercapture=e=>pointers.delete(e.pointerId);
canvas.addEventListener("wheel",e=>{
  e.preventDefault();
  zoom(Math.exp(Math.max(-.5,Math.min(.5,e.deltaY*(e.deltaMode===1?.035:.0012)))));
},{passive:false});
document.addEventListener("visibilitychange",()=>{last=0;});
canvas.addEventListener("webglcontextlost",e=>{
  e.preventDefault();playing=false;playState();
  $("#loading").textContent=tr("图形上下文已丢失，请刷新页面。","Graphics context lost. Reload to continue.");
  $("#loading").hidden=false;
});
new ResizeObserver(()=>{scene.resize();request();}).observe(canvas);
select(query.get("run")==="local"?"local":"fresh");
scene.resize();switchView(view);
$("#loading").hidden=true;
})();
