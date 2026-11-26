# İsimli dönüş değişkeni önerileri

Kural: anlamı/birimi ilk bakışta belli olmayan hesaplanmış bir ifade döndürülüyorsa, birim ekli açıklayıcı bir yerel değişkene atanıp o değişken döndürülür (`_nm`, `_kt`, `_s`, `_deg`, `_ft`). Tek dönüş (sonda `return`) düzeni korunur.
Sahip uygun gördüklerini `[x]` ile işaretler; yalnız işaretlenenler uygulanır.

## calculations/engagement.cpp

- [x] ✅ uygulandı **R-1** `calculations/engagement.cpp:80` — `a_pole_nm` — füze pitbull olduğunda iki uçak arası mesafe
  Şu an:
  ```cpp
  return range_nm - travel_distance_nm(own.picture.closure_kt, *flight_time_s) - POLE_MARGIN_NM;
  ```
  Öneri:
  ```cpp
  const double distance_diff_at_pitbull_nm = range_nm - travel_distance_nm(own.picture.closure_kt, *flight_time_s) - POLE_MARGIN_NM;
  return distance_diff_at_pitbull_nm;
  ```

- [x] ✅ uygulandı **R-2** `calculations/engagement.cpp:95` — `f_pole_nm` — füze hedefe vardığında iki uçak arası mesafe
  Şu an:
  ```cpp
  return range_nm - travel_distance_nm(own.picture.closure_kt, *flight_time_s) - POLE_MARGIN_NM;
  ```
  Öneri:
  ```cpp
  const double distance_diff_at_impact_nm = range_nm - travel_distance_nm(own.picture.closure_kt, *flight_time_s) - POLE_MARGIN_NM;
  return distance_diff_at_impact_nm;
  ```

- [x] ✅ uygulandı **R-3** `calculations/engagement.cpp:122` — `tr_nm` — en kısa atış menzili (TR)
  Şu an:
  ```cpp
  return dor_nm + POLE_MARGIN_NM + travel_distance_nm(closure_kt, *flight_time_s) + 0.5;
  ```
  Öneri:
  ```cpp
  const double shortest_launch_range_nm = dor_nm + POLE_MARGIN_NM + travel_distance_nm(closure_kt, *flight_time_s) + 0.5;
  return shortest_launch_range_nm;
  ```

- [x] ✅ uygulandı **R-4** `calculations/engagement.cpp:150` — `msr_nm` — MSR menzili (yerel `mar_nm` + pay + yaklaşma + 0,5)
  Şu an:
  ```cpp
  return mar_nm + POLE_MARGIN_NM + travel_distance_nm(closure_kt, *flight_time_s) + 0.5;
  ```
  Öneri:
  ```cpp
  const double min_shot_range_nm = mar_nm + POLE_MARGIN_NM + travel_distance_nm(closure_kt, *flight_time_s) + 0.5;
  return min_shot_range_nm;
  ```

- [x] ✅ uygulandı **R-5** `calculations/engagement.cpp:246` — `r_cold_nm` — kaçış hızı/irtifaya göre soğuk (kuyruk) menzil
  Şu an:
  ```cpp
  const double exponent = fit.a + fit.b * x + fit.c * y + fit.d * x * y;
  ...
  return fit.safety * std::exp(exponent);
  ```
  Öneri:
  ```cpp
  const double max_reach_while_fleeing_nm = fit.safety * std::exp(exponent);
  return max_reach_while_fleeing_nm;
  ```

- [x] ✅ uygulandı **R-6** `calculations/engagement.cpp:266` — `nez_nm(own, enemy, ata_deg)` — kaçamama bölgesi yarıçapı
  Şu an:
  ```cpp
  const double lost_while_turning_nm = travel_distance_nm(out.escape_kt, out.turn.time_s);
  return r_cold_nm(own, enemy) + out.approach_nm + lost_while_turning_nm;
  ```
  Öneri:
  ```cpp
  const double no_escape_range_nm = r_cold_nm(own, enemy) + out.approach_nm + lost_while_turning_nm;
  return no_escape_range_nm;
  ```

