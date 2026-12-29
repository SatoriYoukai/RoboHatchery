import { translations } from './translations.js';

const $ = s => document.querySelector(s);
const repo = "https://github.com/SatoriYoukai/RoboHatchery";
const source = p => `${repo}/blob/main/${p.split("/").map(encodeURIComponent).join("/")}`;
const labels = {
  all:["All","全部"], recipe:["Recipes","配方"], robot:["Robots","机器人"], architecture:["Architectures","控制架构"],
  weights:["Weights","权重"], dataset:["Datasets","数据集"], task:["Tasks","任务"],
  benchmark:["Benchmarks","评测"], simulator:["Simulators","仿真器"]
};
const statuses = {any:["Status","收录状态"],tested:["Tested","已实测"],bundled:["Bundled","随仓提供"],upstream:["Upstream","上游链接"]};
const levels = {
  any:["Verification","验证深度"], source:["Source only","仅来源"], integrity:["Integrity only","仅校验"],
  loaded:["Loaded","已加载"], stepped:["Stepped","已步进"], evaluated:["Evaluated","已评测"], unknown:["Unspecified","未注明"]
};
const scope = {
  source:["Check the source for setup and terms. No local run is documented.","安装和使用条款见来源。此卡未记录本地运行。"],
  integrity:["File integrity was checked. Loading remains unverified.","已校验文件完整性，能否加载仍需另验。"],
  loaded:["The stated file or sample was loaded. Check the evidence for the exact coverage.","已加载指定文件或样本，覆盖范围见验证记录。"],
  stepped:["The simulation advanced. Task performance still needs evaluation.","仿真已实际步进，任务表现仍需评测。"],
  evaluated:["An evaluation was run. Check the evidence for outcomes, including failures.","已运行评测，具体结果和失败案例请查看验证记录。"],
  unknown:["The manifest does not specify a verification level.","此清单未注明验证深度。"]
};
const collectionNames = {
  airground:["Air & ground","空地协作"], probes:["Per-item checks","逐项复测"],
  any:["Source","来源"], independent:["Standalone","单独投稿"], menagerie:["Menagerie","Menagerie"],
  gymnasium:["Gymnasium","Gymnasium"], learning:["Learning","学习资源"], experience:["Experience","经验迁移"],
  "ecosystem-lerobot":["LeRobot code","LeRobot 代码"], "ecosystem-maniskill":["ManiSkill tasks","ManiSkill 任务"],
  "ecosystem-robosuite":["robosuite","robosuite"], "ecosystem-dmc":["DM Control","DM Control"]
};
const images = {"gantry-l2":"poster.jpg","g1-bridge":"walk.jpg",allegro:"allegro.png",g1:"g1.png",gantry:"poster.jpg"};
const videos = {"gantry-l2":"assembly.mp4","g1-bridge":"walk.mp4"};
const featured = ["gantry-l2","g1-bridge","feedback-replay","warehouse-survey","allegro","g1","mj-boston-dynamics-spot","gantry","commission-bench","phase-bc","gantry-ab","pick-demos"];


const paths = {
  pause:"M8 5v14M16 5v14",
  fullscreen:"M3 9V4h6M15 4h6v5M21 15v5h-6M9 20H3v-5",
  globe:"M21 12a9 9 0 1 1-18 0 9 9 0 1 1 18 0ZM3 12h18M12 3q-8 9 0 18 8-9 0-18Z",
  git:"M8 5a2 2 0 1 1-4 0 2 2 0 1 1 4 0ZM6 7v10m2 2a2 2 0 1 1-4 0 2 2 0 1 1 4 0Zm12-14a2 2 0 1 1-4 0 2 2 0 1 1 4 0ZM18 7q0 6-6 6t-6 4",
  search:"M17 10a7 7 0 1 1-14 0 7 7 0 1 1 14 0Zm-2 5 6 6",
  down:"M12 4v16M6 14l6 6 6-6",right:"M4 12h16M14 6l6 6-6 6",
  external:"M5 19 19 5M7 5h12v12",play:"M5 3 21 12 5 21Z",
  book:"M5 3h14v18H5zM5 17h14M9 3v14",
  copy:"M9 9h12v12H9zM15 5V3H3v12h2",link:"M9 15l6-6M14 14l-6 6a3 3 0 0 1-4-4l4-4M10 10l6-6a3 3 0 0 1 4 4l-4 4",
  close:"M5 5l14 14M5 19 19 5",all:"M3 3h7v7H3zM3 14h7v7H3zM14 3h7v7h-7zM14 14h7v7h-7z",
  robot:"M4 7h16v12H4zM12 7V3H9M9 12v2M15 12v2M1 11v4M23 11v4",
  task:"M4 5h16v16H4zM8 12l3 3 5-5M8 3h8",
  weights:"M3 8v8M7 5v14M17 5v14M21 8v8M7 12h10",
  architecture:"M9 3h6v6H9zM3 16h6v5H3zM15 16h6v5h-6zM12 9v3M6 16v-4h12v4",
  benchmark:"M4 20h17M6 16v-4M12 16V4M18 16V9",
  recipe:"M4 3h16v18H4zM8 8h8M8 12h8M8 16h4",
  dataset:"M3 6c0-5 18-5 18 0v12c0 5-18 5-18 0ZM3 6c0 5 18 5 18 0M3 12c0 5 18 5 18 0",
  simulator:"M3 7l9-5 9 5v10l-9 5-9-5ZM3 7l9 5 9-5M12 12v10"
};
function icon(name) {
  const ns = "http://www.w3.org/2000/svg";
  const svg = document.createElementNS(ns,"svg");
  svg.setAttribute("viewBox","0 0 24 24");
  svg.setAttribute("aria-hidden","true");
  const path = document.createElementNS(ns,"path");
  path.setAttribute("d",paths[name]);
  path.setAttribute("fill",name==="play" ? "currentColor" : "none");
  path.setAttribute("stroke","currentColor");
  path.setAttribute("stroke-width","1.75");
  path.setAttribute("stroke-linejoin","round");
  path.setAttribute("stroke-linecap","round");
  svg.append(path);
  return svg;
}
document.querySelectorAll("[data-icon]").forEach(i=>i.replaceWith(icon(i.dataset.icon)));


