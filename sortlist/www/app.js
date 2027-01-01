import {openOverview} from './overview.js';
import {emblem, boxIllustration, changeTab, reveal, feedback} from './views.js';
import {openSpeech, microphoneIcon} from './speech.js';
import {openStatistics} from './statistics.js';
import {openBackups} from './backups.js';
import {openCsv} from './csv.js';
import {panel, mirrored, switchInventory} from './mirror.js';
import {ApiError, readInventory, readMarkers, writeInventory, downloadReport, listBackups, createBackup, backupLink, restoreBackup, downloadCsv, downloadSource, previewCsv, importCsv, reconnectSource} from './api.js';
import {colorDot, colorPicker, createOrganization, setupStack} from './organization.js';
import {createTrash} from './trash.js';
import {createPrintOptions} from './label-print.js';
import {createMatcher, duplicateKey, matchesCable, normalize} from './search.js';
import icons from './lib/icons.js';
import {boxSymbol, scannedId, subscribeToBoxes} from './box-links.js';

const $=sel=>document.querySelector(sel);
const E=s=>String(s??'').replace(/[&<>\"']/g,c=>({'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;',"'":'&#39;'}[c]));
const I=(k,w=20)=>`<svg width="${w}" height="${w}" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.85" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true">${icons[k]||icons.package}</svg>`;
const pages={boxes:['Kisten','package','Meine Kisten'],items:['Gegenstände','layers','Gegenstände'],categories:['Kategorien','tag','Kategorien'],places:['Lagerorte','map-pin','Lagerorte'],print:['Etiketten','printer','Etiketten']};
let appSlug=null,requestedBox=null;
const printOptions=createPrintOptions({icon:I,modal,close,getAppSlug:()=>appSlug});
const placeOf=b=>db.places.find(p=>p.id===b.loc);
const selectedBoxes=()=>db.boxes.filter(b=>selection.has(b.id)).map(b=>({...b,color:placeOf(b)?.color}));
const codeOrder=new Intl.Collator('de',{numeric:true});
const D=$('#sheet');
const viewer=$('#viewer');
const trash=createTrash({icon:I,escape:E,modal,confirmDialog,select,write,handleDenial,
  inventory:()=>db,busy:()=>pending>0,cableDescription});
let db=null, selection=new Set();
let page='boxes',mode='grid',term='',where=0,kind='all',sort='number';
const viewKey=panel?'sortlist-test.box-view':'sortlist.box-view';
try{if(localStorage.getItem(viewKey)==='list')mode='list'}catch{ /* Storage may be blocked in an iframe. */ }
let insideQuery=null,insideScroll=0;
let favoritesOnly=false,missingOnly=false,categoryFilter='',cableFilter=null;
let syncing=false, needsRead=false, denied=false, pending=0, queue=Promise.resolve();
let toastTimer,active=null,back=null,stopCam=null;
const loc=b=>placeOf(b)?.name||'Ohne Ort';
const box=k=>db.boxes.find(b=>b.id===k);
const title=b=>b.name||(b.items.length?'Kiste '+b.code:'Freie Kiste');
const organization=createOrganization({inventory:()=>db,icon:I,escape:E,modal,select,write,detail,title,loc});
const star='<svg width="20" height="20" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.8" stroke-linejoin="round" aria-hidden="true"><path d="M12 2.5 15 8.6 21.8 9.6 16.9 14.4 18 21 12 17.9 6 21 7.1 14.4 2.2 9.6 9 8.6Z"/></svg>';
const howMany=n=>n===0?'Leer':n===1?'1 Eintrag':n+' Einträge';
const count=n=>n===1?'1 Kiste':n+' Kisten';
const toast=m=>{clearTimeout(toastTimer);$('#toast').textContent=m;$('#toast').className='show';toastTimer=setTimeout(()=>$('#toast').className='',2600)};
function connectionIssue(message=''){
 const el=$('#connection');
 el.hidden=!message;
 el.querySelector('[data-action="reconnect"]')?.remove();
 el.querySelector('span').textContent=message;
}
function handleDenial(error){
 if(!(error instanceof ApiError)||![401,403].includes(error.status))return false;
 // Stop polling and discard queued writes until the user requests a fresh read.
 denied=needsRead=true;
 db=null;selection.clear();resetFilter();
 clearUndo();viewer.close();close();
 viewer.querySelector('img').alt='';
 $('#viewer-title').textContent='';
 for(const name of ['#head','#main','#mobile','#toast'])$(name).replaceChildren();
 connectionIssue(error.message);
 return true;
}
function applyInventory(next){
 // The display order also determines the order of the printed labels.
 next.boxes.sort((a,b)=>codeOrder.compare(a.code,b.code));
 next.categories??=choices(next.boxes.flatMap(b=>b.items.map(a=>a.category)),categoryKey);
 next.categories.sort(byName);
 const ids=next.boxes.map(b=>b.id);
 if(!db||selection.size===db.boxes.length)selection=new Set(ids);
 else selection=new Set(ids.filter(k=>selection.has(k)));
 db=next;
 if(where&&!db.places.some(p=>p.id===where))where=0;
 const search=$('#q');
 const cursor=search&&document.activeElement===search?[search.selectionStart,search.selectionEnd]:null;
 render();
 if(cursor&&$('#q')){
   $('#q').focus({preventScroll:true});
   $('#q').setSelectionRange(...cursor);
 }
}
function canRefresh(){
 // Never replace a form, a confirmation or a live camera while the user is busy.
 return !denied&&!pending&&!document.hidden&&!viewer.open&&!$('#print-preview')&&
   (!D.open||D.querySelector('.inside')||(requestedBox&&D.querySelector('.qrbig,.camera')));
}
async function refresh(){
 if(syncing||!canRefresh())return;
 syncing=true;
 const before=db;
 try{
   const next=await readInventory(db?.version);
   if(db!==before||!canRefresh())return;
   needsRead=false;
   connectionIssue();
   const changed=next&&db?.version!==next.version;
   if(changed)applyInventory(next);
   // A warm app may get a 304. Resolve the requested ID even if nothing changed.
   if(requestedBox&&db){
     const id=requestedBox;
     requestedBox=null;
     if(box(id))detail(id);
     else{
       if(D.open)close();
       toast('Diese Kiste ist nicht im Bestand.');
     }
   }else if(changed&&active){
     if(box(active))detail(active,true);
     else{close();toast('Die Kiste wurde auf einem anderen Gerät gelöscht.')}
   }
 }catch(error){
   if(denied||handleDenial(error))return;
   if(db===before&&!pending){
     if(mirrored)connectionIssue(error.status ? error.message : 'Hauptbestand nicht erreichbar. Prüfe, ob Sortlist läuft.');
     else connectionIssue(db?'Verbindung unterbrochen. Der Bestand kann veraltet sein.':'Das Inventar konnte nicht geladen werden.');
     if(mirrored&&Number.isSafeInteger(error.reconnect)&&error.reconnect>0){
       needsRead=true;
       const btn=document.createElement('button');
       btn.className='link';btn.dataset.action='reconnect';btn.dataset.id=error.reconnect;
       btn.textContent='Nach Wiederherstellung neu verbinden';
       $('#connection').append(btn);
     }
     if(!db)$('#main').textContent='';
   }
 }finally{syncing=false}
}
function write(method,path,data,record,done){
 // Serialize quick taps on +/−. Only quantity adjustments may queue up.
 if(needsRead){
   fail('Bitte lade zuerst den aktuellen Bestand.');
   refresh();
   return;
 }
 const adjustment=path.endsWith('/adjust');
 if(pending&&!adjustment)return;
 pending++;
 document.body.setAttribute('aria-busy','true');
 queue=queue.then(async()=>{
   if(needsRead)return;
   let saved;
   try{
     saved=await writeInventory(method,path,data,record?.rev);
   }catch(error){
     if(denied||handleDenial(error))return;
     const known=error instanceof ApiError&&[404,409,412,413,415,422,428].includes(error.status);
     const conflict=known&&[404,409,412].includes(error.status);
     if(!known){
       // A lost response can mean a successful commit. Never replay a POST.
       needsRead=true;
       connectionIssue('Speichern nicht bestätigt. Bitte prüfe den Bestand, bevor du es erneut versuchst.');
       fail('Verbindung unterbrochen. Bitte prüfe erst den aktuellen Bestand.');
     }else{
       fail(error.message);
     }
     if((!known||conflict)&&D.open&&!D.querySelector('.inside')){
       const button=document.createElement('button');
       button.className='outline wide';
       button.textContent=known?'Eingabe verwerfen und neu laden':'Aktuellen Bestand prüfen';
       button.onclick=()=>{close();refresh()};
       $('#reload-entry')?.remove();
       button.id='reload-entry';
       $('#error').after(button);
       if(needsRead)D.querySelectorAll('button[type=submit],#confirm').forEach(b=>b.disabled=true);
       button.scrollIntoView({block:'nearest'});
     }
     return;
   }
   if(denied)return;
   connectionIssue();
   applyInventory(saved.inventory);
   done(saved.ids??saved.id,saved.trash_id);
 }).catch(()=>{
   needsRead=true;
   connectionIssue('Bitte lade den Bestand neu.');
   fail('Bitte lade den Bestand neu.');
 }).finally(()=>{
   if(--pending===0){
     document.body.removeAttribute('aria-busy');
     if(needsRead||!$('#connection').hidden||$('#error')?.textContent)refresh();
   }
 });
 return queue;
}
function resetFilter(){
 term='';where=0;kind='all';sort='number';
 favoritesOnly=false;missingOnly=false;categoryFilter='';cableFilter=null;
}
function nav(k,m=false){
 if(k==='scan')return `<button class="mob-scan" data-action="scan"><span>${I('scan-qr-code',25)}</span>Scannen</button>`;
 const p=pages[k];
 const current=page===k||k==='items'&&page==='categories';
 return `<button data-action="page" data-id="${k}" ${current?'aria-current="page"':''}>${I(p[1],m?23:19)}${m&&k==='items'?'Inhalte':m&&k==='places'?'Orte':p[0]}</button>`
}
function layout(){
 document.title=`${pages[page][2]} · Sortlist`;
 $('#head').innerHTML=`<div class="top wrap">
 <button class="brand" data-action="page" data-id="boxes" aria-label="Sortlist Start"><img src="./assets/mark.svg" alt="" width="34" height="36">Sortlist</button>
 <nav aria-label="Hauptnavigation">${['boxes','items','places','print'].map(k=>nav(k)).join('')}</nav>
 <div class="tools"><button class="outline scan" data-action="scan">${I('scan-qr-code')}Scannen</button>
 <button class="profile chart" data-action="quick-stats" aria-label="Inventarstatistik" title="Inventarstatistik">
   <svg width="21" height="21" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2.4" stroke-linecap="round" aria-hidden="true"><path d="M5 19v-6"/><path d="M12 19V5"/><path d="M19 19V9"/></svg>
 </button>
 <button class="profile" data-action="trash" aria-label="Papierkorb" title="Papierkorb">${I('trash-2',20)}</button>
 <button class="profile" data-action="about" aria-label="Über Sortlist" title="Über Sortlist">${I('settings',21)}</button></div></div>`;
 $('#mobile').innerHTML=['boxes','items','scan','places','print'].map(k=>nav(k,true)).join('');
}
function render(){
 layout();
 let isBox=page==='boxes',isLabel=page==='print',canFilter=isBox||page==='items';
 const contents=page==='items'||page==='categories';
 let numb=isBox?db.boxes.length:db.places.length;
 let action=isBox?'newbox':page==='places'?'newplace':isLabel?'print-preview':page==='categories'?'newcategory':'newitem';
 let add=isBox?'Neue Kiste':page==='places'?'Neuer Ort':isLabel?'Druckvorschau':page==='categories'?'Neue Kategorie':'Hinzufügen';
 let filt=where||missingOnly||kind!=='all'||sort!=='number';
 $('#main').innerHTML=`<div class="wrap content">
 <div class="heading"><h1>${contents?'Inhalte':pages[page][2]}${!contents?` <span>${isLabel?selection.size:numb}</span>`:''}</h1>
 <button class="primary" data-action="${action}" ${isLabel&&!selection.size?'disabled':''}>${I(isLabel?'printer':'plus',21)}${add}</button></div>
 ${contents?itemTabs():''}
 ${canFilter?`<div class="bar"><label class="search">${I('search',21)}
 <input id="q" type="search" autocomplete="off" placeholder="${isBox?'Kisten und Inhalte':'Gegenstände suchen'}" aria-label="Inventar durchsuchen" value="${E(term)}"><kbd>/</kbd></label>
 <button class="outline filters ${filt?'on':''}" data-action="filter" aria-label="Filtern und sortieren">${I('sliders-horizontal',18)}<span>Filter</span></button>
 ${isBox?`<div class="switch" role="group" aria-label="Darstellung">${['grid','list'].map((m,i)=>`<button aria-label="${i?'Listenansicht':'Rasteransicht'}" aria-pressed="${mode===m}" data-action="mode" data-id="${m}">${I(i?'list':'layout-grid',20)}</button>`).join('')}</div>`:''}</div>`:''}
 ${page==='items'?itemFilters():''}
 ${canFilter?'<div id="result-tools"></div>':''}
 ${isLabel?`<section class="paper" aria-label="Druckeinstellungen"></section>
 <div class="label-selection"><b id="num">${selection.size} ausgewählt</b><button class="link" data-action="selectall">${selection.size===db.boxes.length?'Auswahl aufheben':'Alle auswählen'}</button></div>
 <p class="label-tip">Drucke bei 100 % ohne Seitenanpassung. Prüfe die Position zuerst auf Normalpapier.</p>`:''}
 <div id="results"></div>
 <footer><button data-action="about">${I('info',15)} Über Sortlist</button><span>Gemeinsames Inventar</span></footer>
 </div>`;
 if(isLabel)printOptions.mount($('.paper'),selectedBoxes(),$('#main [data-action=print-preview]'));
 if(page==='items')$('#category-filter').onchange=e=>{
   categoryFilter=e.target.value;
   e.target.classList.toggle('on',!!categoryFilter);
   results();reveal($('#results'));
 };
 results();
}
function visual(b,s=''){
 const im=b.img;
 let pic=typeof im==='string'?`<img class="real" loading="lazy" decoding="async" alt="" src="${E(im)}">`:im>=0?`<div class="stock p${im}"></div>`:boxIllustration(b,I);
 return `<div class="art ${s}">${pic}</div>`
}
function card(b,matches){
 return `<article class="card">
 <button class="tile" data-action="box" data-id="${b.id}" aria-label="${b.code} ${E(title(b))} öffnen">
 ${visual(b)}<span class="code">${colorDot(placeOf(b)?.color)}${b.code}</span>
 <div class="caption"><strong>${E(title(b))}</strong><div class="sub">${I('map-pin',16)}<span>${E(loc(b))}</span><small title="${howMany(b.items.length)}" aria-label="${howMany(b.items.length)}">${I('layers',14)}${b.items.length||'Leer'}</small></div>
 ${matches.length?`<div class="match">${I('search',14)}${E(matches[0].name)}${matches.length>1?' u. a.':''}</div>`:''}</div>
 </button><button class="qrbtn" data-action="qr" data-id="${b.id}" aria-label="QR-Code ${b.code}" title="QR-Code anzeigen">${I('qr-code',19)}</button>
 </article>`
}
const commonConnectors=['USB-C','USB-A','USB-B','Micro-USB','Mini-USB','Lightning','HDMI','DisplayPort','RJ45','Klinke 3,5 mm','Cinch','Schuko'];
const categoryKey=value=>value.trim().normalize('NFC').toLocaleLowerCase('de');
const itemCategory=name=>name?'category:'+categoryKey(name):'none';
const byName=(a,b)=>a.localeCompare(b,'de',{numeric:true});
const byFavorite=(a,b)=>Number(b.favorite)-Number(a.favorite);
const hasCable=a=>!!(a?.connector_a||a?.connector_b||a?.length_cm);
const meters=cm=>cm?(cm/100).toLocaleString('de-DE',{useGrouping:false}) : '';
function choices(values,key){
 const unique=new Map();
 for(const value of values){
   if(!value)continue;
   const id=key(value);
   if(id&&!unique.has(id))unique.set(id,value);
 }
 return [...unique.values()].sort(byName);
}
function selectedCategory(){
 return categoryFilter&&db.categories.find(name=>itemCategory(name)===categoryFilter);
}
function itemTabs(){
 const amounts={items:db.boxes.reduce((n,b)=>n+b.items.length,0),categories:db.categories.length};
 return `<nav class="item-tabs" aria-label="Inhalte">${['items','categories'].map(k=>
  `<button data-action="page" data-id="${k}" ${page===k?'aria-current="page"':''}>${pages[k][0]} <span>${amounts[k]}</span></button>`
 ).join('')}</nav>`;
}
function categoryList(){
 const names=db.categories,counts=new Map();
 if(!names.length)return `<div class="nothing">${I('tag',40)}<h2>Noch keine Kategorien</h2>
 <p class="hint">Lege hier Kategorien an, die du bei deinen Gegenständen auswählen kannst.</p>
 <button class="link" data-action="newcategory">Erste Kategorie anlegen</button></div>`;
 for(const b of db.boxes)for(const a of b.items){
   if(a.category)counts.set(a.category,(counts.get(a.category)||0)+1);
 }
 return `<div class="categories">${names.map(name=>`
  <button class="row rowbody category-row" data-action="bycategory" data-id="${E(name)}">
   ${emblem(name,I)}<b>${E(name)}</b>
   <small>${howMany(counts.get(name)||0)}</small>${I('chevron-right',17)}
  </button>`).join('')}</div>`;
}
function connectors(){
 const used=db.boxes.flatMap(b=>b.items.flatMap(a=>[a.connector_a,a.connector_b]));
 return choices([...commonConnectors,...used],normalize);
}
function itemFilters(){
 const options=db.categories.map(name=>[itemCategory(name),name]);
 // A reset of the test inventory may remove the active category.
 if(categoryFilter&&categoryFilter!=='none'&&!options.some(([key])=>key===categoryFilter))categoryFilter='';
 const summary=cableFilter?[cableFilter.a,cableFilter.b,cableFilter.minCm?'ab '+meters(cableFilter.minCm)+' m':''].filter(Boolean).join(' · '):'';
 return `<div class="item-filters" role="group" aria-label="Gegenstände filtern">
   <button class="outline" data-action="favorites" aria-pressed="${favoritesOnly}" aria-label="Nur Favoriten">${star}<span>Favoriten</span></button>
   <div class="select"><select id="category-filter" aria-label="Nach Kategorie filtern" class="${categoryFilter?'on':''}">
    ${[['','Kategorie'],['none','Ohne Kategorie'],...options].map(([key,label])=>`<option value="${E(key)}" ${key===categoryFilter?'selected':''}>${E(label)}</option>`).join('')}
   </select>${I('chevron-down',16)}</div>
   <button class="outline ${cableFilter?'on':''}" data-action="cablefilter">${I('cable',18)}Kabelfinder</button>
 </div>
 ${missingOnly?`<button class="chip cable-summary" data-action="clear-missing">Vermisst ${I('x',15)}</button>`:''}
 ${summary?`<button class="chip cable-summary" data-action="clearcable" aria-label="Kabelfilter entfernen, ${E(summary)}">${E(summary)}${I('x',15)}</button>`:''}`;
}
function cableDescription(a){
 const ends=[a.connector_a,a.connector_b].filter(Boolean).join(' ↔ ');
 return [ends,a.length_cm?meters(a.length_cm)+' m':''].filter(Boolean).join(' · ');
}
function matchItem(match,a,...context){
 return match(a.name,a.note,a.category,a.connector_a,a.connector_b,a.length_cm?meters(a.length_cm)+' m':'',...context);
}
function resultTools(boxes,total,filtered){
 const root=$('#result-tools');
 if(!root)return;
 const empty=page==='boxes'?boxes.filter(b=>!b.items.length).length:0;
 const kinds=[['all','Alle',boxes.length],['full','Belegt',boxes.length-empty],['empty','Leer',empty]];
 const chips=[];
 if(where)chips.push(['place',db.places.find(p=>p.id===where)?.name]);
 if(page==='items'&&kind!=='all')chips.push(['kind',kind==='counted'?'Mit Stückzahl':'Ohne Stückzahl']);
 if(sort!=='number')chips.push(['sort','A bis Z']);
 root.innerHTML=`${page==='boxes'?`<div class="occupancy" role="group" aria-label="Kisten nach Inhalt">
   ${kinds.map(([id,label,n])=>`<button data-action="occupancy" data-id="${id}" aria-pressed="${kind===id}">${label}<span>${n}</span></button>`).join('')}
 </div>`:''}
 ${chips.map(([key,label])=>`<button class="chip" data-action="remove-filter" data-id="${key}" aria-label="Filter ${E(label)} entfernen">${E(label)}${I('x',15)}</button>`).join('')}
 <span role="status">${filtered?total+' Treffer':''}</span>
 ${filtered||sort!=='number'?`<button class="link" data-action="clear">Zurücksetzen</button>`:''}`;
}
function results(){
 const el=$('#results');
 if(page==='categories'){el.innerHTML=categoryList();return}
 const match=createMatcher(term);
 let html='',total=0;
 let list=db.boxes.filter(b=>!where||where===b.loc);
 if(sort==='name')list.sort((a,b)=>byName(title(a),title(b)));
 if(page==='boxes'){
  const cards=[],found=[];
  for(const b of list){
   const boxFields=[b.code,title(b),loc(b),b.stack||''];
   const hit=match(...boxFields);
   const matches=hit?[]:b.items.filter(a=>matchItem(match,a,...boxFields));
   if(!hit&&!matches.length)continue;
   found.push(b);
   if(kind==='all'||(kind==='full')===!!b.items.length)cards.push(card(b,matches));
  }
  list=found;
  total=cards.length;
  if(cards.length)html=`<div class="tiles ${mode}">${cards.join('')}</div>`;
 } else if(page==='items'){
  const items=list.flatMap(b=>b.items.filter(a=>
    (!favoritesOnly||a.favorite)&&(!missingOnly||a.missing)&&(!categoryFilter||itemCategory(a.category)===categoryFilter)&&
    (kind==='all'||(kind==='counted')===(a.n!=null))&&
    (!cableFilter||matchesCable(a,cableFilter))&&matchItem(match,a,b.code,b.name,loc(b),b.stack||'')
  ).map(a=>[b,a]));
  total=items.length;
  items.sort(([,a],[,b])=>byFavorite(a,b)||(sort==='name'?byName(a.name,b.name):0));
  if(items.length)html=`<div class="rows">${items.map(([b,a])=>row(b,a,true)).join('')}</div>`;
  else if(selectedCategory()&&!term.trim()&&!where&&kind==='all'&&!favoritesOnly&&!missingOnly&&!cableFilter)
    html=`<div class="nothing">${I('tag',40)}<h2>Noch keine Gegenstände in „${E(selectedCategory())}“</h2>
      <button class="link" data-action="newitem">Gegenstand hinzufügen</button></div>`;
 } else if(page==='places'){
  html=`<div class="locations">${db.places.map(p=>{
    const bs=db.boxes.filter(b=>b.loc===p.id);
    return `<section class="location tint-${E(p.color||'blue')}"><div class="inline">
    <div class="lead"><span class="itemicon">${I('warehouse',24)}</span><div><h2>${E(p.name)}</h2><small>${p.prefix} · ${count(bs.length)} · ${howMany(bs.reduce((n,b)=>n+b.items.length,0))}</small></div></div><button class="icon" data-action="place" data-id="${p.id}" aria-label="Ort bearbeiten">${I('pencil',18)}</button></div>
    <div class="tags">${bs.map(b=>`<button data-action="box" data-id="${b.id}" title="${E(title(b))}" aria-label="${b.code} ${E(title(b))} öffnen">${b.code}</button>`).join('')}</div>
    <div class="place-actions">${bs.length?`<button class="outline" data-action="stacks" data-id="${p.id}">${I('layers',18)}Stapelansicht</button>
    <button class="link" data-action="byplace" data-id="${p.id}">Kisten anzeigen ${I('chevron-right',16)}</button>`:
    `<button class="link" data-action="first-box" data-id="${p.id}">${I('plus',18)}Erste Kiste anlegen</button>`}</div></section>`}).join('')}</div>`;
 } else {
  html=`<div class="labels">${db.boxes.map(b=>`<label class="sticker" for="select${b.id}"><input type="checkbox" data-label="${b.id}" id="select${b.id}" ${selection.has(b.id)?'checked':''}>${codeSvg(b)}<div><strong>${colorDot(placeOf(b)?.color)}${b.code}</strong>${b.name.trim()?`<small>${E(b.name)}</small>`:'<small class="write-line" aria-label="Zum Beschriften"></small>'}</div></label>`).join('')}</div>`
 }
 const filtersActive=term.trim()||where||kind!=='all'||favoritesOnly||missingOnly||categoryFilter||cableFilter;
 resultTools(list,total,filtersActive);
 el.innerHTML=html||`<div class="nothing">${I('package-search',40)}<h2>${filtersActive?'Keine Treffer':'Noch keine Einträge'}</h2><button class="link" data-action="${filtersActive?'clear':page==='items'?'newitem':'newbox'}">${filtersActive?'Suche und Filter zurücksetzen':page==='items'?'Gegenstand hinzufügen':'Kiste anlegen'}</button></div>`;
}
function row(b,a,all=false){
 const extra=all?[b.name,loc(b),b.stack&&b.stack+' · Position '+b.position].filter(Boolean).join(' · '):'';
 const meta=all?[a.category,cableDescription(a)].filter(Boolean).join(' · '):a.category||cableDescription(a)||a.note;
 const favoriteLabel=a.favorite?'Aus Favoriten entfernen':'Zu Favoriten hinzufügen';
 const hasPhoto=typeof a.img==='string';
 const preview=hasPhoto?`<button type="button" class="thumbnail" data-action="preview" data-id="${b.id}" data-key="${a.id}" aria-label="Foto von ${E(a.name)} vergrößern"><img loading="lazy" decoding="async" src="${E(a.thumb)}" ${all?'':`srcset="${E(a.img)} 2x"`} alt=""></button>`:'';
 const fallback=hasPhoto?'':all?emblem(a.category||a.name,I,'package'):`<button class="no-photo" data-action="item" data-id="${b.id}" data-key="${a.id}" aria-label="Foto für ${E(a.name)} hinzufügen">${I('image-plus',36)}</button>`;
 return `<div class="row${all?' record':''}">
 <button class="favorite" data-action="favorite" data-id="${b.id}" data-key="${a.id}" aria-pressed="${!!a.favorite}" title="${favoriteLabel}" aria-label="${E(a.name)} · ${favoriteLabel}">${star}</button>
 ${preview||fallback}
 <button data-action="item" data-id="${b.id}" data-key="${a.id}" class="rowbody">
 <div>${a.missing?'<span class="missing">Vermisst</span>':''}<b>${E(a.name)}</b>${meta?`<small class="item-meta">${E(meta)}</small>`:''}</div></button>
 ${all?`<button class="find-box" data-action="box" data-id="${b.id}" title="${E(extra)}" aria-label="Kiste ${b.code} öffnen · ${E(extra)}">${colorDot(placeOf(b)?.color)}<strong>${b.code}</strong><span>${E(extra)}</span>${I('chevron-right',15)}</button>`:''}
 ${a.n==null?`<button class="uncounted" data-action="item" data-id="${b.id}" data-key="${a.id}" title="Menge optional">Ohne Menge</button>`:`<div class="step"><button aria-label="${E(a.name)} verringern" data-action="dec" data-id="${b.id}" data-key="${a.id}" ${a.n===0?'disabled':''}>${I('minus',16)}</button><button title="Menge eingeben" aria-label="${E(a.name)} ${a.n} Stück bearbeiten" data-action="item" data-id="${b.id}" data-key="${a.id}">${a.n}</button><button aria-label="${E(a.name)} erhöhen" data-action="inc" data-id="${b.id}" data-key="${a.id}" ${a.n>=99999?'disabled':''}>${I('plus',16)}</button></div>`}
 </div>`
}
function codeSvg(b){
 const q=boxSymbol(b.id,appSlug);let n=q.getModuleCount(),path='';
 for(let y=0;y<n;y++)for(let x=0;x<n;x++)if(q.isDark(y,x))path+=`M${x} ${y}h1v1h-1z`;
 return `<svg role="img" aria-label="QR-Code für ${b.code}" viewBox="-4 -4 ${n+8} ${n+8}" shape-rendering="crispEdges"><rect x="-4" y="-4" width="${n+8}" height="${n+8}" fill="white"/><path d="${path}"/></svg>`;
}
function modal(title,inner,goBack=null,footer=''){
 trash.stop();
 if(stopCam)stopCam();
 const switching=D.open&&D.getAttribute('aria-label')!==title;
 if(D.querySelector('.inside'))insideScroll=D.querySelector('.sheetbody').scrollTop;
 back=goBack;
 D.innerHTML=`<div class="sheethead">
 ${back?`<button class="icon" aria-label="Zurück" data-action="back">${I('chevron-left',23)}</button>`:''}
 <h2>${E(title)}</h2>
 <button class="icon" aria-label="Schließen" data-action="close">${I('x',22)}</button></div>
 <div class="sheetbody">${inner}<p id="error" role="alert"></p></div>${footer}`;
 D.setAttribute('aria-label',title);
 if(!D.open)D.showModal();document.body.classList.add('locked');D.scrollTop=0;
 if(switching)reveal(D.querySelector('.sheetbody'));
 placeUndo();
}
function close(){
 trash.stop();
 if(stopCam)stopCam();
 D.close();document.body.classList.remove('locked');D.innerHTML='';active=null;back=null;
 placeUndo();queueMicrotask(refresh);
}
let undo,undoTimer;
function clearUndo(){
 clearTimeout(undoTimer);
 undo?.remove();undo=null;
}
function placeUndo(){
 // An open native dialog makes buttons outside it inert.
 if(!undo)return;
 if(Date.now()>=undo.until)return clearUndo();
 const footer=D.open&&D.querySelector('.box-footer');
 if(footer)footer.prepend(undo);
 else document.body.append(undo);
}
function offerUndo(label,trashId){
 clearUndo();
 if(!trashId)return;
 undo=document.createElement('div');
 undo.id='undo';
 undo.setAttribute('role','status');
 undo.until=Date.now()+10000;
 undo.innerHTML=`<span>${E(label)} gelöscht</span><button type="button">${I('rotate-ccw',17)}Rückgängig</button>`;
 undo.querySelector('button').onclick=()=>{
   if(pending||!undo)return;
   if(Date.now()>=undo.until)return clearUndo();
   clearUndo();
   write('POST','trash/'+trashId+'/restore',{},null,id=>{
     const code=box(id)?.code;
     if(active&&box(active))detail(active,true);
     else toast(code&&code!==label?label+' als '+code+' wiederhergestellt':'Wiederhergestellt');
   });
 };
 placeUndo();
 undoTimer=setTimeout(clearUndo,10000);
}
function fail(m){if($('#error')?.textContent===m)return;if($('#error')){$('#error').textContent=m;$('#error').scrollIntoView({block:'nearest'})}else toast(m)}
function detail(k,preserve=false){
 const b=box(k);if(!b)return;
 const keep=active===k;
 if(!keep)insideQuery=null;
 const cursor=preserve&&document.activeElement?.id==='inside-query'?document.activeElement.selectionStart:null;
 const addItem=`<div class="box-footer">
   <button type="button" data-action="newitem" data-id="${k}" aria-label="Gegenstand hinzufügen">
     <span>Gegenstand hinzufügen</span><span class="primary quick-add">${I('plus',25)}</span>
   </button>
 </div>`;
 active=k;
 modal('Kiste '+b.code,`
 <div class="hero">${visual(b,'medium')}<div><h3>${E(title(b))}</h3><div class="sub">${colorDot(placeOf(b)?.color)||I('map-pin',16)}${E(loc(b))}</div>
 ${b.stack?`<button class="stack-link" data-action="stacks" data-id="${b.loc}">${I('layers',15)}${E(b.stack)} · Position ${b.position}</button>`:''}</div></div>
 <div class="pair box-options"><button data-action="editbox" data-id="${k}" class="outline">${I('pencil',17)}Bearbeiten</button><button data-action="qr" data-id="${k}" class="outline">${I('qr-code',18)}QR-Code</button><button data-action="overview" data-id="${k}" class="outline">${I('scan-search',18)}Draufsicht</button></div>
 <div class="sect inline"><h3>Inhalt <span role="status">${b.items.length}</span></h3>
 ${b.items.length&&db.boxes.length>1?`<button class="link" data-action="move" data-id="${b.id}">${I('boxes',17)}Umpacken</button>`:''}</div>
 <div class="inside"></div>`,null,addItem);
 const body=D.querySelector('.sheetbody');
 const items=[...b.items].sort(byFavorite);
 function showItems(){
   const match=createMatcher(insideQuery||'');
   const visible=insideQuery?items.filter(a=>matchItem(match,a)):items;
   D.querySelector('.sect h3 span').textContent=insideQuery?visible.length+' / '+items.length:items.length;
   D.querySelector('.inside').innerHTML=visible.map(a=>row(b,a)).join('')||
     (items.length?'<p class="hint">Keine Treffer in dieser Kiste.</p>':'<p class="hint">In dieser Kiste ist noch nichts erfasst.</p>');
 }
 if(items.length||insideQuery!==null){
   // A narrow match must not resize the sheet or move the search field.
   body.classList.toggle('many-items',items.length>=3);
   const head=D.querySelector('.sheethead');
   head.querySelector('h2').insertAdjacentHTML('afterend',`
     <label class="search inside-search"><input type="search" id="inside-query" autocomplete="off" placeholder="In ${b.code} suchen" aria-label="In dieser Kiste suchen" value="${E(insideQuery)}"></label>
     <button type="button" class="icon" data-find aria-label="In dieser Kiste suchen" aria-controls="inside-query">${I('search')}</button>`);
   const input=$('#inside-query'),button=head.querySelector('[data-find]');
   function toggle(){
     head.classList.toggle('finding',insideQuery!==null);
     button.setAttribute('aria-expanded',String(insideQuery!==null));
     button.innerHTML=I(insideQuery!==null?'arrow-left':'search');
     button.setAttribute('aria-label',insideQuery!==null?'Suche beenden':'In dieser Kiste suchen');
   }
   toggle();
   button.onclick=()=>{
     insideQuery=insideQuery===null?'':null;
     input.value='';
     toggle();
     if(insideQuery!==null)input.focus({preventScroll:true});
     else showItems();
   };
   input.oninput=()=>{
     insideQuery=input.value;
     showItems();
     body.scrollTop=insideQuery?D.querySelector('.sect').offsetTop-body.offsetTop:0;
   };
   if(cursor!==null){
     input.focus({preventScroll:true});
     input.setSelectionRange(cursor,cursor);
   }
 }
 showItems();
 body.scrollTop=keep?insideScroll:0;
}
function overview(k){
 const b=box(k);
 if(!b)return;
 const reopen=()=>overview(k);
 openOverview({box:b,version:db.version,icon:I,escape:E,modal,back:()=>detail(k),handleDenial,
   editBox:()=>boxForm(k,false,reopen),editItem:id=>itemForm(k,id,{returnTo:reopen}),
   load:()=>readMarkers(k),
   save:async(markers,version)=>{
     const result=await whileBusy(writeInventory,'PUT','boxes/'+k+'/markers',{markers},version);
     applyInventory(result.inventory);
     return result;
   }});
}
function showCode(k){
 const b=box(k);
 const hint=appSlug?'Mit der Handykamera scannen und den Link antippen. Home Assistant öffnet diese Kiste.':'Mit dem Sortlist-Scanner öffnen.';
 modal('QR-Code',`<div class="qrbig">${codeSvg(b)}<h3>${b.code} · ${E(title(b))}</h3><p class="hint">${hint} Der QR-Code bleibt auch bei einem Lagerortwechsel gültig.</p></div>
 <button class="primary wide" data-action="singlepdf" data-id="${k}">${I('printer')}Einzeletikett vorbereiten</button>
 <button data-action="page" data-id="print" class="link wide">Zum Etikettenbogen</button>`,active?()=>detail(k):null)
}
function select(name,choices,val){return `<div class="select"><select name="${name}">${choices.map(([v,t])=>`<option value="${E(v)}" ${String(v)===String(val)?'selected':''}>${E(t)}</option>`).join('')}</select>${I('chevron-down',17)}</div>`}
function field(name,text,v='',ph='',extra=''){return `<label>${E(text)}<input name="${name}" value="${E(v)}" placeholder="${E(ph)}" ${extra}></label>`}
const submit=(t='Speichern')=>`<button type="submit" class="primary wide">${I('check',19)}${t}</button>`;
const byLoc=()=>db.places.map(p=>[p.id,p.name]);
function suggestions(id,values){
 return `<datalist id="${id}">${values.map(v=>`<option value="${E(v)}"></option>`).join('')}</datalist>`;
}
function lengthInput(label,cm){
 return field('length_m',label,meters(cm),'z. B. 1,5','inputmode="decimal" maxlength="7" autocomplete="off"');
}
function readLength(form){
 const input=form.elements.length_m;
 const value=input.value.trim().replace(',','.');
 if(!value)return null;
 const cm=Math.round(Number(value)*100);
 if(!/^(?:\d{1,4}(?:\.\d{1,2})?|\.\d{1,2})$/.test(value)||cm<1){
  const details=input.closest('details');
  if(details)details.open=true;
  input.focus();
  fail('Bitte gib die Länge in Metern von 0,01 bis 9999,99 an.');
  return undefined;
 }
 return cm;
}
function categoryForm(){
 modal('Neue Kategorie',`<form id="categoryform">
 ${field('name','Bezeichnung','','z. B. Computerzubehör','required maxlength="45" autocomplete="off"')}
 ${submit('Kategorie anlegen')}</form>`);
 $('#categoryform').onsubmit=e=>{
   e.preventDefault();
   const name=e.target.elements.namedItem('name').value.trim(),before=db.categories;
   if(!name)return fail('Bitte gib eine Bezeichnung ein.');
   write('POST','categories',{name},null,saved=>{
     close();toast(before.includes(saved)?'Schon vorhanden als „'+saved+'“':'Kategorie angelegt');
   });
 };
}
// Stored names are trimmed. A leading space keeps this option distinct from any name.
const newCategory=' new';
function itemFields(a,preselect){
 const options=[['','Ohne Kategorie'],...db.categories.map(name=>[name,name]),[newCategory,'+ Neue Kategorie …']];
 return `<label>Kategorie (optional)${select('category',options,a?.category??preselect)}</label>
 <div hidden>${field('new_category','Neue Kategorie','','z. B. Computerzubehör','required disabled maxlength="45" autocomplete="off"')}</div>
 <details class="cable-details" ${hasCable(a)?'open':''}>
  <summary>${I('cable',19)}Anschlüsse und Kabellänge${I('chevron-down',17)}</summary>
  <div class="cable-ends">
   ${field('connector_a','Anschluss 1',a?.connector_a,'z. B. USB-C','maxlength="40" list="connector-list" autocomplete="off"')}
   ${field('connector_b','Anschluss 2',a?.connector_b,'z. B. HDMI','maxlength="40" list="connector-list" autocomplete="off"')}
  </div>
  ${suggestions('connector-list',connectors())}
  ${lengthInput('Kabellänge in Metern',a?.length_cm)}
 </details>`;
}
function findCable(){
 const names=choices([cableFilter?.a,cableFilter?.b,...connectors()],normalize);
 const options=[['','Beliebig'],...names.map(v=>[v,v])];
 modal('Kabelfinder',`<form id="cablefilter">
  <p class="hint">Wähle einen oder beide Anschlüsse. Die Reihenfolge ist egal.</p>
  <div class="cable-ends">
   <label>Anschluss 1${select('connector_a',options,cableFilter?.a)}</label>
   <label>Anschluss 2${select('connector_b',options,cableFilter?.b)}</label>
  </div>
  ${lengthInput('Mindestlänge in Metern',cableFilter?.minCm)}
  <p class="hint">Trage beim Gegenstand unter „Anschlüsse und Kabellänge“ die passenden Angaben ein. Die Suche nutzt diese Felder.</p>
  ${submit('Kabel finden')}
  ${cableFilter?'<button type="button" class="link" data-action="clearcable">Kabelfilter entfernen</button>':''}
 </form>`);
 const form=$('#cablefilter');
 form.onsubmit=e=>{
   e.preventDefault();
   const minCm=readLength(form);
   if(minCm===undefined)return;
   const a=form.elements.connector_a.value,b=form.elements.connector_b.value;
   if(!a&&!b&&!minCm)return fail('Wähle einen Anschluss oder gib eine Mindestlänge ein.');
   cableFilter={a,b,minCm:minCm||0};
   close();render();
 };
}

function filter(){
 modal('Filtern und sortieren',`<form id="filters">
 <label>Lagerort${select('loc',[[0,'Alle Lagerorte'],...byLoc()],where)}</label>
 <label>${page==='items'?'Menge':'Belegung'}${select('kind',page==='items'?[['all','Alle Gegenstände'],['counted','Mit Stückzahl'],['none','Ohne Stückzahl']]:[['all','Alle Kisten'],['full','Mit Inhalt'],['empty','Leere Kisten']],kind)}</label>
 <label>Reihenfolge${select('sort',[['number','Kistennummer'],['name','Name von A bis Z']],sort)}</label>
 ${page==='items'?`<label class="check-line"><input type="checkbox" name="missing" ${missingOnly?'checked':''}>Nur vermisste Gegenstände</label>`:''}
 ${submit('Anwenden')}<button type="button" class="link" data-action="clear">Zurücksetzen</button></form>`)
}

// A separate native dialog keeps the form, scroll position and unsaved edits intact.
viewer.querySelector('button').innerHTML=I('x',22);
viewer.querySelector('button').onclick=()=>viewer.close();
viewer.onclick=e=>{if(e.target===viewer)viewer.close()};
viewer.onclose=()=>{
 viewer.querySelector('img').removeAttribute('src');
 refresh();
};
function showPhoto(src,name){
 const image=viewer.querySelector('img'),status=viewer.querySelector('[role=status]');
 $('#viewer-title').textContent=name||'Foto';
 image.alt=name||'Foto';
 image.hidden=true;
 status.textContent='Foto wird geladen …';
 status.hidden=false;
 image.onload=()=>{status.hidden=true;image.hidden=false};
 image.onerror=()=>{status.textContent='Foto nicht verfügbar. Bitte öffne den Eintrag erneut.'};
 image.src=src;
 viewer.showModal();
}

async function compressPhoto(file){
 // Leave room for base64 encoding and form fields within the 1 MiB request limit.
 const canvas=await canvasFile(file,1024);
 for(const quality of [.84,.72,.56]){
   const jpeg=canvas.toDataURL('image/jpeg',quality);
   if(jpeg.startsWith('data:image/jpeg;base64,')&&jpeg.length<1000000)return jpeg;
 }
 throw new Error('Das Foto lässt sich nicht verkleinern.');
}

function photoEditor(form,original=-1){
 const container=form.querySelector('.photoform');
 const save=form.querySelector('button[type=submit]');
 const preview=container.querySelector('.thumbnail');
 const remove=container.querySelector('.remove-photo');
 const inputs=container.querySelectorAll('input[type=file]');
 const error=container.querySelector('[role=alert]');
 let img=original;
 function update(){
   const empty=img===-1;
   preview.hidden=remove.hidden=empty;
   const photo=preview.querySelector('img');
   if(empty)photo.removeAttribute('src');
   else photo.src=img;
   container.querySelector('.pick-label').textContent=empty?'Foto hinzufügen':'Foto ändern';
   const hint=form.querySelector('.pin-reset');
   if(hint)hint.hidden=img===original;
   error.textContent='';
 }
 preview.onclick=()=>showPhoto(img,form.elements.namedItem('name').value.trim());
 remove.onclick=()=>{img=-1;update()};
 for(const input of inputs)input.onchange=async()=>{
   const file=input.files[0];
   if(!file)return;
   input.value='';
   save.disabled=remove.disabled=true;
   inputs.forEach(el=>el.disabled=true);
   container.setAttribute('aria-busy','true');
   try{
     img=await compressPhoto(file);
     update();
   }catch{
     error.textContent='Dieses Foto lässt sich nicht lesen. Bitte wähle ein anderes Bild.';
   }finally{
     container.removeAttribute('aria-busy');
     inputs.forEach(el=>el.disabled=false);
     remove.disabled=false;
     save.disabled=needsRead||!!form.querySelector('#box-number:invalid');
   }
 };
 update();
 return ()=>img===original?{}:{img};
}

function photoField(item=false){
 return `<div class="photoform" role="group" aria-label="Foto (optional)">
 <button type="button" class="thumbnail" hidden aria-label="Foto vergrößern"><img alt="">${I('expand',14)}</button>
 ${item?`<label class="outline take-photo">${I('camera',18)}Kamera<input type="file" capture="environment" accept="image/*" class="hide"></label>`:''}
 <label class="outline pick-photo">${I('image',18)}<span class="pick-label">Foto hinzufügen</span>${item?'<span class="gallery-label">Galerie</span>':''}<input type="file" accept="image/*" class="hide"></label>
 <button type="button" class="icon remove-photo" hidden title="Foto entfernen" aria-label="Foto entfernen">${I('trash-2',18)}</button>
 <p role="alert"></p></div>`;
}

function batchFields(){
 return `<fieldset id="box-batch" hidden disabled>
  <div class="inline">
   <label for="box-count">Anzahl Kisten</label>
   <div class="label-step">
    <button type="button" aria-label="Eine Kiste weniger">${I('minus',17)}</button>
    <input id="box-count" type="number" min="2" max="100" step="1" value="2" inputmode="numeric" required>
    <button type="button" aria-label="Eine Kiste mehr">${I('plus',17)}</button>
   </div>
  </div>
  <div class="box-range" role="status"></div>
  <details class="box-names">
   <summary>${I('pen-line',18)}Namen vergeben (optional)${I('chevron-down',17)}</summary>
   <div></div>
  </details>
  <p>Ohne Namen bleibt auf dem Etikett eine Linie zum Beschriften.</p>
 </fieldset>`;
}

// Collapse only consecutive runs. A range must never include occupied labels.
function codeSummary(codes){
 const suffix=code=>Number(code.replace(/^[A-Z]+/,''));
 const runs=[];
 let first=codes[0];
 for(const [i,code] of codes.entries()){
   const next=codes[i+1];
   if(next&&suffix(next)===suffix(code)+1)continue;
   runs.push(first===code?code:first+' – '+code);
   first=next;
 }
 return runs.join(', ');
}

function setupCreation(form){
 const batch=form.querySelector('#box-batch');
 const amount=batch.querySelector('input');
 const [less,more]=batch.querySelectorAll('button');
 const range=batch.querySelector('.box-range');
 const rows=batch.querySelector('details div');
 const save=form.querySelector('button[type=submit]');
 const modes=form.querySelectorAll('.box-mode button');
 const place=()=>db.places.find(p=>p.id===Number(form.elements.loc.value));
 const number=form.querySelector('#box-number');
 const preview=form.querySelector('.number-preview');
 const used=new Set(db.boxes.map(b=>b.code));
 const selectedCode=()=>place().prefix+String(Number(number.value)).padStart(2,'0');
 let codes;
 const max=Math.min(100,99999-db.last);
 amount.max=max;
 function checkNumber(){
   const code=selectedCode();
   const next=place().next_code;
   let error='';
   if(!/^\d{1,5}$/.test(number.value)||Number(number.value)<1)error='Gib eine Zahl von 1 bis 99999 ein.';
   else if(used.has(code))error=code+' ist bereits vergeben. Frei ist '+next+'.';
   number.setCustomValidity(error);
   number.setAttribute('aria-invalid',String(!!error));
   preview.classList.toggle('danger',!!error);
   preview.textContent=error||(code===next?'Kleinste freie Nummer · '+next:code+' ist frei.');
   save.disabled=!!error||needsRead||form.querySelector('.photoform').hasAttribute('aria-busy');
 }
 number.oninput=checkNumber;
 number.onfocus=()=>number.select();
 number.onblur=()=>{
   if(number.validity.valid)number.value=String(Number(number.value)).padStart(2,'0');
 };
 function changePlace(){
   const {prefix,next_code}=place();
   form.querySelector('#box-prefix').textContent=prefix;
   number.value=next_code.slice(prefix.length);
   if(batch.disabled)checkNumber();
   else update();
 }
 form.elements.loc.onchange=changePlace;
 changePlace();
 // Enter advances to the next name instead of submitting a half-filled batch.
 rows.onkeydown=e=>{
   if(e.key!=='Enter'||e.isComposing)return;
   const next=e.target.closest('label')?.nextElementSibling;
   if(next&&!next.hidden){
     e.preventDefault();
     next.querySelector('input').focus();
   }
 };
 function update(){
   const n=amount.valueAsNumber;
   const valid=amount.validity.valid&&Number.isInteger(n);
   less.disabled=max<2||n<=2;
   more.disabled=max<2||n>=max;
   save.disabled=!valid||needsRead;
   save.lastChild.textContent=valid?count(n)+' anlegen':'Kisten anlegen';
   range.classList.toggle('label-error',!valid);
   batch.querySelector('details').hidden=!valid;
   if(!valid){
     range.textContent=max<2?'Es sind nicht mehr genug Kistennummern frei.':'Gib eine ganze Zahl von 2 bis '+max+' ein.';
     return;
   }
   const {prefix,next_code}=place();
   codes=[];
   for(let i=Number(next_code.slice(prefix.length));codes.length<n;i++){
     const code=prefix+String(i).padStart(2,'0');
     if(!used.has(code))codes.push(code);
   }
   range.textContent=codeSummary(codes);
   // Keep drafts while the user changes the quantity or location.
   while(rows.children.length<n){
     const row=document.createElement('label');
     row.innerHTML='<span></span><input maxlength="55" placeholder="Name (optional)" autocomplete="off">';
     rows.append(row);
   }
   Array.from(rows.children).forEach((row,i)=>{
     row.hidden=i>=n;
     if(i<n)row.firstChild.textContent=codes[i];
   });
 }
 for(const button of modes)button.onclick=()=>{
   if(pending||form.querySelector('.photoform').hasAttribute('aria-busy'))return;
   const multiple=button.dataset.mode==='batch';
   for(const option of modes)option.setAttribute('aria-pressed',option===button);
   const heading=multiple?'Neue Kisten':'Neue Kiste';
   D.querySelector('h2').textContent=heading;
   D.setAttribute('aria-label',heading);
   form.elements.name.closest('label').hidden=multiple;
   form.querySelector('.photoform').hidden=multiple;
   form.querySelector('.stack-fields').hidden=multiple;
   form.elements.stack.disabled=form.elements.position.disabled=multiple;
   number.disabled=number.closest('.box-number').hidden=preview.hidden=multiple;
   batch.hidden=batch.disabled=!multiple;
   if(multiple)update();
   else{
     save.lastChild.textContent='Kiste anlegen';
     checkNumber();
   }
 };
 amount.oninput=update;
 amount.onfocus=()=>amount.select();
 for(const step of [less,more])step.onclick=()=>{
   const n=Number.isInteger(amount.valueAsNumber)?amount.valueAsNumber:2;
   amount.value=Math.max(2,Math.min(max,n+(step===less?-1:1)));
   update();
 };
 function createBatch(){
   const names=Array.from(rows.querySelectorAll('label:not([hidden]) input'),input=>input.value.trim());
   const {id:loc,next_code}=place();
   const request=write('POST','boxes/batch',{loc,next_code,names,codes},null,batchCreated);
   if(request){
     form.inert=true;
     request.finally(()=>{form.inert=false});
   }
 }
 return {selectedCode,createBatch};
}

function batchCreated(ids){
 const first=box(ids[0]);
 modal(count(ids.length)+' angelegt',`<div class="batch-created">
   <strong>${E(codeSummary(ids.map(id=>box(id).code)))}</strong>
   <p class="sub">${I('map-pin',16)}${E(loc(first))}</p>
   <button class="primary wide" id="batch-print">${I('printer',18)}Etiketten vorbereiten</button>
   <button class="outline wide" data-action="byplace" data-id="${first.loc}">Kisten am Lagerort anzeigen</button>
 </div>`);
 $('#batch-print').onclick=()=>{selection=new Set(ids);toPage('print')};
}

function boxForm(k,editStack=false,returnTo=null,place=where){
 const orig=box(k),b=orig||{id:null,name:'',loc:place||db.places[0].id,img:-1};
 modal(orig?b.code+' bearbeiten':'Neue Kiste',`<form id="boxform"><div class="entry-fields">
 ${orig?'':`<div class="box-mode" role="group" aria-label="Kisten anlegen">
  <button type="button" data-mode="single" aria-pressed="true">${I('package',18)}Einzeln</button>
  <button type="button" data-mode="batch" aria-pressed="false">${I('boxes',18)}Mehrere</button>
 </div>`}
 ${field('name','Name (optional)',b.name,'Leer lassen für eine Schreiblinie','maxlength="55"')}
 <label>Lagerort${select('loc',byLoc(),b.loc)}</label>
 ${orig?'':`<div class="box-number inline">
   <label for="box-number">Kistennummer</label>
   <div><span id="box-prefix"></span><input id="box-number" inputmode="numeric" autocomplete="off" aria-describedby="box-prefix code-hint" required></div>
 </div>`}
 <div id="code-hint" class="number-preview" role="status"></div>
 ${orig?'':batchFields()}
 <details class="stack-fields cable-details" ${editStack||b.stack?'open':''}>
  <summary>${I('layers',18)}Stapel (optional)${I('chevron-down',17)}</summary>
  <div class="stack-inputs">
   ${field('stack','Stapel',b.stack,'z. B. Regal links','maxlength="45" list="stack-list" autocomplete="off"')}
   <datalist id="stack-list"></datalist>
   ${field('position','Position',b.position,'1','type="number" inputmode="numeric" min="1" max="999"')}
  </div>
  <small>Position 1 ist ganz unten. Leere beide Felder, um die Kiste aus dem Stapel zu nehmen.</small>
 </details>
 ${photoField()}
 ${typeof b.img==='string'?'<p class="pin-reset hint" hidden>Beim Speichern entfernst du auch die Markierungen auf dem bisherigen Kistenfoto.</p>':''}
 ${orig&&!b.items.length?`<button type="button" class="link danger" data-action="delbox" data-id="${k}">Leere Kiste löschen</button>`:''}
 </div>${submit(orig?'Speichern':'Kiste anlegen')}
 </form>`,returnTo||(editStack?()=>organization.stacks(placeOf(b)):orig?()=>detail(k):null));
 const form=$('#boxform');
 setupStack(form,db.boxes);
 const creation=orig?null:setupCreation(form);
 if(orig){
   form.elements.loc.onchange=()=>{
     const place=db.places.find(p=>p.id===Number(form.elements.loc.value));
     form.querySelector('.number-preview').textContent=place.id!==b.loc
       ? b.code+' → '+place.next_code+' · Der QR-Code bleibt gültig.'
       : 'Kistennummer · '+b.code;
   };
   form.elements.loc.onchange();
 }
 const photo=photoEditor(form,b.img);
 form.onsubmit=e=>{
   e.preventDefault();
   if(form.querySelector('button[type=submit]').disabled)return;
   if(creation&&!form.querySelector('#box-batch').disabled)return creation.createBatch();
   const f=new FormData(form);
   const name=String(f.get('name')).trim();
   const stack=f.get('stack').trim(),position=f.get('position')?Number(f.get('position')):null;
   if(Boolean(stack)!==(position!=null)){
     form.querySelector('.stack-fields').open=true;
     form.elements[stack?'position':'stack'].focus();
     return fail('Gib Stapel und Position zusammen an oder lass beide leer.');
   }
   const data={name,loc:Number(f.get('loc')),stack,position,...photo()};
   if(creation)data.code=creation.selectedCode();
   write(orig?'PUT':'POST',orig?'boxes/'+k:'boxes',data,orig,savedId=>{
     if(!orig)selection.add(savedId);
     if(where&&where!==data.loc){where=0;render()}
     if(returnTo)returnTo();
     else if(editStack)organization.stacks(placeOf(box(savedId)));
     else detail(savedId);
   });
 };
}
function duplicateSummary(b,a){
 const meta=[loc(b),b.name,a.category,cableDescription(a),a.note].filter(Boolean).join(' · ');
 return `<div class="duplicate-info"><strong>${b.code} · ${E(a.name)}</strong>
 <span>${a.n==null?'Ohne Stückzahl':a.n+' Stück'}</span><small>${E(meta)}</small></div>`;
}
function increaseStock(form,b,a,button,hasExtras,afterSave){
 // Keep the entire draft, including the selected photo, available on cancel.
 const draftBack=back,heading=D.querySelector('h2'),original=heading.textContent;
 const step=document.createElement('form');
 step.id='increase-stock';
 const max=99999-a.n;
 step.innerHTML=`${duplicateSummary(b,a)}
 ${field('add','Wie viele kommen dazu?',form.elements.qty.value||1,'',
   'required type="number" inputmode="numeric" min="1" step="1" max="'+max+'"')}
 <output class="number-preview"></output>
 ${hasExtras?'<p class="hint">Nur die Stückzahl ändert sich. Neue Angaben und Fotos aus dem Entwurf gehen beim Speichern verloren.</p>':''}
 ${submit('Bestand erhöhen')}<button type="button" class="link">Abbrechen</button>`;
 function cancel(){
   if(pending)return;
   back=draftBack;
   heading.textContent=original;
   D.setAttribute('aria-label',original);
   step.replaceWith(form);
   $('#error').textContent='';
   button.focus();
 }
 back=cancel;
 heading.textContent='Bestand erhöhen';
 D.setAttribute('aria-label',heading.textContent);
 form.replaceWith(step);
 $('#error').textContent='';
 step.querySelector('.link').onclick=cancel;
 const amount=step.elements.add;
 const preview=step.querySelector('output');
 amount.oninput=()=>{
   preview.textContent=amount.validity.valid
     ? a.n+' → '+(a.n+amount.valueAsNumber)+' Stück in '+b.code
     : 'Bitte gib eine ganze Zahl zwischen 1 und '+max+' ein.';
 };
 amount.oninput();
 amount.focus();
 amount.select();
 step.onsubmit=e=>{
   e.preventDefault();
   if(pending||!amount.validity.valid)return;
   // The existing revision protects against another device changing the item.
   // Omitted optional details and the photo stay exactly as stored.
   const data={box:b.id,name:a.name,n:a.n+amount.valueAsNumber,note:a.note};
   write('PUT','items/'+a.id,data,a,()=>afterSave(b));
 };
}
function duplicateHints(form,photo,series,afterSave){
 const names=new Map();
 for(const b of db.boxes)for(const a of b.items){
   const key=duplicateKey(a.name);
   if(!key)continue;
   if(!names.has(key))names.set(key,[]);
   names.get(key).push([b,a]);
 }
 const panel=form.querySelector('.duplicates'),save=form.querySelector('button[type=submit]');
 const name=form.elements.namedItem('name');
 name.oninput=()=>{
   const matches=names.get(duplicateKey(name.value))||[];
   panel.hidden=!matches.length;
   save.innerHTML=I('check',19)+(matches.length?'Trotzdem neu anlegen':series()?'Speichern und weiter':'Hinzufügen');
   panel.innerHTML=`<strong>Bereits vorhanden (${matches.length})</strong><div class="duplicate-list">`+
     matches.map(([b,a],i)=>`<div class="duplicate">${duplicateSummary(b,a)}
       ${a.n!=null&&a.n<99999?`<button type="button" class="outline" data-match="${i}">Bestand erhöhen</button>`:''}</div>`).join('')+'</div>';
   panel.onclick=e=>{
     const button=e.target.closest('button[data-match]');
     if(!button||pending||save.disabled)return;
     const [b,a]=matches[button.dataset.match];
     const extras=photo().img||form.elements.missing.checked||['category','connector_a','connector_b','length_m','note']
       .some(key=>form.elements[key].value.trim());
     increaseStock(form,b,a,button,extras,afterSave);
   };
 };
}
function dictate(form){
 // Temporarily detach the form so cancel also keeps unsaved photos and notes.
 const fields=form.querySelector('.entry-fields');
 const previousBack=back,heading=D.getAttribute('aria-label'),scroll=fields.scrollTop;
 function restore(){
   modal(heading,'<div id="draft"></div>',previousBack);
   $('#draft').replaceWith(form);
   fields.scrollTop=scroll;
 }
 openSpeech({boxes:db.boxes,box:box(form.elements.target.value),icon:I,escape:E,modal,
   back:restore,apply:draft=>{
     restore();
     form.elements.target.value=draft.box;
     form.elements.qty.value=draft.n;
     const name=form.elements.namedItem('name');
     name.value=draft.name;
     name.dispatchEvent(new Event('input'));
     name.scrollIntoView({block:'nearest'});
   }});
}
function itemForm(k,itemId,{returnTo=null,series=false,count=0}={}){
 const b=box(k)||db.boxes.find(v=>!where||where===v.loc)||db.boxes[0];if(!b)return boxForm();
 const a=b.items.find(v=>v.id===itemId);
 modal(a?'Gegenstand bearbeiten':'Neuer Gegenstand',`<form id="itemform"><div class="entry-fields">
 ${a?'':`<div class="entry-tools">
   <button type="button" class="outline" data-action="speech">${microphoneIcon}Spracheingabe</button>
   <button type="button" class="outline" id="series" aria-pressed="${series}">${I('layers',17)}Serie</button>
 </div>
 <div class="series-status" ${series?'':'hidden'}><span role="status">${count?count+' erfasst · ':''}Nach dem Speichern weiter</span>
 <button type="button" class="link">Fertig</button></div>`}
 ${field('name','Bezeichnung',a?.name,'z. B. HDMI-Kabel','required maxlength="100"')}
 ${a?'':'<section class="duplicates" aria-live="polite" hidden></section>'}
 ${photoField(true)}
 <div class="entry-target"><label>Kiste${select('target',db.boxes.map(v=>[v.id,v.code+' · '+title(v)]),b.id)}</label>
 ${field('qty','Stückzahl',a?(a.n??''):1,'Optional','type="number" inputmode="numeric" min="0" max="99999" step="1"')}</div>
 ${itemFields(a,!k?selectedCategory():'')}
 ${field('note','Details und Suchbegriffe',a?.note,'z. B. 2 m, 4K, Fernseher','maxlength="200"')}
 <label class="check-line"><input type="checkbox" name="missing" ${a?.missing?'checked':''}>Als vermisst markieren</label>
 ${a?`<button type="button" class="link danger" data-action="delitem" data-id="${b.id}" data-key="${a.id}">Gegenstand löschen</button>`:''}
 </div>${submit(a?'Speichern':'Hinzufügen')}
 </form>`,returnTo||(active||count?()=>detail(b.id):null));
 const form=$('#itemform');
 const photo=photoEditor(form,a?.img);
 form.elements.category.onchange=()=>{
   const input=form.elements.new_category;
   input.disabled=input.closest('div').hidden=form.elements.category.value!==newCategory;
   if(!input.disabled)input.focus();
 };
 function nextEntry(savedBox){
   // Increasing a duplicate elsewhere must not redirect the rest of the series.
   const target=box(form.elements.target.value);
   if(target)itemForm(target.id,null,{series:true,count:count+1});
   else detail(savedBox.id);
   toast('Gespeichert in '+savedBox.code);
 }
 if(!a){
   const seriesButton=$('#series'),status=form.querySelector('.series-status');
   const name=form.elements.namedItem('name');
   form.querySelector('[data-action="speech"]').onclick=()=>{
     if(!pending&&!form.querySelector('[aria-busy=true]'))dictate(form);
   };
   duplicateHints(form,photo,()=>series,(savedBox)=>{
     if(series)nextEntry(savedBox);
     else detail(savedBox.id);
   });
   seriesButton.onclick=()=>{
     if(pending)return;
     series=!series;
     seriesButton.setAttribute('aria-pressed',String(series));
     status.hidden=!series;
     name.oninput();
   };
   const draftValues=()=>JSON.stringify([...new FormData(form)].filter(([key])=>key!=='target'));
   const initial=draftValues();
   status.querySelector('button').onclick=()=>{
     if(pending||form.querySelector('[aria-busy=true]'))return;
     const target=form.elements.target.value;
     if(draftValues()!==initial||photo().img){
       if(!window.confirm('Ungespeicherten Entwurf verwerfen und Serie beenden?'))return;
     }
     detail(target);
   };
   if(series)name.oninput();
 }

 form.onsubmit=e=>{
   e.preventDefault();
   if(pending||form.querySelector('button[type=submit]').disabled)return;
   const f=new FormData(form),target=box(f.get('target'));
   const fields={name:String(f.get('name')).trim(),note:String(f.get('note')).trim(),n:f.get('qty')===''?null:Number(f.get('qty'))};
   if(!fields.name)return fail('Bitte gib eine Bezeichnung ein.');
   const length_cm=readLength(form);
   if(length_cm===undefined)return;
   const connector_a=f.get('connector_a').trim(),connector_b=f.get('connector_b').trim();
   if([connector_a,connector_b].some(v=>v&&!normalize(v)))return fail('Gib für den Anschluss einen Namen ein, z. B. USB-C.');
   const category=(f.get('new_category')??f.get('category')).trim();
   if(f.has('new_category')&&!category)return fail('Bitte gib eine Bezeichnung für die Kategorie ein.');
   const data={...fields,box:target.id,missing:f.has('missing'),category,connector_a,connector_b,length_cm,...photo()};
   write(a?'PUT':'POST',a?'items/'+a.id:'items',data,a,()=>{
     if(!a)insideQuery=null;
     if(!a&&series)nextEntry(target);
     else if(returnTo&&target===b)returnTo();
     else if(active||!a||target!==b)detail(target.id);
     else{close();toast('Gespeichert in '+target.code)}
   });
 };
}
function placeForm(n){
 const p=db.places.find(v=>v.id===n);
 const del=p&&!db.boxes.some(b=>b.loc===p.id)&&db.places.length>1;
 modal(p?'Lagerort bearbeiten':'Neuer Lagerort',`<form id="placeform">
 ${field('name','Bezeichnung',p?.name,'z. B. Arbeitszimmer','required maxlength="45"')}
 <div class="number-preview">${p?'Aktuelles Kürzel · '+p.prefix+'. Bei einem neuen Kürzel ändern sich die Kistennummern.':'Kürzel aus dem ersten und letzten Wort, z. B. Dominik Keller → DK01.'}</div>
 ${colorPicker(p?.color)}
 ${submit(p?'Speichern':'Lagerort anlegen')}${del?'<button type="button" class="link danger" data-action="delplace" data-id="'+n+'">Ort löschen</button>':''}</form>`);
 $('#placeform').onsubmit=e=>{
  e.preventDefault();const name=String(new FormData(e.target).get('name')).trim();
  if(!name)return fail('Bitte gib eine Bezeichnung ein.');
  write(p?'PUT':'POST',p?'places/'+p.id:'places',{name,color:e.target.elements.color.value},p,()=>{
    close();toast('Lagerort gespeichert');
  });
 };
}
function confirmDialog(title,text,yes,fn,cancel){
 modal(title,`<p class="hint">${E(text)}</p><div class="pair"><button class="outline" id="cancel">Abbrechen</button><button class="primary warn" id="confirm">${E(yes)}</button></div>`);
 $('#cancel').onclick=()=>{if(!pending)cancel()};$('#confirm').onclick=fn;
}
async function whileBusy(task,...args){
 pending++;
 try{return await task(...args)}
 finally{pending--}
}
function about(){
 modal('Über Sortlist',`<div class="about">
 <div class="inventory-summary"><img src="./assets/mark.svg" width="38" height="40" alt=""><div>
 ${mirrored?`<h3>Hauptbestand im Test</h3>
 <p>Neue Einträge aus Sortlist erscheinen automatisch. Deine Änderungen bleiben in Sortlist Test.</p>`:
 `<h3>${panel?'Eigener Testbestand':'Gemeinsames Inventar'}</h3>
 <p>${panel?'Dieser Bestand bleibt vom Hauptbestand getrennt.':'Kisten, Fotos und Stückzahlen werden zentral in Sortlist gespeichert. Andere Geräte übernehmen Änderungen nach wenigen Sekunden.'}</p>`}
 </div></div>
 <div class="preferences">
 <button data-action="statistics">${I('file-text',20)}Statistik &amp; Export ${I('chevron-right',18)}</button>
 <button data-action="backups">${I('archive',20)}Datensicherungen ${I('chevron-right',18)}</button>
 <button data-action="csv">${I('file-down',20)}CSV-Sicherung ${I('chevron-right',18)}</button>
 </div>
 ${panel?`<button class="outline wide" data-action="switch-inventory">${mirrored?'Eigenen Testbestand öffnen':'Hauptbestand im Test öffnen'}</button>`:''}
 ${mirrored?'<button class="outline wide danger" data-action="reset-mirror">Teständerungen zurücksetzen</button>':''}
 <p>Scanne einen Sortlist-Code oder gib die Kistennummer ein. Die Etiketten enthalten keine Inventardaten.</p>
 <button class="outline wide" data-action="refresh">${I('rotate-ccw',17)}Jetzt aktualisieren</button></div>`)
}
async function canvasFile(file,size){
 const url=URL.createObjectURL(file);
 try{
  const image=new Image();image.src=url;await image.decode();
  const scale=Math.min(1,size/Math.max(image.width,image.height));
  const c=document.createElement('canvas');c.width=Math.round(image.width*scale);c.height=Math.round(image.height*scale);
  c.getContext('2d').drawImage(image,0,0,c.width,c.height);return c;
 } finally{URL.revokeObjectURL(url)}
}
let library;
function scannerLib(){
 if(!library)library=new Promise((res,rej)=>{
  let tag=document.createElement('script');tag.src='./lib/jsQR.js';tag.onload=()=>res(window.jsQR);tag.onerror=()=>{library=null;rej(new Error('Laden fehlgeschlagen'))};document.head.append(tag);
 });
 return library
}
function scan(){
 modal('Kiste scannen',`<div class="camera"><video playsinline muted></video><div id="cammsg">${I('scan-qr-code',59)}<button class="primary" data-action="startcam">${I('camera',19)}Kamera starten</button></div></div>
 <label class="outline wide upload">${I('image',19)}QR-Code aus Foto lesen<input type="file" accept="image/*" class="hide" id="loadqr"></label>
 <div class="separator">oder</div>
 <form id="manual"><label for="scan-number">Kistennummer</label><div class="inline"><input id="scan-number" name="number" aria-label="Kistennummer" placeholder="z. B. DK01" maxlength="100" autocapitalize="characters" required><button class="primary" type="submit">Öffnen</button></div></form>`);
 const video=D.querySelector('video');
 let stream,timeout,cancelled=false;
 const canvas=document.createElement('canvas'),ctx=canvas.getContext('2d',{willReadFrequently:true});
 const stop=()=>{stream?.getTracks().forEach(t=>t.stop());video.srcObject=null;clearTimeout(timeout)};
 stopCam=()=>{cancelled=true;stop();stopCam=null};
 function openCode(payload,manual=false){
  // A QR payload always references the permanent ID. Typed numbers refer to the current label.
  const raw=payload.trim();
  const qrId=scannedId(raw,appSlug);
  if(!qrId&&raw.startsWith('homeassistant://navigate/app/')){
    fail('Dieser Link passt nicht zu dieser Sortlist-App. Prüfe, ob du Sortlist oder Sortlist Test geöffnet hast.');
    return false;
  }
  if(!manual&&!qrId){fail('Das ist kein Sortlist-Code. Scanne ein Kistenetikett oder gib die Nummer ein.');return false}
  const m=/^([A-Z]*)\s*0*(\d{1,10})$/.exec(raw.toUpperCase());
  const code=m&&(m[1]||'K')+m[2].padStart(2,'0');
  const found=qrId?box(qrId):db.boxes.find(b=>b.code===code);
  if(!found){fail('Keine passende Kiste gefunden. Prüfe den Code oder gib die Nummer ein.');return false}
  detail(found.id);return true;
 }
 $('#manual').onsubmit=e=>{e.preventDefault();openCode(e.target.elements.number.value,true)};
 $('#loadqr').onchange=async e=>{
  const file=e.target.files[0];e.target.value='';if(!file)return;
  try{
   const [decode,c]=await Promise.all([scannerLib(),canvasFile(file,1900)]);if(cancelled)return;
   const pix=c.getContext('2d').getImageData(0,0,c.width,c.height);const result=decode(pix.data,c.width,c.height);
   if(result)openCode(result.data);else fail('Kein QR-Code erkannt. Wähle ein schärferes Foto mit einem einzelnen Code.');
  }catch{if(!cancelled)fail('Foto nicht lesbar. Bitte gib die Nummer ein.')}
 };
 const msg=$('#cammsg');
 D.querySelector('[data-action=startcam]').onclick=async()=>{
  msg.innerHTML='Kamera wird gestartet …';
  try {
   if(!navigator.mediaDevices?.getUserMedia)throw Error();
   stream=await navigator.mediaDevices.getUserMedia({video:{facingMode:{ideal:'environment'}},audio:false});
   if(cancelled){stop();return}
   video.srcObject=stream;await video.play();const decode=await scannerLib();if(cancelled)return;
   msg.innerHTML='';msg.classList.add('running');
   const tick=()=>{
    if(cancelled)return;
    if(video.readyState>=2&&video.videoWidth){
     const n=Math.min(video.videoWidth,video.videoHeight);canvas.width=canvas.height=Math.min(n,750);
     ctx.drawImage(video,(video.videoWidth-n)/2,(video.videoHeight-n)/2,n,n,0,0,canvas.width,canvas.height);
     const result=decode(ctx.getImageData(0,0,canvas.width,canvas.height).data,canvas.width,canvas.height,{inversionAttempts:'dontInvert'});
     if(result&&openCode(result.data))return;
    }
    timeout=setTimeout(tick,180);
   };tick();
  }catch{stop();if(!cancelled){msg.classList.remove('running');msg.innerHTML='Kamera nicht verfügbar. Öffne ein Foto oder gib die Kistennummer ein.'}}
 };
}
function toPage(k,category='',place=0){
 close();resetFilter();categoryFilter=category;where=place;page=k;render();window.scrollTo(0,0);
 reveal($('#results'));
 document.querySelectorAll('nav [aria-current] svg').forEach(el=>reveal(el,-4));
}
document.addEventListener('click',async e=>{
 const btn=e.target.closest('[data-action]');if(!btn)return;
 const {action,id:k,key:ix}=btn.dataset;
 if(action==='reconnect'&&mirrored&&!pending){
   if(!window.confirm('Nur nach einer Wiederherstellung der Haupt-App. Alle Teständerungen am Hauptbestand und der Test-Papierkorb werden gelöscht. Alte Testetiketten werden ungültig. Lokale Sicherungen bleiben bis zum Ablauf erhalten. Neu verbinden?'))return;
   try{await whileBusy(reconnectSource,Number(k));location.reload()}
   catch(error){if(!handleDenial(error))connectionIssue('Bitte prüfe die Verbindung und lade erneut.')}
   return;
 }
 if(action==='switch-inventory'&&panel&&!pending){
   try{switchInventory()}catch{fail('Bitte erlaube die Speicherung der Ansicht im Browser.')}
   return;
 }
 if(action==='refresh'&&!pending){
   if(denied){denied=false;refresh();return}
   close();refresh();return;
 }
 if(!db||(pending&&action!=='inc'&&action!=='dec'))return;
 const b=box(k),a=b?.items.find(i=>i.id===Number(ix));
 switch(action){
  case 'page':
   if(btn.closest('.item-tabs'))changeTab('.item-tabs',()=>toPage(k));
   else toPage(k);
   break;
  case 'newcategory':categoryForm();break;
  case 'bycategory':toPage('items',itemCategory(k));break;
  case 'mode':
   mode=k;
   try{localStorage.setItem(viewKey,k)}catch{ /* Keep the view for this session. */ }
   render();reveal($('#results'));
   $('.switch [aria-pressed=true]').focus({preventScroll:true});
   break;
  case 'occupancy':
   kind=k;changeTab('.occupancy',render);reveal($('#results'));
   $(`.occupancy [data-id="${k}"]`)?.focus({preventScroll:true});
   break;
  case 'remove-filter':
   if(k==='place')where=0;
   if(k==='sort')sort='number';
   if(k==='kind')kind='all';
   render();break;
  case 'box':detail(k);break;
  case 'qr':showCode(k);break;
  case 'overview':overview(k);break;
  case 'filter':filter();break;
  case 'move':organization.move(b);break;
  case 'stacks':organization.stacks(db.places.find(p=>p.id===Number(k)));break;
  case 'edit-stack':boxForm(k,true);break;
  case 'clear-missing':missingOnly=false;render();break;
  case 'favorites':
   favoritesOnly=!favoritesOnly;
   btn.setAttribute('aria-pressed',favoritesOnly);
   results();reveal($('#results'));
   break;
  case 'cablefilter':findCable();break;
  case 'clearcable':cableFilter=null;close();render();break;
  case 'favorite':
   if(!a)return;
   write('PUT','items/'+a.id+'/favorite',{favorite:!a.favorite},a,()=>{
     if(active&&box(active))detail(active,true);
     const root=active?D:$('#results');
     feedback(root,a.id,'favorite');
     toast(a.favorite?'Aus Favoriten entfernt':'Zu Favoriten hinzugefügt');
   });
   break;
  case 'clear':resetFilter();close();render();break;
  case 'byplace':toPage('boxes','',Number(k));break;
  case 'first-box':boxForm(null,false,null,Number(k));break;
  case 'about':about();break;
  case 'quick-stats':case 'statistics':
   openStatistics({inventory:db,mirrored,icon:I,escape:E,modal,back:action==='statistics'?about:null,handleDenial,download:downloadReport});break;
  case 'backups':
   openBackups({icon:I,escape:E,modal,back:about,close,toast,handleDenial,mirrored,version:db.version,
     list:listBackups,create:()=>whileBusy(createBackup),link:backupLink,
     restore:(id,v)=>whileBusy(restoreBackup,id,v),apply:data=>{clearUndo();applyInventory(data)}});break;
  case 'csv':
   openCsv({icon:I,escape:E,modal,back:about,download:downloadCsv,downloadSource:mirrored?downloadSource:null,
     preview:file=>whileBusy(previewCsv,file),commit:(file,v)=>whileBusy(importCsv,file,v),
     apply:applyInventory,handleDenial,close,toast});break;
  case 'reset-mirror':
   if(mirrored)confirmDialog('Teständerungen löschen?',
     'Alle Änderungen am eingeblendeten Hauptbestand werden für alle Testgeräte entfernt, auch Testfotos und Test-Papierkorb. Der Hauptbestand und dein bisheriger eigener Testbestand bleiben erhalten. Lokale Sicherungen bleiben bis zum Ablauf erhalten.',
     'Zurücksetzen',()=>write('POST','reset',{},{rev:db.version},()=>{
       clearUndo();close();toast('Teständerungen zurückgesetzt');
     }),about);
   break;
  case 'trash':clearUndo();trash.open();break;
  case 'close':close();break;
  case 'back':if(back)back();else close();break;
  case 'newbox':boxForm();break;
  case 'editbox':boxForm(k);break;
  case 'newitem':itemForm(k);break;
  case 'item':itemForm(k,Number(ix));break;
  case 'preview':if(a)showPhoto(a.img,a.name);break;
  case 'newplace':placeForm();break;
  case 'place':placeForm(Number(k));break;
  case 'inc':case 'dec':
   if(!a)return;
   write('POST','items/'+a.id+'/adjust',{delta:action==='inc'?1:-1},null,()=>{
     if(active&&box(active))detail(active,true);
     feedback(active?D:$('#results'),a.id,action);
   });
   break;
  case 'delitem':
   confirmDialog('Gegenstand löschen?',a.name+' aus '+b.code+' für 30 Tage in den Papierkorb verschieben?','Löschen',()=>{
     write('DELETE','items/'+a.id,undefined,a,(_,trashId)=>{
       if(active)detail(k);
       else close();
       offerUndo(a.name,trashId);
     });
   },()=>itemForm(k,a.id));break;
  case 'delbox':
   if(b.items.length)return;
   confirmDialog(b.code+' löschen?','Die Kiste bleibt 30 Tage im Papierkorb. Ihr QR-Code funktioniert wieder, wenn du sie wiederherstellst.','Löschen',()=>{
     write('DELETE','boxes/'+k,undefined,b,(_,trashId)=>{close();offerUndo(b.code,trashId)});
   },()=>boxForm(k));break;
  case 'delplace':{
   const place=db.places.find(p=>p.id===Number(k));
   if(!place||db.boxes.some(v=>v.loc===place.id)||db.places.length<2)return;
   confirmDialog('Ort löschen?',place.name+' für 30 Tage in den Papierkorb verschieben?','Löschen',()=>{
     write('DELETE','places/'+place.id,undefined,place,(_,trashId)=>{close();offerUndo(place.name,trashId)});
   },()=>placeForm(place.id));break;
  }
  case 'scan':scan();break;
  case 'selectall':
   selection=new Set(selection.size===db.boxes.length?[]:db.boxes.map(b=>b.id));
   document.querySelectorAll('[data-label]').forEach(input=>input.checked=selection.has(input.dataset.label));
   updateLabelSelection();break;
  case 'singlepdf':selection=new Set([k]);toPage('print');break;
  case 'print-preview':
   if(page!=='print'||!selection.size||btn.disabled)return;
   try{printOptions.preview()}catch{fail('Druckvorschau konnte nicht geöffnet werden.')}
   break;
 }
});
document.addEventListener('change',e=>{
 const k=e.target.dataset.label;if(!k)return;
 if(e.target.checked)selection.add(k);else selection.delete(k);
 updateLabelSelection();
});
function updateLabelSelection(){
 $('#num').textContent=selection.size+' ausgewählt';
 $('.heading h1 span').textContent=selection.size;
 $('[data-action=selectall]').textContent=selection.size===db.boxes.length?'Auswahl aufheben':'Alle auswählen';
 printOptions.update(selectedBoxes());
}
document.addEventListener('input',e=>{if(e.target.id==='q'){term=e.target.value;results()}});
document.addEventListener('submit',e=>{
 if(e.target.id!=='filters')return;e.preventDefault();
 const f=new FormData(e.target);where=Number(f.get('loc'));kind=f.get('kind');sort=f.get('sort');missingOnly=f.has('missing');close();render();
});
document.addEventListener('keydown',e=>{if(e.key==='/'&&!D.open&&!viewer.open&&!e.ctrlKey&&!e.metaKey&&$('#q')&&document.activeElement!==$('#q')){e.preventDefault();$('#q').focus()}});
D.addEventListener('cancel',e=>{
 // A file input also emits a bubbling cancel when the picker is dismissed.
 if(e.target!==D)return;
 e.preventDefault();
 if(!pending)close();
});
// A drag from an input to the backdrop can produce a click targeting the dialog.
// Only dismiss if the press and the release were both on the backdrop.
function onBackdrop(event){
 if(event.target!==D)return false;
 const r=D.getBoundingClientRect();
 return event.clientY<r.top||event.clientY>r.bottom||event.clientX<r.left||event.clientX>r.right;
}
let pressedBackdrop=false;
D.addEventListener('pointerdown',e=>{
 pressedBackdrop=e.isPrimary&&e.button===0&&onBackdrop(e);
},true);
D.addEventListener('pointercancel',()=>{pressedBackdrop=false});
D.addEventListener('click',e=>{
 const dismiss=pressedBackdrop&&!pending&&onBackdrop(e);
 pressedBackdrop=false;
 if(dismiss)close();
});
document.addEventListener('visibilitychange',()=>{if(document.hidden&&stopCam&&D.querySelector('video')?.srcObject)close()});
window.addEventListener('pagehide',()=>{if(stopCam)close()});
document.addEventListener('visibilitychange',()=>{if(!document.hidden)refresh()});
window.addEventListener('online',refresh);
window.addEventListener('pageshow',()=>{placeUndo();refresh()});
if(mirrored)$('#connection').insertAdjacentHTML('beforeend','<button class="link" data-action="switch-inventory">Eigenen Testbestand öffnen</button>');
setInterval(refresh,5000);
subscribeToBoxes((slug,id,testBox)=>{
 appSlug=mirrored?{slug,mirror:true}:slug;
 if(!id)return;
 if(testBox!==mirrored){
   toast('Dieses Etikett gehört zu einem anderen Bestand.');
   return;
 }
 requestedBox=id;
 refresh();
});
refresh();
