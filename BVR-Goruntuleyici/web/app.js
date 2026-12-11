import {SampleBuffer,ReplayClock} from './stream.js';
import {Scene} from './scene.js';
import {Scene as Scene2D} from './scene2d.js';
import {setupRecordingMenu} from './recording-menu.js';
import {ALTITUDE_UNITS,SPEED_UNITS,DISTANCE_UNITS,ENEMY_ZONES,altitudeValue,altitudeReferenceInfo,speedValue,distanceLabel,munitionState,angleLabel,sideAngleLabel,closureLabel,radarColor} from './units.js';
import {inventoryPanel} from './inventory.js';
import {Ruler} from './ruler.js';
import {OperatorPanel} from './operator/operator-panel.js';   // operatör kontrolü
import {DecisionLog} from './decision-log.js';
import {withRecordingGeometry} from './recording-geometry.js';   // kayıttan geometri ayarı
import {setChannels,channelsOf,isVisible,setVisible,ringsOf,coneOf,channelText,distributionOf} from './channels.js';   // kayıt v1 kanalları

const el=id=>document.getElementById(id);
const defaults={layout:2,left:300,right:280,dock:76,list:true,detail:true,mode:'3d',camera:'orbit',follow:true,
  altitudeGuides:true,velocityGuides:true,objectScale:1,trail:true,trailDuration:300,history:true,grid:true,basemap:false,missileOutcomes:false,labelMode:'all',labelNames:true,labelAltitude:true,labelSpeed:true,speedUnit:'mps',altitudeUnit:'ft',distanceUnit:'nm',
  overlayLine:true,overlayAta:true,overlayBearing:true,overlayRange:true,overlayAspect:false,overlayClosure:true,overlayRadar:true,overlayOwnWez:true,overlayEnemyWez:true,
  overlaySternWez:false,overlayNez:false,overlayMar:false,overlayDr:false,overlayDor:false,overlayTr:false,overlayMsr:false,
  decisionTransitionsOnly:false,decisionOverlay:false,decisionSplit:0,geometryFromRecording:false};
const preferences={...defaults};
try{
  const saved=JSON.parse(localStorage.getItem('bvrgym-layout-v2')||'{}');
  if(typeof saved.velocityGuides!=='boolean'&&typeof saved.headingGuides==='boolean')saved.velocityGuides=saved.headingGuides;
  if(saved.layout!==2){if(saved.left===210)delete saved.left;delete saved.decisionOverlay;saved.layout=2;}   // kararlar sol panele taşındı: eski varsayılanlar yenilenir
  for(const key of Object.keys(defaults))if(typeof saved[key]===typeof defaults[key])preferences[key]=saved[key];
}catch{}
const save=()=>{try{localStorage.setItem('bvrgym-layout-v2',JSON.stringify(preferences));}catch{}};
const buffer=new SampleBuffer(),replayClock=new ReplayClock();
const playbackRates=[.25,.5,1,2,5,10,20,50],hiddenObjects=new Set();
const teamOrder={blue:0,red:1};
let selected=null,viewTime=null,paused=true,scrubbing=false,lastReceive=0,connectionError=null,
  lastLabels=0,listSignature='',filter='all',query='',scene,webglError=null;
const operatorPanel=new OperatorPanel({container:document.querySelector('.surface'),toolbar:document.querySelector('.toolbar-actions'),buffer,formatTime});   // operatör kontrolü: canlı kayıtta görünür
const decisionLog=new DecisionLog({pane:el('decision-pane'),aircraftPane:el('aircraft-pane'),splitter:el('decision-splitter'),surface:document.querySelector('.surface'),
  buffer,seek,preferences,save,phaseName:phase=>phaseName(phase)});

function theme(){el('toggle-theme').setAttribute('aria-checked',String(document.documentElement.dataset.theme==='dark'));}
theme();el('toggle-theme').onclick=()=>{
  document.documentElement.dataset.theme=document.documentElement.dataset.theme==='dark'?'light':'dark';
  try{localStorage.setItem('bvrgym-viewer-theme',document.documentElement.dataset.theme);}catch{}theme();
};

function panel(name,show,persist=true){
  el(name+'-content').hidden=!show;el(name).classList.toggle('collapsed',!show);
  el('layout').classList.toggle(name==='objects'?'no-list':'no-detail',!show);
  const button=el(name==='objects'?'toggle-list':'toggle-detail');
  button.setAttribute('aria-expanded',String(show));button.textContent=name==='objects'?(show?'‹':'›'):(show?'›':'‹');
  button.setAttribute('aria-label',(name==='objects'?'Nesne panelini':'Bilgi panelini')+(show?' kapat':' aç'));
  if(persist){preferences[name==='objects'?'list':'detail']=show;save();}
}
const narrow=matchMedia('(max-width:900px)');
panel('objects',narrow.matches?false:preferences.list,false);panel('detail',narrow.matches?false:preferences.detail,false);
el('toggle-list').onclick=()=>panel('objects',el('objects-content').hidden);
el('toggle-detail').onclick=()=>panel('detail',el('detail-content').hidden);
narrow.addEventListener('change',event=>{panel('objects',event.matches?false:preferences.list,false);panel('detail',event.matches?false:preferences.detail,false);});

function panelWidth(side,width,persist=false){
  const minimum=side==='left'?170:240,maximum=side==='left'?460:420;
  const other=side==='left'?(preferences.detail?preferences.right:32):(preferences.list?preferences.left:32);
  const available=el('layout').clientWidth-other-350;
  preferences[side]=Math.round(Math.max(minimum,Math.min(maximum,width,Math.max(minimum,available))));
  el('layout').style.setProperty(side==='left'?'--left-width':'--right-width',preferences[side]+'px');
  const grip=el(side==='left'?'objects-resizer':'detail-resizer');
  grip.setAttribute('aria-valuenow',preferences[side]);grip.setAttribute('aria-valuemin',minimum);grip.setAttribute('aria-valuemax',maximum);
  if(persist)save();
}
for(const side of ['left','right']){
  panelWidth(side,preferences[side]);const grip=el(side==='left'?'objects-resizer':'detail-resizer');let drag=null;
  grip.onpointerdown=event=>{if(event.button!==0)return;drag={x:event.clientX,width:preferences[side]};grip.setPointerCapture(event.pointerId);document.body.classList.add('resizing');};
  grip.onpointermove=event=>{if(drag)panelWidth(side,drag.width+(event.clientX-drag.x)*(side==='left'?1:-1));};
  const finish=()=>{if(drag){drag=null;document.body.classList.remove('resizing');save();}};
  for(const name of ['pointerup','pointercancel','lostpointercapture'])grip.addEventListener(name,finish);
  grip.onkeydown=event=>{if(['ArrowLeft','ArrowRight'].includes(event.key)){event.preventDefault();panelWidth(side,preferences[side]+(event.key==='ArrowRight'?16:-16)*(side==='left'?1:-1),true);}};
}

let dockNarrow=false,dockDrag=null;
function dockHeight(value,persist=false){
  const minimum=dockNarrow?128:68,maximum=dockNarrow?220:170;
  const height=Math.round(Math.max(minimum,Math.min(maximum,value)));
  el('playback-dock').style.setProperty('--dock-height',height+'px');
  const grip=el('dock-resizer');grip.setAttribute('aria-valuenow',height);grip.setAttribute('aria-valuemin',minimum);grip.setAttribute('aria-valuemax',maximum);
  if(persist){preferences.dock=height;save();}
}
dockHeight(preferences.dock);
new ResizeObserver(entries=>{dockNarrow=entries[0].contentRect.width<=620;dockHeight(preferences.dock);}).observe(el('playback-dock').parentElement);
el('dock-resizer').onpointerdown=event=>{if(event.button!==0)return;dockDrag={y:event.clientY,height:Number(el('dock-resizer').getAttribute('aria-valuenow'))};el('dock-resizer').setPointerCapture(event.pointerId);document.body.classList.add('resizing');};
el('dock-resizer').onpointermove=event=>{if(dockDrag)dockHeight(dockDrag.height+dockDrag.y-event.clientY);};
const finishDock=()=>{if(dockDrag){dockDrag=null;document.body.classList.remove('resizing');dockHeight(Number(el('dock-resizer').getAttribute('aria-valuenow')),true);}};
for(const name of ['pointerup','pointercancel','lostpointercapture'])el('dock-resizer').addEventListener(name,finishDock);
el('dock-resizer').ondblclick=()=>dockHeight(Number(el('dock-resizer').getAttribute('aria-valuenow'))>(dockNarrow?128:76)?0:170,true);
el('dock-resizer').onkeydown=event=>{if(['ArrowUp','ArrowDown','Home','End'].includes(event.key)){event.preventDefault();const current=Number(el('dock-resizer').getAttribute('aria-valuenow'));dockHeight(event.key==='Home'?0:event.key==='End'?220:current+(event.key==='ArrowUp'?12:-12),true);}};