- [x] ✅ uygulandı **R-7** `calculations/engagement.cpp:295` — `mar_nm(own, enemy, ata_deg)` — minimum abort menzili
  Şu an:
  ```cpp
  const double blast_radius_nm = feet_to_nmile(enemy.profile.main_weapon.blast_radius_ft);
  return worst_case_nm + blast_radius_nm + own.profile.out_offset_nm;
  ```
  Öneri:
  ```cpp
  const double minimum_abort_range_nm = worst_case_nm + blast_radius_nm + own.profile.out_offset_nm;
  return minimum_abort_range_nm;
  ```

- [x] ✅ uygulandı **R-8** `calculations/engagement.cpp:314` — `mrr_nm` — minimum recommit menzili
  Şu an:
  ```cpp
  const double enemy_approach_nm = travel_distance_nm(enemy.kinematics.tas_kt, recommit_turn_s(own));

  return planned_mar_nm + enemy_approach_nm + 0.5;
  ```
  Öneri:
  ```cpp
  const double minimum_recommit_range_nm = planned_mar_nm + enemy_approach_nm + 0.5;
  return minimum_recommit_range_nm;
  ```

- [x] ✅ uygulandı **R-9** `calculations/engagement.cpp:324` — `dr_nm` — karar menzili (DR)
  Şu an:
  ```cpp
  const double enemy_approach_nm = travel_distance_nm(enemy.kinematics.tas_kt, own.profile.dr_notch_time_s);
  return stern_wez_nm + enemy_approach_nm + 0.5;
  ```
  Öneri:
  ```cpp
  const double decision_range_nm = stern_wez_nm + enemy_approach_nm + 0.5;
  return decision_range_nm;
  ```

- [x] ✅ uygulandı **R-10** `calculations/engagement.cpp:338` — `dor_nm(own, enemy, ata_deg)` — MAR + recommit dönüşünde düşmanın yaklaşması + pay
  Şu an:
  ```cpp
  const double enemy_approach_nm = travel_distance_nm(enemy.kinematics.tas_kt, recommit_turn_s(own));
  return engagement::mar_nm(own, enemy, ata_deg) + enemy_approach_nm + 0.5;
  ```
  Öneri:
  ```cpp
  const double out_decision_range_nm = engagement::mar_nm(own, enemy, ata_deg) + enemy_approach_nm + 0.5;
  return out_decision_range_nm;
  ```

- [x] ✅ uygulandı **R-11** `calculations/engagement.cpp:352` — `recommit_turn_s` — recommit dönüş süresi
  Şu an:
  ```cpp
  const double radius_m = turn::radius_m(speed_kt, own.profile.out_g);
  return turn::time_s(180 - own.profile.recommit_fire_ata_deg, radius_m, speed_kt);
  ```
  Öneri:
  ```cpp
  const double recommit_turn_time_s = turn::time_s(180 - own.profile.recommit_fire_ata_deg, radius_m, speed_kt);
  return recommit_turn_time_s;
  ```

- [x] ✅ uygulandı **R-12** `calculations/engagement.cpp:359` — `notch_turn_s` — 90° notch dönüş süresi
  Şu an:
  ```cpp
  const double radius_m = turn::radius_m(speed_kt, own.profile.out_g);
  return turn::time_s(90, radius_m, speed_kt);
  ```
  Öneri:
  ```cpp
  const double notch_turn_time_s = turn::time_s(90, radius_m, speed_kt);
  return notch_turn_time_s;
  ```

## calculations/geometry.cpp

