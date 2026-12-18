"use strict";
const $ = selector => document.querySelector(selector);
const $$ = selector => [...document.querySelectorAll(selector)];
const make = (tag, classes, text) => {
  const el = document.createElement(tag);
  if (classes) el.className = classes;
  if (text !== undefined) el.textContent = text;
  return el;
};
const storePrefix = "paperwatch:" + location.pathname.replace(/index\.html$/,"") + ":";
function loadLocal(key, fallback) { try { return JSON.parse(localStorage.getItem(storePrefix + key)) ?? fallback; } catch { return fallback; } }
function saveLocal(key, value) { try { localStorage.setItem(storePrefix + key, JSON.stringify(value)); } catch { /* unavailable in private browsing */ } }
const preferences = {read:new Set(loadLocal("read",[])), saved:new Set(loadLocal("saved",[]))};
const mediaDark = matchMedia("(prefers-color-scheme: dark)");
document.documentElement.dataset.theme = loadLocal("theme", mediaDark.matches ? "dark" : "light");
$("#theme").addEventListener("click", () => {
  document.documentElement.dataset.theme = document.documentElement.dataset.theme === "dark" ? "light" : "dark";
  saveLocal("theme", document.documentElement.dataset.theme);
});
let config = {authors:[],topics:[],site_title:"Paperwatch"};
let data = {papers:[],warnings:[]};
let demo = false, loadError = false, view = "all", page = 1, filtered = [];
const pageSize = 40;
const state = {search:"", type:"", range:"", author:"", position:"", topic:"", sort:"date"};
const views = {
  all:["Latest papers","Publications and preprints from the researchers and topics you follow.","All papers"],
  unread:["Unread papers","Papers you haven't marked as read.","Unread"],
  saved:["Saved papers","Your personal reading list, stored in this browser.","Saved"],
  preprints:["Preprints","Early research from preprint servers. These records may not be peer reviewed.","Preprints"],
  following:["Following","Papers matched to an author on your watchlist.","Following"],
  topics:["Research topics","Publications discovered by your topic queries.","Topics"]
};
const dateOf = d => new Date(d + "T00:00:00Z");
const dayAge = d => Math.floor((Date.now() - dateOf(d).getTime())/86400000);
const prettyDate = d => { const t = dateOf(d); return Number.isNaN(+t) ? d : t.toLocaleDateString(undefined,{month:"short",day:"numeric",year:"numeric",timeZone:"UTC"}); };
const timestamp = date => date ? new Date(date).toLocaleString(undefined,{dateStyle:"medium",timeStyle:"short"}) : "";
const getPapers = () => demo ? demoPapers() : data.papers || [];
const matched = (p,kind,id) => (p.matches || []).some(m=>m.kind===kind && (!id || m.id===id));
const watch = (kind,id) => (kind==="author"?config.authors:config.topics).find(x=>x.id===id);
function safeLink(value) {
  try { const u = new URL(value); return u.protocol === "https:" || u.protocol === "http:" ? u.href : ""; }
  catch { return ""; }
}
function extLink(label,url,className) {
  const a = make("a",className,label), link = safeLink(url);
  if (link) { a.href=link; a.target="_blank"; a.rel="noopener noreferrer"; }
  return a;
}
function pkey(p) { return (demo?"demo:":"")+p.id; }
function isRead(p) { return preferences.read.has(pkey(p)) || (!demo && (p.aliases||[]).some(a=>preferences.read.has(a))); }
function isSaved(p) { return preferences.saved.has(pkey(p)) || (!demo && (p.aliases||[]).some(a=>preferences.saved.has(a))); }
function persist() { saveLocal("read",[...preferences.read]); saveLocal("saved",[...preferences.saved]); }
function toggle(p,kind) {
  const set = preferences[kind]; const active = kind==="read"?isRead(p):isSaved(p);
  if (active) { set.delete(pkey(p)); if (!demo) for (const a of p.aliases||[]) set.delete(a); }
  else set.add(pkey(p));
  persist(); render();
}
function demoPapers() {
  const a = config.authors, t = config.topics;
  const example = [
    ["Illustrative study: transcription elongation and Rho-dependent termination","Example journal","publication",0,0,1],
    ["Illustrative preprint: probing transcription–translation coupling in bacteria","Example preprint server","preprint",1,1,2],
    ["Illustrative study: RNase E and RNA stability under changing growth conditions","Example journal","publication",3,2,5],
    ["Illustrative preprint: molecular dynamics of RNA polymerase pausing","Example preprint server","preprint",2,3,8],
    ["Illustrative study: DNA supercoiling and transcriptional responses","Example journal","publication",4,4,14]
  ];
  return example.map(([title,venue,type,ai,ti,age],i)=>{
    const date = new Date(Date.now()-age*86400000).toISOString().slice(0,10);
    const matches = [];
    if (a[ai]) matches.push({kind:"author",id:a[ai].id,method:"name",position:"last"});
    if (t[ti]) matches.push({kind:"topic",id:t[ti].id,method:"keyword"});
    return {id:"sample-"+i,title,date,first_seen:date,venue,type,authors:["Sample A","Sample B"],abstract:"Fictional placeholder used solely to demonstrate the interface. This is not an actual publication or research finding.",sources:["Demo"],matches,related:[]};
  });
}
function setView(next, reset=true) {
  view = next;
  if (reset) {
    for (const k of ["search","type","range","author","position","topic"]) state[k]="";
    syncControls();
  }
  page = 1;
  $(".sidebar").classList.remove("open");
  render();
}
function syncControls() { for (const key of Object.keys(state)) $("#"+key).value=state[key]; }
function authorGroup() {
  return [...new Set(config.authors.map(a=>a.group||"Other authors"))];
}
function populateNavigation() {
  const watchNav=$("#watch-nav"); watchNav.replaceChildren();
  for (const group of authorGroup()) {
    watchNav.append(make("div","watch-group",group));
    for (const a of config.authors.filter(x=>(x.group||"Other authors")===group)) {
      const button = make("button","watch-item");
      button.type="button";button.dataset.authorId=a.id;
      button.append(make("span","watch-dot"),make("span","name",a.name),make("span","nav-count","0"));
      button.addEventListener("click",()=>{setView("following");state.author=a.id;syncControls();render();});
      watchNav.append(button);
    }
  }
  if (config.topics.length) watchNav.append(make("div","watch-group","Topics"));
  for (const topic of config.topics) {
    const button=make("button","watch-item");
    button.type="button";button.dataset.topicId=topic.id;
    button.append(make("span","watch-dot"),make("span","name",topic.name),make("span","nav-count","0"));
    button.addEventListener("click",()=>{setView("topics");state.topic=topic.id;syncControls();render();});
    watchNav.append(button);
  }
  for (const [key,list] of [["author",config.authors],["topic",config.topics]]) {
    const select=$("#"+key); while(select.options.length>1) select.remove(1);
    for (const item of list) {const option=make("option","",item.name); option.value=item.id;select.append(option);}
  }
}
function currentResults(papers) {
  const search = state.search.trim().toLowerCase();
  return papers.filter(p=>{
    if (view==="unread"&&isRead(p)) return false;
    if (view==="saved"&&!isSaved(p)) return false;
    if (view==="preprints"&&p.type!=="preprint") return false;
    if (view==="following"&&!matched(p,"author")) return false;
    if (view==="topics"&&!matched(p,"topic")) return false;
    if (state.type && p.type!==state.type) return false;
    if (state.range && !(dayAge(p.date)>=0&&dayAge(p.date)<Number(state.range))) return false;
    if (state.author&&!matched(p,"author",state.author)) return false;
    if (state.topic&&!matched(p,"topic",state.topic)) return false;
    if (state.position && !(p.matches||[]).some(m=>m.kind==="author"&&(!state.author||m.id===state.author)&&(m.position===state.position||(["first","last"].includes(state.position)&&m.position==="sole")))) return false;
    const terms = [p.title,p.venue,p.doi,p.abstract,...(p.authors||[]),...(p.matches||[]).map(m=>watch(m.kind,m.id)?.name)].join(" ").toLowerCase();
    if (search && !search.split(/\s+/).every(s=>terms.includes(s))) return false;
    return true;
  }).sort((a,b)=>{
    if (state.sort==="title") return a.title.localeCompare(b.title);
    if (state.sort==="oldest") return a.date.localeCompare(b.date);
    if (state.sort==="discovery") return (b.first_seen||b.date).localeCompare(a.first_seen||a.date)||b.date.localeCompare(a.date);
    return b.date.localeCompare(a.date)||a.title.localeCompare(b.title);
  });
}
function makePaper(p) {
  const card=make("article","paper "+(isRead(p)?"read":"unread")), content=make("div");
  const meta=make("div","meta");
  meta.append(make("span","type-tag "+p.type,p.type==="preprint"?"Preprint":"Publication"),make("span","",p.venue||"Unknown venue"),make("span","","·"),make("time","",prettyDate(p.date)));
  if (dayAge(p.date)>=0&&dayAge(p.date)<7) { const n=make("span");n.append(make("i","new-dot"),document.createTextNode("This week"));meta.append(n); }
  content.append(meta);
  if (demo) content.append(make("div","paper-title",p.title));
  else {
    const link=extLink(p.title,p.url,"paper-title"); link.addEventListener("click",()=>{preferences.read.add(pkey(p));persist();setTimeout(render,0);});content.append(link);
  }
  const line = make("div","author-line");
  const names=p.authors||[];
  line.textContent=names.slice(0,6).join(", ")+(names.length>6?" +"+(names.length-6)+" more":"");
  if (names.length>6) line.title=names.join(", ");
  content.append(line);
  if (p.matches?.length) {
    const tags=make("div","tags");
    for (const m of p.matches) {
      const item=watch(m.kind,m.id);if(!item)continue;
      const text=item.name+(m.kind==="author"?(m.position&&m.position!=="unknown"?" · "+m.position:"")+(m.method==="name"?" · name match":""):"");
      tags.append(make("span","tag "+m.kind,text));
    }
    content.append(tags);
  }
  if (p.abstract) { const details=make("details","abstract");details.append(make("summary","","Abstract preview"),make("p","",p.abstract));if(!demo)details.append(extLink("Full record ↗",p.url));content.append(details); }
  for (const r of p.related||[]) {
    const el=make("div","related","Possible related version: ");
    el.append(extLink(r.type==="preprint"?"preprint ↗":"publication ↗",r.url));content.append(el);
  }
  const controls=make("div","paper-controls");
  const bookmark=make("button","icon-button "+(isSaved(p)?"saved":""),isSaved(p)?"★":"☆");
  bookmark.type="button";bookmark.setAttribute("aria-label",isSaved(p)?"Remove saved paper":"Save paper");bookmark.title=bookmark.getAttribute("aria-label");bookmark.setAttribute("aria-pressed",String(isSaved(p)));bookmark.addEventListener("click",()=>toggle(p,"saved"));
  const read=make("button","icon-button "+(isRead(p)?"read-on":""),isRead(p)?"✓":"○");
  read.type="button";read.setAttribute("aria-label",isRead(p)?"Mark unread":"Mark read");read.title=read.getAttribute("aria-label");read.setAttribute("aria-pressed",String(isRead(p)));read.addEventListener("click",()=>toggle(p,"read"));
  controls.append(bookmark,read);card.append(content,controls);return card;
}
function showNotice() {
  const notice=$("#notice");notice.replaceChildren();notice.className="notice";notice.hidden=false;
  if (demo) {
    notice.append(make("strong","","Demo mode — fictional examples only"),make("p","","These records demonstrate the dashboard. They are not actual papers or part of your RSS feed."));
    const b=make("button","button small","Return to actual feed");b.addEventListener("click",()=>{demo=false;setView("all");});notice.append(b);
  } else if (loadError) {
    notice.classList.add("warn");notice.append(make("strong","","Unable to load local feed data"),make("p","","Open this project using a local HTTP server or GitHub Pages, not by double-clicking index.html."));
  } else if (!data.updated_at) {
    notice.append(make("strong","","Your feed is ready to be connected"),make("p","","Run the “Update papers and publish” workflow on GitHub to retrieve actual publications. See README.md for setup."));
    const b=make("button","button small","Explore demo");b.addEventListener("click",()=>{demo=true;setView("all");});notice.append(b);
  } else if (data.warnings?.length) {
    notice.classList.add("warn");
    notice.append(make("strong","",data.queries_successful?"Feed updated with warnings":"Last sync did not succeed"),make("p","",data.queries_successful+" / "+data.queries_attempted+" queries succeeded. Previous results are retained where possible."));
    const details=make("details");details.append(make("summary","","View update warnings"));const list=make("ul");for (const w of data.warnings) list.append(make("li","",w));details.append(list);notice.append(details);
  } else {notice.hidden=true;}
}
function render() {
  const papers=getPapers();
  const counts={all:papers.length, unread:papers.filter(p=>!isRead(p)).length, saved:papers.filter(isSaved).length, preprints:papers.filter(p=>p.type==="preprint").length, following:papers.filter(p=>matched(p,"author")).length,topics:papers.filter(p=>matched(p,"topic")).length};
  for(const c of $$("[data-count]"))c.textContent=counts[c.dataset.count]||0;
  for (const b of $$(".watch-item")) {
    const kind=b.dataset.authorId?"author":"topic", id=b.dataset.authorId||b.dataset.topicId;
    b.querySelector(".nav-count").textContent=papers.filter(p=>matched(p,kind,id)).length;
    b.classList.toggle("active",state[kind]===id);
  }
  for(const b of $$(".nav-item")){const selected=b.dataset.view===view;b.classList.toggle("active",selected);if(selected)b.setAttribute("aria-current","page");else b.removeAttribute("aria-current");}
  $("#heading").textContent=state.author&&view==="following"?watch("author",state.author)?.name||views[view][0]:state.topic&&view==="topics"?watch("topic",state.topic)?.name||views[view][0]:views[view][0];
  $("#subtitle").textContent=views[view][1];$("#crumb").textContent=views[view][2];
  $("#metric-unread").textContent=counts.unread;$("#metric-new").textContent=papers.filter(p=>dayAge(p.date)>=0&&dayAge(p.date)<7).length;$("#metric-preprints").textContent=counts.preprints;$("#metric-authors").textContent=config.authors.length;$("#metric-topic-detail").textContent=config.authors.length+" authors · "+config.topics.length+" topics";
  $("#status").classList.toggle("ok",!!data.last_success_at&&!data.warnings?.length&&!demo);
  $("#status").replaceChildren(make("span","status-dot"),document.createTextNode(demo?"Demo mode":data.last_success_at?"Synced "+prettyDate(data.last_success_at.slice(0,10)):"Not yet synced"));
  $("#foot-status").textContent=data.last_success_at?"Last successful query: "+timestamp(data.last_success_at):"Awaiting first sync";
  showNotice();
  filtered=currentResults(papers);
  const container=$("#papers");container.replaceChildren();
  $("#result-count").textContent=filtered.length+" "+(filtered.length===1?"paper":"papers")+" · "+Math.min(filtered.length,page*pageSize)+" shown";
  for(const p of filtered.slice(0,page*pageSize))container.append(makePaper(p));
  $("#load-more").hidden=filtered.length<=page*pageSize;
  for (const selector of ["#csv","#bib","#mark-all"]) $(selector).disabled=!filtered.length;
  if (!filtered.length) {
    const empty=make("div","empty");const initial=!data.updated_at&&!demo;
    empty.append(make("h2","",initial?"No papers collected yet":"No papers match this view"),
      make("p","",initial?"Once the scheduled update runs, newly discovered papers will appear here.":"Try adjusting your filters or adding relevant researchers and topic queries to the watchlist."));
    const b=make("button","button",initial?"Manage watchlist":"Clear filters");b.addEventListener("click",initial?openConfig:()=>setView("all"));empty.append(b);container.append(empty);
  }
}
for (const b of $$(".nav-item")) b.addEventListener("click",()=>setView(b.dataset.view));
for (const b of $$("[data-metric]")) b.addEventListener("click",()=>{const v=b.dataset.metric;if(v==="recent"){setView("all");state.range="7";syncControls();render();}else setView(v);});
$("#metric-watch").addEventListener("click",openConfig);
for (const key of Object.keys(state)) $("#"+key).addEventListener(key==="search"?"input":"change",e=>{state[key]=e.target.value;page=1;render();});
$("#clear").addEventListener("click",()=>setView("all"));
$("#load-more").addEventListener("click",()=>{page++;render();});
$("#mark-all").addEventListener("click",()=>{if(filtered.length>1&&!confirm("Mark all "+filtered.length+" matching papers as read?"))return;for(const p of filtered)preferences.read.add(pkey(p));persist();render();});
$("#mobile-menu").addEventListener("click",()=>$(".sidebar").classList.toggle("open"));
function download(name,body,mime) {
  const url=URL.createObjectURL(new Blob([body],{type:mime}));const a=make("a");a.href=url;a.download=name;document.body.append(a);a.click();a.remove();setTimeout(()=>URL.revokeObjectURL(url),1000);
}
function csvQuote(value) { let s=String(value??""); if (/^[=+\-@\t\r]/.test(s))s="'"+s; return '"'+s.replaceAll('"','""')+'"'; }
$("#csv").addEventListener("click",()=>{
  const table=[["Title","Authors","Publication date","Venue","Type","DOI","URL","Matched authors","Matched topics","First discovered"]];
  for (const p of filtered)table.push([p.title,p.authors.join("; "),p.date,p.venue,p.type,p.doi||"",p.url||"",p.matches.filter(m=>m.kind==="author").map(m=>watch(m.kind,m.id)?.name).join("; "),p.matches.filter(m=>m.kind==="topic").map(m=>watch(m.kind,m.id)?.name).join("; "),p.first_seen]);
  download((demo?"DEMO-":"")+"paperwatch.csv","\ufeff"+table.map(r=>r.map(csvQuote).join(",")).join("\r\n"),"text/csv;charset=utf-8");
});
function bibSafe(value){return String(value??"").replace(/[\\{}%&#_$~^]/g,c=>({"\\":"\\textbackslash{}","{":"\\{","}":"\\}","%":"\\%","&":"\\&","#":"\\#","_":"\\_","$":"\\$","~":"\\textasciitilde{}","^":"\\textasciicircum{}"}[c]));}
$("#bib").addEventListener("click",()=>{
  const records=filtered.map((p,i)=>{
    const key=(p.authors[0]||"Paper").split(" ").pop().replace(/[^a-zA-Z0-9]/g,"")+p.date.slice(0,4)+"_"+(i+1);
    const fields={title:p.title,author:p.authors.join(" and "),year:p.date.slice(0,4),[p.type==="preprint"?"howpublished":"journal"]:p.venue,doi:p.doi,url:p.url,note:p.type==="preprint"?"Preprint":undefined};
    return "@"+(p.type==="preprint"?"misc":"article")+"{"+key+",\n"+Object.entries(fields).filter(([,v])=>v).map(([k,v])=>"  "+k+" = {"+bibSafe(v)+"}").join(",\n")+"\n}";
  });
  download((demo?"DEMO-":"")+"paperwatch.bib",records.join("\n\n")+"\n","application/x-bibtex;charset=utf-8");
});
function openConfig() {
  const content=$("#config-content");content.replaceChildren();
  content.append(make("div","config-info","Edit watchlist.json in your GitHub repository and run the update workflow. Name-based matches may include other researchers with the same initials; use ORCID or a verified OpenAlex ID for precision. Changes take effect after the next successful update."));
  content.append(make("h3","","Tracked researchers ("+config.authors.length+")"));
  for (const a of config.authors) {
    const row=make("div","config-row"),description=make("div");
    description.append(make("strong","",a.name),make("small","",(a.group||"Other authors")+" · "+(a.orcid?"ORCID: "+a.orcid:a.openalex_id?"OpenAlex ID configured":"Name search — verify identity")));
    row.append(description,extLink("Find ID ↗","https://openalex.org/authors?search="+encodeURIComponent(a.name)));content.append(row);
  }
  content.append(make("h3","","Topic queries ("+config.topics.length+")"));
  for (const t of config.topics) {const row=make("div","config-row"),description=make("div");description.append(make("strong","",t.name),make("small","",t.query));row.append(description);content.append(row);}
  const edit=$("#edit-config"),repo=safeLink(config.repository_url);edit.hidden=!repo;if(repo)edit.href=repo.replace(/\/$/,"")+"/edit/main/watchlist.json";
  const dialog=$("#config-dialog");if (!dialog.open)dialog.showModal();
}
$("#open-config").addEventListener("click",openConfig);
$("#config-button").addEventListener("click",openConfig);
$("#close-config").addEventListener("click",()=>$("#config-dialog").close());
$("#download-config").addEventListener("click",()=>{
  const copy={...config};delete copy.repository_url;delete copy.site_url;download("watchlist.json",JSON.stringify(copy,null,2)+"\n","application/json");
});
async function init() {
  try {
    const requests=await Promise.all([fetch("data/watchlist.json",{cache:"no-cache"}),fetch("data/papers.json",{cache:"no-cache"})]);
    if(requests.some(r=>!r.ok))throw Error("Data request failed");
    [config,data]=await Promise.all(requests.map(r=>r.json()));
    if(!Array.isArray(config.authors)||!Array.isArray(config.topics)||!Array.isArray(data.papers))throw Error("Invalid data format");
    $("#brand-name").textContent=config.site_title||"Paperwatch";document.title=(config.site_title||"Paperwatch")+" — Research feed";
  } catch (error) { console.error(error);loadError=true;config={authors:[],topics:[],site_title:"Paperwatch"};data={papers:[]};}
  populateNavigation();syncControls();render();
}
init();