function updateFollow(){
  el('follow').checked=scene.follow;
  const name=buffer.tracks.get(selected)?.samples[0].name;
  el('follow-caption').textContent=scene.follow&&name?'Takip · '+name:'Seçili nesneyi takip et';
}
function selectEntity(id){selected=id;renderList();updateFollow();}
function focusEntity(id){
  const track=buffer.tracks.get(id);if(!track)return;
  let entity=buffer.at(id,viewTime);
  if(!entity){seek(track.samples[0].record_start_s);entity=buffer.at(id,viewTime);}
  if(!entity)return;
  hiddenObjects.delete(id);selectEntity(id);scene.focusEntity(entity);scene.follow=true;
  preferences.follow=true;save();updateFollow();
}
el('entity-list').ondblclick=event=>{const munition=event.target.closest('.munition'),button=event.target.closest('.entity');if(munition)focusEntity(munition.dataset.id);else if(button)focusEntity(button.closest('.aircraft-card').dataset.id);};
try{scene=new Scene(el('scene'),selectEntity,()=>{preferences.follow=scene.follow;save();updateFollow();});}
catch{
  webglError='3D açılamadı; 2D görünüm kullanılıyor.';
  const canvas=el('scene').cloneNode(true);el('scene').replaceWith(canvas);
  scene=new Scene2D(canvas,selectEntity,()=>{preferences.follow=scene.follow;save();updateFollow();});
  el('view-3d').disabled=true;preferences.mode='2d';
}
scene.onFocus=focusEntity;if(scene.flat)scene.flat.onFocus=focusEntity;scene.follow=preferences.follow;
function setMode(value){
  if(!['2d','3d'].includes(value))value='3d';
  if(webglError)value='2d';else scene.setMode(value);
  preferences.mode=value;save();
  el('view-3d').setAttribute('aria-pressed',String(value==='3d'));el('view-2d').setAttribute('aria-pressed',String(value==='2d'));
  el('view-title').textContent=value==='3d'?'3D uçuş görünümü':'Üstten görünüm';
  el('camera-help').textContent=value==='3d'?'Sol tuş: döndür · Sağ tuş: taşı':'Sürükle: taşı · Tekerlek: yakınlaştır';
  el('camera-mode').disabled=Boolean(webglError)||value==='2d';
}
setMode(preferences.mode);el('view-3d').onclick=()=>setMode('3d');el('view-2d').onclick=()=>setMode('2d');
const ruler=new Ruler(el('scene').parentElement,()=>scene,active=>el('ruler').setAttribute('aria-pressed',String(active)));
el('ruler').onclick=()=>ruler.setActive(!ruler.active);
function camera(value){
  preferences.camera=value==='top'?'top':'orbit';save();
  if(!webglError&&preferences.mode==='3d')scene.setView(preferences.camera);
}
preferences.camera=preferences.camera==='top'?'top':'orbit';el('camera-mode').value=preferences.camera;
el('camera-mode').onchange=event=>camera(event.target.value);
// Üstten bakışta kullanıcı kamerayı eğerse seçim Serbest'e döner.
if(!webglError)scene.controls.addEventListener('end',()=>{if(preferences.camera==='top'&&scene.controls.getPolarAngle()>.05){preferences.camera='orbit';scene.viewMode='orbit';el('camera-mode').value='orbit';save();}});
el('frame-all').onclick=()=>{
  scene.follow=false;preferences.follow=false;save();updateFollow();scene.frameAll(visibleEntities());
  if(!webglError&&preferences.mode==='3d'&&preferences.camera==='top')scene.setView('top');
};
el('focus-selected').onclick=()=>{if(selected)focusEntity(selected);};
el('follow').onclick=()=>{scene.follow=!scene.follow;preferences.follow=scene.follow;save();updateFollow();};
el('zoom-in').onclick=()=>scene.zoom(1.25);el('zoom-out').onclick=()=>scene.zoom(.8);

function viewSettings(){
  scene.mapEnabled=el('basemap').checked;
  scene.altitudeGuides=el('altitude-guides').checked;scene.velocityGuides=el('velocity-guides').checked;scene.objectScale=Number(el('object-scale').value);scene.trail=el('trail').checked;scene.grid=el('grid').checked;scene.trailDuration=Number(el('trail-duration').value);
  scene.labelMode=el('label-mode').value;scene.labelNames=el('label-names').checked;scene.labelAltitude=el('label-altitude').checked;scene.labelSpeed=el('label-speed').checked;
  Object.assign(preferences,{altitudeGuides:scene.altitudeGuides,velocityGuides:scene.velocityGuides,objectScale:scene.objectScale,trail:scene.trail,grid:scene.grid,trailDuration:scene.trailDuration,history:el('show-history').checked,
    labelMode:scene.labelMode,labelNames:scene.labelNames,labelAltitude:scene.labelAltitude,labelSpeed:scene.labelSpeed,
    missileOutcomes:el('missile-outcomes').checked,basemap:scene.mapEnabled});save();
  // Mühimmat durumu ve olay işaretleri bu tercihe bağlı: bir sonraki karede yenilensinler.
  listSignature='';
}
for(const [id,key] of [['basemap','basemap'],['altitude-guides','altitudeGuides'],['velocity-guides','velocityGuides'],['trail','trail'],['grid','grid'],['show-history','history'],['label-names','labelNames'],['label-altitude','labelAltitude'],['label-speed','labelSpeed'],['missile-outcomes','missileOutcomes']])el(id).checked=preferences[key];
el('object-scale').value=[1,3,25,50,100].includes(preferences.objectScale)?preferences.objectScale:1;
el('trail-duration').value=[60,300,-1].includes(preferences.trailDuration)?preferences.trailDuration:300;
el('label-mode').value=['all','selected','none'].includes(preferences.labelMode)?preferences.labelMode:'all';
for(const id of ['basemap','altitude-guides','velocity-guides','object-scale','trail','grid','show-history','label-names','label-altitude','label-speed','missile-outcomes','trail-duration','label-mode'])el(id).onchange=viewSettings;
viewSettings();updateFollow();
// Sahnede gösterilecek otopilot hesapları: sağ paneldeki seçimler.
const overlayInputs=[['overlay-line','overlayLine'],['overlay-ata','overlayAta'],['overlay-bearing','overlayBearing'],['overlay-range','overlayRange'],['overlay-aspect','overlayAspect'],['overlay-closure','overlayClosure'],['overlay-own-wez','overlayOwnWez'],['overlay-enemy-wez','overlayEnemyWez'],['overlay-radar','overlayRadar'],
  ['overlay-stern-wez','overlaySternWez'],['overlay-nez','overlayNez'],['overlay-mar','overlayMar'],['overlay-dr','overlayDr'],['overlay-dor','overlayDor'],['overlay-tr','overlayTr'],['overlay-msr','overlayMsr']];
const groupInputs=box=>[...box.closest('.measure-group').querySelectorAll('input[id^="overlay-"]')];
function overlaySettings(){
  for(const [id,key] of overlayInputs)preferences[key]=el(id).checked;
  for(const id of ['overlay-ata','overlay-bearing','overlay-range','overlay-aspect','overlay-closure'])el(id).disabled=!preferences.overlayLine;
  for(const box of document.querySelectorAll('.group-all')){const inputs=groupInputs(box),on=inputs.filter(input=>input.checked).length;box.checked=on===inputs.length;box.indeterminate=on>0&&on<inputs.length;}
  save();
}
for(const [id,key] of overlayInputs){el(id).checked=preferences[key];el(id).onchange=overlaySettings;}
for(const box of document.querySelectorAll('.group-all'))box.onchange=()=>{for(const input of groupInputs(box))input.checked=box.checked;overlaySettings();};
overlaySettings();
const toolbarMenus=[...document.querySelectorAll('.toolbar-menu')];
function closeMenus(except=null){for(const menu of toolbarMenus)if(menu!==except)menu.open=false;}
function positionMenu(menu){
  const panel=menu.querySelector('.popover'),anchor=menu.querySelector('summary').getBoundingClientRect();
  if(!panel||!menu.open)return;
  const width=panel.offsetWidth,top=anchor.bottom+6;
  panel.style.left=Math.max(10,Math.min(innerWidth-width-10,anchor.right-width))+'px';
  panel.style.top=top+'px';panel.style.maxHeight=Math.max(100,innerHeight-top-12)+'px';
}
for(const menu of toolbarMenus){
  menu.addEventListener('toggle',()=>{
    menu.querySelector('summary').setAttribute('aria-expanded',String(menu.open));
    if(menu.open){closeMenus(menu);positionMenu(menu);if(menu.id==='record-options'){recordingError('');libraries();}}
  });
}
document.addEventListener('pointerdown',event=>{if(!toolbarMenus.some(menu=>menu.contains(event.target)))closeMenus();});
document.addEventListener('keydown',event=>{if(event.key==='Escape'&&toolbarMenus.some(menu=>menu.open)){const summary=toolbarMenus.find(menu=>menu.open).querySelector('summary');closeMenus();summary.focus();event.preventDefault();event.stopImmediatePropagation();}},true);
addEventListener('resize',()=>toolbarMenus.filter(menu=>menu.open).forEach(positionMenu));
new ResizeObserver(()=>toolbarMenus.filter(menu=>menu.open).forEach(positionMenu)).observe(document.querySelector('.topbar'));

