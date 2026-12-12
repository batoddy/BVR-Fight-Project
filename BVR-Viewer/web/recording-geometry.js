// "Kayıttan geometri hesapla" ayarı: kayıtta C++ hesabı olmayan geometri alanlarını (ATA, bearing, range,
// aspect, closure) görüntüleyici kayıttaki konum, burun yönü ve hızdan hesaplar. Tanımlar C++ ile aynıdır
// (projects/otopilot-cpp/calculations/geometry.cpp): düz dünya yaklaşımı, ortalama enlemle doğu düzeltmesi, R = 6371 km.
// Kayıtta değeri olan alana dokunulmaz; hesaplanan alanların adı computedGeometryKeys'te döner.
const EARTH_RADIUS_M=6371000,DEG_TO_RAD=Math.PI/180,RAD_TO_DEG=180/Math.PI,SAME_POINT_M=1;
export const GEOMETRY_KEYS=['range_2d_m','range_3d_m','bearing_deg','ata_deg','aspect_deg','rate_of_closure_mps'];
const wrap180=angle=>((angle%360)+540)%360-180;

// own'dan other'a vektör, m: kuzey, doğu, aşağı (other benden alçaksa aşağı +).
function lineOfSight(own,other){
  const meanLatitudeRad=(own.latitude_deg+other.latitude_deg)/2*DEG_TO_RAD;
  const north=(other.latitude_deg-own.latitude_deg)*DEG_TO_RAD*EARTH_RADIUS_M;
  const east=(other.longitude_deg-own.longitude_deg)*DEG_TO_RAD*EARTH_RADIUS_M*Math.cos(meanLatitudeRad);
  const down=own.altitude_m-other.altitude_m;
  return {north,east,down};
}
// Kuzeyden saat yönünde, own'dan other'a yön.
const bearingDeg=(own,other)=>{const los=lineOfSight(own,other);return Math.atan2(los.east,los.north)*RAD_TO_DEG;};
const velocityNed=entity=>({north:entity.velocity_north_mps,east:entity.velocity_east_mps,down:-entity.velocity_up_mps});

// Kayıttaki iki örnekten geometri; hesaplanamayan alan null.
export function recordingGeometry(own,other){
  const los=lineOfSight(own,other);
  const range2dM=Math.hypot(los.north,los.east),range3dM=Math.hypot(los.north,los.east,los.down);
  const bearing=Math.atan2(los.east,los.north)*RAD_TO_DEG;
  const ownVelocity=velocityNed(own),otherVelocity=velocityNed(other);
  const isVelocityKnown=[ownVelocity,otherVelocity].every(velocity=>Object.values(velocity).every(Number.isFinite));
  // Closure: ben other'a doğru gittikçe ve other bana doğru geldikçe mesafe azalır (+ yaklaşıyoruz).
  const unit=range3dM<SAME_POINT_M?{north:0,east:0,down:0}:{north:los.north/range3dM,east:los.east/range3dM,down:los.down/range3dM};
  const along=velocity=>velocity.north*unit.north+velocity.east*unit.east+velocity.down*unit.down;
  const geometry={range_2d_m:range2dM,range_3d_m:range3dM,bearing_deg:bearing,
    ata_deg:Number.isFinite(own.heading_deg)?wrap180(bearing-own.heading_deg):null,
    aspect_deg:Number.isFinite(other.heading_deg)?wrap180(bearingDeg(other,own)-other.heading_deg):null,   // C++ TA: other'ın gözünden ATA
    rate_of_closure_mps:isVelocityKnown?along(ownVelocity)-along(otherVelocity):null};
  return geometry;
}

// Hedef: kayıttaki hedef (target_entity_id) varsa o; yoksa o anda kaydı süren en yakın karşı takım uçağı
// (takımlar belirsizse en yakın başka uçak).
function opponentOf(entity,candidates){
  const others=candidates.filter(other=>other.kind==='aircraft'&&other.id!==entity.id&&!other.measurement_ended);
  const enemies=others.filter(other=>other.team!==entity.team&&other.team!=='unknown'&&entity.team!=='unknown');
  const pool=enemies.length>0?enemies:others;
  const distance=other=>Math.hypot(other.east_m-entity.east_m,other.north_m-entity.north_m,other.altitude_m-entity.altitude_m);
  const nearest=pool.reduce((best,other)=>(best===null||distance(other)<distance(best))?other:best,null);
  return nearest;
}

// calc + kayıttan hesaplanan eksik geometri. Dönüş: {calc, computedGeometryKeys}; hesaplanacak bir şey yoksa calc aynen.
export function withRecordingGeometry(entity,calc,candidates){
  const target=calc?.target_entity_id?candidates.find(other=>other.id===calc.target_entity_id)??null:opponentOf(entity,candidates);
  const missingKeys=GEOMETRY_KEYS.filter(key=>!Number.isFinite(calc?.[key]));
  let result={calc,computedGeometryKeys:[]};
  if(entity.kind==='aircraft'&&target&&missingKeys.length>0){
    const geometry=recordingGeometry(entity,target);
    const computedGeometryKeys=missingKeys.filter(key=>Number.isFinite(geometry[key]));
    const filled=Object.fromEntries(computedGeometryKeys.map(key=>[key,geometry[key]]));
    result={calc:{...(calc??{}),...filled,target_entity_id:target.id},computedGeometryKeys};
  }
  return result;
}
