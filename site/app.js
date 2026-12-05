"use strict";
const el = id => document.getElementById(id);
let employers = [], jobs = [], reviewJobs = [], page = 0, loaded = false, aggregateMode = false;
const pageSize = 25;
const number = v => typeof v === "number" ? v.toLocaleString("en-US") : "—";
const date = v => v ? String(v).slice(0,10) : "—";
function cell(row, value) { const td = row.insertCell(); td.textContent = value == null ? "—" : String(value); return td; }
function link(td, raw, label) { try { const url = new URL(raw); if (url.protocol !== "https:") return; const a = document.createElement("a"); a.href = url.href; a.textContent = label; a.target = "_blank"; a.rel = "noopener noreferrer"; td.append(a); } catch { td.textContent = "Unavailable"; } }
function showTab(name) { for (const n of ["jobs","employers"]) { el(n+"Panel").hidden = n !== name; el(n+"Tab").classList.toggle("active", n === name); el(n+"Tab").setAttribute("aria-pressed", String(n === name)); } }
function renderEmployers() {
 const q = el("search").value.trim().toLowerCase(), state = el("state").value;
 const matches = employers.filter(e => (!state || e.employer_state === state) && [e.employer_name,e.example_titles,e.top_job_title,e.institution_hints].join(" ").toLowerCase().includes(q));
 const pages = Math.ceil(matches.length/pageSize);
 page = Math.max(0, Math.min(page, pages-1));
 el("employerRows").replaceChildren();
 for (const e of matches.slice(page*pageSize,(page+1)*pageSize)) { const row = el("employerRows").insertRow(); cell(row,e.employer_name);cell(row,e.employer_state);cell(row,aggregateMode?e.aggregate_lca_count:e.certified_lca_count);cell(row,e.example_titles || e.top_job_title);cell(row,e.cap_exempt_status || "unverified"); }
 el("employerResults").textContent = (loaded || aggregateMode) ? number(matches.length)+" candidate institutions — not verified sponsors" : "No successful historical import is currently published.";
 el("page").textContent = pages ? "Page "+(page+1)+" of "+pages : "";
 el("prev").disabled = page===0;el("next").disabled = page+1>=pages;
}
function showFailedBoards(coverage, watchlist) {
 const boards = new Map(watchlist.map(source => [source.name, source.public_base]));
 const list = el("failedBoardLinks");
 list.replaceChildren();
 for (const source of coverage) {
  if (source.status !== "failed" || !boards.has(source.employer)) continue;
  const item = document.createElement("li");
  link(item, boards.get(source.employer), source.employer);
  list.append(item);
 }
 el("failedBoards").hidden = !list.childElementCount;
}
function renderJobs() {
 const q=el("jobSearch").value.trim().toLowerCase();
 el("jobRows").replaceChildren();
 for(const j of jobs.filter(j=>[j.title,j.employer,j.location].join(" ").toLowerCase().includes(q))) { const row=el("jobRows").insertRow();cell(row,j.title);cell(row,[j.employer,j.location].filter(Boolean).join(" · "));const sponsor=cell(row,j.sponsorship_status || "unconfirmed"); if(j.policy_url){sponsor.append(document.createElement("br"));link(sponsor,j.policy_url,"Employer policy");if(j.policy_note){sponsor.append(document.createElement("br"));const n=document.createElement("small");n.textContent=j.policy_note; sponsor.append(n);}if(j.cap_basis){sponsor.append(document.createElement("br"));const n=document.createElement("small");n.textContent=j.cap_basis;sponsor.append(n);}if(j.cap_source){sponsor.append(document.createElement("br"));link(sponsor,j.cap_source,"Cap basis evidence");}} if(j.skills?.length){row.cells[0].append(document.createElement("br"));const note=document.createElement("small");note.textContent=[j.match_tier,j.skills.join(" · ")].filter(Boolean).join(" — ");row.cells[0].append(note);}cell(row,[j.posted_at || (j.updated_at?"Updated "+date(j.updated_at):"Posted date unknown"),"Checked "+date(j.checked_at),j.closing_date?"Closes "+j.closing_date:""].filter(Boolean).join(" / "));link(cell(row,""),j.url,"Official listing"); }
}
el("jobsTab").addEventListener("click",()=>showTab("jobs"));
el("employersTab").addEventListener("click",()=>showTab("employers"));
for(const id of ["search","state"]) el(id).addEventListener("input",()=>{page=0;renderEmployers();});
el("prev").addEventListener("click",()=>{page--;renderEmployers();});
el("next").addEventListener("click",()=>{page++;renderEmployers();});
el("jobSearch").addEventListener("input",renderJobs);
function reviewKey(raw) {
 try { const u=new URL(raw); if(u.hostname.endsWith(".myworkdayjobs.com") && u.pathname.includes("/job/")) return u.hostname+"/"+u.pathname.split("/").pop();for(const k of [...u.searchParams.keys()])if(k.startsWith("utm_")||["source","gh_src","lever-source"].includes(k))u.searchParams.delete(k);u.hash="";return u.href; }catch{return raw;}
}
function renderReview() {
 const q=el("reviewSearch").value.trim().toLowerCase(), list=el("reviewLinks");
 list.replaceChildren();
 const filtered=reviewJobs.filter(j=>[j.title,j.employer,j.location,j.source,j.match_tier,...(j.domain_matches||[]),...(j.skills||[])].join(" ").toLowerCase().includes(q));
 for(const j of filtered){const item=document.createElement("li");item.className="list-group-item px-0";link(item,j.url,j.title+" · "+j.employer); if(j.alternate_url){item.append(" · ");link(item,j.alternate_url,"Alternate listing");}const detail=document.createElement("div");detail.className="small text-secondary";detail.textContent=[j.source||"Employer directory",j.location,j.date_label,j.salary,j.match_tier,j.review_reason||"Availability and sponsorship unverified",(j.domain_matches||[]).join(", "),(j.skills||[]).join(", ")].filter(Boolean).join(" · ");item.append(detail);if(j.policy_url)link(item,j.policy_url,"Employer policy");list.append(item);}
 el("reviewCount").textContent=filtered.length+(q?" / "+reviewJobs.length:"");
}
el("reviewSearch").addEventListener("input",renderReview);