function unitSettings(refresh=true){
  for(const [id,key,definitions] of [['speed-unit','speedUnit',SPEED_UNITS],['altitude-unit','altitudeUnit',ALTITUDE_UNITS],['distance-unit','distanceUnit',DISTANCE_UNITS]]){
    const value=el(id).value;preferences[key]=Object.hasOwn(definitions,value)?value:defaults[key];scene[key]=preferences[key];
  }
  el('altitude-unit-label').textContent=' '+ALTITUDE_UNITS[preferences.altitudeUnit].symbol;
  el('speed-unit-label').textContent=' '+SPEED_UNITS[preferences.speedUnit].symbol;
  el('label-speed-caption').textContent='Hız · '+SPEED_UNITS[preferences.speedUnit].symbol;
  el('reference-units').textContent='İrtifa '+ALTITUDE_UNITS[preferences.altitudeUnit].symbol+' · Hız '+SPEED_UNITS[preferences.speedUnit].symbol;
  save();if(refresh)labels();
}
for(const [id,key,definitions] of [['speed-unit','speedUnit',SPEED_UNITS],['altitude-unit','altitudeUnit',ALTITUDE_UNITS],['distance-unit','distanceUnit',DISTANCE_UNITS]]){
  el(id).value=Object.hasOwn(definitions,preferences[key])?preferences[key]:defaults[key];el(id).onchange=()=>unitSettings();
}
unitSettings(false);
el('close-settings').onclick=()=>el('settings-options').open=false;
el('close-warnings').onclick=()=>el('warnings-options').open=false;
// Uyarılar: kayıtta eksik ya da okunamayan veriler. Liste yalnız içerik değişince yeniden kurulur.
let shownWarnings=null;
function showWarnings(warnings){
  const key=warnings.join('\n');
  if(key===shownWarnings)return;
  shownWarnings=key;
  const items=warnings.map(text=>{const item=document.createElement('li');item.textContent=text;return item;});
  if(!items.length){const item=document.createElement('li');item.className='empty';item.textContent='Uyarı yok.';items.push(item);}
  el('warning-list').replaceChildren(...items);
  el('warning-count').textContent=warnings.length?String(warnings.length):'';el('warning-count').hidden=!warnings.length;
  el('open-warnings').classList.toggle('has-warnings',warnings.length>0);
  el('open-warnings').title=warnings.length?'Uyarılar · '+warnings.length:'Uyarı yok';
}
el('reset-units').onclick=()=>{el('speed-unit').value=defaults.speedUnit;el('altitude-unit').value=defaults.altitudeUnit;el('distance-unit').value=defaults.distanceUnit;unitSettings();};

const number=(value,digits=0)=>Number(value).toLocaleString('tr-TR',{minimumFractionDigits:digits,maximumFractionDigits:digits});
function formatTime(value){const ticks=Math.round(Math.max(0,value)*10),m=Math.floor(ticks/600),s=(ticks%600)/10;return String(m).padStart(2,'0')+':'+s.toFixed(1).padStart(4,'0');}
function seek(time,pausePlayback=true){const bounds=buffer.bounds();if(!bounds||!Number.isFinite(time))return;operatorPanel.stopFollow();/* operatör kontrolü: geçmişe bakış */viewTime=Math.max(bounds.first,Math.min(bounds.last,time));if(pausePlayback)paused=true;replayClock.seek(viewTime,performance.now()/1000);renderList();updateTimeline();}
function updateTimeline(){
  const loaded=buffer.complete?buffer.bounds():null,bounds=loaded&&{first:loaded.first,last:operatorPanel.timelineEnd(loaded)};   // operatör kontrolü: canlıda çubuk senaryo süresi kadar
  for(const id of ['timeline','play-pause','restart-playback','record-end','seek-time','step-back','step-forward'])el(id).disabled=!bounds;
  if(bounds){el('timeline').min=bounds.first;el('timeline').max=bounds.last;if(!scrubbing)el('timeline').value=viewTime??bounds.first;
    el('timeline-last').textContent=formatTime(bounds.last);el('timeline').setAttribute('aria-valuetext',formatTime(viewTime??bounds.first));}
  if(document.activeElement!==el('seek-time'))el('seek-time').value=formatTime(viewTime??0);
  el('play-icon').hidden=!paused;el('pause-icon').hidden=paused;
  el('play-pause').setAttribute('aria-label',paused?'Oynat':'Duraklat');el('play-pause').setAttribute('aria-pressed',String(paused));
  drawEventMarks(bounds);drawPhaseStrip(bounds);
  for(const control of [el('playback-speed'),...document.querySelectorAll('[data-rate]')])control.disabled=operatorPanel.isLive();   // operatör kontrolü: canlıda hız sim'in, paneldedir
}
// Kayittaki olaylar zaman cubuguna isaretlenir; olay yoksa cubuk eskisi gibi bos kalir.
const eventLabels={target_assigned:'Hedef atandı',target_cleared:'Hedef kaldırıldı',missile_launched:'Fırlatma',
  missile_hit:'İsabet',missile_lost:'Kayıp',health_changed:'Sağlık değişti',
  // Protokol v2 (simülatör olayları)
  launch_accepted:'Fırlatma',launch_rejected:'Fırlatma reddedildi',missile_pitbull:'Pitbull',
  missile_lock_lost:'Kilit koptu',missile_lock_regained:'Kilit geri geldi',
  missile_launch_warning:'Füze uyarısı',missile_active_warning:'Arayıcı aktif uyarısı',hit_received:'Vuruldu',
  ground_impact:'Yere çarptı',
  radar_contact:'Radar teması',radar_contact_lost:'Radar teması koptu'};
const reasonLabels={shooter_dead:'atan ölü',target_dead:'hedef ölü',no_ready_missile:'hazır füze yok',invalid_target:'geçersiz hedef'};
function eventText(event){
  const parts=[eventLabels[event.type]||event.type];
  if(event.agent)parts.push(event.agent);
  if(event.ammo!=null)parts.push('mühimmat '+event.ammo);
  if(event.target)parts.push('→ '+event.target);
  if(event.target_id)parts.push('→ '+event.target_id);
  if(event.guidance_mode)parts.push(event.guidance_mode);
  if(event.reason)parts.push(reasonLabels[event.reason]||event.reason);
  if(event.type==='health_changed')parts.push(event.from+' → '+event.to);
  return parts.join(' · ')+' · '+formatTime(event.sim_time_s);
}
// Sonuç olayları (isabet, kayıp, sağlık) yalnız "Füze sonuçları" açıkken; fırlatma ve hedef olayları her zaman.
const OUTCOME_EVENTS=new Set(['missile_hit','missile_lost','health_changed','hit_received','ground_impact']);
function drawEventMarks(bounds){
  const events=(buffer.packet.events||[]).filter(event=>preferences.missileOutcomes||!OUTCOME_EVENTS.has(event.type)),host=el('timeline-events');
  const span=bounds?bounds.last-bounds.first:0;
  const signature=bounds&&span>0&&events.length?buffer.packet.session+':'+events.length+':'+bounds.first+':'+bounds.last+':'+preferences.missileOutcomes:'';
  if(host.dataset.signature===signature)return;
  host.dataset.signature=signature;host.replaceChildren();
  if(!signature)return;
  for(const event of events){
    const fraction=(event.sim_time_s-bounds.first)/span;
    if(!Number.isFinite(fraction)||fraction<0||fraction>1)continue;
    const mark=document.createElement('button');
    mark.className='timeline-event';mark.dataset.event=event.type;
    mark.style.left=(fraction*100)+'%';
    mark.title=eventText(event);mark.setAttribute('aria-label',mark.title);
    mark.onclick=()=>seek(event.sim_time_s);
    host.append(mark);
  }
}
// Manevra şeridi: seçili uçağın (füzede taşıyıcısının) otopilot aşamaları, ardışık aynı aşama tek parça.
let phaseCache={key:'',segments:[]};
function phaseSegments(id){
  const samples=buffer.tracks.get(id)?.samples;if(!samples)return [];
  const key=buffer.session+':'+id+':'+samples.length;
  if(phaseCache.key===key)return phaseCache.segments;
  const segments=[];let current=null;
  for(const sample of samples){
    const phase=sample.calc?.phase;
    if(!Number.isFinite(phase)&&!phase){current=null;continue;}   // eski kayıtta sıra numarası, protokol v2'de ad
    if(current)current.end=sample.sim_time_s;
    if(current?.phase===phase)continue;
    current={phase,start:sample.sim_time_s,end:sample.sim_time_s,decision:sample.calc.decision};segments.push(current);
  }
  phaseCache={key,segments};return segments;
}
function drawPhaseStrip(bounds){
  const host=el('timeline-phases'),segments=bounds&&buffer.complete?phaseSegments(perspectiveId()):[];
  const span=bounds?bounds.last-bounds.first:0;
  const signature=span>0&&segments.length?phaseCache.key+':'+bounds.first+':'+bounds.last:'';
  if(host.dataset.signature===signature)return;
  host.dataset.signature=signature;host.replaceChildren();
  if(!signature)return;
  for(const segment of segments){
    const mark=document.createElement('button');mark.className='phase-segment';mark.tabIndex=-1;
    mark.style.left=(segment.start-bounds.first)/span*100+'%';mark.style.width=Math.max(.15,(segment.end-segment.start)/span*100)+'%';
    mark.style.background=phaseColor(segment.phase);
    mark.title=phaseName(segment.phase)+' · '+formatTime(segment.start)+'–'+formatTime(segment.end)+(segment.decision?' · '+segment.decision:'');
    mark.onclick=()=>seek(segment.start);host.append(mark);
  }
}
// Bir kayıt örneği ileri/geri: verilen nesnenin, verilmezse seçili nesnenin, o da yoksa bakış uçağının örnekleri.
function step(direction,id=selected){
  const samples=(buffer.tracks.get(id)??buffer.tracks.get(perspectiveId()))?.samples;
  if(!samples?.length||viewTime===null)return;
  let lo=0,hi=samples.length;
  const before=direction>0?time=>time<=viewTime+1e-6:time=>time<viewTime-1e-6;
  while(lo<hi){const mid=(lo+hi)>>1;if(before(samples[mid].sim_time_s))lo=mid+1;else hi=mid;}
  const index=direction>0?lo:lo-1;
  if(index>=0&&index<samples.length)seek(samples[index].sim_time_s);
}
el('step-back').onclick=()=>step(-1);el('step-forward').onclick=()=>step(1);
function playPause(){if(operatorPanel.isLive())operatorPanel.togglePause();else playPauseReplay();}   // operatör kontrolü: canlı kayıtta sim'i duraklatır
function playPauseReplay(){const bounds=buffer.bounds();if(!bounds)return;if(paused&&viewTime>=bounds.last)seek(bounds.first);paused=!paused;replayClock.seek(viewTime,performance.now()/1000);updateTimeline();}
el('play-pause').onclick=playPause;
el('restart-playback').onclick=()=>{seek(buffer.bounds()?.first);paused=false;};el('record-end').onclick=()=>seek(buffer.bounds()?.last);
el('seek-time').onchange=()=>{const parts=el('seek-time').value.trim().replace(',','.').split(':');const time=parts.length===1?Number(parts[0]):parts.length===2?Number(parts[0])*60+Number(parts[1]):NaN;if(Number.isFinite(time)&&time>=0)seek(time);else{el('seek-time').value=formatTime(viewTime??0);}};
el('seek-time').onkeydown=event=>{if(event.key==='Enter'){el('seek-time').dispatchEvent(new Event('change'));el('seek-time').blur();}};
el('timeline').onpointerdown=()=>{scrubbing=true;};el('timeline').oninput=event=>seek(Number(event.target.value));
for(const name of ['change','pointerup','pointercancel','blur'])el('timeline').addEventListener(name,()=>{scrubbing=false;});
function setSpeed(rate){if(!playbackRates.includes(rate))return;replayClock.speed=rate;replayClock.seek(viewTime,performance.now()/1000);el('playback-speed').value=playbackRates.indexOf(rate);const label=rate.toLocaleString('tr-TR')+'×';el('playback-rate').textContent=label;el('playback-speed').setAttribute('aria-valuetext',label);for(const button of document.querySelectorAll('[data-rate]'))button.setAttribute('aria-pressed',String(Number(button.dataset.rate)===rate));}
el('playback-speed').oninput=event=>setSpeed(playbackRates[Number(event.target.value)]);
for(const [index,button] of [...document.querySelectorAll('[data-rate]')].entries()){button.style.left=(100*index/(playbackRates.length-1))+'%';button.onclick=()=>setSpeed(Number(button.dataset.rate));}
document.addEventListener('keydown',event=>{
  const target=event.target instanceof Element?event.target:null;
  const isStepKey=event.ctrlKey&&!event.altKey&&!event.metaKey&&['ArrowLeft','ArrowRight'].includes(event.key);
  if(isStepKey&&buffer.complete&&!toolbarMenus.some(menu=>menu.open)&&!target?.closest('input:not([type=range],[type=checkbox]),textarea,select')){
    event.preventDefault();step(event.key==='ArrowRight'?1:-1,perspectiveId());   // uçağın her kaydı bir simülasyon adımıdır
    return;
  }
  if(toolbarMenus.some(menu=>menu.open)||event.altKey||event.ctrlKey||event.metaKey)return;
  if(event.code==='Space'){
    if(target?.closest('input:not([type="range"]),select,textarea,summary,[contenteditable]:not([contenteditable="false"])'))return;
    event.preventDefault();
    if(!event.repeat&&buffer.complete&&!el('play-pause').disabled)playPause();
    return;
  }
  const speedArrow=['ArrowUp','ArrowDown'].includes(event.key);
  if(target!==el('timeline')&&!(speedArrow&&target===el('playback-speed'))&&target?.closest('input,select,textarea,summary,[contenteditable]:not([contenteditable="false"])'))return;
  if(speedArrow&&!target?.closest('[role=separator]')){
    event.preventDefault();
    const index=playbackRates.indexOf(replayClock.speed),next=Math.max(0,Math.min(playbackRates.length-1,index+(event.key==='ArrowUp'?1:-1)));
    if(next!==index)setSpeed(playbackRates[next]);
    return;
  }
  if(['ArrowLeft','ArrowRight'].includes(event.key)&&!target?.closest('[role=separator]')){
    event.preventDefault();seek((viewTime??0)+(event.key==='ArrowRight'?1:-1)*(event.shiftKey?10:1),false);
    return;
  }
  if((event.key===','||event.key==='.')&&buffer.complete){event.preventDefault();step(event.key==='.'?1:-1);}
},true);
// Sekme arka plandayken çizim durur; dönüşte geçen süre tek seferde eklenmesin.
document.addEventListener('visibilitychange',()=>{if(!document.hidden&&viewTime!==null)replayClock.seek(viewTime,performance.now()/1000);});

