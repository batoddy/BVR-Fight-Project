// Karar günlüğü: otopilotun yazdığı her karar değişimi bir satır; tek tick sürenler de görünür.
// Kaynak yalnız kayıttaki calc.decision ve calc.state'tir (C++ own.decision / own.state); burada karar üretilmez.

const SEPARATOR=/\s*\|\s*/;                        // C++ aynı step'teki geçişleri " | " ile birleştirir (OtopilotFSM::go_to)
const LOOP_MAX_PERIOD=6,LOOP_MIN_REPEATS=3,LOOP_MAX_ROW_S=1;   // en çok 6 satırlık, en az 3 kez dönen, her satırı ≤ 1 s süren tekrar = döngü
const TOAST_LIMIT=6,TOAST_LIFE_S=8;                // sahnedeki son kararlar: en çok 6 satır, gerçek saatle 8 s
const EPSILON_S=1e-6;
const SETTLE_SAMPLES=2;                            // karar satırının manevrası ilk iki tick'te belli olur
const PANE_MIN_PX=120;                             // ayırıcı sürüklenirken uçak listesinin de kararların da en az yüksekliği

// "COMMIT -> TRADE — (neden)" → başlık ve neden.
function splitText(text){
  const dash=text.indexOf(' — '),title=(dash<0?text:text.slice(0,dash)).trim(),raw=dash<0?'':text.slice(dash+3).trim();
  const reason=(raw.startsWith('(')&&raw.endsWith(')'))?raw.slice(1,-1):raw;
  return {title,reason};
}

// Kenar rengi durumdur (otopilot_state.hpp adları; SHOT, DEFEND, COLD eski kayıtlardan).
const STATE_COLORS={COMMIT:'#2563eb',RECOMMIT:'#2563eb',CHASE:'#2563eb',SUPPORT:'#9333ea',SUPPORT_W_THREAT:'#9333ea',SHOT:'#9333ea',
  TRADE:'#eab308',OUT:'#ea580c',COLD_DEFEND:'#ea580c',DEFEND:'#ea580c',ABORT:'#dc2626',OPERATOR:'#14b8a6'};
export const stateColor=state=>STATE_COLORS[state]??'#64748b';   // REASSESS_* ve durumu yazmayan eski kayıtlar gri

// Bir uçağın örneklerinden satırlar: {start,end,title,reason,state,phase,isTransition,isFire,isManeuver}. state: geçişte gidilen durum.
// phase: kararın uçurduğu manevra. C++ geçiş tick'inde eski manevrayı uçar; bu yüzden kararın ilk SETTLE_SAMPLES örneğindeki
// son manevra kararınkidir, sonraki değişim ayrı manevra satırı olur.
export function decisionRows(samples){
  const rows=[];let previousText=null,previousState='',current=[],age=0,phase=null;
  for(const sample of samples){
    const calc=sample.calc;
    if(calc){
      const text=calc.decision||'',key=(calc.state||'')+'\n'+text,start=sample.sim_time_s,isNew=(key!==previousText);
      for(const row of current)row.end=start;
      if(isNew){
        const parts=text.split(SEPARATOR).filter(part=>part.trim());
        current=parts.map((part,index)=>{
          const {title,reason}=splitText(part);
          const isTransition=(/->|→/.test(title)||calc.state==='OPERATOR');   // operatörün her yeni emri de geçiştir
          const fullTitle=title.startsWith('->')?(previousState+' '+title).trim():title;   // üst kurallar kaynağı yazmaz: " -> TRADE"
          const isLast=(index===parts.length-1);   // son parçanın durumu kayıttaki durumdur, öncekilerinki oktan sonra yazar
          const state=isLast?calc.state:title.split(/->|→/).at(-1).replace(/^.*&/,'').trim();
          return {start,end:start,title:fullTitle,reason,state,phase:calc.phase,isTransition,isFire:/\bFIRE\b|ateş|atış emri/i.test(title)};
        });
        rows.push(...current);previousText=key;age=0;
      }
      if(current.length&&age<SETTLE_SAMPLES)for(const row of current)row.phase=calc.phase;
      else if(calc.phase!==phase&&calc.phase!=null&&calc.phase!==''){
        current=[...current.filter(row=>!row.isManeuver),{start,end:start,title:'',reason:'',state:calc.state,phase:calc.phase,isTransition:false,isFire:false,isManeuver:true}];
        rows.push(current.at(-1));
      }
      phase=calc.phase;age++;previousState=calc.state||'';
    }
  }
  return rows;
}

