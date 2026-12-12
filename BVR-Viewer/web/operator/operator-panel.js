// Operatör kontrolü (protokol v2.2): canlı kayıtta red'e manevra ve atış emri; sim'i duraklatma ve hız.
// app.js'teki "operatör kontrolü" yorumlu satırlar bu sınıfı çağırır. Kayıt canlı değilse panel görünmez, hepsi etkisizdir.
import {ReplayClock} from '../stream.js';
import {munitionState} from '../units.js';

const MANEUVERS=[['hold','Hold'],['commit','Commit'],['out','Out'],['crank','Crank'],['beam','Beam'],['notch','Notch'],['drag','Drag'],['recommit','Recommit']];
const PURSUIT_MODES=[['pure','Pure'],['lag','Lag'],['lead','Lead'],['collision','Collision']];
const THROTTLES=[[null,'Oto','Gazı manevra belirler'],[.1,'Rölanti','%10'],[.45,'Seyir','%45'],[.5,'Askeri','%50: art yakıcısız en yüksek'],[1,'AB','%100: tam art yakıcı']];   // seviyeler: C++ throttle:: (flight_command.hpp)
const SPEEDS=[.5,1,2,4,10,20];   // sim'in kabul ettiği aralık: 0,5–20× (live_control.py)
// Canlı gösterim en yeni ölçümün gerisinden akar, çünkü veri parça parça gelir: gecikme = (1,5 × geliş aralığı + 0,1 s) × hız.
// Geliş aralığı ölçülür (sunucu kaydı her yoklamada baştan okur; uzun kayıtta aralık büyür).
const ARRIVAL_START_S=.25,ARRIVAL_SMOOTHING=.2;
const CATCH_UP=.5,SNAP_FACTOR=4;   // takip hız düzeltmesi sınırı; bu kadar gecikme payından fazla kopunca atlanır
const NAMES=Object.fromEntries([...MANEUVERS,['pursuit','Pursuit'],['flank','Flank'],['offset','Offset'],['fly_heading','Fly heading']]);

const make=(tag,props={},...children)=>{const node=Object.assign(document.createElement(tag),props);node.append(...children);return node;};
const numberInput=(value,min,max,label)=>make('input',{type:'number',value,min,max,step:1,title:label,ariaLabel:label});
const select=(options,label)=>make('select',{title:label,ariaLabel:label},...options.map(([value,text])=>make('option',{value},text)));

