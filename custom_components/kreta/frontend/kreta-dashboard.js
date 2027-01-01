// KRÉTA Home Assistant – dashboard cards, MIT licensed.
(()=>{
/* KRÉTA – one Monday–Friday calendar, local-only, version 2027-01-01. */
const dateKey=(date,tz)=>{const a=new Intl.DateTimeFormat('en-CA',{timeZone:tz,year:'numeric',month:'2-digit',day:'2-digit'}).formatToParts(date);const p=Object.fromEntries(a.map(x=>[x.type,x.value]));return p.year+'-'+p.month+'-'+p.day;};
const addDays=(key,n)=>{const d=new Date(key+'T12:00:00Z');d.setUTCDate(d.getUTCDate()+n);return d.toISOString().slice(0,10);};
const monday=key=>addDays(key,-((new Date(key+'T12:00:00Z').getUTCDay()+6)%7));
const defaultWeek=key=>{const d=new Date(key+'T12:00:00Z').getUTCDay();return d===0||d===6?addDays(monday(key),7):monday(key);};
const midnight=(key,tz)=>{const desired=Date.parse(key+'T00:00:00Z');let guess=desired;for(let i=0;i<3;i++){const parts=new Intl.DateTimeFormat('en-CA',{timeZone:tz,year:'numeric',month:'2-digit',day:'2-digit',hour:'2-digit',minute:'2-digit',second:'2-digit',hourCycle:'h23'}).formatToParts(new Date(guess));const p=Object.fromEntries(parts.map(x=>[x.type,x.value]));guess-=Date.UTC(+p.year,+p.month-1,+p.day,+p.hour,+p.minute,+p.second)-desired;}return new Date(guess).toISOString();};
const value=x=>typeof x==='string'?x:(x?.dateTime||x?.date||'');
const eventDay=(x,tz)=>{const s=value(x);if(/^\d{4}-\d{2}-\d{2}$/.test(s))return s;const d=new Date(s);return Number.isNaN(d.getTime())?'':dateKey(d,tz);};
const eventTime=(x,tz)=>{const s=value(x);if(/^\d{4}-\d{2}-\d{2}$/.test(s))return '';const d=new Date(s);return Number.isNaN(d.getTime())?'':new Intl.DateTimeFormat('hu-HU',{timeZone:tz,hour:'2-digit',minute:'2-digit',hourCycle:'h23'}).format(d);};
const schoolDays=key=>Array.from({length:5},(_,i)=>addDays(key,i));
const titles=['Hétfő','Kedd','Szerda','Csütörtök','Péntek'];
const normalize=v=>String(v||'').trim().toLocaleLowerCase('hu');
const displaySubject=raw=>{const s=String(raw||'Tanóra').trim(),key=normalize(s).replace(/\s+/g,' ').replace(/\.+$/,'');const names={'mat':'Matematika','matek':'Matematika','körny':'Környezetismeret','környism':'Környezetismeret','dig. kult':'Digitális kultúra','dig kult':'Digitális kultúra','digit. kult':'Digitális kultúra','szakkör, dig. kult':'Digitális kultúra szakkör','rehab':'Rehabilitáció','testn':'Testnevelés','magyar ny':'Magyar nyelv','irod':'Irodalom','ang. ny':'Angol nyelv','ének-z':'Ének-zene','viz. kult':'Vizuális kultúra','techn. és terv':'Technika és tervezés'};return names[key]||s.charAt(0).toLocaleUpperCase('hu')+s.slice(1);};
class PaliKretaWeekCard extends HTMLElement{
 constructor(){super();this.attachShadow({mode:'open'});this._auto=true;this._token=0;this._events=[];this._status='loading';}
 setConfig(config){if(!/^calendar\.[a-z0-9_]+$/.test(config.entity||''))throw Error('Naptár entitás szükséges');if(config.detail_entity&&!/^sensor\.[a-z0-9_]+$/.test(config.detail_entity))throw Error('Érvénytelen részletező érzékelő');this._config={...config};this._auto=true;this._started=false;this._maybeStart();}
 set hass(hass){this._hass=hass;this._tz=hass.config?.time_zone||'Europe/Budapest';this._maybeStart();const d=this._today();if(this._todayKey&&d!==this._todayKey){this._todayKey=d;if(this._auto)this._load(true);else this._render();}const stamp=this._config?.detail_entity&&hass.states[this._config.detail_entity]?.last_updated;const gstamp=hass.states[this._gradeEntity()]?.last_updated;if(stamp!==this._detailStamp||gstamp!==this._gradeStamp){this._detailStamp=stamp;this._gradeStamp=gstamp;if(this._status==='ready')this._render();}}
 connectedCallback(){this._maybeStart();this._timer=setInterval(()=>{if(!this._hass||!this._config)return;const d=this._today();if(d!==this._todayKey){this._todayKey=d;if(this._auto){this._load(true);return;}this._render();}if(Date.now()-(this._loadedAt||0)>300000&&this._status!=='loading')this._load(this._auto);},60000);}
 disconnectedCallback(){clearInterval(this._timer);this._token++;this._started=false;}
 getCardSize(){return 7;}
 _gradeEntity(){return this._config?.grade_entity;}
 _grades(){const state=this._hass.states[this._gradeEntity()];if(!state||['unknown','unavailable'].includes(state.state))return [];let raw=state.attributes?.grades_json;try{if(typeof raw==='string')raw=JSON.parse(raw);}catch(_){return [];}return Array.isArray(raw?.grades)?raw.grades.filter(g=>g&&/^\d{4}-\d{2}-\d{2}$/.test(g.grade_date)&&g.subject_name&&g.value!==undefined&&g.value!==null&&String(g.value).trim()):[];}
 _gradeMap(day,events,grades){const matched=new Map(),unmatched=[];for(const g of grades.filter(g=>g.grade_date===day)){const key=normalize(displaySubject(g.subject_name));const candidates=events.filter(e=>normalize(displaySubject(this._detail(e)?.subject_name||e.summary))===key);if(candidates.length===1){const e=candidates[0];if(!matched.has(e))matched.set(e,[]);matched.get(e).push(g);}else unmatched.push({g,ambiguous:candidates.length>1});}return {matched,unmatched};}
 _gradeBadge(g){const badge=this._el('span','grade',String(g.value));badge.setAttribute('aria-label','Jegy: '+String(g.value));if(g.grade_type||g.topic)badge.title=[g.grade_type,g.topic].filter(Boolean).join(' · ');return badge;}
 _today(){return dateKey(new Date(),this._tz||'Europe/Budapest');}
 _maybeStart(){if(!this.isConnected||!this._hass||!this._config||this._started)return;this._started=true;this._todayKey=this._today();this._week=defaultWeek(this._todayKey);this._load(true);}
 async _fetchWeek(week){const end=addDays(week,5),q=new URLSearchParams({start:midnight(week,this._tz),end:midnight(end,this._tz)});const result=await this._hass.callApi('GET','calendars/'+encodeURIComponent(this._config.entity)+'?'+q);if(!Array.isArray(result))throw Error('Érvénytelen naptárválasz');const days=schoolDays(week);return result.filter(e=>days.includes(eventDay(e.start,this._tz))).sort((a,b)=>value(a.start).localeCompare(value(b.start)));}
 async _load(auto){if(!this.isConnected||!this._hass||!this._config)return;const token=++this._token;let week=auto?defaultWeek(this._today()):this._week;this._week=week;this._status='loading';this._render();try{let events=await this._fetchWeek(week);if(auto&&events.length===0){const next=addDays(week,7);try{const upcoming=await this._fetchWeek(next);if(upcoming.length){week=next;events=upcoming;}}catch(_){/* keep successfully read empty week */}}if(token!==this._token||!this.isConnected)return;this._week=week;this._events=events;this._status='ready';this._loadedAt=Date.now();this._render();}catch(_){if(token!==this._token||!this.isConnected)return;this._events=[];this._status='error';this._loadedAt=Date.now();this._render();}}
 _navigate(n){this._auto=false;this._week=addDays(this._week,n*7);this._load(false);}
 _reset(){this._auto=true;this._load(true);}
 _detail(e){const data=this._config.detail_entity?this._hass.states[this._config.detail_entity]?.attributes?.events:null;if(!Array.isArray(data))return null;const day=eventDay(e.start,this._tz),time=eventTime(e.start,this._tz),name=normalize(String(e.summary||'').replace(/\s*⚠️?\s*$/u,''));const end=eventTime(e.end,this._tz);let matches=data.filter(d=>eventDay(d.start,this._tz)===day&&eventTime(d.start,this._tz)===time&&eventTime(d.end,this._tz)===end&&(normalize(d.subject_name)===name||normalize(d.summary)===name));if(matches.length>1&&e.location)matches=matches.filter(d=>d.location===e.location);return matches.length===1?matches[0]:null;}
 _teacher(e,d){const field=v=>typeof v==='string'&&v.trim()?v.trim():null;const desc=typeof e.description==='string'?e.description:'';const read=label=>field(desc.split(/\r?\n/).find(x=>x.startsWith(label))?.slice(label.length));const substitute=field(d?.substitute_teacher_name)||read('Helyettesítő tanár: ');const teacher=field(d?.teacher_name)||read('Tanár: ');return substitute?substitute+' (helyettesítés)':teacher;}
 _el(tag,cls,text){const e=document.createElement(tag);if(cls)e.className=cls;if(text!==undefined)e.textContent=String(text);return e;}
 _button(text,label,fn){const b=this._el('button','navbtn',text);b.type='button';b.setAttribute('aria-label',label);b.onclick=fn;return b;}
 _formatDay(key){return new Intl.DateTimeFormat('hu-HU',{timeZone:'UTC',month:'long',day:'numeric'}).format(new Date(key+'T12:00:00Z'));}
 _render(){if(!this.shadowRoot||!this._week)return;const root=this.shadowRoot;root.replaceChildren();const style=this._el('style');style.textContent=':host{display:block;container-type:inline-size}ha-card{padding:18px;box-sizing:border-box}.head{display:flex;align-items:center;justify-content:space-between;gap:12px;flex-wrap:wrap;margin-bottom:16px}.heading{font-size:clamp(18px,2.1vw,25px);font-weight:700;color:var(--primary-text-color);margin:0}.period{font-size:14px;color:var(--secondary-text-color);margin-top:5px}.nav{display:flex;gap:6px;align-items:center}.navbtn{font:inherit;color:var(--primary-text-color);background:var(--secondary-background-color);border:1px solid var(--divider-color);border-radius:8px;cursor:pointer;padding:7px 12px}.navbtn:hover,.navbtn:focus-visible{border-color:var(--primary-color);outline:none}.week{display:grid;grid-template-columns:repeat(5,minmax(0,1fr));gap:10px}.day{min-width:0;background:var(--secondary-background-color);border:1px solid var(--divider-color);border-radius:12px;padding:10px;display:flex;flex-direction:column;gap:8px}.day.today{border:2px solid var(--primary-color);padding:9px}.dayname{font-size:16px;font-weight:700;line-height:1.3}.date{font-size:12px;color:var(--secondary-text-color);margin-top:2px}.lesson{background:var(--ha-card-background,var(--card-background-color));border-left:3px solid var(--primary-color);border-radius:7px;padding:9px 8px;overflow-wrap:anywhere;display:flex;flex-direction:column;gap:4px}.time{font-size:11px;font-weight:700;color:var(--secondary-text-color);font-variant-numeric:tabular-nums}.subject{font-size:14px;font-weight:600;line-height:1.33}.room,.teacher{font-size:12px;color:var(--secondary-text-color)}.exam{font-size:12px;font-weight:700;color:var(--warning-color,#e4a247)}.grades{display:flex;flex-wrap:wrap;gap:4px;align-items:center;font-size:12px;color:var(--secondary-text-color)}.grade{display:inline-block;font-size:14px;font-weight:700;color:var(--primary-text-color);border:1px solid var(--primary-color);background:var(--secondary-background-color);border-radius:7px;padding:3px 8px;line-height:1.2}.unmatched{border:1px dashed var(--divider-color);border-radius:7px;padding:7px;font-size:12px;line-height:1.4;color:var(--secondary-text-color)}.unmatched .grades{margin-top:4px}.empty,.notice{font-size:13px;color:var(--secondary-text-color);padding:12px 4px}.footer{margin-top:12px;font-size:12px;color:var(--secondary-text-color)}@container(max-width:760px){.week{grid-template-columns:1fr}.day{padding:12px}.lesson{display:grid;grid-template-columns:90px 1fr;column-gap:8px}.room,.teacher,.exam,.grades{grid-column:2}.head{align-items:flex-start}}';root.append(style);const card=this._el('ha-card');const head=this._el('div','head'),name=this._el('div');const heading=this._el('h2','heading',this._config.title||'Heti órarend');name.append(heading);const yr=this._week.slice(0,4);name.append(this._el('div','period',yr+'. '+this._formatDay(this._week)+' – '+this._formatDay(addDays(this._week,4))));head.append(name);const nav=this._el('div','nav');nav.append(this._button('‹','Előző hét',()=>this._navigate(-1)),this._button('Aktuális hét','Aktuális tanítási hét',()=>this._reset()),this._button('›','Következő hét',()=>this._navigate(1)));head.append(nav);card.append(head);if(this._status==='loading'){card.append(this._el('div','notice','Órarend betöltése…'));root.append(card);return;}if(this._status==='error'){card.append(this._el('div','notice','Az órarend most nem olvasható.'));card.append(this._button('Újra','Órarend lekérése újra',()=>this._load(this._auto)));root.append(card);return;}const grid=this._el('div','week');const days=schoolDays(this._week),today=this._today();const allGrades=this._grades();let count=0;days.forEach((day,i)=>{const col=this._el('section','day'+(day===today?' today':''));col.setAttribute('aria-label',titles[i]+' '+this._formatDay(day));const label=this._el('div');label.append(this._el('div','dayname',titles[i]),this._el('div','date',this._formatDay(day)));col.append(label);const events=this._events.filter(e=>eventDay(e.start,this._tz)===day);const {matched,unmatched}=this._gradeMap(day,events,allGrades);if(!events.length)col.append(this._el('div','empty','Nincs tanóra'));events.forEach(e=>{count++;const d=this._detail(e);const item=this._el('div','lesson');const start=eventTime(e.start,this._tz),end=eventTime(e.end,this._tz);item.append(this._el('div','time',start?(start+(end?'–'+end:'')):'Egész nap'),this._el('div','subject',displaySubject(d?.subject_name||e.summary||'Tanóra')));const teacher=this._teacher(e,d);if(teacher)item.append(this._el('div','teacher',teacher));const room=d?.location||e.location;if(room)item.append(this._el('div','room',room));if(d?.exam)item.append(this._el('div','exam','Dolgozat'));const marks=matched.get(e)||[];if(marks.length){const row=this._el('div','grades','Jegy:');marks.forEach(g=>row.append(this._gradeBadge(g)));item.append(row);}col.append(item);});if(unmatched.length){const box=this._el('div','unmatched');box.append(this._el('div','','Jegyek – pontos óra nem ismert'));unmatched.forEach(({g})=>{const row=this._el('div','grades',displaySubject(g.subject_name)+':');row.append(this._gradeBadge(g));box.append(row);});col.append(box);}grid.append(col);});card.append(grid,this._el('div','footer',count+' tanóra · Hétfő–péntek'));root.append(card);}
}
if(!customElements.get('kreta-week-card'))customElements.define('kreta-week-card',PaliKretaWeekCard);

})();
(()=>{

const SEL_KEY = "kreta-selected-profile-v1";
const SEL_EVENT = "kreta-selected-profile";
function profiles(hass) {
 return Object.values(hass.states || {}).filter(s => {
  const x = s.attributes?.dashboard_entities;
  return x && x.profile === s.entity_id && s.entity_id.startsWith("sensor.") && !["unknown","unavailable"].includes(s.state);
 }).sort((a,b)=>a.state.localeCompare(b.state,"hu"));
}
function remap(value, target) {
 if(typeof value==="string"){
  return value.replace(/__KRETA_ROLE_([a-z0-9_]+)__/g,(_,role)=>{
   const entity=target[role];
   if(typeof entity!=="string"||!(/^[a-z_]+\.[a-z0-9_]+$/).test(entity))throw Error("Unavailable role");
   return entity;
  });
 }
 if(Array.isArray(value))return value.map(item=>remap(item,target));
 if(value&&typeof value==="object")return Object.fromEntries(Object.entries(value).map(([k,v])=>[k,remap(v,target)]));
 return value;
}
const el=(tag,txt)=>{const n=document.createElement(tag); if(txt!==undefined)n.textContent=txt; return n;};
// Native-style masonry: keep cards in DOM order while assigning each
// next card to the shortest rendered column; one column on narrow displays.
function masonryPositions(heights, columns, gap=10) {
 const bottom=Array(Math.max(1,columns)).fill(1);
 return heights.map(height=>{
   const col=bottom.indexOf(Math.min(...bottom));
   const start=bottom[col], span=Math.max(1,Math.ceil(height))+gap;
   bottom[col]+=span;
   return {column:col+1,start,end:start+span};
 });
}
function applyMasonry(grid){
 if(!grid.isConnected)return;
 const items=Array.from(grid.children);
 const columns=getComputedStyle(grid).gridTemplateColumns.split(/\s+/).filter(Boolean).length||1;
 const positions=masonryPositions(items.map(item=>item.getBoundingClientRect().height),columns);
 items.forEach((item,i)=>{const p=positions[i];const col=String(p.column), row=p.start+" / "+p.end;if(item.style.gridColumn!==col)item.style.gridColumn=col;if(item.style.gridRow!==row)item.style.gridRow=row;});
}

class PaliKretaChildView extends HTMLElement {
 constructor(){super();this.attachShadow({mode:"open"});this._version=0;this._onChange=()=>this._refresh();this._cards=[];}
 connectedCallback(){window.addEventListener(SEL_EVENT,this._onChange);this._refresh();}
 disconnectedCallback(){window.removeEventListener(SEL_EVENT,this._onChange);this._version++;this._key=null;this._stopMasonry();}
 setConfig(config){this._config=config;this._key=null;this._refresh();}
 set hass(hass){this._hass=hass;this._refresh();}
 getCardSize(){
  if(!this._config?.single_card)return 8;
  const fallback=this._config.card_size||3;
  const card=this._cards[0];
  const size=card?.getCardSize?.();
  const extra=this._config.show_selector&&profiles(this._hass||{}).length>1?1:0;
  if(size&&typeof size.then==="function")return size.then(n=>(Number.isFinite(n)?n:fallback)+extra,()=>fallback+extra);
  return (Number.isFinite(size)?size:fallback)+extra;
 }
 _stopMasonry(){if(this._masonryObserver){this._masonryObserver.disconnect();this._masonryObserver=null;}if(this._masonryFrame){cancelAnimationFrame(this._masonryFrame);this._masonryFrame=null;}}
 _startMasonry(grid){if(typeof ResizeObserver!=="function")return;
  grid.classList.add("masonry");const arrange=()=>{if(this._masonryFrame)cancelAnimationFrame(this._masonryFrame);this._masonryFrame=requestAnimationFrame(()=>{this._masonryFrame=null;applyMasonry(grid);});};
  this._masonryObserver=new ResizeObserver(arrange);this._masonryObserver.observe(grid);
  for(const item of grid.children)this._masonryObserver.observe(item);
  arrange();
 }
 _refresh(){
  if(!this.isConnected||!this._config||!this._hass)return;
  const ps=profiles(this._hass);
  let selected=sessionStorage.getItem(SEL_KEY);
  if(ps.length===1) selected=ps[0].entity_id;
  if(ps.length>1&&!ps.some(p=>p.entity_id===selected))selected=null;
  const profile=ps.find(p=>p.entity_id===selected);
  const highlight=this._config.highlight_role&&profile?.attributes.dashboard_entities?.[this._config.highlight_role];
  const active=highlight?this._hass.states[highlight]:null;
  this.classList.toggle("kreta-case-active",active?.attributes?.status==="ok"&&Number(active.state)>0);
  const key=JSON.stringify([ps.map(p=>[p.entity_id,p.state]),selected,profile?.attributes.dashboard_entities,this._config]);
  if(key===this._key){this._cards.forEach(c=>c.hass=this._hass);return;}
  this._key=key; const version=++this._version;this._cards=[];this._stopMasonry();
  const root=this.shadowRoot;root.replaceChildren();
  const single=this._config.single_card===true;
  const showSelector=this._config.show_selector!==false;
  const css=el("style",":host{display:block;padding:8px;box-sizing:border-box}:host(.kreta-case-active){border-left:4px solid #e6b800;border-radius:12px}.grid{display:grid;grid-template-columns:repeat(auto-fit,minmax(min(100%,360px),1fr));gap:10px;align-items:start}.grid.masonry{grid-template-columns:repeat(auto-fit,minmax(min(100%,290px),1fr));grid-auto-rows:1px;row-gap:0}.grid.masonry>*{min-width:0;align-self:start}.chooser{padding:10px;margin-bottom:12px;display:flex;align-items:center;gap:12px}.chooser select{font:inherit;background:var(--card-background-color);color:var(--primary-text-color);border:1px solid var(--divider-color);padding:8px;border-radius:6px;max-width:100%}.notice{padding:12px}");if(single)css.textContent+=":host{padding:0}.grid{display:block;gap:0}.grid>*{display:block;width:100%;margin:0}";root.append(css);
  if(ps.length>1&&showSelector){let bar=el("ha-card");bar.className="chooser";bar.append(el("label","Gyermek:"));let chooser=el("select");chooser.setAttribute("aria-label","Gyermek kiválasztása");const o=el("option","Válassz gyermeket");o.value="";chooser.append(o);for(const p of ps){const o=el("option",p.state);o.value=p.entity_id;chooser.append(o);}chooser.value=selected||"";chooser.onchange=()=>{sessionStorage.setItem(SEL_KEY,chooser.value);window.dispatchEvent(new Event(SEL_EVENT));};bar.append(chooser);root.append(bar);}
  if(!profile){if(single&&!showSelector)return;const n=el("ha-card",ps.length?"Válassz gyermeket az adatok megjelenítéséhez.":"A KRÉTA-profilok még nem érhetők el.");n.className="notice";root.append(n);return;}
  const grid=el("div");grid.className="grid";root.append(grid);
  (async()=>{let helpers;try{helpers=await window.loadCardHelpers();}catch{return;}if(version!==this._version||!this.isConnected)return;
   for(const base of this._config.cards){try{const cfg=remap(base,profile.attributes.dashboard_entities);const card=helpers.createCardElement(cfg);card.hass=this._hass;this._cards.push(card);grid.append(card);}catch{const notice=el("ha-card",(base.title||"KRÉTA-adatok")+": az adott gyermek adatai még nem érhetők el.");notice.className="notice";grid.append(notice);}}
   if(!single&&(this._config.layout==="masonry"||this._config.cards.some(card=>card.type==="custom:kreta-office-hours")))this._startMasonry(grid);
  })();
 }
}
class PaliKretaOfficeHours extends HTMLElement{
 constructor(){super();this.attachShadow({mode:"open"});}
 setConfig(c){this._config=c;}
 set hass(h){const s=h.states[this._config?.entity];if(s===this._state)return;this._state=s;this.render(s);}
 getCardSize(){return 4;}
 render(s){const root=this.shadowRoot;const wasOpen=root.querySelector("details")?.open;root.replaceChildren();
 const css=el("style","ha-card{padding:16px;box-sizing:border-box}h2{font-size:20px;margin-top:0}p{margin:6px 0}.entry{padding:10px 0;border-top:1px solid var(--divider-color)}details{margin-top:12px}summary{cursor:pointer;font-weight:600}.muted{color:var(--secondary-text-color)}");root.append(css);const card=el("ha-card");root.append(card);card.append(el("h2","Fogadóórák"));
 if(s?.attributes?.status!=="ok"||!Array.isArray(s.attributes.entries)){card.append(el("p",s?.attributes?.error||"A fogadóórák jelenleg nem érhetők el."));return;}
 const now=Date.now(),past=[],future=[],unknown=[];
 const ts=x=>typeof x==="string"&&x.trim()?Date.parse(x):NaN;
 const fmt=x=>{let t=ts(x);return Number.isFinite(t)?new Intl.DateTimeFormat("hu-HU",{dateStyle:"medium",timeStyle:"short",timeZone:"Europe/Budapest"}).format(t):"Ismeretlen időpont";};
 for(const a of s.attributes.entries){let start=ts(a.start),end=ts(a.end);if(!Number.isFinite(start)){unknown.push(a);continue;}((Number.isFinite(end)?end:start)<now?past:future).push(a);}
 const add=(dest,a)=>{const d=el("div");d.className="entry";d.append(el("strong",a.teacher||"Ismeretlen tanár"),el("p",fmt(a.start)+(a.end?" – "+fmt(a.end):"")),el("p",a.room?"Terem: "+a.room:"Terem nincs megadva"));if(a.registration_deadline)d.append(el("p","Jelentkezési határidő: "+fmt(a.registration_deadline)));if(a.registration_enabled!==null)d.append(el("p",a.registration_enabled?"Jelentkezés engedélyezett":"Jelentkezés nincs engedélyezve"));
 for(const slot of a.slots||[]){if(slot.registered===true)d.append(el("p","Saját lefoglalt időpont: "+fmt(slot.start)));}dest.append(d);};
 if(!future.length)card.append(el("p","Nincs közelgő fogadóóra."));else future.forEach(a=>add(card,a));
 const details=el("details");details.open=!!wasOpen;details.append(el("summary","Korábbi fogadóórák ("+past.length+")"));if(!past.length)details.append(el("p","Nem érkezett korábbi fogadóóra a KRÉTA-tól."));else past.forEach(a=>add(details,a));card.append(details);
 if(unknown.length){card.append(el("h3","Ismeretlen időpont"));unknown.forEach(a=>add(card,a));}
 }
}
if(!customElements.get("kreta-child-view"))customElements.define("kreta-child-view",PaliKretaChildView);
if(!customElements.get("kreta-office-hours"))customElements.define("kreta-office-hours",PaliKretaOfficeHours);

})();