const sameRow=(a,b)=>a.title===b.title&&a.reason===b.reason&&a.isManeuver===b.isManeuver&&(!a.isManeuver||a.phase===b.phase);
const isShort=row=>row.end-row.start<=LOOP_MAX_ROW_S;

// Kısa süreli tekrarları tek girişte toplar: {start,end,rows,period,repeats}; tekrar etmeyen satır tek satırlık giriştir.
export function groupLoops(rows){
  const entries=[];let index=0;
  while(index<rows.length){
    let period=0,length=1;
    for(let candidate=1;candidate<=LOOP_MAX_PERIOD&&!period;candidate++){
      let end=index+candidate;
      while(end<rows.length&&isShort(rows[end-candidate])&&sameRow(rows[end],rows[end-candidate]))end++;
      const repeated=Math.floor((end-index)/candidate);
      if(repeated>=LOOP_MIN_REPEATS){period=candidate;length=repeated*candidate;}
    }
    const members=rows.slice(index,index+length);
    entries.push({start:members[0].start,end:members.at(-1).end,rows:members,period,repeats:period?length/period:1});
    index+=length;
  }
  return entries;
}

const make=(tag,props={},...children)=>{const node=Object.assign(document.createElement(tag),props);node.append(...children);return node;};
const duration=seconds=>seconds.toLocaleString('tr-TR',{maximumFractionDigits:seconds<10?2:0})+' s';
// dk:sn.ss — bir tick 0,083 s; ardışık kararların saati ayrı görünsün.
const clock=seconds=>{const hundredths=Math.round(seconds*100);return String(Math.floor(hundredths/6000)).padStart(2,'0')+':'+(hundredths%6000/100).toFixed(2).padStart(5,'0');};
// "COMMIT -> TRADE": kaynak küçük, hedef ayrı satırda; hedef durumlar alt alta hizalanır.
function titleNodes(title){
  const arrow=title.match(/^(.*?)\s*(?:->|→)\s*(.*)$/);
  return arrow?[make('small',{className:'from'},arrow[1]),make('b',{},'→ '+arrow[2])]:[make('b',{},title)];
}
const rowClass=row=>'decision-row'+(row.isManeuver?' maneuver':row.isTransition?' transition':' keep')+(row.isFire?' fire':'');