- [x] ✅ uygulandı **R-13** `calculations/geometry.cpp:83` — `lateral_speed_kt` — hızın LOS'a dik (yanal) bileşeni
  Şu an:
  ```cpp
  const double bearing_rad = bearing_deg * DEG_TO_RAD;
  return velocity_ned_kt.east * std::cos(bearing_rad) - velocity_ned_kt.north * std::sin(bearing_rad);
  ```
  Öneri:
  ```cpp
  const double speed_right_of_los_kt = velocity_ned_kt.east * std::cos(bearing_rad) - velocity_ned_kt.north * std::sin(bearing_rad);
  return speed_right_of_los_kt;
  ```

- [x] ✅ uygulandı **R-14** `calculations/geometry.cpp:90` — `range_2d_nm` — yatay mesafe
  Şu an:
  ```cpp
  const Ned los = los_nm(own, other);
  return std::sqrt(los.north * los.north + los.east * los.east);
  ```
  Öneri:
  ```cpp
  const double horizontal_range_nm = std::sqrt(los.north * los.north + los.east * los.east);
  return horizontal_range_nm;
  ```

- [x] ✅ uygulandı **R-15** `calculations/geometry.cpp:97` — `range_3d_nm` — 3B (eğik) mesafe
  Şu an:
  ```cpp
  const Ned los = los_nm(own, other);
  return std::sqrt(los.north * los.north + los.east * los.east + los.down * los.down);
  ```
  Öneri:
  ```cpp
  const double slant_range_nm = std::sqrt(los.north * los.north + los.east * los.east + los.down * los.down);
  return slant_range_nm;
  ```

- [x] ✅ uygulandı **R-16** `calculations/geometry.cpp:105` — `bearing_deg` — kuzeyden saat yönünde LOS yönü
  Şu an:
  ```cpp
  const Ned los = los_nm(own, other);
  return std::atan2(los.east, los.north) * RAD_TO_DEG;
  ```
  Öneri:
  ```cpp
  const double bearing_to_other_deg = std::atan2(los.east, los.north) * RAD_TO_DEG;
  return bearing_to_other_deg;
  ```

- [x] ✅ uygulandı **R-17** `calculations/geometry.cpp:112` — `ata_deg` — burnuma göre hedef açısı
  Şu an:
  ```cpp
  return wrap_180(bearing_deg(own, other) - own.heading_deg);
  ```
  Öneri:
  ```cpp
  const double other_angle_off_my_nose_deg = wrap_180(bearing_deg(own, other) - own.heading_deg);
  return other_angle_off_my_nose_deg;
  ```

- [x] ✅ uygulandı **R-18** `calculations/geometry.cpp:119` — `ta_deg` — düşmanın burnuna göre benim açım (TA)
  Şu an:
  ```cpp
  const double other_to_own_bearing_deg = bearing_deg(other, own);
  return wrap_180(other_to_own_bearing_deg - other.heading_deg);
  ```
  Öneri:
  ```cpp
  const double my_angle_off_other_nose_deg = wrap_180(other_to_own_bearing_deg - other.heading_deg);
  return my_angle_off_other_nose_deg;
  ```

- [x] ✅ uygulandı **R-19** `calculations/geometry.cpp:156` — `closure_kt` — iki hızın LOS üzerindeki farkı (kapanma hızı)
  Şu an:
  ```cpp
  const Ned unit = los_unit(own, other);
  return dot(own.velocity_ned_kt, unit) - dot(other.velocity_ned_kt, unit);
  ```
  Öneri:
  ```cpp
  const double closure_between_us_kt = dot(own.velocity_ned_kt, unit) - dot(other.velocity_ned_kt, unit);
  return closure_between_us_kt;
  ```

- [x] ✅ uygulandı **R-20** `calculations/geometry.cpp:162` — `other_closure_kt` — düşmanın bana yaklaşma hızı bileşeni
  Şu an:
  ```cpp
  const Ned unit = los_unit(own, other);
  return -dot(other.velocity_ned_kt, unit);   // other LOS'un tersine gidiyorsa bana geliyor: +
  ```
  Öneri:
  ```cpp
  const double other_speed_toward_me_kt = -dot(other.velocity_ned_kt, unit);   // other LOS'un tersine gidiyorsa bana geliyor: +
  return other_speed_toward_me_kt;
  ```

