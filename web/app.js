"use strict";
const $ = sel => document.querySelector(sel);
const e = value => String(value ?? "").replace(/[&<>"']/g, c => ({"&":"&amp;","<":"&lt;",">":"&gt;",'"':"&quot;","'":"&#39;"}[c]));
const icons = {
  plus:"M12 5v14M5 12h14", close:"M6 6l12 12M18 6L6 18", left:"m15 6-6 6 6 6", right:"m9 6 6 6-6 6",
  down:"m6 9 6 6 6-6", up:"M12 20V4m-7 7 7-7 7 7", go:"M5 19 18 6M7 6h11v11",
  panel:"M4 4h16q1 0 1 1v14q0 1-1 1H4q-1 0-1-1V5q0-1 1-1M9 4v16",
  book:"M12 6Q7 3 2 5v14q5-2 10 1 5-3 10-1V5q-5-2-10 1v14",
  chat:"M20.5 11.5a8.5 8.5 0 0 1-12 7.75L3 21l1.6-5.3A8.5 8.5 0 1 1 20.5 11.5ZM8 10h8m-8 4h5",
  outline:"M6 3h13q1 0 1 1v16q0 1-1 1H6q-2 0-2-2V5q0-2 2-2ZM4 18h16M8 8h8m-8 4h5",
  quiz:"M12 4H5a2 2 0 0 0-2 2v13q0 2 2 2h13q2 0 2-2v-7M19 2l3 3-11 11-4 1 1-4Z",
  wrong:"M5 5q0-2 2-2h10q2 0 2 2v16l-7-4-7 4ZM9.5 7.5l5 5m0-5-5 5",
  shelf:"M3 4v16M7 4v16m5-16v16m3-15 4-1 3 15-4 1Z",
  help:"M22 12A10 10 0 1 1 2 12a10 10 0 0 1 20 0ZM9 9a3 3 0 1 1 5 2.2q-2 1-2 2.8m0 3v.1",
  ai:"M10 3q1 8 8 9-7 1-8 9-1-8-8-9 7-1 8-9Zm9-2v6m-3-3h6m-2 12v4m-2-2h4",
  refresh:"M20 10a8 8 0 0 0-14-4L3 9m0-5v5h5m-4 5a8 8 0 0 0 14 4l3-3m0 5v-5h-5",
  compare:"M4 8h16l-4-4m4 12H4l4 4", list:"M9 6h12M9 12h12M9 18h12M3 6h1M3 12h1M3 18h1",
  idea:"M9 17c0-4-4-4-4-9a7 7 0 0 1 14 0c0 5-4 5-4 9Zm1 4h4",
  upload:"M12 16V3m-6 6 6-6 6 6M3 15v4q0 2 2 2h14q2 0 2-2v-4", check:"m4 12 5 5L20 6",
  copy:"M9 9h12v12H9zM15 6V3H3v12h3", bin:"M3 6h18M9 6V3h6v3M5 6l1 15h12l1-15M10 10v7m4-7v7",
  history:"M3 5v5h5M3 10a9 9 0 1 1 1 6m8-9v6l3 2",
};
const icon = key => `<svg aria-hidden="true" viewBox="0 0 24 24"><path d="${icons[key]}"/></svg>`;
const content = $("#content"), panel = $("#panel"), body = $("#panelBody");
const menu = {chat:"教材问答",outline:"章节提纲",quiz:"随堂自测",wrong:"错题本"};
function get(key, fallback) {
  try {return JSON.parse(localStorage.getItem("asking."+key)) ?? fallback} catch {return fallback}
}
function save(key, value) {
  try {localStorage.setItem("asking."+key, JSON.stringify(value))} catch {toast("浏览器存储空间不足，本次记录只能临时保留。")}
}
let records = get("history", []), errors = get("errors", []);
let catalog, book, chapter = "", view = "chat", ai, turn = null, roll = 0, version = 0, toastTimer;
let practice = [], index = 0, score = 0, reviewing = false, pageUrl;
function toast(message) {
  clearTimeout(toastTimer);
  $("#toast").textContent = message;
  $("#toast").classList.add("show");
  toastTimer = setTimeout(() => $("#toast").classList.remove("show"), 3400);
}
async function api(path, data, options) {
  const response = await fetch("/api/"+path, options || (data ? {
    method:"POST", headers:{"Content-Type":"application/json","X-Asking":"1"}, body:JSON.stringify(data)
  } : {}));
  const result = await response.json();
  if (!response.ok) throw Error(result.error || "服务暂时不可用");
  return result;
}
function modal(title, html, kind="") {
  $("#dialogTitle").textContent = title;
  body.innerHTML = html;
  panel.className = kind;
  if (!panel.open) panel.showModal();
  body.scrollTop = 0;
}
function close() {panel.close()}
function side(open) {
  if (matchMedia("(max-width: 800px)").matches) document.body.classList.toggle("drawer", open);
  else document.body.classList.toggle("collapsed", !open);
}
function setup() {
  for (const [id, key, label] of [["collapse","panel",""],["menu","panel",""],["new","plus","新提问"],["read","book","阅读原书"],["library","shelf","我的教材"],["help","help","使用帮助"],["historyAll","history",""],["close","close",""]]) {
    $("#"+id).innerHTML = icon(key)+label;
  }
  $("#collapse").onclick = $("#veil").onclick = () => side(false);
  $("#menu").onclick = () => side(true);
  $("#close").onclick = close;
  panel.addEventListener("click", ev => { if(ev.target === panel && !panel.classList.contains("busy")) close() });
  $("#new").onclick = () => {navigate("chat"); $("#question")?.focus()};
  $("#book").onclick = $("#library").onclick = library;
  $("#help").onclick = help;
  $("#read").onclick = () => reader(book.id, book.chapters.find(c=>c.name===chapter)?.pdf || 1);
  $("#historyAll").onclick = historyModal;
  document.addEventListener("keydown", ev => {
    if (ev.key === "Escape" && !panel.open) document.body.classList.remove("drawer");
  });
}
async function load(prefer) {
  catalog = await api("library");
  ai = catalog.ai && get("ai", true);
  book = catalog.books.find(b=>b.id===(prefer || get("book",""))) || catalog.books[0];
  chapter = "";
  if (book) save("book", book.id);
  navigate("chat");
}
function nav() {
  const active = turn?.result?.mode==="outline" ? "outline" : view;
  $("#book").innerHTML = icon("book")+`<span>${e(book?.name || "选择教材")}</span>`+icon("down");
  $("#read").hidden = !book?.pdf;
  $("nav").innerHTML = Object.entries(menu).map(([id, label]) =>
    `<button data-nav="${id}" class="${active===id?"active":""}">${icon(id)}${label}${id==="wrong"&&mistakes().length?`<small>${mistakes().length}</small>`:""}</button>`).join("");
  $("nav").querySelectorAll("button").forEach(btn=>btn.onclick=()=>navigate(btn.dataset.nav));
  const last = records.filter(r=>r.book===book?.id);
  $("#recent").innerHTML = last.length ? last.slice(0,12).map((r,i)=>
    `<button data-row="${i}" title="${e(r.question)}">${icon("chat")}<span>${e(r.question)}</span></button>`).join("") :
    "<p>提问后，记录会保存在这里</p>";
  $("#recent").querySelectorAll("button").forEach(btn=>btn.onclick=()=>restore(last[btn.dataset.row]));
}
function navigate(to, record=null) {
  version++;
  $("#toast").classList.remove("show");
  view = to; turn = record; roll = 0;
  if (!panel.classList.contains("busy")) close();
  document.body.classList.remove("drawer");
  nav();
  if(!book) {
    content.innerHTML = `<section class="empty"><img src="/books.svg" width="215" alt=""><h1>导入第一本教材</h1><p>选择 PDF，开始提问、整理提纲和自测。</p><button class="primary" id="intro">${icon("plus")}添加教材</button></section>`;
    $("#intro").onclick = upload;
  } else if(to==="chat") chat();
  else if(to==="outline") chapters();
  else if(to==="quiz") quizHome();
  else wrong();
  window.scrollTo(0,0);
}
function restore(r) {
  const target = catalog.books.find(b=>b.id===r.book);
  if(!target) return toast("这本教材已不可用");
  book=target; chapter=r.chapter; save("book",book.id); navigate("chat",r);
}
function historyModal() {
  modal("提问记录", records.length ? records.map((r,i)=>`<div class="log"><button data-open="${i}"><strong>${e(r.question)}</strong><small>${e(r.name)} · ${new Date(r.time).toLocaleString("zh-CN")}</small></button><button title="删除记录" aria-label="删除记录" data-del="${i}">${icon("bin")}</button></div>`).join("") : "<p>还没有提问记录。</p>");
  body.querySelectorAll("[data-open]").forEach(b=>b.onclick=()=>restore(records[b.dataset.open]));
  body.querySelectorAll("[data-del]").forEach(b=>b.onclick=()=>{
    records.splice(Number(b.dataset.del),1); save("history",records); nav(); historyModal();
  });
}
function scope() {
  return `<label class="scope">${icon("list")}<span>${e(chapter||"全部正文")}</span>${icon("down")}
    <select aria-label="检索范围" id="scope"><option value="">全部正文</option>${book.chapters.map(c=>`<option ${chapter===c.name?"selected":""}>${e(c.name)}</option>`).join("")}</select></label>`;
}
function chat() {
  content.innerHTML = turn ? `<section id="answer"></section>` : `<section class="hero">
    <div><h1>今天想<span>复习</span>什么？</h1><p>根据教材回答你的问题，每条引用都能翻回原页。</p></div>
    <img src="/books.svg" alt=""></section>`;
  content.insertAdjacentHTML("beforeend",`<form id="composer">
    <textarea id="question" rows="2" required maxlength="1000" aria-label="输入问题" placeholder="${turn?"继续追问，或换个问题…":"输入你想了解的知识点，或直接提问…"}"></textarea>
    <div class="tools"><button type="button" id="mode"></button><span class="sep"></span>${scope()}
    <button class="send primary" title="发送问题 (Enter)" aria-label="发送问题">${icon("up")}</button></div>
    </form>${turn?"":`<section id="ideas"><div class="row"><h3>试试这样问</h3><button id="shuffle">${icon("refresh")}换一组</button></div><div id="suggest"></div></section>`}`);
  if (turn) answer();
  else {
    suggestions();
    $("#shuffle").onclick=()=>{roll++; suggestions()};
  }
  $("#scope").onchange=ev=>{
    chapter=ev.target.value;
    $(".scope span").textContent=chapter || "全部正文";
    roll=0;
    if(!turn) suggestions();
  };
  function mode() {
    $("#mode").className = ai?"smart":"";
    $("#mode").setAttribute("aria-pressed",String(ai));
    $("#mode").title = ai?"问题和相关片段由百炼处理。点击切换为本地检索":"仅检索本机教材。点击启用百炼 AI 解答";
    $("#mode").innerHTML = icon(ai?"ai":"book")+(ai?"AI 解答":"本地原文")+icon("compare");
  }
  mode();
  $("#mode").onclick=()=>{
    if (!catalog.ai) return toast("请在 .env 配置百炼密钥并重新启动，当前可使用本地原文。");
    ai=!ai; save("ai",ai); mode();
    toast(ai?"AI 解答将把问题和相关片段发送至百炼，可能产生费用。":"本地原文模式不调用云服务。");
  };
  $("#composer").onsubmit=ev=>{ev.preventDefault();ask()};
  $("#question").onkeydown=ev=>{
    if(ev.key==="Enter"&&!ev.shiftKey&&!ev.isComposing&&ev.keyCode!==229) {ev.preventDefault();ask()}
  };
}
function suggestions() {
  const all = book.chapters.filter(c=>c.region==="body");
  let ideas;
  if(!chapter && book.name==="工程招投标与合同管理") {
    ideas = [
      ["compare","公开招标和邀请招标有什么区别？"],["list","工程索赔成立的条件有哪些？"],["outline","帮我梳理第七章的重点知识。"],
      ["idea","什么是投标保证金？"],["compare","资格预审和资格后审有什么区别？"],["list","评标的方法有哪些？"],
      ["list","工程索赔的基本程序是什么？"],["idea","什么是建设工程施工合同？"],["outline","总结第二章的主要知识点，形成复习提纲。"]
    ];
  } else {
    const names = chapter?[chapter]:all.map(c=>c.name);
    ideas = names.flatMap(n=>{
      const label=n.replace(/^第\s*[一二三四五六七八九十百零〇两\d]+\s*章\s*/,"") || n;
      return [["outline","整理这一章的复习提纲",n],["idea","什么是"+label+"？",n],["list",label+"有哪些主要内容？",n]];
    });
  }
  const items = ideas.length ? [0,1,2].map(i=>ideas[(roll*(ideas.length>3?3:1)+i)%ideas.length]) : [];
  $("#suggest").innerHTML=items.map(([key,q,target],i)=>`<button class="idea" data-i="${i}"><span class="tile ${key}">${icon(key)}</span><span>${e(target&&!chapter&&key==="outline"?target+" · "+q:q)}</span>${icon("go")}</button>`).join("");
  $("#suggest").querySelectorAll("button").forEach(b=>b.onclick=()=>{
    const [,q,target]=items[b.dataset.i];
    if (target) {chapter=target;$("#scope").value=target;$(".scope span").textContent=target}
    $("#question").value=q; $("#question").focus();
  });
}
async function ask(text) {
  if($("#pending")) return;
  const question=(text || $("#question").value).trim();
  if(!question) return $("#question").focus();
  const current=++version;
  const input={book:book.id,question,chapter,ai:ai && view!=="outline",previous:turn?.chapter===chapter?turn.question:""};
  const record={...input,name:book.name,time:Date.now()};
  content.innerHTML=`<section id="pending"><h2>${e(question)}</h2><p><i class="spinner"></i>${input.ai?"正在核对教材并组织回答…":"正在检索教材…"}</p></section>`;
  window.scrollTo(0,0);
  try {
    record.result=await api("ask",input);
    if(record.result.mode==="outline") record.chapter=record.result.sources[0].chapter;
    records.unshift(record);records=records.slice(0,40);save("history",records);
    if(version===current) restore(record); else nav();
  } catch(error) {
    if(version!==current) return;
    navigate("chat",turn); $("#question").value=question; toast(error.message);
  }
}
function chapterNotes(sections, sources) {
  return sections.map(({heading,detail,topics},i)=>{
    const links=topics.map(t=>`<button data-page="${Number(t.pdf)}" ${book.pdf?"":"disabled"}>
      <span>${e(t.title)}</span><small>第 ${e(t.page)} 页</small>${icon("right")}</button>`).join("");
    return `<section class="note">
      <div class="row"><h3>${e(heading)}</h3><button data-ref="${i}">${icon("book")}第 ${e(pages(sources[i]))} 页</button></div>
      <div class="detail">${e(detail)}</div>
      ${links?`<details><summary>小节目录 · ${topics.length} 项</summary>${links}</details>`:""}
    </section>`;
  }).join("");
}
function answer() {
  const {mode,answer:text,sources,notice}=turn.result;
  const labels={ai:"AI 解答",local:"教材原文",outline:"章节提纲",empty:"资料不足"};
  const rich=e(text).replace(/\[资料(\d+)\]/g,(m,id)=>sources[id-1]?`<button class="cite" data-ref="${id-1}" title="查看教材第 ${e(sources[id-1].book_page_start)} 页">${id}</button>`:m);
  $("#answer").innerHTML=`<div class="row"><small>${e(turn.chapter||"全部正文")}</small><button id="copy">${icon("copy")}复制</button></div>
  <h2>${e(turn.question)}</h2><div class="label">${icon(mode==="ai"?"ai":"book")}${labels[mode]}</div>
  ${notice?`<p class="notice">${e(notice)}</p>`:""}<div class="prose">${rich}</div>
  ${sources.length?`<div class="refs"><h3>教材出处 <small>${sources.length}</small></h3>${sources.map((s,i)=>`<button data-ref="${i}"><b>${i+1}</b><span>${e(s.subsection||s.section||s.topic||s.chapter)}</span><small>第 ${pages(s)} 页</small>${icon("right")}</button>`).join("")}</div>`:""}
  ${mode==="ai"?'<small>回答依据当前教材版本，重要结论请核对原文。</small>':""}`;
  if (turn.result.sections) {
    const notes=$("#answer .prose");
    notes.innerHTML=chapterNotes(turn.result.sections,sources);
    $("#answer .refs")?.remove();
    notes.querySelectorAll("[data-page]").forEach(btn=>btn.onclick=()=>reader(book.id,Number(btn.dataset.page)));
    $("#answer .row small").textContent=book.name;
    $("#answer h2").textContent=turn.chapter;
    $("#answer .label").innerHTML=icon("outline")+"章节提纲";
    $("#answer").insertAdjacentHTML("beforeend",`<div class="row"><button id="contents">${icon("left")}返回章节列表</button><button id="practice" class="primary">本章自测${icon("right")}</button></div>`);
    $("#contents").onclick=()=>navigate("outline");
    $("#practice").onclick=()=>navigate("quiz");
  }
  $("#answer").querySelectorAll("[data-ref]").forEach(b=>b.onclick=()=>reference(sources[b.dataset.ref]));
  $("#copy").onclick=async()=>{
    try {await navigator.clipboard.writeText(text+"\n\n"+sources.map((s,i)=>`[资料${i+1}]《${s.book_name}》 ${s.chapter} 第${pages(s)}页`).join("\n"));toast("已复制回答和出处")} catch {toast("复制失败，请选中文字复制")}
  };
}

function pages(s) {
  return String(Number(s.book_page_start))+(s.book_page_end!==s.book_page_start?"–"+Number(s.book_page_end):"");
}
function reference(s) {
  modal("教材原文",`<strong>${e(s.book_name)} · 第 ${e(pages(s))} 页</strong><p>${e(s.chapter)}　${e(s.subsection||s.section)}</p>
    <div class="quote">${e(s.content)}</div><button id="page" class="primary">${icon("book")}查看 PDF 第 ${e(s.pdf_page_start)} 页</button>`);
  $("#page").onclick=()=>reader(s.book_id,s.pdf_page_start,s);
  $("#page").hidden=!book.pdf;
}
async function reader(id, number, ref) {
  modal("阅读原书",`<form id="pager">${ref?'<button type="button" id="back">返回摘录</button>':""}
    <button type="button" id="prev" aria-label="上一页">${icon("left")}</button>PDF
    <input id="pageNo" type="number" min="1" value="${Number(number)}" aria-label="PDF 页码"><span id="total"></span>
    <button type="button" id="next" aria-label="下一页">${icon("right")}</button></form>
    <div id="paper"><p>正在翻页…</p></div>`,"reader");
  if(ref) $("#back").onclick=()=>reference(ref);
  const paper=$("#paper");
  $("#pager").onsubmit=ev=>{ev.preventDefault();reader(id,Number($("#pageNo").value),ref)};
  $("#prev").disabled=number<=1;
  $("#prev").onclick=()=>reader(id,number-1,ref);
  $("#next").onclick=()=>reader(id,number+1,ref);
  try {
    const res=await fetch("/api/page?"+new URLSearchParams({book:id,page:number}));
    if(!res.ok) throw Error((await res.json()).error);
    const blob=await res.blob();
    if(!paper.isConnected) return;
    const total=Number(res.headers.get("X-Pages"));
    $("#pageNo").max=total; $("#total").textContent="/ "+total;
    $("#next").disabled=number>=total;
    if(pageUrl)URL.revokeObjectURL(pageUrl);
    pageUrl=URL.createObjectURL(blob);
    const img=new Image(); img.alt="PDF 第 "+number+" 页";img.src=pageUrl;
    paper.replaceChildren(img);
  } catch(err){paper.textContent=err.message}
}
function library() {
  modal("我的教材",catalog.books.map((b,i)=>`<button class="book-row" data-i="${i}"><span class="tile">${icon("book")}</span><span><strong>${e(b.name)}</strong><small>${e(b.edition)}　${b.chapters.length} 个章节与附录 · ${b.count} 个片段</small></span>${book?.id===b.id?icon("check"):""}</button>`).join("")+`<button id="add" class="primary">${icon("plus")}导入 PDF 教材</button>`);
  body.querySelectorAll("[data-i]").forEach(b=>b.onclick=()=>{
    book=catalog.books[b.dataset.i]; chapter=""; save("book",book.id); navigate("chat");
  });
  $("#add").onclick=upload;
}
function upload() {
  modal("导入教材",`<form id="upload">
  <label>PDF 文件 · 最大 200 MB<input type="file" id="file" required accept=".pdf,application/pdf"></label>
  <label>教材名称<input type="text" id="title" maxlength="100" required placeholder="输入书名"></label>
  <label>教材第 1 页对应的 PDF 页码<input type="number" min="1" required id="start" value="1"></label>
  <small>封面和目录在此页之前时，不参与检索。相同文件保留首次导入的设置。</small>
  <label class="check"><input type="checkbox" id="ocr" ${catalog.ocr?"":"disabled"}>扫描件使用 MinerU 识别</label>
  <small>默认在本机提取文字。${catalog.ocr?"勾选后会将整本 PDF 送至 MinerU，可能消耗额度。":"在 .env 配置 MINERU_API_TOKEN 后可用云端识别。"}</small>
  <p id="status" role="status"></p><button class="primary">${icon("upload")}开始导入</button></form>`);
  $("#file").onchange=()=>{$("#title").value=($("#file").files[0]?.name||"").replace(/\.pdf$/i,"").slice(0,100)};
  $("#upload").onsubmit=async ev=>{
    ev.preventDefault();
    const file=$("#file").files[0], status=$("#status");
    if(file.size>200*1024*1024) return toast("文件超过 200 MB，请拆分后再导入。");
    const headers={"X-Asking":"1","X-Title":encodeURIComponent($("#title").value),
      "X-First-Page":$("#start").value,"X-MinerU":$("#ocr").checked?"1":"0"};
    const controls=body.querySelectorAll("input,button");
    controls.forEach(el=>el.disabled=true);
    panel.className="busy"; panel.oncancel=ev=>ev.preventDefault(); $("#close").disabled=true;
    status.textContent="正在接收文件，请保持本页打开…";
    const timer=setInterval(async()=>{
      try {const {message}=await api("progress");if(message)status.textContent=message}catch{}
    },1500);
    try {
      const r=await api("import",null,{method:"POST",headers,body:file});
      await load(r.id);close();toast(r.duplicate?"已切换到原有教材":"已导入，现可开始复习");
    } catch(err){status.textContent=err.message}
    finally {
      clearInterval(timer);panel.oncancel=null;panel.className="";$("#close").disabled=false;
      controls.forEach(el=>el.disabled=el.id==="ocr"&&!catalog.ocr);
    }
  };
}
function help() {
  modal("使用帮助",`<h3>怎样提问？</h3><p>选择顶部教材，可在输入框中限定章节。按 Enter 发送，Shift + Enter 换行。点击回答中的数字查看原文和扫描页。追问时可承接上一个问题。</p>
  <h3>数据和费用</h3><p>AI 解答会将问题及相关教材片段发给阿里云百炼，按账户计费。点输入框左下角可切换到本地原文。章节提纲和选词自测在本机完成。</p>
  <p>提问记录和错题保存在当前浏览器，最多保留 40 次提问和 100 道错题。教材保存在电脑上。</p>
  <h3>新书怎么用？</h3><p>在“我的教材”导入 PDF。扫描件需勾选云端识别。遇到表格或识别错误，可通过阅读原书核对。法规内容以教材出版时的版本为准。</p>`);
}
function chapters() {
  content.innerHTML=`<section class="section"><h1>章节提纲</h1><p>选择一章，按教材顺序查看学习目标、知识点和原文摘录。</p>
  <div class="chapters">${book.chapters.map((c,i)=>`<button data-index="${i}">${icon("outline")}<span>${e(c.name)}</span><small>${c.start}–${c.end} 页</small>${icon("right")}</button>`).join("")}</div></section>`;
  content.querySelectorAll("[data-index]").forEach(btn=>btn.onclick=()=>{
    chapter=book.chapters[btn.dataset.index].name;
    ask("整理复习提纲 · "+chapter);
  });
}
function quizHome() {
  content.innerHTML=`<section class="section"><h1>随堂自测</h1><p>从教材原句中选词填空，每组最多 5 题。答错的题会自动收入错题本。</p>
  <div class="box"><h3>选择练习范围</h3>${scope()}<button id="begin" class="primary">开始自测${icon("right")}</button></div></section>`;
  $("#scope").onchange=ev=>{chapter=ev.target.value;$(".scope span").textContent=chapter||"全部正文"};
  $("#begin").onclick=async()=>{
    const token=++version;
    const begin=$("#begin"); begin.disabled=true;begin.textContent="正在出题…";
    try {
      const response=await api("quiz",{book:book.id,chapter});
      if(token!==version) return;
      if(!response.questions.length) return toast("本节可用原句不足，请扩大练习范围。");
      startQuiz(response.questions,false);
    } catch(err) {toast(err.message)}
    finally {begin.disabled=false;begin.textContent="开始自测"}
  };
}
function mistakes() {return errors.filter(it=>it.source.book_id===book?.id)}
function keyOf(item) {return item.chunk_id+item.prompt}
function startQuiz(items, review) {
  practice=items; index=score=0; reviewing=review; showItem();
}
function showItem() {
  const q=practice[index];
  if(!q) {
    content.innerHTML=`<section class="empty"><img src="/books.svg" alt="" width="180"><h1>答对了 ${score} / ${practice.length} 题</h1><p>当前教材还有 ${mistakes().length} 道错题可重练。</p>
      <button class="quiet" id="again">再练一组</button> <button class="primary" id="review">查看错题本</button></section>`;
    $("#again").onclick=()=>navigate("quiz");$("#review").onclick=()=>navigate("wrong");return;
  }
  content.innerHTML=`<section class="section"><div class="row"><h2>${reviewing?"错题重练":"随堂自测"}</h2><small>${index+1} / ${practice.length}</small></div>
    <progress max="${practice.length}" value="${index+1}"></progress>
    <div class="box"><small>选择最符合教材原文的一项</small><h3 class="prompt">${e(q.prompt)}</h3>
    <div class="choices">${q.choices.map((choice,i)=>`<button data-choice="${i}"><b>${"ABCD"[i]}</b>${e(choice)}</button>`).join("")}</div><div id="feedback" aria-live="polite"></div></div></section>`;
  const buttons=content.querySelectorAll("[data-choice]");
  buttons.forEach((b,i)=>b.onclick=()=>{
    const ok=i===q.correct;
    buttons.forEach((el,k)=>{el.disabled=true;el.className=k===q.correct?"correct":k===i?"incorrect":""});
    errors=errors.filter(item=>keyOf(item)!==keyOf(q));
    if(ok) score++;else errors.unshift(q);
    errors=errors.slice(0,100);save("errors",errors);nav();
    $("#feedback").innerHTML=`<p>${ok?(reviewing?"回答正确，已从错题本移除。":"回答正确！"):"正确答案是「"+e(q.choices[q.correct])+"」，已收入错题本。"}</p><div class="row"><button id="why">${icon("book")}教材第 ${pages(q.source)} 页</button><button id="nextItem" class="primary">${index===practice.length-1?"查看成绩":"下一题"}${icon("right")}</button></div>`;
    $("#why").onclick=()=>reference(q.source);$("#nextItem").onclick=()=>{index++;showItem()};
  });
}
function wrong() {
  const items=mistakes();
  content.innerHTML=`<section class="section"><h1>错题本</h1>${items.length?`<div class="row"><p>共 ${items.length} 道，重练答对后自动移除。</p><button id="redo" class="primary">全部重练</button></div>
  <div class="chapters">${items.map((item,i)=>`<button data-i="${i}"><span>${e(item.prompt)}</span>${icon("right")}</button>`).join("")}</div>`:
  `<div class="empty"><img src="/books.svg" width="178" alt=""><h2>这本书还没有错题</h2><p>随堂自测中的错题会保存在这里。</p><button class="primary" id="try">去自测</button></div>`}</section>`;
  if(!items.length) {$("#try").onclick=()=>navigate("quiz");return}
  $("#redo").onclick=()=>startQuiz(items,true);
  content.querySelectorAll("[data-i]").forEach(b=>b.onclick=()=>startQuiz([items[b.dataset.i]],true));
}
setup();
load().catch(()=>{content.innerHTML="<p>暂时无法连接教材库，请检查本地服务后刷新页面。</p>"});