function allowed(entity){return !hiddenObjects.has(entity.id)&&!hiddenObjects.has(entity.owner_id)&&(filter==='all'||entity.kind===filter||entity.team===filter);}
function visibleEntities(){return viewTime===null?[]:buffer.entities(viewTime).filter(allowed);}
function renderEntities(){
  const entries=visibleEntities();if(!preferences.history||viewTime===null)return entries;
  // Kaydı biten füze kaybolmaz: son konumunda soluk kalır (uçaklardaki "son ölçüm" gibi).
  for(const [id,track] of buffer.tracks){const last=track.samples.at(-1);if(last.kind==='missile'&&viewTime>last.record_end_s&&allowed(last))entries.push({...last,measurement_ended:true});}
  return entries;
}
// Hesaplar seçili uçağın gözünden; füze seçiliyse taşıyıcısının, seçim yoksa dost uçağın.
function perspectiveId(){
  const first=buffer.tracks.get(selected)?.samples[0];
  if(first?.kind==='aircraft')return first.id;
  if(first?.owner_id)return first.owner_id;
  const aircraft=[...buffer.tracks.values()].map(track=>track.samples[0]).filter(entry=>entry.kind==='aircraft');
  return (aircraft.find(entry=>entry.team==='blue')??aircraft[0])?.id??null;
}
const GEOMETRY_FIELDS=[['calc-ata','ata_deg'],['calc-bearing','bearing_deg'],['calc-range-3d','range_3d_m'],['calc-range-2d','range_2d_m'],
  ['calc-aspect','aspect_deg'],['calc-closure','rate_of_closure_mps']];
// Uçağın hesapları; "Kayıttan geometri hesapla" açıksa C++'ın yazmadığı geometri alanları kayıttan doldurulur.
function calculationsOf(entity){
  const result=(entity&&preferences.geometryFromRecording)?withRecordingGeometry(entity,entity.calc??null,buffer.entities(viewTime))
    :{calc:entity?.calc??null,computedGeometryKeys:[]};
  return result;
}
function analysis(){
  if(viewTime===null||!buffer.complete)return null;
  const entity=buffer.at(perspectiveId(),viewTime);
  const calc=calculationsOf(entity).calc;
  if(!entity||!allowed(entity)||!calc)return null;
  const target=calc.target_entity_id?buffer.at(calc.target_entity_id,viewTime):null;
  const shownTarget=target&&allowed(target)?target:null;
  const options={line:preferences.overlayLine,ata:preferences.overlayAta,bearing:preferences.overlayBearing,
      range:preferences.overlayRange,aspect:preferences.overlayAspect,closure:preferences.overlayClosure,radar:preferences.overlayRadar,
      ownWez:preferences.overlayOwnWez,enemyWez:preferences.overlayEnemyWez,
      // Anahtarlar units.js ENEMY_ZONES key'leriyle aynı.
      zones:{sternWez:preferences.overlaySternWez,nez:preferences.overlayNez,mar:preferences.overlayMar,dr:preferences.overlayDr,dor:preferences.overlayDor,tr:preferences.overlayTr,msr:preferences.overlayMsr}};
  return {entity,calc,target:shownTarget,options,...channelGeometry(entity,calc,shownTarget,options)};
}
// Haritadaki geometri kanal bildiriminden: ring (center self/target), cone. Bilinen stiller (nez, mar ...) units.js
// ENEMY_ZONES renk ve çizgisiyle ve kendi aç/kapa seçeneğiyle; bilinmeyen stil gri düz çizgiyle, yalnız Görünüm'den kapanır.
// "İçinde" vurgusu hedefe olan gerçek mesafeden (kayıt konumları); anahtar adına bakılmaz.
const ZONE_BY_STYLE={stern_wez:'sternWez',nez:'nez',mar:'mar',dr:'dr',dor:'dor',tr:'tr',msr:'msr'};
const OTHER_ZONE={style:'line',dark:'#cbd5e1',light:'#475569'};
const distanceBetween=(a,b)=>(a&&b)?Math.hypot(a.east_m-b.east_m,a.north_m-b.north_m,a.altitude_m-b.altitude_m):null;
function channelGeometry(entity,calc,target,options){
  const rings=ringsOf(entity.agent_key,calc),distance=distanceBetween(entity,target);
  const zones=[];
  for(const ring of rings.filter(ring=>ring.center==='target'&&target)){
    const zoneKey=ZONE_BY_STYLE[ring.channel.style],known=zoneKey?ENEMY_ZONES.find(zone=>zone.key===zoneKey):null;
    const zone=known?{...known}:{...OTHER_ZONE,key:ring.channel.key,label:ring.channel.label||ring.channel.key};
    if(zoneKey?options.zones[zoneKey]:true)zones.push({...zone,radiusM:ring.radiusM,active:distance!==null&&distance<ring.radiusM});
  }
  const ownSelf=rings.find(ring=>ring.center==='self');
  const enemySelf=target?ringsOf(target.agent_key,target.calc).find(ring=>ring.center==='self'):null;
  const ownRing=(options.ownWez&&ownSelf)?{radiusM:ownSelf.radiusM,active:distance!==null&&distance<ownSelf.radiusM}:null;
  const enemyRing=(options.enemyWez&&enemySelf)?{radiusM:enemySelf.radiusM,active:distance!==null&&distance<enemySelf.radiusM}:null;
  const cone=options.radar?coneOf(entity.agent_key,calc):null;
  return {zones,ownRing,enemyRing,cone};
}
// C++ phase.hpp enum class Phase ile aynı sıra (1 boş); renkler şerit ve geçiş listesi için.
const PHASE_NAMES=['HOLD','FIRE','OUT','COMMIT','CRANK','BEAM','RECOMMIT','NOTCH','DRAG','OFFSET','FLANK','COLLISION','FLY HEADING','SNAKE','PURE PURSUIT','LAG PURSUIT','LEAD PURSUIT'];
const PHASE_COLORS=['#64748b','#e11d48','#b45309','#2563eb','#9333ea','#eab308','#0891b2','#f97316','#dc2626','#c026d3','#db2777','#4f46e5','#94a3b8','#65a30d','#0284c7','#14b8a6','#1d4ed8'];
// Faz eski kayıtlarda sıra numarası, protokol v2'de ad (PURE_PURSUIT); ikisi de aynı tabloya bağlanır.
const phaseIndex=phase=>typeof phase==='string'?PHASE_NAMES.indexOf(phase.replaceAll('_',' ')):phase;
const phaseName=phase=>PHASE_NAMES[phaseIndex(phase)]??'AŞAMA '+phase;
const phaseColor=phase=>PHASE_COLORS[phaseIndex(phase)]??'#64748b';
// Sahne seçimlerinin yanındaki renk/çizgi örnekleri: sahnedeki çizimle aynı renk ve stil.
const swatches=[...document.querySelectorAll('[data-swatch]')],zoneByKey=Object.fromEntries(ENEMY_ZONES.map(zone=>[zone.key,zone]));
function paintSwatches(entity,target){
  const dark=document.documentElement.dataset.theme==='dark',team=value=>value==='red'?'var(--red)':'var(--blue)';
  for(const swatch of swatches){
    const key=swatch.dataset.swatch,zone=zoneByKey[key];
    swatch.style.color=zone?(dark?zone.dark:zone.light):key==='line'?'var(--accent)':key==='radar'?radarColor(entity.team,dark):key==='ownWez'?team(entity.team):team(target?.team??(entity.team==='red'?'blue':'red'));
    swatch.dataset.style=zone?zone.style:key==='line'?'line':'dash';
  }
}
// "Hedefe göre" paneli önerilen BVR kanal adlarını (C++ otopilotun adları) gösterir; bunlardan hiçbiri bildirilmemişse gizli.
// Paneldeki anahtarlar genel Kanallar panelinde tekrar gösterilmez.
const RELATIVE_KEYS=new Set(['target_id','state','phase','decision','range_2d_nm','range_3d_nm','ata_deg','aspect_deg','bearing_deg',
  'rate_of_closure_kt','radar_range_nm','radar_gimbal_deg','radar','wez_max_range_nm','wez_min_range_nm','enemy_in_my_wez',
  'me_in_enemy_wez','mar_nm','dr_nm','dor_nm','stern_wez_nm','nez_nm','a_pole_nm','f_pole_nm','tr_nm','msr_nm','threat_range_nm',
  'threat_mach','threat_pitbull']);
