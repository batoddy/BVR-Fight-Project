// Kontrolcü kanalları (kayıt spesifikasyonu v1): sunucu paketindeki channels {uçak id: [kanal]}.
// Paneller ve haritadaki geometri neyi göstereceğini buradan öğrenir; anahtar adına değil kanal türüne bakar.
// Görünüm seçimi (hangi kanal gizli) tarayıcıda anahtar adıyla saklanır: aynı ad her uçakta ve her kayıtta aynı seçimle gelir.
const HIDDEN_STORAGE_KEY='bvr-gizli-kanallar';
const METERS_PER_UNIT={NM:1852,nm:1852,km:1000,m:1,ft:0.3048};
let declared={};
let hidden=new Set(readHidden());

function readHidden(){
  let keys=[];
  try{keys=JSON.parse(localStorage.getItem(HIDDEN_STORAGE_KEY)||'[]');}catch{keys=[];}
  return Array.isArray(keys)?keys:[];
}
function saveHidden(){try{localStorage.setItem(HIDDEN_STORAGE_KEY,JSON.stringify([...hidden]));}catch{}}

export function setChannels(channels){declared=channels||{};}
export function declaredChannels(){return declared;}
export function channelsOf(agentKey){return declared[agentKey]||[];}
export function isVisible(key){return !hidden.has(key);}
export function setVisible(key,isShown){if(isShown){hidden.delete(key);}else{hidden.add(key);}saveHidden();}
export function hasChannel(agentKey,key){return channelsOf(agentKey).some(channel=>channel.key===key);}
export function toMeters(value,unit){
  const scale=METERS_PER_UNIT[unit]??1;
  return Number.isFinite(value)?value*scale:null;
}

// Haritadaki halkalar: görünür ring kanalları, yarıçap metre. center 'self' (kanalın uçağı) ya da 'target' (hedefi).
export function ringsOf(agentKey,calc){
  const rings=[];
  for(const channel of channelsOf(agentKey)){
    const radiusM=(channel.type==='ring'&&calc)?toMeters(calc[channel.key],channel.unit):null;
    if(radiusM>0&&isVisible(channel.key))rings.push({channel,radiusM,center:channel.center==='target'?'target':'self'});
  }
  return rings;
}
// Haritadaki koni (radar gibi): ilk görünür cone kanalı; menzil ve yarım açı bildirilen iki kanaldan.
export function coneOf(agentKey,calc){
  const channels=channelsOf(agentKey),cone=channels.find(channel=>channel.type==='cone'&&isVisible(channel.key));
  let result=null;
  if(cone&&calc){
    const rangeChannel=channels.find(channel=>channel.key===cone.range_key);
    const rangeM=toMeters(calc[cone.range_key],rangeChannel?.unit);
    const halfAngleDeg=calc[cone.half_angle_key];
    if(rangeM>0&&halfAngleDeg>0)result={channel:cone,rangeM,halfAngleDeg};
  }
  return result;
}

// Kanal değerinin metni (tür ve birimle). Değer yoksa '—'.
export function channelText(channel,calc){
  const value=calc?.[channel.key];
  let text='—';
  if(channel.type==='flag'&&value!=null){text=value?'Evet':'Hayır';}
  else if(channel.type==='percent'&&Number.isFinite(value)){text='%'+(value*100).toLocaleString('tr-TR',{maximumFractionDigits:1});}
  else if((channel.type==='number'||channel.type==='ring')&&Number.isFinite(value)){
    text=value.toLocaleString('tr-TR',{maximumFractionDigits:2})+(channel.unit?' '+channel.unit:'');
  }
  else if(channel.type==='json'&&value!=null){text=JSON.stringify(value);}
  else if(value!=null&&value!==''){text=String(value);}
  return text;
}
// distribution kanalının seçenekleri: [[seçenek, olasılık]] (CSV'de <key>.<seçenek> sütunları).
export function distributionOf(channel,calc){
  const items=(channel.options||[]).map(option=>[option,calc?.[channel.key+'.'+option]]);
  return items;
}
