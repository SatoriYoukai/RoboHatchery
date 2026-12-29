import { translations } from './translations.js';

const $ = s => document.querySelector(s);
const repo = "https://github.com/SatoriYoukai/RoboHatchery";
const source = p => `${repo}/blob/main/${p.split("/").map(encodeURIComponent).join("/")}`;
const labels = {
  all:["All","全部"], robot:["Robots","机器人"], architecture:["Architectures","控制架构"],
  weights:["Weights","权重"], dataset:["Datasets","数据集"], task:["Tasks","任务"],
  benchmark:["Benchmarks","评测"], recipe:["Recipes","配方"], simulator:["Simulators","仿真器"]
};
const statuses = {any:["All statuses","全部状态"],tested:["Tested","已实测"],bundled:["Bundled","已收录"],upstream:["Upstream","上游链接"]};
const images = {"gantry-l2":"poster.jpg","g1-bridge":"walk.jpg",allegro:"allegro.png",g1:"g1.png",gantry:"poster.jpg"};
const videos = {"gantry-l2":"assembly.mp4","g1-bridge":"walk.mp4"};
const featured = ["gantry-l2","g1-bridge","allegro","g1","gantry","commission-bench","phase-bc","gantry-ab","pick-demos"];


const paths = {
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


let zh = new URL(location.href).searchParams.get("lang")==="zh";
let resources = [], currentKind="all", limit=6, currentRun=0, skill=2, loaded=false;
const query = $("#query"), status = $("#status"), dialog=$("dialog");
const t = (english,chinese) => zh ? chinese : english;
const nameOf = r => zh && (r.title_zh || translations[r.id]?.[0]) || r.title;
const summary = r => zh && (r.summary_zh || translations[r.id]?.[1]) || r.summary;
const find = id => resources.find(r=>r.id===id);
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
  if(slot===0 || slot===1) return slot;
  if(r.preview) return r.video ? 2 : 3;
  return slot===-1 ? 100 : 4+slot;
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
const category = r=>tag("span","kind",icon(r.kind),t(...labels[r.kind]));
const resourceURL = id=>"#r/"+encodeURIComponent(id);
function card(r) {
  const a=link("",resourceURL(r.id),"card");
  const pic=media(r,"preview");
  if(pic) {
    const img=tag("img");
    img.alt="";
    img.src="media/"+pic;
    const style=r.preview?"contribution":pic==="poster.jpg"?"gantry":pic.split(".")[0];
    const preview=tag("div","preview "+style,img);
    preview.style.setProperty("--asset",`url("${img.src}")`);
    a.append(preview);
  }
  const kind=category(r);
  kind.style.width="100%";
  kind.append(tag("span","corner",icon(media(r,"video")?"play":"right")));
  a.append(tag("div","inner",kind,tag("h3","",nameOf(r)),tag("p","desc",summary(r)),
    tag("div","meta",tag("span","",r.maker),statusMark(r))));
  return a;
}
function list() {
  if(!loaded) return;
  const words=query.value.trim().toLowerCase().split(/\s+/);
  const matches=resources.filter(r=>{
    if(currentKind!=="all" && currentKind!==r.kind || status.value!=="any" && status.value!==r.status) return false;
    const haystack=[r.id,r.title,r.summary,r.title_zh,r.summary_zh,r.maker,r.license,r.kind,labels[r.kind],translations[r.id],r.tags,r.compatibility].join(" ").toLowerCase();
    return words.every(w=>haystack.includes(w));
  });
  $("#count").textContent=matches.length;
  $("#cards").replaceChildren(...matches.slice(0,limit).map(card));
  if(!matches.length){
    const clear=tag("button","",t("Reset filters","重置筛选"));
    clear.onclick=()=>{currentKind="all";query.value="";status.value="any";render();query.focus();};
    $("#cards").append(tag("p","notice",t("No results. ","未找到匹配的资源。"),clear));
  }
  $("#more").hidden=matches.length<=limit;
  $("#more").replaceChildren(t(`Show all ${matches.length} resources`,`展示全部 ${matches.length} 项`),icon("down"));
}
query.oninput=status.onchange=()=>{limit=6;list();};
$("#more").onclick=()=>{limit=Infinity;list();};
document.addEventListener("keydown",e=>{
  if(e.key==="/" && !e.altKey && !e.ctrlKey && !e.metaKey && !dialog.open && e.target!==query){
    e.preventDefault(); $("#library").scrollIntoView();query.focus();
  }
});


function detail(r,box) {
  const heading=tag("h2","",nameOf(r));
  heading.id="heading";
  const version=tag("code","",r.version.length>20 ? r.version.slice(0,10)+"…" : r.version);
  version.title=r.version;
  const info=tag("div","badges",statusMark(r),tag("span","",r.maker),version,
    r.license_url ? link(r.license,r.license_url) : tag("span","",r.license));
  const src=tag("div","src",link(t("Source","来源"),r.source),
    link(t("Manifest","资源清单"),source(`catalog/resources/${r.id}.json`)));
  if(r.evidence) src.append(link(t("Evidence","实测依据"),source(r.evidence)));
  box.append(category(r),heading,info,tag("p","",summary(r)),src);
  const movie=media(r,"video"),poster=media(r,"preview");
  if(movie){
    const video=tag("video");
    video.controls=true;
    video.playsInline=true;
    video.preload=poster?"none":"metadata";
    if(poster) video.poster="media/"+poster;
    video.src="media/"+movie;
    video.setAttribute("aria-label",nameOf(r));
    box.append(video);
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
  if(r.kind==="recipe") commands();
  const group=(title,items)=>{
    if(items.length) section(title,tag("div","resource-links",...items.map(x=>link(nameOf(x),resourceURL(x.id),"resource-link"))));
  };
  const deps=r.requires.map(find).filter(Boolean);
  const seen=new Set();
  function walk(x) {
    if(!x || seen.has(x)) return;
    seen.add(x);
    x.requires.forEach(id=>walk(find(id)));
  }
  deps.forEach(walk);
  group(t("Direct dependencies","直接依赖"),deps);
  group(t("Further dependencies","间接依赖"),[...seen].filter(x=>!deps.includes(x)));
  group(t("Used by","被以下资源引用"),resources.filter(x=>x.requires.includes(r.id)));
  section(t("Compatibility tags","兼容标签"),tag("div","resource-links",...r.compatibility.map(label=>tag("span","tag",label))));
  const related=resources.filter(x=>x!==r && x.compatibility.some(k=>r.compatibility.includes(k)));
  group(t("Same tags · check interfaces before reuse","相同标签 · 复用前请核对接口"),related);
  if (r.interface) {
    const terms=Object.entries(r.interface).flatMap(([key,value])=>[tag("dt","",key),tag("dd","",value)]);
    section(t("Control interface","控制接口"),tag("dl","",...terms));
  }
  if(r.kind==="recipe"){
    section(t("Plan locally","本地检查配方"),terminal(`python -m catalog plan ${r.id}`));
  } else {
    section(t("Inspect locally","本地查看"),terminal(`python -m catalog show ${r.id}`));
    commands();
  }
  if(r.artifacts.length){
    section(t("Files · SHA-256","文件及 SHA-256"));
    for(const file of r.artifacts){
      box.append(tag("div","hash",link(file.path,file.url||source(file.path),"file"),`${file.bytes.toLocaleString()} B`),
        tag("code","digest",file.sha256));
    }
  }
}
function route() {
  if(!location.hash.startsWith("#r/")){
    dialog.close();
    $("#detail").replaceChildren();
    return;
  }
  if(!loaded) return;
  const box=$("#detail"),r=find(location.hash.slice(3));
  box.replaceChildren();
  if(r) detail(r,box);
  else box.append(tag("p","",t("Resource not found","未找到该资源")));
  $("#movie").pause();
  if(!dialog.open) dialog.showModal();
  dialog.scrollTop=0;
  $("#close").focus({preventScroll:true});
}
function dismiss() {
  history.replaceState(null,"",location.pathname+location.search);
  route();
}
window.addEventListener("hashchange",route);
dialog.oncancel=e=>{e.preventDefault();dismiss();};
dialog.onclick=e=>{if(e.target===dialog)dismiss();};
$("#close").onclick=dismiss;
$("#permalink").onclick=e=>copy(e.currentTarget,location.href);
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
  $("#close").ariaLabel=t("Close","关闭");
  $("nav").ariaLabel=t("Sections","章节");
  $(".drawing img").alt=t("Exploded view of a rover","小车装配分解图");
  $("#movie").ariaLabel=t("MuJoCo rover assembly","MuJoCo 小车装配回放");
  query.placeholder=query.ariaLabel=t("Search resources","搜索资源");
  status.ariaLabel=t("Filter by status","按状态筛选");
  const prev=status.value || "any";
  status.replaceChildren(...Object.entries(statuses).map(([key,strings])=>new Option(t(...strings),key,false,key===prev)));
  controls($("#filters"),Object.entries(labels).map(([key,strings])=>[key,icon(key),t(...strings)]),currentKind,id=>{
    currentKind=id;limit=6;list();
  });
  tree();
  quickstart();
  list();
  route();
}
$("#language").onclick=$("#translate").onclick=()=>{
  const url=new URL(location.href);
  zh=!zh;
  if(zh) url.searchParams.set("lang","zh");
  else url.searchParams.delete("lang");
  history.replaceState(null,"",url);
  render();
};
render();
try {
  const response=await fetch("catalog.json");
  const data=await response.json();
  if(!response.ok || data.schema!==1 || !Array.isArray(data.resources)) throw new Error("Unsupported catalog");
  resources=data.resources.sort((a,b)=>rank(a)-rank(b));
  loaded=true;
  list();
  route();
  if(["#challenge","#run","#community"].includes(location.hash)) $(location.hash).scrollIntoView();
} catch (error) {
  console.error(error);
  $("#cards").replaceChildren(tag("p","notice",t("Unable to load the catalog. ","未能读取目录。"),
    link(t("Browse on GitHub","在 GitHub 浏览"),repo+"/tree/main/catalog/resources")));
}