// Hesaplar bakış uçağının gözünden: seçili uçak, füze seçiliyse taşıyıcısı, seçim yoksa dost uçak.
function relativePanel(){
  agentPanel();
  const id=perspectiveId(),first=buffer.tracks.get(id)?.samples[0];
  channelPanel(first);
  const hasRelativeChannels=(Boolean(first)&&channelsOf(first.agent_key).some(channel=>RELATIVE_KEYS.has(channel.key)))||preferences.geometryFromRecording;
  el('relative').hidden=!first||viewTime===null||!hasRelativeChannels;
  if(el('relative').hidden)return;
  const entity=buffer.at(id,viewTime)??first;
  const {calc,computedGeometryKeys}=calculationsOf(entity),distance=value=>Number.isFinite(value)?distanceLabel(value,preferences.distanceUnit,2):'—';
  const target=calc?.target_entity_id?buffer.tracks.get(calc.target_entity_id)?.samples[0]:null;
  const targetName=target?target.name:calc?.target_id??'';
  el('relative-target').textContent=(id!==selected?first.name+' ':'')+(targetName?'→ '+targetName:'');
  el('relative-empty').hidden=Boolean(entity.calc);   // kayıttan hesaplanan geometri C++ hesabı sayılmaz
  const phase=Number.isFinite(calc?.phase)||typeof calc?.phase==='string'?calc.phase:null;
  el('calc-phase').textContent=phase===null?'—':phaseName(phase);el('phase-color').style.background=phase===null?'':phaseColor(phase);
  el('calc-decision').textContent=[calc?.state,calc?.decision].filter(Boolean).join(' · ')||'—';   // durum (SUPPORT ...) ve son karar
  el('calc-ata').textContent=sideAngleLabel(calc?.ata_deg);el('calc-bearing').textContent=angleLabel(calc?.bearing_deg);
  el('calc-aspect').textContent=angleLabel(calc?.aspect_deg);el('calc-closure').textContent=closureLabel(calc?.rate_of_closure_mps,preferences.speedUnit);
  el('calc-range-3d').textContent=distance(calc?.range_3d_m);el('calc-range-2d').textContent=distance(calc?.range_2d_m);
  for(const [field,key] of GEOMETRY_FIELDS){   // kayıttan hesaplanan geometri işaretli: C++ değeri değil
    const isComputed=computedGeometryKeys.includes(key);
    el(field).classList.toggle('from-recording',isComputed);el(field).title=isComputed?'Kayıttan hesaplandı (görüntüleyici); C++ hesabı değil':'';
  }
  el('calc-radar').textContent=calc?.radar_gimbal_deg>0&&calc.radar_range_m>0?'±'+number(calc.radar_gimbal_deg)+'° · '+distanceLabel(calc.radar_range_m,preferences.distanceUnit,0):'—';
  const yes=value=>value==null?'—':value?'Evet':'Hayır';
  el('calc-wez').textContent=calc?.wez_max_range_m>0?distance(calc.wez_max_range_m):'—';
  el('calc-wez-min').textContent=calc?.wez_max_range_m>0?distance(calc.wez_min_range_m):'—';
  el('calc-enemy-in-my-wez').textContent=yes(calc?.enemy_in_my_wez??calc?.in_wez);
  el('calc-me-in-enemy-wez').textContent=yes(calc?.me_in_enemy_wez);
  el('calc-mar').textContent=distance(calc?.mar_m);el('calc-dr').textContent=distance(calc?.dr_m);el('calc-dor').textContent=distance(calc?.dor_m);
  el('calc-stern-wez').textContent=distance(calc?.stern_wez_m);el('calc-nez').textContent=distance(calc?.nez_m);
  // Atış tahminlerinde C++ boş optional değerleri 0 olarak kaydeder.
  for(const [field,key] of [['calc-a-pole','a_pole_m'],['calc-f-pole','f_pole_m'],['calc-tr','tr_m'],['calc-msr','msr_m']]){
    const value=calc?.[key];el(field).textContent=value===0?'Çözüm yok':distance(value);
  }
  el('calc-threat').textContent=!Number.isFinite(calc?.threat_range_nm)?'—':calc.threat_range_nm<=0?'Yok'
    :distance(calc.threat_range_m)+' · M'+number(calc.threat_mach,2)+(calc.threat_pitbull?' · pitbull':'');
  paintSwatches(first,target);
}
// Ajan paneli: bakış uçağının kanallarından (türe göre). distribution → manevra olasılıkları, olasılık grubundaki yüzdeler
// → ateş, ajan grubundaki ilk sayı → beklenti ve grafiği, ödül grubu → ödül dökümü, ajan grubundaki metinler → en etkili girdiler.
// Dağılım kanalı yoksa (C++ kaydı, kurallı pilot) ya da bu anda değer yoksa bölüm gizli. Yalnız uçak ya da ölçüm anı değişince çizilir.
let agentSignature='',agentChart={key:'',startTime:0,endTime:1};
function agentChannels(agentKey){
  const channels=channelsOf(agentKey).filter(channel=>isVisible(channel.key));
  return {distribution:channels.find(channel=>channel.type==='distribution'),
    fire:channels.filter(channel=>channel.type==='percent'&&channel.group==='olasılık'),
    fireRequest:channels.find(channel=>channel.type==='flag'&&channel.group==='ajan'),
    value:channels.find(channel=>channel.type==='number'&&channel.group==='ajan'),
    rewards:channels.filter(channel=>channel.group==='ödül'),
    inputs:channels.filter(channel=>channel.type==='text'&&channel.group==='ajan')};
}
function agentPanel(){
  const id=perspectiveId(),track=buffer.tracks.get(id),first=track?.samples[0];
  const entity=(first&&viewTime!==null)?(buffer.at(id,viewTime)??first):null;
  const calc=entity?.calc??null,parts=agentChannels(first?.agent_key);
  const probabilities=parts.distribution?distributionOf(parts.distribution,calc):[];
  const isShown=(probabilities.length>0&&Number.isFinite(probabilities[0][1]));
  el('agent-insight').hidden=!isShown;
  const signature=isShown?buffer.session+':'+id+':'+entity.sim_time_s+':'+agentVisibilitySignature:'';
  if(isShown&&signature!==agentSignature){
    el('agent-distribution-caption').textContent=parts.distribution.label||parts.distribution.key;
    // Kayıtta karşılığı olmayan bölümler (ateş, beklenti, ödül, girdiler) gizli: başka bir projenin ajanı yalnız dağılım gönderebilir.
    const available={fire:parts.fire.length>0,value:Boolean(parts.value),reward:parts.rewards.length>0,inputs:parts.inputs.length>0};
    for(const part of document.querySelectorAll('#agent-insight [data-agent-part]'))part.toggleAttribute('hidden',!available[part.dataset.agentPart]);   // SVG'de .hidden yok
    renderAgentBars(el('agent-maneuvers'),probabilities,Math.max(...probabilities.map(([,probability])=>probability)));
    const fire=parts.fire.map(channel=>[channel.label||channel.key,calc[channel.key]]);
    const isRequested=parts.fireRequest?Boolean(calc[parts.fireRequest.key]):fire.some(([,probability])=>probability>0.5);
    renderAgentBars(el('agent-fire'),fire,isRequested&&fire.length?fire[0][1]:null);
    el('agent-value').textContent=parts.value&&Number.isFinite(calc[parts.value.key])?number(calc[parts.value.key],2):'—';
    const totals=parts.rewards.filter(channel=>['agent_step_reward','agent_return'].includes(channel.key));
    el('agent-reward').textContent=totals.map(channel=>(channel.key==='agent_return'?'toplam ':'adım ')+signedNumber(calc[channel.key])).join(' · ')||'—';
    const items=parts.rewards.filter(channel=>!totals.includes(channel)&&Number.isFinite(calc[channel.key])&&calc[channel.key]!==0);
    el('agent-reward-parts').replaceChildren(...items.map(channel=>{
      const item=document.createElement('li'),name=document.createElement('span'),value=document.createElement('output');
      name.textContent=(channel.label||channel.key).replace(/^ödül: /,'');value.textContent=signedNumber(calc[channel.key]);item.append(name,value);return item;}));
    renderAgentInputs(el('agent-maneuver-inputs'),parts.inputs[0]?calc[parts.inputs[0].key]:'');
    renderAgentInputs(el('agent-fire-inputs'),parts.inputs[1]?calc[parts.inputs[1].key]:'');
    const controller=buffer.packet.controllers?.[first.agent_key];
    el('agent-aircraft').textContent=first.name+(controller?' · '+controller.name:'');
    renderAgentValueChart(id,track.samples,entity.sim_time_s,parts.value?.key);
  }
  agentSignature=signature;
}
// Kanallar paneli: bakış uçağının, başka bir panelde gösterilmeyen görünür kanalları, gruplarıyla (türüne göre biçimlenir).
// Başka bir projenin kaydı da böylece ayarsız açılır; geometri kanalları (ring) değerleriyle listelenir ve haritada çizilir.
function channelPanel(first){
  const calc=(first&&viewTime!==null)?(buffer.at(first.id,viewTime)??first).calc:null;
  const agentShown=!el('agent-insight').hidden,parts=first?agentChannels(first.agent_key):null;
  const agentKeys=new Set(agentShown&&parts?[parts.distribution,parts.value,parts.fireRequest,...parts.fire,...parts.rewards,...parts.inputs].filter(Boolean).map(channel=>channel.key):[]);
  const channels=first?channelsOf(first.agent_key).filter(channel=>isVisible(channel.key)&&!RELATIVE_KEYS.has(channel.key)&&!agentKeys.has(channel.key)&&channel.type!=='cone'):[];
  el('channel-panel').hidden=(channels.length===0||viewTime===null);
  if(!el('channel-panel').hidden){
    const controller=buffer.packet.controllers?.[first.agent_key];
    el('channel-controller').textContent=controller?controller.name+' · '+controller.kind:'';
    const groups=new Map();
    for(const channel of channels){if(!groups.has(channel.group))groups.set(channel.group,[]);groups.get(channel.group).push(channel);}
    const open=new Set([...el('channel-groups').querySelectorAll('details[open]')].map(details=>details.dataset.group));
    const isFirstRender=(el('channel-groups').childElementCount===0);
    el('channel-groups').replaceChildren(...[...groups].map(([group,items])=>{
      const details=document.createElement('details'),summary=document.createElement('summary'),list=document.createElement('dl');
      details.dataset.group=group;details.open=isFirstRender||open.has(group);summary.textContent=group||'diğer';
      for(const channel of items){
        const rows=channel.type==='distribution'
          ?distributionOf(channel,calc).map(([option,value])=>[(channel.label||channel.key)+' · '+option,Number.isFinite(value)?'%'+number(value*100):'—'])
          :[[channel.label||channel.key,channelText(channel,calc)]];
        for(const [label,text] of rows){const term=document.createElement('dt'),value=document.createElement('dd');term.textContent=label;value.textContent=text;list.append(term,value);}
      }
      details.append(summary,list);return details;}));
  }
}
// Görünüm · kanallar (Ayarlar): kayıttaki uçakların kanalları gruplarıyla; kapatılan kanal panellerde ve haritada görünmez.
// Liste kayıt (oturum) ya da kanal sayısı değişince yeniden kurulur.
let channelSettingsSignature='',agentVisibilitySignature='';
function applyChannels(packet){
  const channels=packet.channels||{};
  const signature=packet.session+':'+buffer.tracks.size+':'+JSON.stringify(Object.keys(channels).map(key=>[key,channels[key].length]));
  if(signature!==channelSettingsSignature){
    channelSettingsSignature=signature;setChannels(channels);
    const names=Object.fromEntries([...buffer.tracks.values()].map(track=>track.samples[0]).filter(sample=>sample?.kind==='aircraft').map(sample=>[sample.agent_key,sample.name]));
    const sets=Object.entries(channels).filter(([,items])=>items.length>0).map(([agentKey,items])=>{
      const fieldset=document.createElement('fieldset'),legend=document.createElement('legend'),controller=packet.controllers?.[agentKey];
      legend.textContent=(names[agentKey]||agentKey)+(controller?' · '+controller.name:'');fieldset.append(legend);
      const groups=new Map();for(const channel of items){if(!groups.has(channel.group))groups.set(channel.group,[]);groups.get(channel.group).push(channel);}
      for(const [group,groupItems] of groups){
        const heading=document.createElement('h4');heading.textContent=group||'diğer';fieldset.append(heading);
        for(const channel of groupItems){
          const label=document.createElement('label'),box=document.createElement('input'),type=document.createElement('small');
          box.type='checkbox';box.checked=isVisible(channel.key);box.dataset.channelKey=channel.key;
          box.onchange=()=>{
            setVisible(channel.key,box.checked);
            for(const other of document.querySelectorAll('[data-channel-key]'))if(other.dataset.channelKey===channel.key)other.checked=box.checked;
            agentVisibilitySignature=String(Date.now());relativePanel();
          };
          type.textContent=channel.type+(channel.unit?' · '+channel.unit:'');
          label.append(box,document.createTextNode(channel.label||channel.key),type);fieldset.append(label);
        }
      }
      return fieldset;});
    const empty=document.createElement('p');empty.className='channel-note';empty.textContent='Bu kayıtta kontrolcü kanalı yok.';
    el('channel-settings').replaceChildren(...(sets.length?sets:[empty]));
  }
}
// Olasılık çubukları: ad · çubuk · yüzde. chosenName verilirse o ad, yoksa chosen değerine eşit olan vurgulanır.
function renderAgentBars(container,items,chosen,chosenName=null){
  container.replaceChildren(...items.map(([name,probability])=>{
    const row=document.createElement('div'),label=document.createElement('span'),bar=document.createElement('div'),
      fill=document.createElement('i'),value=document.createElement('output');
    const share=Number.isFinite(probability)?Math.max(0,Math.min(1,probability)):0;
    const isChosen=(chosenName!==null)?(name===chosenName):(probability===chosen);
    row.className=isChosen?'chosen':'';row.title=name+' %'+number(share*100,1);
    label.textContent=name;bar.className='agent-bar';fill.style.width=(share*100).toFixed(1)+'%';bar.append(fill);
    value.textContent='%'+number(share*100);row.append(label,bar,value);return row;}));
}
// Kararın en çok baktığı girdiler: kayıttaki "ad %13, ad %9, ..." metni → olasılıklar gibi çubuk (pay: o kararın
// bütün girdilerine dağılan %100'ün bu girdiye düşeni). Metin bu biçimde değilse (ör. "tetik kilitli") olduğu gibi yazılır.
const AGENT_INPUT_ITEM=/(.+?) %(\d+(?:[.,]\d+)?)(?:, |$)/g;
function renderAgentInputs(container,text){
  const items=[...(text||'').matchAll(AGENT_INPUT_ITEM)].map(([,name,percent])=>[name,Number(percent.replace(',','.'))/100]);
  if(items.length>0){renderAgentBars(container,items,items[0][1]);}
  else{const note=document.createElement('span');note.className='agent-input-note';note.textContent=text||'—';container.replaceChildren(note);}
}
// Uçuş boyunca beklenti V(s): uçak başına bir kez çizilir (değer yalnız karar anlarında değişir), imleç ölçüm anında.
function renderAgentValueChart(id,samples,time,valueKey){
  const key=buffer.session+':'+id+':'+valueKey;
  if(key!==agentChart.key){
    const points=[];let previous=null;
    for(const sample of samples){
      const value=valueKey?sample.calc?.[valueKey]:undefined;
      if(Number.isFinite(value)&&value!==previous){points.push([sample.sim_time_s,value]);previous=value;}
    }
    const values=points.map(([,value])=>value),low=Math.min(0,...values),high=Math.max(0,...values),span=(high-low)||1;
    const startTime=points.length?points[0][0]:0,endTime=points.length?samples[samples.length-1].sim_time_s:1,duration=(endTime-startTime)||1;
    const y=value=>4+(1-(value-low)/span)*56;
    el('agent-value-line').setAttribute('points',points.map(([t,value])=>((t-startTime)/duration*240).toFixed(1)+','+y(value).toFixed(1)).join(' '));
    el('agent-value-zero').setAttribute('y1',y(0).toFixed(1));el('agent-value-zero').setAttribute('y2',y(0).toFixed(1));
    agentChart={key,startTime,endTime};
  }
  const x=Math.max(0,Math.min(240,(time-agentChart.startTime)/((agentChart.endTime-agentChart.startTime)||1)*240));
  el('agent-value-cursor').setAttribute('x1',x.toFixed(1));el('agent-value-cursor').setAttribute('x2',x.toFixed(1));
}
// "Kayıttan geometri hesapla" (Ayarlar): kayıtta olmayan geometri alanlarını görüntüleyici doldurur.
el('geometry-from-recording').checked=preferences.geometryFromRecording;
el('geometry-from-recording').onchange=event=>{preferences.geometryFromRecording=event.target.checked;save();relativePanel();};
const signedNumber=value=>Number.isFinite(value)?(value>=0?'+':'')+number(value,3):'—';
// Ajan kartını küçült/aç (yalnız başlık kalır); sahnenin sol üstünde yüzer.
el('agent-collapse').onclick=()=>{
  const isCollapsed=el('agent-insight').classList.toggle('collapsed');
  el('agent-collapse').textContent=isCollapsed?'+':'−';el('agent-collapse').title=isCollapsed?'Aç':'Küçült';
  el('agent-collapse').setAttribute('aria-expanded',String(!isCollapsed));
};
function renderList(){
  if(!buffer.complete)return;
  for(const button of el('entity-list').querySelectorAll('.entity')){const active=button.closest('.aircraft-card').dataset.id===selected;button.classList.toggle('selected',active);button.setAttribute('aria-pressed',String(active));}
  for(const item of el('entity-list').querySelectorAll('.munition')){const active=item.dataset.id===selected;item.classList.toggle('selected',active);item.setAttribute('aria-pressed',String(active));}
  const inventories=buffer.packet.inventory||{};
  const allAircraft=[...buffer.tracks.values()].map(track=>track.samples[0]).filter(entry=>entry.kind==='aircraft');
  const matches=entry=>!query||[entry.name,entry.model,entry.team,...(inventories[entry.id]||[]).flatMap(m=>[m.name,m.model])].join(' ').toLocaleLowerCase('tr').includes(query);
  const entries=allAircraft.filter(entry=>(filter==='all'||entry.team===filter)&&matches(entry))
    .sort((a,b)=>(teamOrder[a.team]??2)-(teamOrder[b.team]??2));
  if(selected===null&&entries.length)selected=entries.find(entry=>buffer.at(entry.id,viewTime))?.id??entries[0].id;
  const state=entry=>viewTime<entry.record_start_s?'Başlamadı':viewTime>=entry.record_end_s?'Son ölçüm':'Kayıtta';
  const signature=buffer.session+entries.map(entry=>entry.id+state(entry)+hiddenObjects.has(entry.id)+(inventories[entry.id]||[]).map(m=>m.id+munitionState(m,viewTime,preferences.missileOutcomes)).join(',')).join('|')+(buffer.packet.unassigned_inventory||[]).map(m=>m.id+munitionState(m,viewTime,preferences.missileOutcomes)).join(',');
  if(signature===listSignature)return;listSignature=signature;
  el('entity-list').replaceChildren();el('object-count').textContent=entries.length;
  el('list-empty').hidden=entries.length>0;el('list-empty').textContent=buffer.bounds()?'Bu filtrede uçak yok.':'Kayıt açarak başla.';
  for(const entry of entries){
    const card=document.createElement('section');card.className='aircraft-card';card.dataset.id=entry.id;
    const row=document.createElement('div');row.className='entity-row';const button=document.createElement('button');
    button.className='entity'+(entry.id===selected?' selected':'');button.dataset.kind='aircraft';button.dataset.team=entry.team;
    button.setAttribute('aria-pressed',String(entry.id===selected));button.textContent=entry.name;
    const subtitle=document.createElement('span');subtitle.textContent=entry.model+' · '+state(entry);button.append(subtitle);button.onclick=()=>selectEntity(entry.id);
    const eye=document.createElement('button');eye.className='entity-visibility';eye.textContent=hiddenObjects.has(entry.id)?'○':'◉';
    eye.setAttribute('aria-label',entry.name+(hiddenObjects.has(entry.id)?' göster':' gizle'));eye.setAttribute('aria-pressed',String(!hiddenObjects.has(entry.id)));
    eye.onclick=()=>{if(hiddenObjects.has(entry.id))hiddenObjects.delete(entry.id);else hiddenObjects.add(entry.id);listSignature='';renderList();};
    row.append(button,eye);card.append(row,inventoryPanel(inventories[entry.id]||[],viewTime,selected,selectEntity,preferences.missileOutcomes));el('entity-list').append(card);
  }
  const unassigned=(buffer.packet.unassigned_inventory||[]).filter(entry=>filter==='all'||entry.team===filter);
  if(unassigned.length){
    if(selected===null)selected=unassigned.find(entry=>entry.has_track)?.id??null;
    const section=document.createElement('section');section.className='aircraft-card unassigned';
    const title=document.createElement('h3');title.textContent='Sahibi eşleşmeyen mühimmat';
    const note=document.createElement('p');note.className='data-note';note.textContent='Kayıt, taşıyıcı uçağı ayırt etmiyor.';
    section.append(title,note,inventoryPanel(unassigned,viewTime,selected,selectEntity,preferences.missileOutcomes));el('entity-list').append(section);
  }
}
el('object-search').oninput=event=>{query=event.target.value.toLocaleLowerCase('tr');listSignature='';renderList();};
el('object-filter').onchange=event=>{filter=event.target.value;listSignature='';renderList();};