## calculations/missile_geometry.cpp

- [x] ✅ uygulandı **R-21** `calculations/missile_geometry.cpp:26` — `speed_at_time_kt` — t anındaki füze hızı
  Şu an:
  ```cpp
  return missile_profile.start_speed_kt + missile_profile.slowing_accel_kt_s * t_s;
  ```
  Öneri:
  ```cpp
  const double missile_speed_kt = missile_profile.start_speed_kt + missile_profile.slowing_accel_kt_s * t_s;
  return missile_speed_kt;
  ```

## calculations/turn.cpp

- [x] ✅ uygulandı **R-22** `calculations/turn.cpp:18` — `radius_m` — dönüş yarıçapı
  Şu an:
  ```cpp
  const double turning_accel_mps2 = GRAVITY_MPS2 * std::sqrt(n * n - 1.0);
  return speed_mps * speed_mps / turning_accel_mps2;
  ```
  Öneri:
  ```cpp
  const double turn_radius_m = speed_mps * speed_mps / turning_accel_mps2;
  return turn_radius_m;
  ```

- [x] ✅ uygulandı **R-23** `calculations/turn.cpp:37` — `time_s` — yay boyunca dönüş süresi
  Şu an:
  ```cpp
  const double arc_length_m = turn_size_rad * radius_m;
  return arc_length_m / knot_to_mps(speed_kt);
  ```
  Öneri:
  ```cpp
  const double turn_duration_s = arc_length_m / knot_to_mps(speed_kt);
  return turn_duration_s;
  ```

## common/formulas.hpp

- [x] ✅ uygulandı **R-24** `common/formulas.hpp:18` — `accel_travel_distance_nm` — sabit ivmeyle alınan yol (constexpr; yerel const C++14+ ile geçerli)
  Şu an:
  ```cpp
  {
      return (start_kt * time_s + 0.5 * accel_kt_s * time_s * time_s) / SECONDS_PER_HOUR;
  ```
  Öneri:
  ```cpp
  {
      const double distance_covered_nm = (start_kt * time_s + 0.5 * accel_kt_s * time_s * time_s) / SECONDS_PER_HOUR;
      return distance_covered_nm;
  ```

## control/maneuvers/drag.cpp

- [x] ✅ uygulandı **R-25** `control/maneuvers/drag.cpp:14` — `escape_bearing_deg` — kaçılan tehdidin yönü (füze yoksa düşman uçak)
  Şu an:
  ```cpp
  const Missile* threat = own.picture.threat;
  return threat ? geometry::bearing_deg(own.kinematics, threat->kinematics) : own.picture.bearing_deg;
  ```
  Öneri:
  ```cpp
  const double threat_bearing_deg = (threat != nullptr) ? geometry::bearing_deg(own.kinematics, threat->kinematics) : own.picture.bearing_deg;
  return threat_bearing_deg;
  ```

- [x] ✅ uygulandı **R-26** `control/maneuvers/drag.cpp:20` — `escape_ata_deg` — kaçılan tehdidin burnuma göre açısı
  Şu an:
  ```cpp
  const Missile* threat = own.picture.threat;
  return threat ? geometry::ata_deg(own.kinematics, threat->kinematics) : own.picture.ata_deg;
  ```
  Öneri:
  ```cpp
  const double threat_ata_deg = (threat != nullptr) ? geometry::ata_deg(own.kinematics, threat->kinematics) : own.picture.ata_deg;
  return threat_ata_deg;
  ```

## control/maneuvers/notch.cpp