export class DecisionLog{
  // pane: sol panelde günlüğün yeri; aircraftPane/splitter: üstündeki uçak listesi ve sınır; surface: sahne;
  // seek(zaman): o ana git; preferences/save: kalıcı seçimler
  constructor({pane,aircraftPane,splitter,surface,buffer,seek,preferences,save,phaseName}){
    Object.assign(this,{buffer,seek,preferences,phaseName});
    this.cacheKey='';this.rows=[];this.entries=[];this.lines=[];this.lineKeys=[];this.openLoops=new Set();this.currentIndex=-1;this.viewTime=null;
    this.aircraftId=null;this.tabsKey='';
    this.toasts=[];this.toastSource='';this.toastTime=null;this.toastKey='';
    const toggle=(key,text,title)=>{
      const input=make('input',{type:'checkbox',checked:preferences[key]});
      input.onchange=()=>{preferences[key]=input.checked;save();this.cacheKey='';this.toastSource='';};
      return make('label',{title},input,text);
    };
    this.count=make('span',{className:'count'});
    this.tabs=make('div',{className:'decision-tabs',role:'group',ariaLabel:'Kararları gösterilen uçak'});
    this.previous=make('button',{title:'Önceki karara git'},'‹ Önceki');this.next=make('button',{title:'Sonraki karara git'},'Sonraki ›');
    this.previous.onclick=()=>this.jump(-1);this.next.onclick=()=>this.jump(1);
    this.list=make('ol');
    this.empty=make('p',{className:'data-note'},'Bu uçağın kayıtta kararı yok.');
    pane.append(
      make('header',{},make('h3',{},'Kararlar ',this.count),this.tabs),
      make('div',{className:'decision-tools'},this.previous,this.next),
      make('div',{className:'decision-options'},
        toggle('decisionTransitionsOnly','Yalnız geçişler','"Desteğe devam" gibi durum değiştirmeyen kararları ve manevra satırlarını gizle'),
        toggle('decisionOverlay','Sahnede göster','Son kararları sahnenin solunda da göster; sol panel kapalıyken hep gösterilir')),
      this.empty,this.list);
    this.overlay=make('div',{className:'decision-toasts',ariaHidden:'true'});surface.append(this.overlay);
    this.setupSplitter(aircraftPane,splitter,save);
  }
  // Uçak listesinin yüksekliği: 0 = içeriği kadar (en çok yarısı); sürükleyince piksel olarak saklanır.
  setupSplitter(aircraftPane,splitter,save){
    let drag=null;
    const apply=height=>{
      const available=aircraftPane.parentElement.clientHeight,limit=available>2*PANE_MIN_PX?available-PANE_MIN_PX:Infinity;
      this.preferences.decisionSplit=height?Math.round(Math.max(PANE_MIN_PX,Math.min(limit,height))):0;
      aircraftPane.style.flexBasis=this.preferences.decisionSplit?this.preferences.decisionSplit+'px':'';
      aircraftPane.classList.toggle('sized',this.preferences.decisionSplit>0);
    };
    apply(this.preferences.decisionSplit);
    splitter.onpointerdown=event=>{if(event.button===0){drag={y:event.clientY,height:aircraftPane.offsetHeight,moved:false};splitter.setPointerCapture(event.pointerId);document.body.classList.add('resizing');}};
    splitter.onpointermove=event=>{if(drag&&(drag.moved||Math.abs(event.clientY-drag.y)>2)){drag.moved=true;apply(drag.height+event.clientY-drag.y);}};
    const finish=()=>{if(drag){drag=null;document.body.classList.remove('resizing');save();}};
    for(const name of ['pointerup','pointercancel','lostpointercapture'])splitter.addEventListener(name,finish);
    splitter.ondblclick=()=>{apply(0);save();};
    splitter.onkeydown=event=>{if(['ArrowUp','ArrowDown'].includes(event.key)){event.preventDefault();event.stopPropagation();apply(aircraftPane.offsetHeight+(event.key==='ArrowDown'?16:-16));save();}};
  }
  // Uçak sekmeleri seçili nesneden bağımsızdır: sağda birinin sayılarına bakarken solda diğerinin kararları okunabilir.
  updateTabs(){
    const aircraft=[...this.buffer.tracks.values()].map(track=>track.samples[0]).filter(entry=>entry.kind==='aircraft')
      .sort((a,b)=>(a.team==='blue'?0:1)-(b.team==='blue'?0:1));
    if(!aircraft.some(entry=>entry.id===this.aircraftId))this.aircraftId=aircraft[0]?.id??null;
    const key=this.buffer.session+':'+aircraft.map(entry=>entry.id).join('|')+':'+this.aircraftId;
    if(key!==this.tabsKey){
      this.tabsKey=key;
      this.tabs.replaceChildren(...aircraft.map(entry=>{
        const button=make('button',{ariaPressed:String(entry.id===this.aircraftId),title:entry.name+' kararları'},entry.name);button.dataset.team=entry.team;
        button.onclick=()=>{this.aircraftId=entry.id;this.updateTabs();};
        return button;
      }));
    }
  }
  // labels() ile ~150 ms'de bir. Sol panel kapalıyken sekme seçilemez, sahnede bakış uçağının kararları gösterilir.
  update({perspectiveId,isPanelHidden,viewTime,paused,now}){
    this.viewTime=viewTime;this.isPanelHidden=isPanelHidden;this.updateTabs();
    const id=isPanelHidden?perspectiveId:this.aircraftId;
    const samples=this.buffer.tracks.get(id)?.samples??[],source=this.buffer.session+':'+id+':'+this.preferences.decisionTransitionsOnly;
    const key=source+':'+samples.length;
    if(key!==this.cacheKey){
      if(!this.cacheKey.startsWith(source+':')){this.openLoops.clear();this.currentIndex=-1;this.lineKeys=[];}
      this.cacheKey=key;
      this.rows=decisionRows(samples).filter(row=>row.isTransition||!this.preferences.decisionTransitionsOnly);
      this.entries=groupLoops(this.rows);
      this.renderList();
    }
    this.highlight();
    this.updateToasts(source,samples[0]?.name??'',paused,now);
  }
  // Görünen satırlar: döngü başlığı, açıksa altında bütün üyeleri.
  renderList(){
    this.lines=this.entries.flatMap(entry=>{
      const isOpen=this.openLoops.has(entry.start);
      const header=entry.period?{start:entry.start,entry,isOpen}:{start:entry.start,row:entry.rows[0]};
      return entry.period&&isOpen?[header,...entry.rows.map(row=>({start:row.start,row,isMember:true}))]:[header];
    });
    const keys=this.lines.map(line=>line.entry?`döngü|${line.start}|${line.entry.repeats}|${line.isOpen}`:`${line.start}|${line.row.title}|${line.row.reason}|${line.row.phase}|${line.isMember}`);
    let same=0;
    while(same<keys.length&&keys[same]===this.lineKeys[same])same++;   // canlıda yalnız değişen uç yeniden çizilir, tıklama kaybolmaz
    while(this.list.children.length>same)this.list.lastChild.remove();
    this.list.append(...this.lines.slice(same).map(line=>line.entry?this.loopItem(line):this.rowItem(line)));
    if(this.currentIndex>=same)this.currentIndex=-1;
    this.lineKeys=keys;const decisions=this.rows.filter(row=>!row.isManeuver).length;
    this.count.textContent=decisions?String(decisions):'';this.empty.hidden=(this.rows.length>0);
  }
  rowItem({row,isMember}){
    const button=make('button',{className:rowClass(row)+(isMember?' member':'')},make('time',{},clock(row.start)),
      make('span',{},...(row.isManeuver?[make('small',{},'Manevra: '+this.phaseName(row.phase))]:titleNodes(row.title)),row.reason?make('small',{},row.reason):''));
    const hasPhase=(row.phase!=null&&row.phase!=='');
    button.style.borderLeftColor=stateColor(row.state);
    button.onmouseenter=()=>{button.title=clock(row.start)+(row.state?' · '+row.state:'')+(hasPhase?' · '+this.phaseName(row.phase):'')+' · '+duration(row.end-row.start)+' sürdü';};
    button.onclick=()=>this.seek(row.start);
    return make('li',{},button);
  }
  loopItem({entry,isOpen}){
    const button=make('button',{className:'decision-row loop',ariaExpanded:String(isOpen),title:'Döngünün bütün kararlarını aç / kapat'},make('time',{},clock(entry.start)),
      make('span',{},make('b',{},`${isOpen?'▾':'▸'} Döngü ×${entry.repeats} · ${duration(entry.end-entry.start)}`),
        ...entry.rows.slice(0,entry.period).map(row=>make('small',{},this.rowText(row)+(row.reason?' — '+row.reason:'')))));
    button.onclick=()=>{if(isOpen)this.openLoops.delete(entry.start);else this.openLoops.add(entry.start);this.seek(entry.start);this.renderList();this.highlight();};
    return make('li',{},button);
  }
  rowText(row){return row.isManeuver?'Manevra: '+this.phaseName(row.phase):row.title;}
  // viewTime'a kadar başlamış son satırın sırası; yoksa -1.
  indexAt(items,time){
    let low=0,high=items.length;
    while(low<high){const middle=(low+high)>>1;if(items[middle].start<=time+EPSILON_S)low=middle+1;else high=middle;}
    return low-1;
  }
  highlight(){
    const index=this.viewTime===null?-1:this.indexAt(this.lines,this.viewTime);
    if(index!==this.currentIndex){
      this.list.children[this.currentIndex]?.firstChild.classList.remove('current');
      const item=this.list.children[index];
      if(item){
        item.firstChild.classList.add('current');
        if(!this.list.matches(':hover'))this.list.scrollTop=item.offsetTop-this.list.offsetTop-this.list.clientHeight/2+item.clientHeight/2;   // yalnız liste kayar, panel değil
      }
      this.currentIndex=index;
    }
    // Kapalı döngünün içindeyken o tick'in kararı başlık satırında vurgulanır.
    const loop=this.lines[index]?.entry;
    if(loop){
      const member=this.indexAt(loop.rows,this.viewTime)%loop.period;
      [...this.list.children[index].querySelectorAll('small')].forEach((node,position)=>node.classList.toggle('now',position===member&&this.viewTime<=loop.end+EPSILON_S));
    }
    this.previous.disabled=!this.target(-1);this.next.disabled=!this.target(1);
  }
  // Görünen satırlardan, şu andan önceki/sonraki farklı zamanlı ilk karar.
  target(direction){
    const time=this.viewTime??0;
    const line=direction>0?this.lines.find(item=>item.start>time+EPSILON_S):this.lines.findLast(item=>item.start<time-EPSILON_S);
    return line??null;
  }
  jump(direction){const line=this.target(direction);if(line)this.seek(line.start);}
  // Sahnedeki son kararlar: gösterim ilerledikçe geçilen her giriş eklenir, gerçek saatle söner; duraklatınca kalır.
  updateToasts(source,name,paused,now){
    const isForward=(source===this.toastSource&&this.toastTime!==null&&this.viewTime!==null&&this.viewTime>=this.toastTime-EPSILON_S);
    const last=this.viewTime===null?-1:this.indexAt(this.entries,this.viewTime);
    if(!isForward)this.toasts=this.entries.slice(Math.max(0,last+1-TOAST_LIMIT),last+1).map(entry=>({entry,born:now}));   // geri sarma, yeni kayıt ya da uçak
    else this.toasts.push(...this.entries.slice(this.indexAt(this.entries,this.toastTime)+1,last+1).map(entry=>({entry,born:now})));
    if(paused)for(const toast of this.toasts)toast.born=Math.max(toast.born,now-TOAST_LIFE_S/2);
    this.toasts=this.toasts.filter(toast=>now-toast.born<TOAST_LIFE_S).slice(-TOAST_LIMIT);
    this.toastSource=source;this.toastTime=this.viewTime;
    const isShown=((this.preferences.decisionOverlay||this.isPanelHidden)&&this.toasts.length>0);
    const key=isShown?name+this.toasts.map(toast=>toast.entry.start+this.rowText(toast.entry.rows[0])+toast.entry.repeats).join('|'):'';
    if(key!==this.toastKey){
      this.toastKey=key;
      this.overlay.replaceChildren(...(isShown?[make('strong',{},name),...this.toasts.map(({entry})=>this.toastItem(entry))]:[]));
    }
    if(isShown)this.toasts.forEach((toast,index)=>{this.overlay.children[index+1].style.opacity=String(Math.min(1,(TOAST_LIFE_S-(now-toast.born))/2));});   // son 2 s'de söner
    this.overlay.hidden=!isShown;
  }
  toastItem(entry){
    const row=entry.rows[0],title=entry.period?`Döngü ×${entry.repeats}: `+entry.rows.slice(0,entry.period).map(member=>this.rowText(member)).join(' · '):this.rowText(row);
    const item=make('div',{className:entry.period?'decision-row loop':rowClass(row)},make('time',{},clock(entry.start)),
      make('span',{},make('b',{},title),!entry.period&&row.reason?make('small',{},row.reason):''));
    if(!entry.period)item.style.borderLeftColor=stateColor(row.state);
    return item;
  }
}