async function poll(){
  let again=500;
  try{
    const response=await fetch('/api/state?after='+buffer.cursor+'&session='+encodeURIComponent(buffer.session||''),{cache:'no-store',signal:AbortSignal.timeout(5000)});
    if(!response.ok)throw new Error('Kayıt bağlantısı açılamadı');
    const packet=await response.json();if(packet.schema_version!==3||packet.source!=='bvr-recording-v1')throw new Error('Görüntüleyiciyi yeniden başlatıp sayfayı yenile');
    if(buffer.consume(packet)){viewTime=null;selected=null;paused=true;replayClock.reset();hiddenObjects.clear();listSignature='';scene.clear?.();}
    if(operatorPanel.update(packet))paused=true;   // operatör kontrolü: sim bitince kayıt duraklatılmış kalır
    if(buffer.complete&&viewTime===null&&buffer.bounds()){
      viewTime=buffer.bounds().first;replayClock.seek(viewTime,performance.now()/1000);renderList();
      if(!webglError&&preferences.camera==='top')scene.setView('top');
    }
    renderList();updateTimeline();lastReceive=performance.now();connectionError=null;
    if(!buffer.complete)again=0;
    else if(operatorPanel.isLive())again=100;   // operatör kontrolü: canlı kayıtta sık yokla
  }catch(error){connectionError=error.message;again=1000;}
  setTimeout(poll,again);
}
function labels(){
  updateTimeline();updateFollow();
  operatorPanel.render(viewTime);   // operatör kontrolü
  decisionLog.update({perspectiveId:perspectiveId(),isPanelHidden:el('objects-content').hidden,viewTime,paused,now:performance.now()/1000});
  const packet=buffer.packet,bounds=buffer.bounds();
  applyChannels(packet);   // kayıt v1 kanal bildirimi
  el('map-attribution').hidden=!preferences.basemap;
  el('map-status').textContent=scene.basemap.status;
  const altitudeReference=altitudeReferenceInfo(packet.manifest?.altitude_reference);
  el('altitude').closest('div').querySelector('dt').textContent=altitudeReference.label;
  el('altitude').closest('div').title=altitudeReference.note;
  el('altitude-reference-note').textContent=altitudeReference.note;
  showWarnings(packet.warnings||[]);
  let status='Kayıt bekleniyor',notice='',error=false;
  if(connectionError){status='Bağlantı kesildi';notice=connectionError;error=true;}
  else if(packet.phase==='error'){status='Kayıt okunamadı';notice=packet.error;error=true;}
  else if(!buffer.complete){status='Yükleniyor';notice='Kayıt ölçümleri yükleniyor…';}
  else if(packet.phase==='waiting'&&bounds){status='Yeni kayıt bekleniyor';notice='Önceki kayıt gösteriliyor. Yeni dosyalar tamamlanınca açılacak.';}
  else if(bounds)status=paused?(viewTime>=bounds.last?'Kayıt sonu':'Duraklatıldı'):replayClock.speed.toLocaleString('tr-TR')+'×';
  if(operatorPanel.isLive()&&bounds&&!error)status='Canlı · '+(operatorPanel.simPaused()?'sim duraklatıldı':'sim akıyor');   // operatör kontrolü
  const operatorNotice=operatorPanel.notice();if(operatorNotice&&!error)notice+=(notice?' · ':'')+operatorNotice;           // operatör kontrolü: sim bekleniyor / erken bitti
  if(webglError)notice+=(notice?' · ':'')+webglError;
  el('status').textContent=status;el('status').classList.toggle('error',error);
  el('scene-message').hidden=!notice;el('scene-message').textContent=notice;el('scene-message').classList.toggle('error',error);
  el('empty-scene').hidden=Boolean(bounds);el('record-title').textContent=bounds?(packet.recording_name||'Uçuş kaydı'):'Kayıt seç';
  el('record-source').textContent=packet.catalog_root||'Dizin seçilmedi';el('record-source').title=el('record-source').textContent;
  el('record-duration').textContent=bounds?formatTime(bounds.last-bounds.first)+' · '+packet.objects+' nesne':'Tacview CSV';
  const track=buffer.tracks.get(selected),first=track?.samples[0],last=track?.samples.at(-1);
  if(!first){el('speed-measure').hidden=false;el('mach-measure').hidden=preferences.speedUnit==='mach';el('missing-data').hidden=true;el('selected-name').textContent='Nesne seç';el('detail-title').textContent='Nesne bilgisi';el('model').textContent='Kayıt ölçümleri';el('entity-state').textContent='';for(const id of ['altitude','heading','heading-command','speed','mach','roll','pitch','load-factor','throttle','east','north'])el(id).textContent='—';relativePanel();return;}
  const current=buffer.at(selected,viewTime),entity=current||(viewTime<first.record_start_s?first:last);
  el('detail-title').textContent=first.kind==='missile'?'Füze bilgisi':'Uçak bilgisi';el('selected-name').textContent=first.name;
  el('model').textContent=first.model+' · '+(first.team==='blue'?'Dost takım':first.team==='red'?'Karşı takım':'Takım belirtilmemiş');
  el('entity-state').textContent=viewTime<first.record_start_s?'Henüz başlamadı · başlangıç ölçümü':viewTime>first.record_end_s?'Ölçüm bitti · son konum sabit':'Kaydedilmiş uçuş durumu';
  el('altitude').textContent=number(altitudeValue(entity.altitude_m,preferences.altitudeUnit),0);
  for(const [id,key] of [['heading','heading_deg'],['roll','roll_deg'],['pitch','pitch_deg']])el(id).textContent=entity[key+'_known']===false?'—':number(entity[key],1);
  const speed=entity.true_airspeed_mps??entity.position_speed_mps;
  const mach=entity.mach??entity.estimated_mach;
  const estimatedSpeed=entity.true_airspeed_mps==null&&speed!=null,estimatedMach=entity.mach==null&&mach!=null;
  const displayedSpeed=speedValue(entity,preferences.speedUnit);
  el('speed').textContent=displayedSpeed==null?'—':number(displayedSpeed,SPEED_UNITS[preferences.speedUnit].digits);
  el('mach').textContent=mach==null?'—':number(mach,2);
  el('load-factor').textContent=Number.isFinite(entity.load_factor_g)?number(entity.load_factor_g,1):'—';
  el('throttle').textContent=Number.isFinite(entity.throttle_norm)?number(entity.throttle_norm*100,0):'—';
  el('heading-command').textContent=Number.isFinite(entity.heading_command_deg)?number(entity.heading_command_deg,1):'—';
  el('speed-measure').hidden=false;el('mach-measure').hidden=preferences.speedUnit==='mach';
  el('speed-measure').querySelector('dt').textContent=preferences.speedUnit==='mach'?'Hız · Mach':estimatedSpeed?'Hız · hesaplanan':'Hava hızı · TAS';
  el('mach-measure').querySelector('dt').textContent=estimatedMach?'Mach · tahmini':'Mach';
  el('missing-data').hidden=!estimatedSpeed&&!estimatedMach&&speed!=null&&mach!=null;
  el('missing-data').textContent=[speed==null?'Hız bilgisi yok.':null,mach==null?'Mach bilgisi yok.':null].filter(Boolean).join(' ');
  el('missing-data').hidden=!el('missing-data').textContent;
  el('speed-measure').title=estimatedSpeed?'Hız hesabında rüzgâr düzeltmesi uygulanmaz.':'';
  el('east').textContent=distanceLabel(entity.east_m,preferences.distanceUnit);el('north').textContent=distanceLabel(entity.north_m,preferences.distanceUnit);
  relativePanel();
}