const initial = new URL(location.href).searchParams;
const recipeModes = {all:["All recipes","全部配方"],combined:["Combinations","组合配方"],cases:["Per-item checks","逐项复测"]};
const modeFrom = params=>params.get("kind")==="recipe" && Object.hasOwn(recipeModes,params.get("mode")) ? params.get("mode") : "all";
let recipeMode=modeFrom(initial);
let activeSearch=location.search;
const firstBatch = 6, pageSize = 12;
let zh = initial.get("lang")==="zh";
let resources = [], matches = [], limit=firstBatch, currentRun=0, skill=2, loaded=false;
let currentKind = Object.hasOwn(labels,initial.get("kind")) ? initial.get("kind") : "all";
const query = $("#query"), dialog=$("dialog");
query.value=initial.get("q") || "";
const inputs = {collection:$("#collection"), verification:$("#verification"), status:$("#status")};
const searchIndex = new Map(), byID = new Map(), recipesByItem = new Map();
const t = (english,chinese) => zh ? chinese : english;
const nameOf = r => zh && (r.title_zh || translations[r.id]?.[0]) || r.title;
const summary = r => zh && (r.summary_zh || translations[r.id]?.[1]) || r.summary;
const find = id => byID.get(id);
const collectionOf = r=>r.collection || "independent";
const collectionName = id=>Object.hasOwn(collectionNames,id) ? collectionNames[id] : [id,id];
const levelOf = r=>Object.hasOwn(scope,r.verification) ? r.verification : "unknown";
// Extra cards need only a manifest. Do not fetch off-site images or embed contributor markup.
function media(r,key){
  const hint=r[key];
  const legacy=key==="video"?videos:images;
  const pattern=key==="video"?/^docs\/media\/[A-Za-z0-9][A-Za-z0-9_-]*\.mp4$/:
    /^docs\/media\/[A-Za-z0-9][A-Za-z0-9_-]*\.(?:jpg|png|webp)$/;
  if(typeof hint==="string" && pattern.test(hint)) {
    return hint.slice("docs/media/".length);
  }
  return Object.hasOwn(legacy,r.id) ? legacy[r.id] : null;
}
function rank(r) {
  const slot=featured.indexOf(r.id);
  if(slot>=0) return slot;
  if(r.video) return 20;
  if(r.status==="bundled") return 45;
  return {evaluated:40,stepped:50,loaded:60,integrity:70,source:80}[levelOf(r)] ?? 90;
}
const tag = (what,cls="",...children) => {
  const el=document.createElement(what);
  el.className=cls;
  el.append(...children);
  return el;
};
function link(text,href,cls="textlink") {
  if(!/^(https:\/\/|#r\/)/.test(href)) return tag("span","",text);
  const a=tag("a",cls,text);
  a.href=href;
  if(cls==="textlink") a.append(icon("external"));
  return a;
}
function controls(target,options,selected,change) {
  target.replaceChildren(...options.map(([id,...body])=>{
    const b=tag("button","",...body);
    b.setAttribute("aria-pressed",id===selected);
    b.onclick=()=>{
      for(const child of target.children) child.setAttribute("aria-pressed",child===b);
      change(id);
    };
    return b;
  }));
}
async function copy(b,text) {
  if(b.disabled) return;
  try {
    await navigator.clipboard.writeText(text);
    const previous=[...b.childNodes];
    b.replaceChildren(t("Copied","已复制"));
    b.disabled=true;
    setTimeout(()=>{b.replaceChildren(...previous); b.disabled=false;},1400);
  } catch {
    window.prompt(t("Copy this text","请复制以下内容"),text);
  }
}
function terminal(text) {
  const b=tag("button","",icon("copy"),t("Copy","复制"));
  b.onclick=()=>copy(b,text);
  return tag("div","terminal",tag("pre","",text),b);
}
const statusMark = r=>tag("span",`status ${r.status}`,t(...statuses[r.status]));
function levelMark(r) {
  const level = levelOf(r);
  const mark=tag("span","level "+level,t(...levels[level]));
  mark.title=t(...scope[level]);
  return mark;
}
const recipeType = r=>r.cases?"cases":"combined";
const recipeLabel = r=>r.cases?["Per-item checks","逐项复测配方"]:["Combined recipe","组合配方"];
const category = r=>tag("span","kind",icon(r.kind),t(...(r.kind==="recipe"?recipeLabel(r):labels[r.kind])));
const resourceURL = id=>"#r/"+encodeURIComponent(id);
const caseURL = (recipe,id)=>resourceURL(recipe.id)+"?case="+encodeURIComponent(id);
function card(r) {
  const a=link("",resourceURL(r.id),"card");
  const pic=media(r,"preview");
  if(pic) {
    const img=tag("img");
    img.alt="";
    img.loading="lazy";
    img.decoding="async";
    const style=r.preview?"contribution":pic==="poster.jpg"?"gantry":pic.split(".")[0];
    const preview=tag("div","preview "+style,img);
    if(r.collection==="menagerie") preview.classList.add("model");
    // Only start the blurred background once the lazy image has actually loaded.
    img.onload=()=>preview.style.setProperty("--asset",`url("${img.src}")`);
    img.onerror=()=>preview.remove();
    img.src="media/"+pic;
    a.append(preview);
  }
  const kind=category(r);
  kind.style.width="100%";
  if(r.cases) {
    const n=Object.keys(r.cases).length;
    kind.append(tag("span","case-count",t(`${n} cases`,`${n} 项`)));
  }
  kind.append(tag("span","corner",icon(media(r,"video")?"play":"right")));
  const mark=levelOf(r)==="unknown" ? statusMark(r) : levelMark(r);
  a.append(tag("div","inner",kind,tag("h3","",nameOf(r)),tag("p","desc",summary(r)),
    tag("div","meta",tag("span","",r.maker),mark)));
  return a;
}
function indexCard(r) {
  byID.set(r.id,r);
  searchIndex.set(r,[
    r.id,r.title,r.summary,r.title_zh,r.summary_zh,r.maker,r.license,r.kind,labels[r.kind],
    translations[r.id],r.tags,r.compatibility,r.collection,collectionName(collectionOf(r)),r.verification,
    r.kind==="recipe"?recipeLabel(r):""
  ].join(" ").toLowerCase());
}

function dependencies(r) {
  const found=new Set();
  function visit(id) {
    const item=find(id);
    if(!item || found.has(item)) return;
    found.add(item);
    item.requires.forEach(visit);
  }
  r.requires.forEach(visit);
  return found;
}

// Mirror catalog recipes: a case includes its own prerequisites and the recipe's
// shared dependencies. Other cases in the same recipe are independent runs.
function indexRecipe(recipe) {
  if(recipe.kind!=="recipe" || recipe.status!=="tested" || !recipe.evidence) return;
  const shared=dependencies(recipe);
  const record=(item,target)=>{
    if(!recipesByItem.has(item)) recipesByItem.set(item,new Map());
    const links=recipesByItem.get(item);
    if(!links.has(recipe)) links.set(recipe,[]);
    if(target) links.get(recipe).push(target);
  };
  if(!recipe.cases) {
    for(const item of shared) record(item);
    return;
  }
  for(const id of Object.keys(recipe.cases)) {
    const target=find(id);
    if(!target || target.version!==recipe.cases[id]) continue;
    for(const item of new Set([target,...dependencies(target),...shared])) record(item,target);
  }
}

function selectors() {
  const groups=[...new Set(resources.map(collectionOf))].sort();
  const makers=[...new Set(resources.map(r=>r.maker))].sort();
  const available=new Set(resources.map(levelOf));
  const options={
    verification:Object.entries(levels).filter(([id])=>id==="any" || available.has(id)),
    status:Object.entries(statuses)
  };
  const previousSource=inputs.collection.value || initial.get("collection");
  const groupOptions=(label,entries)=>{
    const bucket=tag("optgroup");
    bucket.label=label;
    for(const [id,name] of entries) bucket.append(new Option(name,id,false,id===previousSource));
    return bucket;
  };
  inputs.collection.replaceChildren(
    new Option(t(...collectionNames.any),"any"),
    groupOptions(t("Collections","来源组"),groups.map(id=>[id,t(...collectionName(id))])),
    groupOptions(t("Creators","提供者"),makers.map(maker=>["maker:"+maker,maker]))
  );
  for(const key of Object.keys(options)) {
    const input=inputs[key];
    const previous=input.value || initial.get(key);
    input.replaceChildren(...options[key].map(([id,label])=>new Option(t(...label),id,false,id===previous)));
  }
}

function saveFilters() {
  const url=new URL(location.href);
  const values={q:query.value.trim(),kind:currentKind==="all"?"":currentKind};
  values.mode=recipeMode==="all"?"":recipeMode;
  for(const [key,input] of Object.entries(inputs)) values[key]=input.value==="any"?"":input.value;
  for(const [key,value] of Object.entries(values)) {
    if(value) url.searchParams.set(key,value);
    else url.searchParams.delete(key);
  }
  url.hash="library";
  history.replaceState(null,"",url);
  activeSearch=location.search;
}

function addCards(start) {
  const cards=matches.slice(start,limit).map(card);
  $("#cards").append(...cards);
  const shown=start+cards.length;
  const next=Math.min(pageSize,matches.length-shown);
  $(".paging").hidden=matches.length<=firstBatch;
  $("#progress").textContent=t(`Showing ${shown} of ${matches.length}`,`已显示 ${shown} / ${matches.length} 项`);
  $("#more").hidden=!next;
  $("#more").replaceChildren(t(`Show ${next} more`,`再看 ${next} 项`),icon("down"));
  if(start) cards[0]?.focus({preventScroll:true});
}

function list() {
  if(!loaded) return;
  const {collection,verification,status}=inputs;
  const term=query.value.trim().toLowerCase();
  const words=term.split(/\s+/);
  const counts=new Map();
  matches=resources.filter(r=>{
    if(collection.value!=="any" && collection.value!==collectionOf(r) && collection.value!=="maker:"+r.maker) return false;
    if(verification.value!=="any" && verification.value!==levelOf(r)) return false;
    if(status.value!=="any" && status.value!==r.status) return false;
    if(!words.every(w=>searchIndex.get(r).includes(w))) return false;
    counts.set(r.kind,(counts.get(r.kind)||0)+1);
    counts.set("all",(counts.get("all")||0)+1);
    if(r.kind==="recipe") counts.set(recipeType(r),(counts.get(recipeType(r))||0)+1);
    if(currentKind==="recipe" && recipeMode!=="all" && recipeType(r)!==recipeMode) return false;
    return currentKind==="all" || currentKind===r.kind;
  });
  if(byID.has(term)) matches.sort((a,b)=>Number(b.id===term)-Number(a.id===term));
  const filtered=!!term || currentKind!=="all" || Object.values(inputs).some(i=>i.value!=="any");
  $("#reset").hidden=!filtered;
  const modes=$("#recipe-modes");
  modes.hidden=currentKind!=="recipe";
  for(const button of modes.children) {
    const mode=button.dataset.mode;
    button.querySelector("small").textContent=counts.get(mode==="all"?"recipe":mode)||0;
    button.setAttribute("aria-pressed",mode===recipeMode);
  }
  $("#count").textContent=filtered ? `${matches.length} / ${resources.length}` : resources.length;
  for(const button of $("#filters").children) {
    const count=counts.get(button.dataset.kind)||0;
    button.querySelector("small").textContent=count;
    button.setAttribute("aria-pressed",button.dataset.kind===currentKind);
  }
  for(const input of Object.values(inputs)){
    input.classList.toggle("active",input.value!=="any");
    input.title=input.selectedOptions[0]?.textContent || "";
  }
  $("#cards").replaceChildren();
  addCards(0);
  if(!matches.length){
    const clear=tag("button","",t("Reset filters","重置筛选"));
    clear.onclick=reset;
    $("#cards").append(tag("p","notice",t("No results. ","未找到匹配的资源。"),clear));
  }
}
function filter() {
  if(!loaded) return;
  if(currentKind!=="recipe") recipeMode="all";
  limit=firstBatch;
  saveFilters();
  list();
}
function reset() {
  currentKind="all";
  query.value="";
  for(const input of Object.values(inputs)) input.value="any";
  filter();
  query.focus();
}
$("#reset").onclick=reset;
query.oninput=filter;
for(const input of Object.values(inputs)) input.onchange=filter;
$("#more").onclick=()=>{
  const start=limit;
  limit+=pageSize;
  addCards(start);
};
document.addEventListener("keydown",e=>{
  if(e.key==="/" && !e.altKey && !e.ctrlKey && !e.metaKey && !dialog.open && e.target!==query){
    e.preventDefault(); $("#library").scrollIntoView();query.focus();
  }
});


function casePicker(recipe,requested) {
  const ids=Object.keys(recipe.cases);
  const picker=tag("select");
  picker.id="case-picker";
  picker.setAttribute("aria-label",t("Resource to recheck","复测对象"));
  for(const id of ids) {
    const item=find(id);
    picker.append(new Option(item ? nameOf(item)+" · "+id : id,id));
  }
  if(requested!==null) picker.value=requested;
  const result=tag("div","selected-case");
  function show() {
    const item=find(picker.value);
    if(!item || item.version!==recipe.cases[item.id]) {
      result.replaceChildren(tag("p","",t("This case or version is unavailable. Choose another item.",
        "当前对象或版本不在此配方中，请重新选择。")));
      return;
    }
    const evidence=tag("div","src",link(nameOf(item),resourceURL(item.id),"resource-link"),levelMark(item));
    if(item.evidence) evidence.append(link(t("Case evidence","单项记录"),source(item.evidence)));
    result.replaceChildren(evidence,tag("code","digest",item.id+"@"+item.version),tag("p","",summary(item)),
      tag("h4","",t("Inspect this plan without running it","查看单项计划（不执行）")),
      terminal(`python -m catalog plan ${recipe.id} --case ${item.id}`),
      tag("h4","",t("Rerun this item","复测这一项")),
      tag("p","",t("Check the prerequisites, licenses and output paths before running these commands.",
        "请先核对环境要求、许可与输出目录，再执行下列命令。")),terminal(item.commands.join("\n")));
  }
  picker.onchange=()=>{
    history.replaceState(null,"",caseURL(recipe,picker.value));
    show();
  };
  show();
  return tag("section","case-picker",
    tag("h3","",t(`Choose one of ${ids.length} cases`,`选择复测对象（共 ${ids.length} 项）`)),
    tag("p","",t("Each item was checked separately. Compatibility between items remains untested.",
      "每个对象分别复测，项与项之间的兼容性需要另验。")),picker,result);
}

function recipeLinks(item) {
  const panel=tag("section","recipe-links",tag("h3","",t("Tested recipes","实测配方")));
  for(const [recipe,targets] of recipesByItem.get(item)) {
    const selected=targets.includes(item)?item:targets[0];
    const href=selected ? caseURL(recipe,selected.id) : resourceURL(recipe.id);
    const row=link("",href,"recipe-link");
    const mode=selected?t("Per-item","逐项复测"):t("Combined","组合配方");
    row.append(tag("span","",mode),tag("strong","",nameOf(recipe)),icon("right"));
    if(selected && selected!==item) {
      row.append(tag("small","",t(`Dependency of ${targets.length} cases. Open ${nameOf(selected)}.`,
        `本资源是 ${targets.length} 项的依赖。查看「${nameOf(selected)}」。`)));
    }
    panel.append(row);
  }
  panel.append(tag("details","",tag("summary","",t("Find recipes from the CLI","在本地查找配方")),
    terminal(`python -m catalog recipes ${item.id}`)));
  return panel;
}

function detail(r,box,requested) {
  const heading=tag("h2","",nameOf(r));
  heading.id="heading";
  const version=tag("code","",r.version.length>20 ? r.version.slice(0,10)+"…" : r.version);
  version.title=r.version;
  const info=tag("div","badges",statusMark(r),tag("span","",r.maker),version,
    r.license_url ? link(r.license,r.license_url) : tag("span","",r.license));
  const manifest=r.collection ? `catalog/collections/${r.collection}.json` : `catalog/resources/${r.id}.json`;
  const src=tag("div","src",link(t("Source","来源"),r.source),
    link(t("Manifest","资源清单"),source(manifest)));
  if(r.evidence) src.append(link(t("Evidence","验证记录"),source(r.evidence)));
  const identity=tag("div","identity",category(r),tag("code","",r.id));
  if(r.collection) identity.append(tag("span","",t(...collectionName(r.collection))));
  box.append(identity,heading,info,tag("p","",summary(r)),
    tag("div","scope",levelMark(r),tag("span","",t(...scope[levelOf(r)]))),src);
  const movie=media(r,"video"),poster=media(r,"preview");
  if(movie){
    const video=tag("video");
    video.controls=true;
    video.playsInline=true;
    video.preload=poster?"none":"metadata";
    if(poster) video.poster="media/"+poster;
    video.src=r.id==="warehouse-survey"?filmSource():"media/"+movie;
    video.setAttribute("aria-label",nameOf(r));
    box.append(video);
    if(r.id==="warehouse-survey"){
      const cover=$("#flight-play").cloneNode(true);
      cover.removeAttribute("id");
      cover.removeAttribute("aria-controls");
      box.append(tag("div","warehouse",video,cover));
      filmControls(video,cover);
      const viewer=$("#flight-viewer").cloneNode(true);
      viewer.removeAttribute("id");
      const clip=tag("a","textlink",icon("play"),t("8 s preview","8 秒预览"));
      clip.href="media/warehouse-preview.mp4";
      src.append(clip,viewer);
      box.append(tag("p","",t(
        "When the north aisle was open, waiting for the drone cost 4.20 s. A fixed sensor at 1.5 m let the cart finish in 28.42 s on all three layouts. The 3D viewer plays back recorded motion from a simulation with known positions and ideal range sensing.",
        "北路畅通时，等无人机反而多花 4.20 秒。把传感器固定在 1.5 米高处，三种布局都只用 28.42 秒。交互回放读取仿真轨迹，实验假定位姿已知，测距理想。")));
      box.append(link(t("Earlier aisle study","查看早期通道对照实验"),resourceURL("airground-aisles"),"resource-link"));
    }
    if(r.id==="airground-aisles"){
      box.append(tag("div","links",link(t("Drone and cart in one 3D scene","查看同一场景中的无人机与小车"),resourceURL("warehouse-survey"),"resource-link")));
    }
    if(r.id==="g1-bridge") box.append(tag("p","",t(
      "Matching joint names alone led to a fall at 3.18 s. With 29 pairs of servo gains adjusted, the same policy traveled 3.40 m in six seconds. At a 1.5 m/s command, it veered out of lane.",
      "仅匹配关节名称时，3.18 秒触发跌倒判定。调整 29 对伺服增益后，同一策略在 6 秒内走了 3.40 米。速度指令提高到 1.5 米/秒时，模型仍会偏离规定通道。")));
  } else if(poster){
    const still=tag("img");still.src="media/"+poster;still.alt=nameOf(r);
    box.append(still);
    if(!r.preview && ["allegro","g1"].includes(r.id)){
      const button=tag("button","button more",t("Play motion","播放动作"));
      button.onclick=()=>{
        const play=still.src.endsWith(".png");
        still.src=`media/${r.id}.${play?"gif":"png"}`;
        button.textContent=play?t("Stop","停止"):t("Play motion","播放动作");
      };
      box.append(button);
    }
  }
  const section=(title,...nodes)=>box.append(tag("h3","",title),...nodes);
  const commands=()=>{
    if(r.commands.length) section(t("Commands","运行命令"),
      tag("p","",t("Review the manifest and prerequisites first. Run from the project directory after setup.",
        "请先检查资源清单和前置条件。安装后在项目根目录运行。")),terminal(r.commands.join("\n")));
  };
  if(r.cases) {
    box.append(casePicker(r,requested));
    const defaults=tag("details","default-plan",
      tag("summary","",t("Default recipe plan","查看配方的默认计划")),
      tag("p","",t("The default commands can run a whole group or a representative example. Use the selector above for a specific item.",
        "默认命令可能运行整组，也可能只运行一个代表样例。复测指定对象时请使用上方的单项命令。")),
      terminal(`python -m catalog plan ${r.id}`));
    if(r.commands.length) defaults.append(tag("h4","",t("Default commands","默认运行命令")),terminal(r.commands.join("\n")));
    box.append(defaults);
  }
  else if(r.kind==="recipe") commands();
  if(recipesByItem.has(r)) box.append(recipeLinks(r));
  const group=(title,items)=>{
    if(!items.length) return;
    const links=tag("div","resource-links");
    const more=tag("button","resource-link expand");
    let offset=0;
    function reveal() {
      const next=items.slice(offset,offset+pageSize).map(x=>link(nameOf(x),resourceURL(x.id),"resource-link"));
      more.remove();
      links.append(...next);
      if(offset) next[0].focus({preventScroll:true});
      offset+=next.length;
      if(offset<items.length) {
        more.textContent=t(`Show more (${items.length-offset} left)`,`查看更多（还剩 ${items.length-offset} 项）`);
        links.append(more);
      }
    }
    more.onclick=reveal;
    reveal();
    section(title,links);
  };
  const deps=r.requires.map(find).filter(Boolean);
  group(r.cases?t("Shared dependencies","共同依赖"):t("Direct dependencies","直接依赖"),deps);
  group(t("Further dependencies","间接依赖"),[...dependencies(r)].filter(x=>!deps.includes(x)));
  group(t("Used by","被以下资源引用"),resources.filter(x=>x.requires.includes(r.id) && !recipesByItem.get(r)?.has(x)));
  if (r.interface) {
    const terms=Object.entries(r.interface).flatMap(([key,value])=>[tag("dt","",key),tag("dd","",value)]);
    section(t("Control interface","控制接口"),tag("dl","",...terms));
  }
  if(r.kind==="recipe"){
    if(!r.cases) section(t("Plan locally","本地检查配方"),terminal(`python -m catalog plan ${r.id}`));
  } else {
    section(t("Inspect locally","本地查看"),terminal(`python -m catalog show ${r.id}`));
    commands();
  }
  const tagFilter=label=>{
    const button=tag("button","tag",icon("search"),label);
    button.title=t("Find resources","查找资源");
    button.onclick=()=>{
      dismiss();
      currentKind="all";
      for(const input of Object.values(inputs)) input.value="any";
      query.value=label;
      filter();
      $("#library").scrollIntoView();
      query.focus({preventScroll:true});
    };
    return button;
  };
  section(t("Compatibility tags","兼容标签"),tag("div","resource-links",...r.compatibility.map(tagFilter)));
  const related=resources.filter(x=>x!==r && x.compatibility.some(k=>r.compatibility.includes(k)));
  group(t("Same tags · check interfaces before reuse","相同标签 · 复用前请核对接口"),related);
  if(r.tags.length) section(t("Explore topics","相关主题"),tag("div","resource-links",...r.tags.map(tagFilter)));
  if(r.artifacts.length){
    section(t("Files · SHA-256","文件及 SHA-256"));
    for(const file of r.artifacts){
      box.append(tag("div","hash",link(file.path,file.url||source(file.path),"file"),`${file.bytes.toLocaleString()} B`),
        tag("code","digest",file.sha256));
    }
  }
  if(r.external_artifacts?.length) {
    section(t("External files · manual download","外部文件 · 手动下载"),
      tag("p","",t("Review upstream terms first. These files are outside catalog fetch.",
        "请先查阅上游许可。catalog fetch 不会下载这些外部文件。")));
    for(const file of r.external_artifacts){
      box.append(tag("div","hash",link(file.url,file.url,"file"),`${file.bytes.toLocaleString()} B`),
        tag("code","digest",file.sha256));
    }
  }
  const report=new URL(repo+"/issues/new");
  report.searchParams.set("template","reproduction.md");
  report.searchParams.set("title","[Rollout] "+r.id);
  box.append(tag("div","links contribute",
    link(t("Report a run","反馈复测结果"),report.href),
    link(t("Contribute a resource","贡献资源"),source("CONTRIBUTING.md")+"#share-a-resource")));
}
function route() {
  if(!location.hash.startsWith("#r/")){
    dialog.close();
    $("#detail").replaceChildren();
    return;
  }
  if(!loaded) return;
  const [id,options]=location.hash.slice(3).split("?");
  const box=$("#detail"),r=find(id);
  box.replaceChildren();
  if(r) detail(r,box,new URLSearchParams(options).get("case"));
  else box.append(tag("p","",t("Resource not found","未找到该资源")));
  $("#movie").pause();
  $("#flight-movie").pause();
  if(!dialog.open) dialog.showModal();
  dialog.scrollTop=0;
  $("#close").focus({preventScroll:true});
}
function dismiss() {
  history.replaceState(null,"",location.pathname+location.search);
  route();
}
window.addEventListener("hashchange",route);
// A tag search and the list it came from can both have the same #library hash.
window.addEventListener("popstate",()=>{
  if(!loaded || activeSearch===location.search) return;
  activeSearch=location.search;
  const params=new URLSearchParams(activeSearch);
  zh=params.get("lang")==="zh";
  query.value=params.get("q") || "";
  currentKind=Object.hasOwn(labels,params.get("kind")) ? params.get("kind") : "all";
  recipeMode=modeFrom(params);
  for(const [key,input] of Object.entries(inputs)) {
    input.value=params.get(key) || "any";
    if(!input.value) input.value="any";
  }
  limit=firstBatch;
  render();
});
dialog.oncancel=e=>{e.preventDefault();dismiss();};
dialog.onclick=e=>{if(e.target===dialog)dismiss();};
$("#close").onclick=dismiss;
$("#permalink").onclick=e=>{
  const url=new URL(location.href);
  url.search=zh ? "?lang=zh" : "";
  copy(e.currentTarget,url.href);
};
const warehouseFilm=$("#flight-movie");
const filmSource=()=>t("media/warehouse.mp4","media/warehouse-zh.mp4");
function syncFilm(){
  const next=filmSource();
  if(warehouseFilm.getAttribute("src")===next) return;
  const time=warehouseFilm.currentTime,resume=!warehouseFilm.paused;
  warehouseFilm.src=next;
  if(time>0) warehouseFilm.currentTime=time;
  if(resume) warehouseFilm.play().catch(()=>{});
}
// Keep controls below the film so they never cover the embedded captions.
function filmControls(video,cover){
  const frame=video.parentElement;
  video.controls=false;
  cover.hidden=false;
  const toggle=tag("button"),seek=tag("input"),clock=tag("output"),full=tag("button","",icon("fullscreen"));
  seek.type="range";
  seek.min="0";
  seek.max="0";
  seek.step="0.1";
  full.hidden=!(frame.requestFullscreen || video.webkitEnterFullscreen);
  const panel=tag("div","film-controls",toggle,seek,clock,full);
  panel.hidden=true;
  frame.append(panel);
  const stamp=s=>Math.floor(s/60)+":"+String(Math.floor(s%60)).padStart(2,"0");
  const update=()=>{
    const duration=Number.isFinite(video.duration)?video.duration:0;
    seek.max=String(duration);
    seek.value=String(video.currentTime);
    clock.value=stamp(video.currentTime)+" / "+stamp(duration);
    seek.ariaLabel=t("Film position","影片进度");
    seek.setAttribute("aria-valuetext",clock.value);
    full.ariaLabel=t("Toggle fullscreen","切换全屏");
    toggle.ariaLabel=video.paused?t("Play","播放"):t("Pause","暂停");
    toggle.replaceChildren(icon(video.paused?"play":"pause"));
  };
  const start=()=>{
    cover.hidden=true;
    panel.hidden=false;
    update();
    video.play().catch(error=>{
      if(error.name==="AbortError") return;
      video.controls=true;
      panel.hidden=true;
    });
  };
  cover.onclick=()=>{start();toggle.focus({preventScroll:true});};
  toggle.onclick=()=>video.paused?start():video.pause();
  video.onclick=()=>{if(!video.controls) toggle.click();};
  seek.oninput=()=>{if(video.duration) video.currentTime=Number(seek.value);};
  full.onclick=()=>{
    if(document.fullscreenElement) document.exitFullscreen();
    else if(frame.requestFullscreen) frame.requestFullscreen().catch(()=>video.controls=true);
    else video.webkitEnterFullscreen();
  };
  video.addEventListener("play",()=>{cover.hidden=true;panel.hidden=false;});
  for(const event of ["timeupdate","play","pause","loadedmetadata"]) video.addEventListener(event,update);
  return update;
}
const syncControls=filmControls(warehouseFilm,$("#flight-play"));
warehouseFilm.onplay=()=>$("#movie").pause();
$("#movie").onplay=()=>warehouseFilm.pause();
$("#watch").onclick=()=>{
  location.hash="challenge";
  $("#challenge").scrollIntoView();
  $("#movie").play().catch(()=>$("#movie").focus());
};


function tree() {
  const stages=[
    ["A",t("Pick","抓取"),t("Lift the first module","抓起第一个模块"),
      t("A scripted teacher demonstrates approach, descent, grasp and lift. The learned policy receives part coordinates and a phase clock. Its output sets gripper position and opening.",
        "脚本示范接近、下降、夹紧、提起。策略读取零件坐标和阶段时钟，预测夹爪位置及开度。"),"gantry-a"],
    ["B",t("Place","放置"),t("Seat the part and retract","放置零件并收回夹爪"),
      t("Freeze A and run it on new layouts. A scripted teacher finishes each placement. Learn B from the placement stages of successful runs.",
        "冻结 A 的参数，在新布局上执行抓取。脚本示范如何完成放置，再从成功回合的放置阶段中学习 B。"),"gantry-b"],
    ["A + B",t("Assemble","装配"),t("Two modules, one road test","装上两个模块，再试车"),
      t("Level 1 needs a battery. In level 2 the gantry installs a controller first, then the battery. A script powers the rover and drives it toward a target. Both parts must stay in place through the stop.",
        "第一级只需电池。第二级先安装控制器，再放入电池。脚本为小车上电并驱动它驶向目标，停车时两个零件必须仍在位。"),"gantry-ab"]
  ];
  const show=i=>{
    skill=i;
    const [, , heading,body,id]=stages[i];
    $("#explain").replaceChildren(tag("h3","",heading),tag("p","",body),
      tag("p","",link(t("Inspect weights","查看权重"),resourceURL(id))));
  };
  controls($("#branches"),stages.map(([letter,title],i)=>[i,tag("strong","",letter),title]),skill,show);
  show(skill);
}
function quickstart() {
  const install=`git clone ${repo}.git\ncd RoboHatchery\npython -m pip install -e ".[video]"`;
  const options=[
    [t("Use weights","复用权重"),t("In a fresh Python 3.10 environment, test the shared policy on 16 development scenes. Inspect runs/registry/eval-AB.json for per-scene results.","在全新的 Python 3.10 环境中，用 16 个开发场景复测共享策略。逐场景结果见 runs/registry/eval-AB.json。"),
      install+"\npython -m catalog fetch gantry-l2 --out runs/registry\npython -m robotfoundry eval --out runs/registry --level 2 --seed 500 --count 16 --policy AB"],
    [t("Train A + B","训练 A + B"),t("From a new Python 3.10 environment, train the two skills in sequence. Compare on the same development scenes.","在新的 Python 3.10 环境中依次训练两个技能，用相同开发场景作比较。"),
      install+"\npython -m robotfoundry train --level 2 --skill A --seed 100 --count 24\npython -m robotfoundry train --level 2 --skill B --seed 124 --count 24\npython -m robotfoundry eval --level 2 --policy AB --seed 500 --count 16"],
    [t("G1 transfer","G1 迁移"),t("Use a fresh environment for the walking benchmark. This command downloads the models and runs the reference, transfer and stress tests.","请在独立环境下载模型，运行参考、迁移和压力测试。"),
      install.replace("[video]","[bridge]")+"\npython -m examples.bridge.walk --fetch --check"],
    [t("Warehouse","仓库巡检"),t("Fetch the Crazyflie model and compare three routing strategies in the same warehouse. Rendering requires OpenGL. To include the Chinese film, install a Chinese font listed in the recipe and omit --english-only.","下载 Crazyflie 模型，比较同一仓库中的三种选路方法。渲染影片需要 OpenGL。若已安装微软雅黑、苹方或 Noto Sans CJK，去掉 --english-only 可同时生成中文版。"),
      install+"\npython -m examples.warehouse.run --fetch\npython -m examples.warehouse.render --english-only\npython -m examples.warehouse.aircheck --fetch"],
    [t("Coach","智能体练习"),t("After installation, let a human or coding agent run one round, read the failures and choose the next experiment. Use a fresh output folder.","安装后由人或编程智能体先跑一轮，根据失败记录决定下一轮实验。使用全新输出目录。"),
      'python -m robotfoundry.coach --out runs/coach step --level 2 --skill A --count 2 --note "Check first lift"\npython -m robotfoundry.coach --out runs/coach history'],
    [t("Reproduce","复测"),t("Run in the installed project and review the JSON before sharing it in a reproduction report.","在已安装的项目中执行。分享复测报告前，请先检查输出的 JSON。"),"python -m examples.community.recheck"]
  ];
  function show(i){
    currentRun=i;
    $("#instruction").textContent=options[i][1];
    $("#quick").replaceChildren(terminal(options[i][2]));
  }
  controls($("#runs"),options.map(([title],i)=>[i,title]),currentRun,show);
  show(currentRun);
}


function render() {
  document.documentElement.lang=t("en","zh-CN");
  document.title=t("RoboHatchery · Open robotics lab","RoboHatchery · 开放机器人仿真实验室");
  document.querySelectorAll("[data-zh]").forEach(el=>{
    el.dataset.en ??= el.textContent;
    el.textContent=t(el.dataset.en,el.dataset.zh);
  });
  $("#guide").href=source(t("README.md","README.zh-CN.md"));
  $("#flight-viewer").href="flight/?lang="+t("en","zh");
  syncFilm();
  syncControls();
  warehouseFilm.ariaLabel=t("Drone and cart in a MuJoCo warehouse","MuJoCo 仓库仿真实录，看看无人机如何为小车探路");
  $("#close").ariaLabel=t("Close","关闭");
  $("nav").ariaLabel=t("Sections","章节");
  $(".drawing img").alt=t("Exploded view of a rover","小车装配分解图");
  $("#movie").ariaLabel=t("MuJoCo rover assembly","MuJoCo 小车装配回放");
  query.placeholder=query.ariaLabel=t("Search resources","搜索资源");
  inputs.status.ariaLabel=t("Filter by status","按收录状态筛选");
  inputs.verification.ariaLabel=t("Filter by verification level","按验证深度筛选");
  inputs.collection.ariaLabel=t("Filter by collection or creator","按来源组或提供者筛选");
  if(loaded) selectors();
  controls($("#filters"),Object.entries(labels).map(([key,strings])=>{
    const total=tag("small");
    total.setAttribute("aria-hidden","true");
    return [key,icon(key),t(...strings),total];
  }),currentKind,id=>{
    currentKind=id;
    filter();
  });
  Object.keys(labels).forEach((key,i)=>$("#filters").children[i].dataset.kind=key);
  const modes=$("#recipe-modes");
  controls(modes,Object.entries(recipeModes).map(([mode,label])=>[mode,t(...label),tag("small")]),
    recipeMode,mode=>{recipeMode=mode;filter();});
  Object.keys(recipeModes).forEach((key,i)=>modes.children[i].dataset.mode=key);
  tree();
  quickstart();
  list();
  route();
}
$("#language").onclick=$("#translate").onclick=()=>{
  // Keep the same section or card in view as translated text reflows.
  const top=$("header").offsetHeight+48;
  const anchor=[...document.querySelectorAll("#library,.card,#challenge,#run,#community")]
    .findLast(el=>el.getBoundingClientRect().top<=top);
  const y=anchor?.getBoundingClientRect().top;
  const url=new URL(location.href);
  zh=!zh;
  if(zh) url.searchParams.set("lang","zh");
  else url.searchParams.delete("lang");
  history.replaceState(null,"",url);
  activeSearch=location.search;
  render();
  if(anchor) {
    const replacement=anchor.id ? anchor : [...document.querySelectorAll(".card")].find(a=>a.hash===anchor.hash);
    if(replacement) window.scrollBy(0,replacement.getBoundingClientRect().top-y);
  }
};
render();
try {
  const response=await fetch("catalog.json");
  const data=await response.json();
  if(!response.ok || data.schema!==1 || !Array.isArray(data.resources)) throw new Error("Unsupported catalog");
  resources=data.resources.sort((a,b)=>rank(a)-rank(b));
  resources.forEach(indexCard);
  resources.forEach(indexRecipe);
  loaded=true;
  selectors();
  list();
  route();
  if(["#library","#challenge","#run","#community"].includes(location.hash)) $(location.hash).scrollIntoView();
} catch (error) {
  console.error(error);
  $("#cards").replaceChildren(tag("p","notice",t("Unable to load the catalog. ","未能读取目录。"),
    link(t("Browse on GitHub","在 GitHub 浏览"),repo+"/tree/main/catalog/resources")));
}