- [x] ✅ uygulandı **R-27** `control/maneuvers/notch.cpp:14` — `escape_bearing_deg` — drag.cpp ile aynı (R-25 ile birlikte düşünülmeli)
  Şu an:
  ```cpp
  return threat ? geometry::bearing_deg(own.kinematics, threat->kinematics) : own.picture.bearing_deg;
  ```
  Öneri:
  ```cpp
  const double threat_bearing_deg = (threat != nullptr) ? geometry::bearing_deg(own.kinematics, threat->kinematics) : own.picture.bearing_deg;
  return threat_bearing_deg;
  ```

- [x] ✅ uygulandı **R-28** `control/maneuvers/notch.cpp:20` — `escape_ata_deg` — drag.cpp ile aynı (R-26 ile birlikte düşünülmeli)
  Şu an:
  ```cpp
  return threat ? geometry::ata_deg(own.kinematics, threat->kinematics) : own.picture.ata_deg;
  ```
  Öneri:
  ```cpp
  const double threat_ata_deg = (threat != nullptr) ? geometry::ata_deg(own.kinematics, threat->kinematics) : own.picture.ata_deg;
  return threat_ata_deg;
  ```

## Boolean dönüşler (anlamı açık olsa da değişkene alınır)

Bu maddeler K2'deki parantez kuralını da karşılar.

- [x] ✅ uygulandı **R-29** `calculations/engagement.cpp:128` — `engagement::in_tr` — menzil TR içinde mi

  Şu an:
  ```cpp
  return range_nm <= tr_nm(own, enemy);
  ```

  Öneri:
  ```cpp
  const bool is_within_tr = (range_nm <= tr_nm(own, enemy));
  return is_within_tr;
  ```

- [x] ✅ uygulandı **R-30** `calculations/engagement.cpp:156` — `engagement::in_msr` — menzil MSR içinde mi

  Şu an:
  ```cpp
  return range_nm <= msr_nm(own, enemy);
  ```

  Öneri:
  ```cpp
  const bool is_within_msr = (range_nm <= msr_nm(own, enemy));
  return is_within_msr;
  ```

- [x] ✅ uygulandı **R-31** `calculations/engagement.cpp:165` — `engagement::in_nez` — menzil NEZ içinde mi

  Şu an:
  ```cpp
  return range_nm > min_nm && range_nm <= nez_nm(enemy, own);
  ```

  Öneri:
  ```cpp
  const bool is_within_nez = (range_nm > min_nm && range_nm <= nez_nm(enemy, own));
  return is_within_nez;
  ```

- [x] ✅ uygulandı **R-32** `calculations/engagement.cpp:301` — `engagement::in_mar` — menzil MAR içinde mi

  Şu an:
  ```cpp
  return range_nm <= mar_nm(own, enemy);
  ```

  Öneri:
  ```cpp
  const bool is_within_mar = (range_nm <= mar_nm(own, enemy));
  return is_within_mar;
  ```

- [x] ✅ uygulandı **R-33** `calculations/engagement.cpp:344` — `engagement::in_dor` — menzil DOR içinde mi

  Şu an:
  ```cpp
  return range_nm <= dor_nm(own, enemy);
  ```

  Öneri:
  ```cpp
  const bool is_within_dor = (range_nm <= dor_nm(own, enemy));
  return is_within_dor;
  ```

- [x] ✅ uygulandı **R-34** `control/conditions.cpp:58` — `condition::enemy_in_my_tr_plus` — düşman TR + pay içinde mi

  Şu an:
  ```cpp
  return own.weapons.tr_nm && own.picture.range_3d_nm <= *own.weapons.tr_nm + extra_nm;
  ```

  Öneri:
  ```cpp
  const bool is_enemy_within_tr_plus = (own.weapons.tr_nm && own.picture.range_3d_nm <= *own.weapons.tr_nm + extra_nm);
  return is_enemy_within_tr_plus;
  ```