export class OperatorPanel{
  constructor({container,toolbar,buffer,formatTime}){
    this.buffer=buffer;this.formatTime=formatTime;this.live=null;this.following=true;this.clock=new ReplayClock();
    this.message='';this.messageIsError=false;this.lastFireRequest=null;
    this.arrival=ARRIVAL_START_S;this.arrivalLast=null;this.arrivalWall=null;   // verinin geliş aralığı, s (follow)
    this.pauseButton=make('button',{className:'operator-pause',title:'Sim\'i duraklat / devam ettir · Space'});
    this.pauseButton.onclick=()=>this.togglePause();
    this.speedButtons=SPEEDS.map(rate=>{const button=make('button',{title:'Sim hızı'},rate.toLocaleString('tr-TR')+'×');button.onclick=()=>this.send({type:'speed',value:rate});return button;});
    this.throttleButtons=THROTTLES.map(([value,text,title])=>{const button=make('button',{title},text);button.onclick=()=>this.send({type:'throttle',value});return button;});
    this.throttleNow=make('span',{className:'operator-throttle-now'});
    this.liveButton=make('button',{className:'operator-live',title:'Gösterimi sim\'in şu anına getir'},'Canlıya dön');
    this.liveButton.onclick=()=>{this.following=true;this.render(null);};
    this.state=make('span',{className:'operator-state'});
    this.order=make('strong');this.decision=make('span',{className:'operator-decision'});
    this.maneuverButtons=Object.fromEntries(MANEUVERS.map(([name,text])=>{const button=make('button',{},text);button.onclick=()=>this.order_({maneuver:name});return [name,button];}));
    this.pursuitMode=select(PURSUIT_MODES,'Pursuit modu');
    this.flankAngle=numberInput(40,-180,180,'Flank açısı, derece: + sağ, − sol');
    this.offsetAngle=numberInput(40,0,180,'Offset açısı, derece');
    this.offsetSide=select([['left','Sol'],['right','Sağ']],'Offset tarafı');
    this.heading=numberInput(0,0,360,'Yön, derece');
    const applied=(name,read)=>{const button=make('button',{},NAMES[name]);button.onclick=()=>{const params=read();if(params)this.order_({maneuver:name,...params});};this.maneuverButtons[name]=button;return button;};
    const angle=(input,min,max)=>{
      const value=Number(input.value),isValid=(Number.isFinite(value)&&value>=min&&value<=max);
      if(!isValid){this.show(`Açı ${min}..${max} derece olmalı`,true);this.render(null);}
      return isValid?value:null;
    };
    this.fireButton=make('button',{className:'operator-fire',title:'Red\'in düşmanına bir füze'},'Ateş');
    this.fireButton.onclick=()=>{this.lastFireRequest=performance.now();this.send({type:'fire'});};
    this.fireCrankButton=make('button',{className:'operator-fire',title:'Bir füze at, ardından crank'},'Ateş & Crank');
    this.fireCrankButton.onclick=()=>this.fireAndCrank();
    this.ammo=make('span',{className:'operator-ammo'});this.wez=make('span',{className:'operator-wez'});
    this.note=make('p',{className:'operator-note',role:'status'});
    this.title=make('h2',{},'Operatör');
    this.collapse=make('button',{className:'operator-collapse',title:'Paneli küçült',ariaLabel:'Paneli küçült',ariaExpanded:'true'},'−');
    this.collapse.onclick=()=>{const collapsed=this.element.classList.toggle('collapsed');this.collapse.textContent=collapsed?'+':'−';this.collapse.ariaExpanded=String(!collapsed);};
    const section=(title,...children)=>make('div',{className:'operator-section'},make('h3',{},title),...children);
    const param=(button,...controls)=>[button,make('div',{className:'operator-param-controls'},...controls)];
    this.element=make('section',{id:'operator-panel',className:'operator-panel',hidden:true,ariaLabel:'Operatör kontrolü'},
      make('header',{},make('div',{className:'operator-heading'},this.title,this.state,
        make('small',{className:'operator-current'},'Emir: ',this.order,this.decision)),this.collapse),
      section('Sim',
        make('div',{className:'operator-sim'},this.pauseButton,this.liveButton),
        make('div',{className:'operator-speeds',role:'group',ariaLabel:'Sim hızı'},...this.speedButtons)),
      section('Manevra',make('div',{className:'operator-grid'},...Object.values(this.maneuverButtons))),
      section('Parametreli',make('div',{className:'operator-params'},
        ...param(applied('pursuit',()=>({mode:this.pursuitMode.value})),this.pursuitMode),
        ...param(applied('flank',()=>{const value=angle(this.flankAngle,-180,180);return value===null?null:{angle_deg:value};}),this.flankAngle,make('small',{},'° · + sağ, − sol')),
        ...param(applied('offset',()=>{const value=angle(this.offsetAngle,0,180);return value===null?null:{angle_deg:value,side:this.offsetSide.value};}),this.offsetAngle,make('small',{},'°'),this.offsetSide),
        ...param(applied('fly_heading',()=>{const value=angle(this.heading,0,360);return value===null?null:{heading_deg:value};}),this.heading,make('small',{},'°')))),
      section('Gaz',this.throttleNow,make('div',{className:'operator-speeds operator-throttles',role:'group',ariaLabel:'Gaz'},...this.throttleButtons)),
      section('Atış',
        make('div',{className:'operator-weapon'},this.ammo,this.wez),
        make('div',{className:'operator-fire-row'},this.fireButton,this.fireCrankButton)),
      this.note);
    container.append(this.element);
    // Üst çubuk: oynatma / kontrol kipi (sunucu tutar; viewer.py --mode ile de açılır).
    this.mode='playback';this.endNotice='';
    this.modeButtons=Object.fromEntries([['playback','Oynatma','Kayıt oynatma: kayıtları aç ve izle'],['control','Kontrol','Çalışan sim\'e bağlan, red\'i yönet']].map(([mode,text,title])=>{
      const button=make('button',{title},text);button.onclick=()=>this.setMode(mode);return [mode,button];}));
    toolbar.prepend(make('div',{className:'mode-switch',role:'group',ariaLabel:'Kip'},...Object.values(this.modeButtons)));
    this.paintMode();
  }
  paintMode(){for(const [mode,button] of Object.entries(this.modeButtons))button.setAttribute('aria-pressed',String(mode===this.mode));}
  async setMode(mode){
    this.mode=mode;this.paintMode();
    try{
      const response=await fetch('/api/mode',{method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify({mode})});
      if(!response.ok)this.show('Kip değiştirilemedi',true);
    }catch(error){this.show('Görüntüleyiciye ulaşılamadı: '+error.message,true);}
  }
  // Sahne notu (app.js labels): kontrol kipinde sim beklenirken ya da canlı koşu erken bittiyse.
  notice(){
    const waiting=(this.mode==='control'&&!this.live)?'Kontrol kipi: sim bekleniyor. Workspace içinde: python packages/bvr-sim/simulator/main.py --live · projects/otopilot-cpp/main.exe --operator red':'';
    return [this.endNotice,waiting].filter(Boolean).join(' · ');
  }
  isLive(){return Boolean(this.live);}
  isFollowing(){return Boolean(this.live)&&this.following;}
  simPaused(){return Boolean(this.live?.paused);}
  // Her poll paketiyle: live alanı yoksa kayıt canlı değildir. Canlı kayıt bu pakette bittiyse true.
  update(packet){
    const previous=this.live;this.live=packet.live||null;this.element.hidden=!this.live;
    if(packet.mode&&packet.mode!==this.mode){this.mode=packet.mode;this.paintMode();}
    if(!this.live)this.following=true;
    if(this.live&&!previous){this.heading.value=Math.round(this.operatorSample()?.heading_deg??0);this.endNotice='';}
    const hasEnded=(Boolean(previous)&&!this.live);
    // Süre dolmadan biten koşu: sim ya da C++ kapandı (ör. C++ hatası). Ayrıntı terminal çıktısındadır.
    const duration=packet.manifest?.duration_s;this.duration=duration;
    const isStillControl=(packet.mode==='control');   // oynatmaya geçmek de canlıyı kapatır; o bir bitiş değildir
    if(hasEnded&&isStillControl&&Number.isFinite(duration)&&previous.time_s<duration-2*Math.max(1,previous.speed||1))   // son yoklama sonun biraz gerisinde kalabilir
      this.endNotice=`Canlı koşu ${this.formatTime(previous.time_s)}'de beklenmedik şekilde bitti: C++ ya da sim kapandı, terminal çıktısına bak.`;
    return hasEnded;
  }
  // Canlı izlemede gösterim zamanı; izlenmiyorsa null (app.js kendi saatini kullanır).
  follow(now){
    const bounds=this.buffer.bounds();
    let time=null;
    if(bounds&&bounds.last!==this.arrivalLast){
      if(this.arrivalWall!=null&&!this.live?.paused)this.arrival+=ARRIVAL_SMOOTHING*(Math.min(3,now-this.arrivalWall)-this.arrival);
      this.arrivalLast=bounds.last;this.arrivalWall=now;
    }
    if(this.isFollowing()&&bounds){
      const speed=this.live.speed||1,delay=(1.5*this.arrival+.1)*speed,target=Math.max(bounds.first,bounds.last-delay);
      // Geri sıçrama yok: gösterim hedefin gerisindeyse biraz hızlı, önündeyse biraz yavaş akar (en çok ±%50).
      const lead=Number.isFinite(this.clock.time)?(target-this.clock.time)/delay:0;
      this.clock.speed=speed*(1+Math.max(-CATCH_UP,Math.min(CATCH_UP,lead)));
      time=this.clock.tick(this.buffer,now,!this.live.paused);
      if(this.live.paused&&time<bounds.last-1e-6){time=bounds.last;this.clock.seek(time,now);}
      else if(!this.live.paused&&Math.abs(time-target)>SNAP_FACTOR*delay){time=target;this.clock.seek(time,now);}   // çok koptuysa (sekme arka planda kaldı vb.)
    }
    return time;
  }
  // Zaman çubuğunun sonu: canlıda senaryo süresi (veri geldikçe uç kaymaz, imleç geri oynamaz); değilse kaydın sonu.
  timelineEnd(bounds){
    const end=(this.live&&Number.isFinite(this.duration))?Math.max(bounds.last,this.duration):bounds.last;
    return end;
  }
  stopFollow(){if(this.live)this.following=false;}
  togglePause(){if(this.live)this.send({type:this.live.paused?'resume':'pause'});}
  order_(params){return this.send({type:'order',...params});}
  // Sim emri kabul ettiyse true.
  async send(request){
    let isAccepted=false;
    try{
      const response=await fetch('/api/control',{method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify(request)});
      const reply=await response.json();
      if(reply.status&&this.live)this.live={...this.live,...reply.status};
      isAccepted=(response.ok&&Boolean(reply.ok));
      this.show(isAccepted?'':reply.error||'Sim emri kabul etmedi',!isAccepted);
    }catch(error){this.show('Sim\'e ulaşılamadı: '+error.message,true);}
    this.render(null);
    return isAccepted;
  }
  // Ateş & Crank: atış kabul edilince hemen crank emri (sim duraklatılmışsa ikisi aynı tick'te uygulanır).
  async fireAndCrank(){
    this.lastFireRequest=performance.now();
    const isFired=await this.send({type:'fire'});
    if(isFired)await this.order_({maneuver:'crank'});
  }
  show(text,isError){this.message=text;this.messageIsError=isError;}
  operatorTrack(){
    const key=this.live?.operator;
    return [...this.buffer.tracks.values()].find(track=>track.samples[0]?.kind==='aircraft'&&(track.samples[0].agent_key===key||track.samples[0].id===key));
  }
  operatorSample(){const samples=this.operatorTrack()?.samples;return samples?.at(-1)??null;}
  // labels() ile ~150 ms'de bir.
  render(){if(this.live)this.renderLive();}
  renderLive(){
    const live=this.live,latest=this.operatorSample(),calc=latest?.calc;
    this.title.textContent='Operatör · '+(latest?.name?latest.name+' ('+live.operator+')':live.operator);
    this.state.textContent=(live.paused?'Sim duraklatıldı':'Sim '+live.speed.toLocaleString('tr-TR')+'×')+' · '+this.formatTime(live.time_s)+(this.following?' · canlı':' · geçmişe bakılıyor');
    this.state.classList.toggle('paused',live.paused);
    this.pauseButton.textContent=live.paused?'▶ Devam':'⏸ Duraklat';
    for(const [index,button] of this.speedButtons.entries())button.setAttribute('aria-pressed',String(SPEEDS[index]===live.speed));
    this.liveButton.hidden=this.following;
    const throttle=live.throttle_norm??null;
    for(const [index,button] of this.throttleButtons.entries())button.setAttribute('aria-pressed',String(THROTTLES[index][0]===throttle));
    this.throttleNow.textContent=Number.isFinite(latest?.throttle_norm)?`Uçakta %${Math.round(latest.throttle_norm*100)}`+(throttle===null?' · manevra belirliyor':' · elle'):'';
    const order=live.order||{maneuver:'hold'};
    const detail=order.maneuver==='flank'?` ${order.angle_deg}°`:order.maneuver==='offset'?` ${order.angle_deg}° ${order.side==='right'?'sağ':'sol'}`
      :order.maneuver==='fly_heading'?` ${order.heading_deg}°`:order.maneuver==='pursuit'?' '+order.mode:'';
    this.order.textContent=(NAMES[order.maneuver]||order.maneuver)+detail;
    this.decision.textContent=calc?.decision?' · C++: '+calc.decision.replace(/^OPERATÖR · /,''):'';
    for(const [name,button] of Object.entries(this.maneuverButtons))button.setAttribute('aria-pressed',String(name===order.maneuver));
    // Kalan füze: kayıttaki envanterden, sim'in şu anına göre.
    const track=this.operatorTrack(),inventory=track?this.buffer.packet.inventory?.[track.samples[0].id]??[]:[];
    const ready=inventory.filter(munition=>munitionState(munition,live.time_s)==='carried').length;
    this.ammo.textContent=inventory.length?`Füze ${ready}/${inventory.length}`:'';
    this.fireButton.disabled=this.fireCrankButton.disabled=(inventory.length>0&&ready===0);
    const inWez=calc?.enemy_in_my_wez??calc?.in_wez;
    this.wez.textContent=inWez==null?'':inWez?'WEZ içinde':'WEZ dışı';this.wez.classList.toggle('outside',inWez===false);
    // C++'tan gelen uyarılar: red FSM'de mi, son atış reddedildi mi.
    let note=this.message,isError=this.messageIsError;
    if(!note&&calc&&calc.state!=='OPERATOR'){note='C++ red\'i FSM ile uçuruyor: main.exe --operator red ile başlat.';isError=true;}
    const rejected=(this.buffer.packet.events||[]).filter(event=>event.type==='launch_rejected'&&event.agent===live.operator).at(-1);
    if(!note&&rejected&&this.lastFireRequest)note='Son atış reddedildi: '+(rejected.reason||'');
    this.note.textContent=note;this.note.classList.toggle('error',isError);this.note.hidden=!note;
  }
}