const recordingMenu=setupRecordingMenu({
  open:()=>{closeMenus(el('record-options'));el('record-options').open=true;positionMenu(el('record-options'));},
  current:()=>buffer.packet.recording
});
const libraries=()=>recordingMenu.refresh();
const recordingError=message=>recordingMenu.error(message);
el('empty-open').onclick=()=>recordingMenu.open();
const decimal=value=>Number.isFinite(value)?value.toLocaleString('tr-TR',{maximumFractionDigits:6}):null;
const rate=value=>Number.isFinite(value)?value.toLocaleString('tr-TR',{maximumFractionDigits:1}):null;
function sessionRows(packet,bounds){
  const rows=[['Kayıt',packet.recording_name],['Süre',formatTime(bounds.last-bounds.first)],
    ['Nesne',String(packet.objects)],['Olay',String((packet.events||[]).length)],
    ['Kaynak',packet.recording||'Kayıt dizini']];
  const session=packet.manifest;
  // Manifest yoksa kayıt kendini bildirmiyor: uydurma yerine bunu yazıyoruz.
  if(!session)return rows.concat([['Oturum bilgisi','manifest.json yok; kaydı yerleşik BVRGym logger’ı yazmış olabilir']]);
  const snapshots=session.snapshots,span=bounds.last-bounds.first;
  return rows.concat([
    ['Senaryo',session.agent_count!=null?session.agent_count+' ajan'+(session.duration_s!=null?' · '+session.duration_s+' s hedef süre':''):null],
    ['Enlem referansı',session.latitude_reference],
    ['İrtifa referansı',session.altitude_reference],
    ['Birim dönüşümü',session.conversions],
    ['Fizik adımı',session.physics_dt_s?decimal(session.physics_dt_s)+' s · '+rate(1/session.physics_dt_s)+' Hz':null],
    ['Komut adımı',session.aircraft_sim_time_step!=null&&session.aircraft_control_time_step!=null&&session.physics_dt_s
      ?'Sim '+session.aircraft_sim_time_step+' × Control '+session.aircraft_control_time_step+' → '
        +decimal(session.aircraft_sim_time_step*session.aircraft_control_time_step*session.physics_dt_s)+' s':null],
    ['Snapshot',snapshots!=null?snapshots+' kayıt'+(span>0?' · '+rate(snapshots/span)+' Hz':''):null],
    ['Oluşturulma',session.created_at],
    ['Koordinat notu',session.coordinate_note],
  ]);
}
function columnTable(columns){
  const details=document.createElement('details');details.className='session-columns';
  const summary=document.createElement('summary');summary.textContent='Sütun kaynakları ('+Object.keys(columns).length+')';
  const table=document.createElement('table');
  const thead=document.createElement('thead'),head=document.createElement('tr');
  for(const label of ['Sütun','Kaynak','Birim']){const th=document.createElement('th');th.textContent=label;head.append(th);}
  thead.append(head);
  const tbody=document.createElement('tbody');
  for(const [column,info] of Object.entries(columns)){
    const row=document.createElement('tr');
    for(const value of [column,info.source,info.unit]){const td=document.createElement('td');td.textContent=value??'—';row.append(td);}
    tbody.append(row);
  }
  table.append(thead,tbody);
  details.append(summary,table);return details;
}
el('record-info').onclick=event=>{
  const packet=buffer.packet,bounds=buffer.bounds();
  if(!bounds){event.preventDefault();recordingMenu.open();return;}
  el('record-details').replaceChildren();
  for(const [label,value] of sessionRows(packet,bounds)){
    const dt=document.createElement('dt'),dd=document.createElement('dd');
    dt.textContent=label;dd.textContent=value??'—';dd.classList.toggle('absent',value==null);
    el('record-details').append(dt,dd);
  }
  el('session-columns')?.remove();
  if(packet.manifest?.columns){const table=columnTable(packet.manifest.columns);table.id='session-columns';el('record-details').after(table);}
};
el('close-info').onclick=()=>el('record-info-options').open=false;