- [x] ✅ uygulandı **R-35** `control/conditions.cpp:68` — `condition::enemy_in_my_r_cold` — düşman R_cold içinde mi

  Şu an:
  ```cpp
  return own.picture.range_3d_nm <= own.weapons.r_cold_nm;
  ```

  Öneri:
  ```cpp
  const bool is_enemy_within_r_cold = (own.picture.range_3d_nm <= own.weapons.r_cold_nm);
  return is_enemy_within_r_cold;
  ```

- [x] ✅ uygulandı **R-36** `control/conditions.cpp:73` — `condition::beyond_mrr` — MRR dışında mıyım

  Şu an:
  ```cpp
  return own.picture.range_3d_nm >= own.picture.mrr_nm;
  ```

  Öneri:
  ```cpp
  const bool is_beyond_mrr = (own.picture.range_3d_nm >= own.picture.mrr_nm);
  return is_beyond_mrr;
  ```

- [x] ✅ uygulandı **R-37** `control/conditions.cpp:88` — `condition::enemy_cold` — düşman cold mu

  Şu an:
  ```cpp
  return enemy_aspect(own) == Aspect::Cold;
  ```

  Öneri:
  ```cpp
  const bool is_enemy_cold = (enemy_aspect(own) == Aspect::Cold);
  return is_enemy_cold;
  ```

- [x] ✅ uygulandı **R-38** `control/conditions.cpp:94` — `condition::enemy_hot` — düşman hot ya da flank mı

  Şu an:
  ```cpp
  return aspect == Aspect::Hot || aspect == Aspect::Flank;
  ```

  Öneri:
  ```cpp
  const bool is_enemy_hot = (aspect == Aspect::Hot || aspect == Aspect::Flank);
  return is_enemy_hot;
  ```

- [x] ✅ uygulandı **R-39** `control/conditions.cpp:99` — `condition::has_live_missile` — atış emrim bekliyor ya da aktif füzem var

  Şu an:
  ```cpp
  return own.weapons.launch_pending() || own.weapons.active_missile() != nullptr;
  ```

  Öneri:
  ```cpp
  const bool is_my_missile_live = (own.weapons.launch_pending() || own.weapons.active_missile() != nullptr);
  return is_my_missile_live;
  ```

- [x] ✅ uygulandı **R-40** `control/conditions.cpp:104` — `condition::out_of_missiles` — atılacak ve canlı füzem kalmadı

  Şu an:
  ```cpp
  return own.weapons.missiles_left() == 0 && !has_live_missile(own);
  ```

  Öneri:
  ```cpp
  const bool is_out_of_missiles = (own.weapons.missiles_left() == 0 && !has_live_missile(own));
  return is_out_of_missiles;
  ```

- [x] ✅ uygulandı **R-41** `control/conditions.cpp:109` — `condition::has_alive_threat` — bana gelen havada füze var

  Şu an:
  ```cpp
  return !own.picture.threats.empty();
  ```

  Öneri:
  ```cpp
  const bool is_any_threat_in_air = (!own.picture.threats.empty());
  return is_any_threat_in_air;
  ```

- [x] ✅ uygulandı **R-42** `control/conditions.cpp:114` — `condition::is_harmless_threat` — füze benden yavaş

  Şu an:
  ```cpp
  return (threat.kinematics.tas_kt < own.kinematics.tas_kt);
  ```

  Öneri:
  ```cpp
  const bool is_threat_slower_than_me = (threat.kinematics.tas_kt < own.kinematics.tas_kt);
  return is_threat_slower_than_me;
  ```

- [x] ✅ uygulandı **R-43** `control/conditions.cpp:119` — `condition::is_dangerous_threat` — güdümlü ve zararsız değil

  Şu an:
  ```cpp
  return (threat.target.is_guided && !is_harmless_threat(own, threat));
  ```

  Öneri:
  ```cpp
  const bool is_threat_dangerous = (threat.target.is_guided && !is_harmless_threat(own, threat));
  return is_threat_dangerous;
  ```

