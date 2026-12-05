"use strict";
const el = id => document.getElementById(id);
let employers = [], jobs = [], page = 0, loaded = false;
const pageSize = 25;
const number = v => typeof v === "number" ? v.toLocaleString("en-US") : "—";
const date = v => v ? String(v).slice(0,10) : "—";
function cell(row, value) { const td = row.insertCell(); td.textContent = value == null ? "—" : String(value); return td; }
function link(td, raw, label) { try { const url = new URL(raw); if (url.protocol !== "https:") return; const a = document.createElement("a"); a.href = url.href; a.textContent = label; a.target = "_blank"; a.rel = "noopener noreferrer"; td.append(a); } catch { td.textContent = "Unavailable"; } }
function showTab(name) { for (const n of ["jobs","employers"]) { el(n+"Panel").hidden = n !== name; el(n+"Tab").classList.toggle("active", n === name); el(n+"Tab").setAttribute("aria-pressed", String(n === name)); } }
function renderEmployers() {
 const q = el("search").value.trim().toLowerCase(), state = el("state").value;
 const matches = employers.filter(e => (!state || e.employer_state === state) && [e.employer_name,e.example_titles,e.institution_hints].join(" ").toLowerCase().includes(q));
 const pages = Math.ceil(matches.length/pageSize);
 page = Math.max(0, Math.min(page, pages-1));
 el("employerRows").replaceChildren();
 for (const e of matches.slice(page*pageSize,(page+1)*pageSize)) { const row = el("employerRows").insertRow(); cell(row,e.employer_name);cell(row,e.employer_state);cell(row,e.certified_lca_count);cell(row,e.example_titles);cell(row,e.cap_exempt_status || "unverified"); }
 el("employerResults").textContent = loaded ? number(matches.length)+" candidate institutions — not verified sponsors" : "No successful historical import is currently published.";
 el("page").textContent = pages ? "Page "+(page+1)+" of "+pages : "";
 el("prev").disabled = page===0;el("next").disabled = page+1>=pages;
}
function renderJobs() {
 const q=el("jobSearch").value.trim().toLowerCase();
 el("jobRows").replaceChildren();
 for(const j of jobs.filter(j=>[j.title,j.employer,j.location].join(" ").toLowerCase().includes(q))) { const row=el("jobRows").insertRow();cell(row,j.title);cell(row,[j.employer,j.location].filter(Boolean).join(" · "));const sponsor=cell(row,j.sponsorship_status || "unconfirmed"); if(j.policy_url){sponsor.append(document.createElement("br"));link(sponsor,j.policy_url,"Staff policy");} if(j.skills?.length){row.cells[0].append(document.createElement("br"));const note=document.createElement("small");note.textContent=j.skills.join(" · ");row.cells[0].append(note);}cell(row,[j.posted_at,j.checked_at].filter(Boolean).join(" / "));link(cell(row,""),j.url,"Official listing"); }
}
el("jobsTab").addEventListener("click",()=>showTab("jobs"));
el("employersTab").addEventListener("click",()=>showTab("employers"));
for(const id of ["search","state"]) el(id).addEventListener("input",()=>{page=0;renderEmployers();});
el("prev").addEventListener("click",()=>{page--;renderEmployers();});
el("next").addEventListener("click",()=>{page++;renderEmployers();});
el("jobSearch").addEventListener("input",renderJobs);
async function load() {
 try {
  const res=await fetch("data/dashboard.json",{cache:"no-cache"});if(!res.ok) throw Error("HTTP "+res.status);
  const d=await res.json(); employers=d.employers || [];jobs=d.jobs || [];loaded=d.import_available===true;
  el("employerCount").textContent=loaded?number(employers.length):"—";
  el("lcaCount").textContent=number(d.summary?.matching_certified_lcas);
  el("lastImport").textContent=date(d.import_at);
  const coverage=d.job_sources || []; const ok=coverage.filter(x=>x.status==="success").length; el("jobCount").textContent=ok?number(jobs.length):"—";
  el("jobsEmpty").hidden=d.jobs_connected && jobs.length>0;
  if(d.jobs_connected && !jobs.length) el("jobsEmpty").textContent=ok?"No matching leads in the successfully scanned sources.":"Vacancy collection failed for every source; no conclusions can be drawn.";
  el("jobResults").hidden=!d.jobs_connected || !jobs.length;
  el("download").hidden=!loaded;
  const state=el("state");for(const v of [...new Set(employers.map(e=>e.employer_state).filter(Boolean))].sort()){const o=document.createElement("option");o.value=v;o.textContent=v;state.append(o);}
  const status=el("status");status.className="alert "+(loaded && d.latest_import_status==="success"?"alert-info":"alert-warning");
  status.textContent=(loaded?"Historical snapshot available. ":"No successful historical import available. ")+"Latest completed import: "+(d.latest_import_status || "not run")+". Published "+date(d.published_at)+". "+(!d.jobs_connected?"Live vacancy collection is not connected yet.":"");
  if(d.jobs_connected){status.textContent+=" Jobs checked "+date(d.jobs_checked_at)+"; sources succeeded "+ok+"/"+coverage.length+". "+coverage.filter(x=>x.status!=="success").map(x=>x.employer+": source failed").join("; "); if(ok<coverage.length)status.className="alert alert-warning";} renderEmployers();renderJobs();
 } catch(e) { el("status").className="alert alert-danger";el("status").textContent="Unable to load published data. Check GitHub Actions for deployment status.";renderEmployers(); }
}
load();