function render(timestamp){
  const canPlay=!connectionError&&timestamp-lastReceive<6000&&buffer.complete&&buffer.packet.phase==='ready'&&!paused&&!scrubbing;
  const liveTime=operatorPanel.follow(timestamp/1000);   // operatör kontrolü: canlı izlemede gösterim zamanı; değilse null
  if(liveTime!==null){viewTime=liveTime;paused=operatorPanel.simPaused();replayClock.seek(viewTime,timestamp/1000);}
  else if(buffer.complete)viewTime=replayClock.tick(buffer,timestamp/1000,canPlay);
  const bounds=buffer.bounds();if(canPlay&&liveTime===null&&bounds&&viewTime>=bounds.last)paused=true;
  renderList();scene.analysis=analysis();const entities=buffer.complete?renderEntities():[];
  scene.draw(entities,buffer,viewTime??0,selected);ruler.draw(entities,buffer,viewTime??0);
  if(!webglError&&preferences.mode==='3d'){const north=scene.controls.target.clone().set(0,0,-1).applyQuaternion(scene.camera.quaternion.clone().invert());el('north-arrow').style.transform=`rotate(${Math.atan2(north.x,north.y)*180/Math.PI}deg)`;}
  else el('north-arrow').style.transform='none';
  if(timestamp-lastLabels>150){labels();lastLabels=timestamp;}
  requestAnimationFrame(render);
}
poll();requestAnimationFrame(render);
export {scene,buffer};
