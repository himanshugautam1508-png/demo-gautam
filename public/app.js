const $ = (s, root=document) => root.querySelector(s);
const $$ = (s, root=document) => [...root.querySelectorAll(s)];
let state = null;
let currentView = "marketplace";
let selectedOffer = null;
let toastTimer = null;

const escapeHtml = (value) => String(value ?? "").replace(/[&<>"']/g, c => ({"&":"&amp;","<":"&lt;",">":"&gt;",'"':"&quot;","'":"&#39;"}[c]));
const dateTime = value => new Date(value).toLocaleString([], {dateStyle:"medium",timeStyle:"short"});
const money = value => `${value} credit${Math.abs(value)===1?"":"s"}`;

function notify(message, ok=true) {
  const box = $("#toast");
  box.textContent = message;
  box.className = `toast show ${ok ? "success" : "error"}`;
  clearTimeout(toastTimer);
  toastTimer = setTimeout(() => box.className = "toast", 5500);
}
async function api(path, payload={}) {
  const response = await fetch(path, {method:"POST",headers:{"Content-Type":"application/json"},body:JSON.stringify(payload)});
  const data = await response.json();
  if (response.status===401) showAuthGate();
  if (!response.ok || !data.ok) throw new Error(data.message || "Something went wrong.");
  return data;
}
function showAuthGate(message="") {
  $("#authGate").hidden=false; $("#appHeader").hidden=true; $("#appMain").hidden=true;
  if(message){const n=$("#authNotice");n.textContent=message;n.style.display="block";}
}
function showApp() { $("#authGate").hidden=true; $("#appHeader").hidden=false; $("#appMain").hidden=false; }
async function loadState() {
  const response=await fetch("/api/state");
  if(response.status===401){state=null;showAuthGate();return;}
  if(!response.ok) throw new Error("Could not load SkillSwap.");
  state=await response.json(); showApp(); render();
}
function render() {
  if (!state) return;
  $("#headerMemberName").textContent = state.current_member.name;
  $("#headerBalance").textContent = state.balance;
  $$(".tab").forEach(t => t.classList.toggle("active",t.dataset.view===currentView));
  const view = $("#view");
  if (currentView==="marketplace") view.innerHTML = renderMarketplace();
  if (currentView==="wallet") view.innerHTML = renderWallet();
  if (currentView==="sessions") view.innerHTML = renderSessions();
  if (currentView==="mentor") view.innerHTML = renderMentor();
  bindViewEvents();
}
function renderMarketplace() {
  const categories = [...new Set(state.offers.map(o=>o.category))].sort();
  return `
    <div class="section-head"><div><h2>Find your next skill</h2><p>Learn from peers. Share what you know. Spend time credits, not money.</p></div><span class="pill">${state.offers.length} skills available</span></div>
    <div class="filters">
      <div class="field search-field"><label for="searchInput">Search skills or mentors</label><input id="searchInput" placeholder="Try Python, Priya..." value="${escapeHtml($("#searchInput")?.value||"")}"></div>
      <div class="field"><label for="categoryFilter">Category</label><select id="categoryFilter"><option value="">All categories</option>${categories.map(c=>`<option>${escapeHtml(c)}</option>`).join("")}</select></div>
      <div class="field"><label for="levelFilter">Level</label><select id="levelFilter"><option value="">All levels</option><option>Beginner</option><option>Intermediate</option><option>Advanced</option></select></div>
      <div class="field"><label for="sortFilter">Sort by</label><select id="sortFilter"><option value="default">Recommended</option><option value="costAsc">Credits: low to high</option><option value="costDesc">Credits: high to low</option><option value="ratingDesc">Rating: high to low</option></select></div>
    </div>
    <div id="offerGrid" class="offer-grid"></div>
    <div id="slotModal" class="panel hidden"></div>`;
}
function renderOfferCards() {
  const grid = $("#offerGrid");
  if (!grid) return;
  const search = ($("#searchInput")?.value||"").trim().toLowerCase();
  const category = $("#categoryFilter")?.value||"";
  const level = $("#levelFilter")?.value||"";
  const sort = $("#sortFilter")?.value||"default";
  let offers = state.offers.filter(o =>
    (!search || o.title.toLowerCase().includes(search) || o.mentor_name.toLowerCase().includes(search)) &&
    (!category || o.category===category) && (!level || o.level===level)
  );
  if (sort==="costAsc") offers.sort((a,b)=>a.cost-b.cost);
  if (sort==="costDesc") offers.sort((a,b)=>b.cost-a.cost);
  if (sort==="ratingDesc") offers.sort((a,b)=>(b.avg_rating||0)-(a.avg_rating||0));
  if (!offers.length) {
    grid.innerHTML = `<div class="empty" style="grid-column:1/-1"><b>No matching skills found</b>Try changing your search, category or level filters.</div>`;
    return;
  }
  grid.innerHTML = offers.map(o=>{
    const own = o.mentor_id===state.current_member.id;
    const full = o.open_slots===0;
    const slotBadge = full
      ? '<span class="pill red">Fully Booked</span>'
      : own
        ? '<span class="pill gold">Your offer</span>'
        : `<span class="pill">${o.open_slots} open slot${o.open_slots===1?"":"s"}</span>`;
    return `<article class="offer-card">
      <div class="offer-top"><span class="pill">${escapeHtml(o.category)}</span>${slotBadge}</div>
      <h3>${escapeHtml(o.title)}</h3><div class="mentor-name">Mentor · ${escapeHtml(o.mentor_name)}</div>
      <div class="offer-meta"><span>${escapeHtml(o.level)}</span><span>${o.duration} min</span><span>★ ${o.avg_rating?Number(o.avg_rating).toFixed(1):"New"} (${o.rating_count})</span></div>
      <div class="offer-bottom"><div class="cost">${o.cost} <small>credits / session</small></div><button class="btn ${own||full?"btn-outline":"btn-primary"} btn-small" data-open-offer="${o.id}" ${full?"disabled":""}>${own?"Your offer":full?"Fully booked":"View slots"}</button></div>
    </article>`;
  }).join("");
}
function renderWallet() {
  return `<div class="section-head"><div><h2>Credit wallet</h2><p>Your credits are earned by teaching and spent on learning.</p></div></div>
    <div class="balance-panel"><div><div class="label">AVAILABLE BALANCE · ${escapeHtml(state.current_member.name)}</div><div class="balance-number">${state.balance} <span style="font-size:17px">credits</span></div><div class="balance-note">Every transaction is recorded in your ledger.</div></div><div class="balance-symbol">◈</div></div>
    <div class="panel"><div class="section-head"><div><h3 style="margin:0;font:800 17px Manrope">Transaction history</h3><p>Newest transactions first · ${state.ledger.length} entries</p></div><button id="exportCsv" class="btn btn-outline btn-small">Export CSV</button></div>
    ${state.ledger.length?`<div class="table-wrap"><table class="data-table"><thead><tr><th>Date & time</th><th>Type</th><th>Related session</th><th>Amount</th><th>Running balance</th></tr></thead><tbody>${state.ledger.map(l=>`<tr><td>${dateTime(l.created_at)}</td><td>${escapeHtml(l.type)}</td><td>${escapeHtml(l.booking_id||"—")}<br><span class="muted">${escapeHtml(l.skill||l.description)}</span></td><td class="${l.amount>=0?"positive":"negative"}">${l.amount>0?"+":""}${l.amount}</td><td><b>${l.running_balance}</b></td></tr>`).join("")}</tbody></table></div>`:`<div class="empty"><b>No transactions yet</b>Your bookings, refunds and earnings will appear here.</div>`}
    <div class="reconcile">Starting ${state.starting_credits} + ledger sum (${state.ledger_sum>=0?"+":""}${state.ledger_sum}) = <strong>${state.balance} credits</strong> · ${state.balance===state.starting_credits+state.ledger_sum?"Reconciled ✓":"Check ledger"}</div></div>`;
}
function renderSessions() {
  return `<div class="section-head"><div><h2>My sessions</h2><p>Track your learning bookings, cancellations and reviews.</p></div><span class="pill">${state.my_sessions.filter(s=>s.status==="Booked").length} active</span></div>
  ${state.my_sessions.length?`<div class="session-list">${state.my_sessions.map(s=>`<article class="session-card"><div><div class="offer-top"><span class="status ${s.status}">${s.status}</span><span class="muted" style="font-size:10px">${escapeHtml(s.id)}</span></div><h3>${escapeHtml(s.skill)}</h3><div class="session-detail">Mentor: ${escapeHtml(s.mentor_name)}<br>${dateTime(s.start_at)} · ${s.duration} min · ${s.cost} credits</div>
  ${s.status==="Completed" && s.my_rating?`<div class="notice">Your rating: ${"★".repeat(s.my_rating)}${"☆".repeat(5-s.my_rating)}</div>`:""}
  </div><div class="session-actions">${s.status==="Booked"?`<button class="btn btn-danger btn-small" data-cancel="${s.id}">Cancel session</button>`:""}
  ${s.status==="Completed"&&!s.my_rating?`<select class="rating-select" id="rating-${s.id}" aria-label="Rating for ${escapeHtml(s.skill)}"><option value="">Rate 1–5</option><option value="5">★★★★★ · 5</option><option value="4">★★★★ · 4</option><option value="3">★★★ · 3</option><option value="2">★★ · 2</option><option value="1">★ · 1</option></select><button class="btn btn-primary btn-small" data-rate="${s.id}">Submit rating</button>`:""}</div></article>`).join("")}</div>`:`<div class="empty"><b>No sessions yet</b>Visit the Marketplace to book a skill session with another member.</div>`}`;
}
function renderMentor() {
  return `<div class="section-head"><div><h2>Mentor desk</h2><p>Create an offer and manage the sessions learners have booked with you.</p></div></div>
  <div class="panel"><h3 style="font:800 17px Manrope;margin:0 0 16px">Create a skill offer</h3>
    <form id="offerForm"><div class="form-grid">
      <div class="field full"><label for="offerTitle">Skill title *</label><input id="offerTitle" required maxlength="80" placeholder="e.g. Intro to Python"></div>
      <div class="field"><label for="offerCategory">Category *</label><select id="offerCategory" required><option value="">Choose category</option>${["Programming","Languages","Music","Design","Academics","Business","Career","Other"].map(x=>`<option>${x}</option>`).join("")}</select></div>
      <div class="field"><label for="offerLevel">Level *</label><select id="offerLevel" required><option value="">Choose level</option><option>Beginner</option><option>Intermediate</option><option>Advanced</option></select></div>
      <div class="field"><label for="offerDuration">Duration *</label><select id="offerDuration"><option value="30">30 minutes</option><option value="60">60 minutes</option></select></div>
      <div class="field"><label for="offerCost">Credit cost (1–5) *</label><input id="offerCost" type="number" min="1" max="5" value="2" required></div>
      <div class="field full"><label>Time slots * (at least one)</label><div id="slotInputs"><div class="slot-input-row"><input type="datetime-local" class="offer-slot" required><button type="button" class="btn btn-outline btn-small remove-slot" disabled>Remove</button></div></div><button type="button" id="addSlot" class="btn btn-outline btn-small">+ Add another slot</button><p class="hint">Slots must be in the future and cannot overlap for this offer.</p></div>
      <div class="full"><button class="btn btn-primary" type="submit">Publish offer</button></div>
    </div></form>
  </div>
  <div class="section-head"><div><h3 style="font:800 18px Manrope;margin:0">Learner bookings on your offers</h3><p>Sessions are ordered by start time.</p></div></div>
  ${state.mentor_sessions.length?`<div class="session-list">${state.mentor_sessions.map(s=>`<article class="session-card"><div><div class="offer-top"><span class="status ${s.status}">${s.status}</span><span class="muted" style="font-size:10px">${escapeHtml(s.id)}</span></div><h3>${escapeHtml(s.skill)}</h3><div class="session-detail">Learner: ${escapeHtml(s.learner_name)}<br>${dateTime(s.start_at)} · ${s.cost} credits</div></div>
  <div class="session-actions">${s.status==="Booked"?`<button class="btn btn-primary btn-small" data-complete="${s.id}">Mark completed</button>`:""}</div></article>`).join("")}</div>`:`<div class="empty"><b>No learner bookings yet</b>When someone books one of your offers, it will appear here.</div>`}`;
}
function bindViewEvents() {
  if (currentView==="marketplace") {
    ["searchInput","categoryFilter","levelFilter","sortFilter"].forEach(id=>$("#"+id)?.addEventListener(id==="searchInput"?"input":"change",renderOfferCards));
    renderOfferCards();
  }
  $("#exportCsv")?.addEventListener("click",exportCsv);
  $("#offerForm")?.addEventListener("submit",submitOffer);
  $("#addSlot")?.addEventListener("click",()=>{
    const row=document.createElement("div"); row.className="slot-input-row";
    row.innerHTML='<input type="datetime-local" class="offer-slot" required><button type="button" class="btn btn-outline btn-small remove-slot">Remove</button>';
    $("#slotInputs").appendChild(row); updateRemoveButtons();
  });
  $$(".remove-slot").forEach(b=>b.addEventListener("click",()=>{b.parentElement.remove();updateRemoveButtons();}));
  $$("[data-open-offer]").forEach(b=>b.addEventListener("click",()=>openOffer(b.dataset.openOffer)));
  $$("[data-cancel]").forEach(b=>b.addEventListener("click",()=>cancel(b.dataset.cancel)));
  $$("[data-complete]").forEach(b=>b.addEventListener("click",()=>complete(b.dataset.complete)));
  $$("[data-rate]").forEach(b=>b.addEventListener("click",()=>rate(b.dataset.rate)));
  $$("[data-shift]").forEach(b=>b.addEventListener("click",()=>shiftTime(b.dataset.shift,Number(b.dataset.hours))));
}
function updateRemoveButtons(){const rows=$$(".slot-input-row");rows.forEach(r=>$(".remove-slot",r).disabled=rows.length===1);}
function openOffer(id) {
  const offer=state.offers.find(o=>o.id===id); if(!offer)return;
  selectedOffer=id;
  const modal=$("#slotModal"); modal.classList.remove("hidden");
  modal.innerHTML=`<div class="section-head"><div><h3 style="margin:0;font:800 18px Manrope">${escapeHtml(offer.title)} · Time slots</h3><p>${escapeHtml(offer.mentor_name)} · ${offer.duration} min · ${offer.cost} credits</p></div><button id="closeSlots" class="btn btn-outline btn-small">Close</button></div>
  <div class="slot-list">${offer.slots.map(s=>`<div class="slot-row"><div><b>${dateTime(s.start_at)}</b><small>${s.status==="available"?"Available to book":s.status==="taken"?"Already taken":"Past slot"}</small></div><div style="display:flex;align-items:center;gap:12px"><span class="slot-status ${s.status}">${s.status}</span><button class="btn btn-primary btn-small" data-book="${s.id}" ${s.status!=="available"||offer.mentor_id===state.current_member.id?"disabled":""}>Book slot</button></div></div>`).join("")}</div>`;
  $("#closeSlots").addEventListener("click",()=>modal.classList.add("hidden"));
  $$("[data-book]",modal).forEach(b=>b.addEventListener("click",()=>book(b.dataset.book)));
  modal.scrollIntoView({behavior:"smooth",block:"nearest"});
}
async function refreshAndNotify(message){await loadState();notify(message,true);}
async function book(slotId){try{const r=await api("/api/book",{member_id:state.current_member.id,slot_id:slotId});await loadState();notify(r.message,true);}catch(e){notify(e.message,false);await loadState();}}
async function cancel(id){
  const s=state.my_sessions.find(x=>x.id===id); if(!s)return;
  const hours=(new Date(s.start_at)-Date.now())/3600000;
  const refund=hours>=2?s.cost:Math.floor(s.cost/2);
  if(!confirm(`Cancel ${s.skill}?\nExpected refund: ${refund} credit(s).\n${hours>=2?"You are at least 2 hours before the session.":"Less than 2 hours remain; 50% refund rounded down."}`))return;
  try{const r=await api("/api/cancel",{member_id:state.current_member.id,booking_id:id});await loadState();notify(r.message,true);}catch(e){notify(e.message,false);await loadState();}
}
async function complete(id){try{const r=await api("/api/complete",{member_id:state.current_member.id,booking_id:id});await loadState();notify(r.message,true);}catch(e){notify(e.message,false);await loadState();}}
async function rate(id){const value=$("#rating-"+CSS.escape(id))?.value;if(!value){notify("Choose a rating from 1 to 5 first.",false);return;}try{const r=await api("/api/rate",{member_id:state.current_member.id,booking_id:id,rating:value});await loadState();notify(r.message,true);}catch(e){notify(e.message,false);await loadState();}}
async function shiftTime(id,hours){try{const r=await api("/api/demo/shift",{member_id:state.current_member.id,booking_id:id,hours_from_now:hours});await loadState();notify(r.message,true);}catch(e){notify(e.message,false);await loadState();}}
async function submitOffer(e){
  e.preventDefault();
  const slots=$$(".offer-slot").map(x=>x.value).filter(Boolean);
  const data={member_id:state.current_member.id,title:$("#offerTitle").value,category:$("#offerCategory").value,level:$("#offerLevel").value,duration:$("#offerDuration").value,cost:$("#offerCost").value,slots};
  try{const r=await api("/api/offers",data);await loadState();notify(r.message,true);}catch(err){notify(err.message,false);}
}
function exportCsv(){
  const rows=[["Date","Type","Booking ID","Skill","Amount","Running balance"],...state.ledger.map(l=>[l.created_at,l.type,l.booking_id||"",l.skill||l.description,l.amount,l.running_balance])];
  const csv=rows.map(row=>row.map(v=>`"${String(v??"").replace(/"/g,'""')}"`).join(",")).join("\n");
  const blob=new Blob([csv],{type:"text/csv;charset=utf-8"});const url=URL.createObjectURL(blob);
  const a=document.createElement("a");a.href=url;a.download=`skillswap-${state.current_member.name.toLowerCase()}-ledger.csv`;a.click();URL.revokeObjectURL(url);
}

$$(".tab").forEach(t=>t.addEventListener("click",()=>{currentView=t.dataset.view;selectedOffer=null;render();}));
$("#showSignup").addEventListener("click",()=>{$("#loginForm").hidden=true;$("#signupForm").hidden=false;$("#authNotice").style.display="none";});
$("#showLogin").addEventListener("click",()=>{$("#signupForm").hidden=true;$("#loginForm").hidden=false;$("#authNotice").style.display="none";});
$("#loginForm").addEventListener("submit",async e=>{
  e.preventDefault();const button=e.submitter;button.disabled=true;button.textContent="Signing in...";
  try{await authRequest("/auth/login",{email:$("#loginEmail").value,password:$("#loginPassword").value});await loadState();}
  catch(err){showAuthGate(err.message||"Sign in failed. Please try again.");}
  finally{button.disabled=false;button.textContent="Sign in";}
});
async function authRequest(path,payload) {
  const controller=new AbortController();
  const timeout=setTimeout(()=>controller.abort(),18000);
  try {
    const response=await fetch(path,{method:"POST",headers:{"Content-Type":"application/json"},body:JSON.stringify(payload),signal:controller.signal});
    let data={};try{data=await response.json();}catch{}
    if(!response.ok||!data.ok) throw new Error(data.message||("Request failed ("+response.status+"). Please try again."));
    return data;
  } catch(err) {
    if(err.name==="AbortError") throw new Error("The request took too long. Please check your connection and try again.");
    throw err;
  } finally {clearTimeout(timeout);}
}
$("#signupForm").addEventListener("submit",async e=>{
  e.preventDefault();const button=e.submitter;button.disabled=true;button.textContent="Creating account...";
  $("#authNotice").style.display="none";
  try {
    const d=await authRequest("/auth/signup",{name:$("#signupName").value,email:$("#signupEmail").value,password:$("#signupPassword").value});
    if(d.needs_signin){$("#signupForm").hidden=true;$("#loginForm").hidden=false;showAuthGate(d.message);return;}
    await loadState();
  } catch(err) {
    const message=err.message||"Could not create account. Please try again.";
    if (/already exists|already registered|user already/i.test(message)) {
      $("#loginEmail").value=$("#signupEmail").value.trim();
      $("#signupForm").hidden=true; $("#loginForm").hidden=false;
      showAuthGate("This email already has a SkillSwap account. Sign in below using the same email and the password you created.");
    } else showAuthGate(message);
  }
  finally {button.disabled=false;button.textContent="Create account";}
});
$("#logoutBtn").addEventListener("click",async()=>{await fetch("/auth/logout",{method:"POST"});state=null;showAuthGate("You have signed out.");});
loadState().catch(e=>showAuthGate("Could not load SkillSwap. Please refresh the page."));