async function load() {
 try {
  const res=await fetch("data/dashboard.json",{cache:"no-cache"});if(!res.ok) throw Error("HTTP "+res.status);
  const d=await res.json(); employers=d.employers || [];jobs=d.jobs || [];loaded=d.import_available===true;
  aggregateMode=!loaded && Boolean(d.aggregate?.candidates?.length); if(aggregateMode){employers=d.aggregate.candidates;el("aggregateNote").hidden=false;el("aggregateNote").textContent=d.aggregate.warning+" Coverage: "+d.aggregate.coverage+".";el("countLabel").textContent="All certified LCAs (aggregate)";link(el("aggregateNote"),d.aggregate.source," Dataset source");}
  el("employerCount").textContent=(loaded || aggregateMode)?number(employers.length):"—";
  for(const s of d.watchlist || []){const div=document.createElement("div");div.className="list-group-item";const name=document.createElement("strong");name.textContent=s.name;div.append(name,document.createElement("br"));const note=document.createElement("small");note.textContent=s.policy_note+" · "+s.cap_basis+" · "+(s.kind==="watch"?"Manual watchlist":"Automated pilot");div.append(note,document.createElement("br"));link(div,s.public_base,"Careers");if(s.policy){div.append(" · ");link(div,s.policy,"Immigration policy");}if(s.cap_source){div.append(" · ");link(div,s.cap_source,"Cap-exemption evidence");}el("watchlist").append(div);}
  el("lcaCount").textContent=number(d.summary?.matching_certified_lcas);
  el("lastImport").textContent=date(d.import_at);
  const coverage=d.job_sources || []; const ok=coverage.filter(x=>x.status==="success").length; el("jobCount").textContent=(ok || jobs.length)?number(jobs.length):"—";
  const michigan = coverage.find(source => source.employer === "University of Michigan");
  if (michigan?.unique_postings != null) {
   const summary = el("michiganCoverage");
   summary.hidden = false;
   summary.textContent = "U-M Careers: " + michigan.unique_postings + " postings found, " + michigan.descriptions_checked + " matching titles checked, " + (michigan.matches ?? "unknown") + " leads.";
  }
  const checked=new Set(jobs.map(j=>reviewKey(j.url)));
  const unique=new Map();
  for(const j of coverage.flatMap(source=>source.review||[])){const key=reviewKey(j.url);if(!checked.has(key)&&(!unique.has(key)||(j.fit_score||0)>(unique.get(key).fit_score||0)))unique.set(key,j);}
  reviewJobs=[...unique.values()].sort((a,b)=>(b.fit_score||0)-(a.fit_score||0));
  el("reviewLeads").hidden=!reviewJobs.length;renderReview();
  showFailedBoards(coverage, d.watchlist || []);
  el("jobsEmpty").hidden=d.jobs_connected && jobs.length>0;
  if(d.jobs_connected && !jobs.length) el("jobsEmpty").textContent=ok?"No matching leads in the successfully scanned sources.":"Vacancy collection failed for every source; no conclusions can be drawn.";
  el("jobResults").hidden=!d.jobs_connected || !jobs.length;
  el("download").hidden=!loaded;
  const state=el("state");for(const v of [...new Set(employers.map(e=>e.employer_state).filter(Boolean))].sort()){const o=document.createElement("option");o.value=v;o.textContent=v;state.append(o);}
  const status=el("status");status.className="alert "+(loaded && d.latest_import_status==="success"?"alert-info":"alert-warning");
  status.textContent=(loaded?"Historical snapshot available. ":"No successful historical import available. ")+"Latest completed import: "+(d.latest_import_status || "not run")+". Published "+date(d.published_at)+". "+(!d.jobs_connected?"Live vacancy collection is not connected yet.":"");
  if(d.jobs_connected){status.textContent+=" Jobs checked "+date(d.jobs_checked_at)+"; sources succeeded "+ok+"/"+coverage.length+". "+coverage.filter(x=>x.status!=="success").map(x=>x.employer+": "+x.status).join("; "); if(ok<coverage.length)status.className="alert alert-warning";} renderEmployers();renderJobs();
 } catch(e) { el("status").className="alert alert-danger";el("status").textContent="Unable to load published data. Check GitHub Actions for deployment status.";renderEmployers(); }
}
load();