- [x] ✅ uygulandı **R-44** `control/conditions.cpp:125` — `condition::has_active_threat` — listede tehlikeli füze var

  Şu an:
  ```cpp
  return std::any_of(threats.begin(), threats.end(), [&own](const Missile* threat) { return is_dangerous_threat(own, *threat); });
  ```

  Öneri:
  ```cpp
  const bool is_any_threat_dangerous = std::any_of(threats.begin(), threats.end(),
                                                   [&own](const Missile* threat) { return is_dangerous_threat(own, *threat); });
  return is_any_threat_dangerous;
  ```

- [x] ✅ uygulandı **R-45** `control/conditions.cpp:132` — `condition::supporting` — atış bekliyor ya da füzem pitbull değil

  Şu an:
  ```cpp
  return own.weapons.launch_pending() || (missile != nullptr && !missile->target.is_pitbull);
  ```

  Öneri:
  ```cpp
  const bool is_supporting = (own.weapons.launch_pending() || (missile != nullptr && !missile->target.is_pitbull));
  return is_supporting;
  ```

- [x] ✅ uygulandı **R-46** `control/maneuvers/crank.cpp:56` — `Crank::in_radar_sight` — düşman radar konisinde mi

  Şu an:
  ```cpp
  return std::abs(own.picture.ata_deg) < own.profile.radar_gimbal_deg;
  ```

  Öneri:
  ```cpp
  const bool is_enemy_in_gimbal = (std::abs(own.picture.ata_deg) < own.profile.radar_gimbal_deg);
  return is_enemy_in_gimbal;
  ```

- [x] ✅ uygulandı **R-47** `control/maneuvers/maneuver.hpp:34` — `Maneuver::is_satisfied` — manevra koşulu şu an sağlanıyor mu

  Şu an:
  ```cpp
  return status(own) == ManeuverStatus::Satisfied;
  ```

  Öneri:
  ```cpp
  const bool is_condition_met = (status(own) == ManeuverStatus::Satisfied);
  return is_condition_met;
  ```

## Önerilmeyenler

Sadece ileten sarmalayıcı / tek çağrı:
- calculations/engagement.cpp:178, 258, 280, 332
- calculations/missile_geometry.cpp:12, 17, 31, 41, 58, 72
- control/conditions.cpp:78, 83
- control/sim.cpp:25
- io/connection.cpp:169

Tek satırlık yardımcı / anlamı ismi açık:
- common/formulas.hpp:13, 14 (`travel_distance_nm`, `travel_time_s`)
- common/ned.hpp:15 (`dot`)
- calculations/turn.cpp:24 (`angle_deg`), 29 (`average_speed_kt`)
- calculations/missile_geometry.cpp:98 (`catch_margin_nm` zaten `margin_nm` döndürür)

Zaten isimli değişken / üye / `*this` / enum / literal döndürenler:
- model/flight_command.hpp (tüm `return *this;` ve getter'lar), model/phase.hpp, control/fsm/otopilot_state.hpp:41
- calculations/geometry.cpp:148 (`heading_deg`), calculations/threats.cpp, model/weapons.cpp, io/state_reader.cpp:21, 32, model/profiles/*.hpp:44, 72
- io/messages.cpp:11 (`value.dump() + "\n"`, biçimlendirme)

## Özet

| Dosya | Adet |
|---|---|
| calculations/engagement.cpp | 12 |
| calculations/geometry.cpp | 8 |
| calculations/missile_geometry.cpp | 1 |
| calculations/turn.cpp | 2 |
| common/formulas.hpp | 1 |
| control/maneuvers/drag.cpp | 2 |
| control/maneuvers/notch.cpp | 2 |
| calculations/engagement.cpp (boolean) | 5 |
| control/conditions.cpp (boolean) | 12 |
| control/maneuvers/crank.cpp (boolean) | 1 |
| control/maneuvers/maneuver.hpp (boolean) | 1 |
| **Toplam** | **47** |
