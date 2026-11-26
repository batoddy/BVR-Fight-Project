# Stil düzeltmeleri

Bu dosya `src/otopilot` altındaki .cpp/.hpp dosyalarında (build/, control/legacy/, tests/, third_party/ hariç) bulunan iki stil kuralı ihlalini ve önerilen düzeltmelerini listeler.

- **Kural 1 — ara return / break / continue yok:** bir fonksiyonda `return` yalnız son ifade olur; döngüden çıkan `break`, `continue`, `goto` kullanılmaz (switch case sonundaki `break` serbest). `throw` bu kuralın dışındadır. Davranış aynı kalır: sonuç yerel değişkene atanır, tek `return` en sonda olur.
- **Kural 2 — koşul ifadesi parantezi:** değişkene atanan ya da `return` edilen karşılaştırma (`==  !=  <  >  <=  >=`) ve mantıksal (`&&  ||  !`) ifadeler parantez içinde olur: `const bool done = (a == b);`, `return (x < y && z);`, `return (!x);`, `x = (a > b) ? c : d;`. `if`/`while` koşulları, tek değişken ya da çağrı (`return flag;`) kapsam dışıdır. `std::sort` gibi karşılaştırıcı lambdalarda da karşılaştırma parantezlenir.

Uygulama: yapılmasını istediğin maddeleri `[ ]` yerine `[x]` yaparak işaretle; yalnızca işaretli maddeler uygulanır. Kural 1 düzeltmesi bir Kural 2 satırını da kapsıyorsa o satır yalnız Kural 1 altında yer alır ve notunda belirtilir.

Genel not: Kural 1 önerilerindeki `!(a < b)` yerine `a >= b` dönüşümü yalnız NaN değerlerde farklı davranır; bu durumdaki maddelerin notunda yazar. Gövdesi boş taslak fonksiyonlarda (örn. `decide::recommit_or_leave`) return olmadığı için madde açılmadı.

## Kural 1 — ara return / break / continue

### calculations/engagement.cpp

- [ ] **K1-1** `calculations/engagement.cpp:70` — `engagement::a_pole_nm` — tek ara return (nullopt); sonuç değişkeni ile tek çıkış

  Şu an:
  ```cpp
  std::optional<double> engagement::a_pole_nm(const Aircraft& own, const Aircraft& enemy)
  {
      (void)enemy;   // menzil ve kapanma own.picture'da
      const double range_nm = own.picture.range_3d_nm;
      const double missile_path_nm = range_nm - own.profile.main_weapon.pitbull_range_nm;
      const std::optional<double> flight_time_s = missile_geometry::time_at_distance_s(own.profile.main_weapon, missile_path_nm);
      if (!flight_time_s)
      {
          return std::nullopt;   // füze o mesafeye erişemez
      }
      return range_nm - travel_distance_nm(own.picture.closure_kt, *flight_time_s) - POLE_MARGIN_NM;
  }
  ```

  Öneri:
  ```cpp
  std::optional<double> engagement::a_pole_nm(const Aircraft& own, const Aircraft& enemy)
  {
      (void)enemy;   // menzil ve kapanma own.picture'da
      const double range_nm = own.picture.range_3d_nm;
      const double missile_path_nm = range_nm - own.profile.main_weapon.pitbull_range_nm;
      const std::optional<double> flight_time_s = missile_geometry::time_at_distance_s(own.profile.main_weapon, missile_path_nm);

      std::optional<double> pole_nm = std::nullopt;   // füze o mesafeye erişemezse boş kalır
      if (flight_time_s)
      {
          pole_nm = range_nm - travel_distance_nm(own.picture.closure_kt, *flight_time_s) - POLE_MARGIN_NM;
      }
      return pole_nm;
  }
  ```

- [ ] **K1-2** `calculations/engagement.cpp:86` — `engagement::f_pole_nm` — tek ara return (nullopt); sonuç değişkeni ile tek çıkış

  Şu an:
  ```cpp
  std::optional<double> engagement::f_pole_nm(const Aircraft& own, const Aircraft& enemy) // 30.000 ft
  {
      (void)enemy;   // menzil ve kapanma own.picture'da
      const double range_nm = own.picture.range_3d_nm;
      const std::optional<double> flight_time_s = missile_geometry::time_at_distance_s(own.profile.main_weapon, range_nm);
      if (!flight_time_s)
      {
          return std::nullopt;   // füze o mesafeye erişemez
      }
      return range_nm - travel_distance_nm(own.picture.closure_kt, *flight_time_s) - POLE_MARGIN_NM;
  }
  ```

  Öneri:
  ```cpp
  std::optional<double> engagement::f_pole_nm(const Aircraft& own, const Aircraft& enemy) // 30.000 ft
  {
      (void)enemy;   // menzil ve kapanma own.picture'da
      const double range_nm = own.picture.range_3d_nm;
      const std::optional<double> flight_time_s = missile_geometry::time_at_distance_s(own.profile.main_weapon, range_nm);

      std::optional<double> pole_nm = std::nullopt;   // füze o mesafeye erişemezse boş kalır
      if (flight_time_s)
      {
          pole_nm = range_nm - travel_distance_nm(own.picture.closure_kt, *flight_time_s) - POLE_MARGIN_NM;
      }
      return pole_nm;
  }
  ```

- [ ] **K1-3** `calculations/engagement.cpp:103` — `engagement::tr_nm` — iki ara return (nullopt); ilk koşul sağlanmazsa accel_travel_time_s çağrılmamalı, bu yüzden iç içe if (yalnız gap_nm NaN ise `<` ile `>=` farklıdır, pratikte oluşmaz)

  Şu an:
  ```cpp
  std::optional<double> engagement::tr_nm(const Aircraft& own, const Aircraft& enemy)
  {
      const MissileProfile& missile = own.profile.main_weapon;
      const double crank_ata_deg = own.profile.radar_gimbal_deg - 5;   // pitbull anında crank'teyim: ATA'dan bağımsız
      const double closure_kt = own.picture.enemy_closure_kt + own.kinematics.tas_kt * std::cos(crank_ata_deg * DEG_TO_RAD);
      const double dor_nm = engagement::dor_nm(own, enemy, crank_ata_deg);

      const double gap_nm = dor_nm + POLE_MARGIN_NM - missile.pitbull_range_nm;
      if (gap_nm < 0.0)
      {
          return std::nullopt;   // DOR pitbull mesafesinden kısa: bu tanımla TR yok
      }

      const double relative_start_kt = missile.start_speed_kt - closure_kt;
      const std::optional<double> flight_time_s = accel_travel_time_s(gap_nm, relative_start_kt, missile.slowing_accel_kt_s);
      if (!flight_time_s)
      {
          return std::nullopt;   // füze bu kapanmayla pitbull'a erişemez
      }
      return dor_nm + POLE_MARGIN_NM + travel_distance_nm(closure_kt, *flight_time_s) + 0.5;
  }
  ```

  Öneri:
  ```cpp
  std::optional<double> engagement::tr_nm(const Aircraft& own, const Aircraft& enemy)
  {
      const MissileProfile& missile = own.profile.main_weapon;
      const double crank_ata_deg = own.profile.radar_gimbal_deg - 5;   // pitbull anında crank'teyim: ATA'dan bağımsız
      const double closure_kt = own.picture.enemy_closure_kt + own.kinematics.tas_kt * std::cos(crank_ata_deg * DEG_TO_RAD);
      const double dor_nm = engagement::dor_nm(own, enemy, crank_ata_deg);

      const double gap_nm = dor_nm + POLE_MARGIN_NM - missile.pitbull_range_nm;

      std::optional<double> tr_range_nm;   // DOR pitbull mesafesinden kısaysa veya füze pitbull'a erişemezse boş kalır
      if (gap_nm >= 0.0)
      {
          const double relative_start_kt = missile.start_speed_kt - closure_kt;
          const std::optional<double> flight_time_s = accel_travel_time_s(gap_nm, relative_start_kt, missile.slowing_accel_kt_s);
          if (flight_time_s)
          {
              tr_range_nm = dor_nm + POLE_MARGIN_NM + travel_distance_nm(closure_kt, *flight_time_s) + 0.5;
          }
      }
      return tr_range_nm;
  }
  ```

- [ ] **K1-4** `calculations/engagement.cpp:131` — `engagement::msr_nm` — iki ara return (nullopt); ilk koşul sağlanmazsa accel_travel_time_s çağrılmamalı, bu yüzden iç içe if (yalnız gap_nm NaN ise `<` ile `>=` farklıdır, pratikte oluşmaz)

  Şu an:
  ```cpp
  std::optional<double> engagement::msr_nm(const Aircraft& own, const Aircraft& enemy)
  {
      const MissileProfile& missile = own.profile.main_weapon;
      const double crank_ata_deg = own.profile.radar_gimbal_deg - 5;   // pitbull anında crank'teyim: ATA'dan bağımsız
      const double closure_kt = own.picture.enemy_closure_kt + own.kinematics.tas_kt * std::cos(crank_ata_deg * DEG_TO_RAD);
      const double mar_nm = engagement::mar_nm(own, enemy, crank_ata_deg);

      const double gap_nm = mar_nm + POLE_MARGIN_NM - missile.pitbull_range_nm;
      if (gap_nm < 0.0)
      {
          return std::nullopt;   // DOR pitbull mesafesinden kısa: bu tanımla TR yok
      }

      const double relative_start_kt = missile.start_speed_kt - closure_kt;
      const std::optional<double> flight_time_s = accel_travel_time_s(gap_nm, relative_start_kt, missile.slowing_accel_kt_s);
      if (!flight_time_s)
      {
          return std::nullopt;   // füze bu kapanmayla pitbull'a erişemez
      }
      return mar_nm + POLE_MARGIN_NM + travel_distance_nm(closure_kt, *flight_time_s) + 0.5;
  }
  ```

  Öneri:
  ```cpp
  std::optional<double> engagement::msr_nm(const Aircraft& own, const Aircraft& enemy)
  {
      const MissileProfile& missile = own.profile.main_weapon;
      const double crank_ata_deg = own.profile.radar_gimbal_deg - 5;   // pitbull anında crank'teyim: ATA'dan bağımsız
      const double closure_kt = own.picture.enemy_closure_kt + own.kinematics.tas_kt * std::cos(crank_ata_deg * DEG_TO_RAD);
      const double mar_nm = engagement::mar_nm(own, enemy, crank_ata_deg);

      const double gap_nm = mar_nm + POLE_MARGIN_NM - missile.pitbull_range_nm;

      std::optional<double> msr_range_nm;   // MAR pitbull mesafesinden kısaysa veya füze pitbull'a erişemezse boş kalır
      if (gap_nm >= 0.0)
      {
          const double relative_start_kt = missile.start_speed_kt - closure_kt;
          const std::optional<double> flight_time_s = accel_travel_time_s(gap_nm, relative_start_kt, missile.slowing_accel_kt_s);
          if (flight_time_s)
          {
              msr_range_nm = mar_nm + POLE_MARGIN_NM + travel_distance_nm(closure_kt, *flight_time_s) + 0.5;
          }
      }
      return msr_range_nm;
  }
  ```

### calculations/geometry.cpp

- [x] ✅ uygulandı **K1-5** `calculations/geometry.cpp:37` — `geometry::los_unit` — ara return (sıfır vektör); if/else ile tek çıkış

  Şu an:
  ```cpp
  Ned geometry::los_unit(const Kinematics& own, const Kinematics& other)
  {
      Ned los = los_nm(own, other);
      const double length = std::sqrt(los.north * los.north + los.east * los.east + los.down * los.down);

      if (length < meter_to_nmile(1.0))
      {
          return Ned{};   // aynı noktadalar: yön tanımsız, sıfır vektör
      }

      los.north /= length;
      los.east /= length;
      los.down /= length;
      return los;
  }
  ```

  Öneri:
  ```cpp
  Ned geometry::los_unit(const Kinematics& own, const Kinematics& other)
  {
      Ned los = los_nm(own, other);
      const double length = std::sqrt(los.north * los.north + los.east * los.east + los.down * los.down);

      if (length < meter_to_nmile(1.0))
      {
          los = Ned{};   // aynı noktadalar: yön tanımsız, sıfır vektör
      }
      else
      {
          los.north /= length;
          los.east /= length;
          los.down /= length;
      }
      return los;
  }
  ```

- [x] ✅ uygulandı **K1-6** `calculations/geometry.cpp:54` — `geometry::los_rate_deg_s` — ara return (0.0); else içindeki hesap yalnız aynı noktada değilken çalışır

  Şu an:
  ```cpp
  double geometry::los_rate_deg_s(const Kinematics& own, const Kinematics& other)
  {
      const double range_nm = range_2d_nm(own, other);
      if (range_nm < meter_to_nmile(1.0))
      {
          return 0.0;   // aynı noktadalar: yön tanımsız
      }

      const Ned los = los_nm(own, other);
      const double v_north_kt = other.velocity_ned_kt.north - own.velocity_ned_kt.north;
      const double v_east_kt = other.velocity_ned_kt.east - own.velocity_ned_kt.east;

      const double v_dik_kt = (los.north * v_east_kt - los.east * v_north_kt) / range_nm;
      return v_dik_kt / range_nm / SECONDS_PER_HOUR * RAD_TO_DEG;
  }
  ```

  Öneri:
  ```cpp
  double geometry::los_rate_deg_s(const Kinematics& own, const Kinematics& other)
  {
      const double range_nm = range_2d_nm(own, other);

      double rate_deg_s = 0.0;
      if (range_nm < meter_to_nmile(1.0))
      {
          rate_deg_s = 0.0;   // aynı noktadalar: yön tanımsız
      }
      else
      {
          const Ned los = los_nm(own, other);
          const double v_north_kt = other.velocity_ned_kt.north - own.velocity_ned_kt.north;
          const double v_east_kt = other.velocity_ned_kt.east - own.velocity_ned_kt.east;

          const double v_dik_kt = (los.north * v_east_kt - los.east * v_north_kt) / range_nm;
          rate_deg_s = v_dik_kt / range_nm / SECONDS_PER_HOUR * RAD_TO_DEG;
      }
      return rate_deg_s;
  }
  ```

- [x] ✅ uygulandı **K1-7** `calculations/geometry.cpp:115` — `geometry::flank_heading_deg` — ara return (own.heading_deg); if/else ile tek çıkış; throw olduğu gibi kalır

  Şu an:
  ```cpp
  double geometry::flank_heading_deg(const Kinematics& own, const Picture& picture, double target_ta_deg, double range_nm, double response_s)
  {
      if (!std::isfinite(response_s) || response_s <= 0.0)
      {
          throw std::invalid_argument("Flank tepki suresi pozitif ve sonlu olmalidir");
      }
      const double enemy_heading_deg = wrap_180(picture.bearing_deg + 180.0 - picture.ta_deg);
      const double target_bearing_rad = (enemy_heading_deg + target_ta_deg) * DEG_TO_RAD;
      const double target_north_nm = picture.los_nm.north + range_nm * std::cos(target_bearing_rad);
      const double target_east_nm = picture.los_nm.east + range_nm * std::sin(target_bearing_rad);
      const double correction_north_kt = target_north_nm / response_s * SECONDS_PER_HOUR;
      const double correction_east_kt = target_east_nm / response_s * SECONDS_PER_HOUR;
      const double desired_north_kt = picture.enemy_velocity_ned_kt.north + correction_north_kt;
      const double desired_east_kt = picture.enemy_velocity_ned_kt.east + correction_east_kt;

      if (std::abs(desired_north_kt) < MIN_GUIDANCE_SPEED_KT && std::abs(desired_east_kt) < MIN_GUIDANCE_SPEED_KT)
      {
          return own.heading_deg;
      }
      return std::atan2(desired_east_kt, desired_north_kt) * RAD_TO_DEG;
  }
  ```

  Öneri:
  ```cpp
  double geometry::flank_heading_deg(const Kinematics& own, const Picture& picture, double target_ta_deg, double range_nm, double response_s)
  {
      if (!std::isfinite(response_s) || response_s <= 0.0)
      {
          throw std::invalid_argument("Flank tepki suresi pozitif ve sonlu olmalidir");
      }
      const double enemy_heading_deg = wrap_180(picture.bearing_deg + 180.0 - picture.ta_deg);
      const double target_bearing_rad = (enemy_heading_deg + target_ta_deg) * DEG_TO_RAD;
      const double target_north_nm = picture.los_nm.north + range_nm * std::cos(target_bearing_rad);
      const double target_east_nm = picture.los_nm.east + range_nm * std::sin(target_bearing_rad);
      const double correction_north_kt = target_north_nm / response_s * SECONDS_PER_HOUR;
      const double correction_east_kt = target_east_nm / response_s * SECONDS_PER_HOUR;
      const double desired_north_kt = picture.enemy_velocity_ned_kt.north + correction_north_kt;
      const double desired_east_kt = picture.enemy_velocity_ned_kt.east + correction_east_kt;

      double heading_deg = 0.0;
      if (std::abs(desired_north_kt) < MIN_GUIDANCE_SPEED_KT && std::abs(desired_east_kt) < MIN_GUIDANCE_SPEED_KT)
      {
          heading_deg = own.heading_deg;
      }
      else
      {
          heading_deg = std::atan2(desired_east_kt, desired_north_kt) * RAD_TO_DEG;
      }
      return heading_deg;
  }
  ```

### calculations/missile_geometry.cpp

- [ ] **K1-8** `calculations/missile_geometry.cpp:34` — `missile_geometry::time_at_distance_s` — ara return (nullopt); sonuç değişkeni ile tek çıkış (yalnız distance_nm NaN ise `<` ile `>=` farklıdır, pratikte oluşmaz)

  Şu an:
  ```cpp
  std::optional<double> missile_geometry::time_at_distance_s(const MissileProfile& missile_profile, double distance_nm)
  {
      if (distance_nm < 0.0)
      {
          return std::nullopt;   // negatif yol: füze zaten geçmiş
      }

      return accel_travel_time_s(distance_nm, missile_profile.start_speed_kt, missile_profile.slowing_accel_kt_s);   // hız sıfıra inmeden erişemezse yok
  }
  ```

  Öneri:
  ```cpp
  std::optional<double> missile_geometry::time_at_distance_s(const MissileProfile& missile_profile, double distance_nm)
  {
      std::optional<double> flight_time_s;   // negatif yol: füze zaten geçmiş, boş kalır
      if (distance_nm >= 0.0)
      {
          flight_time_s = accel_travel_time_s(distance_nm, missile_profile.start_speed_kt, missile_profile.slowing_accel_kt_s);   // hız sıfıra inmeden erişemezse yok
      }
      return flight_time_s;
  }
  ```

- [ ] **K1-9** `calculations/missile_geometry.cpp:49` — `missile_geometry::catch_time_left_s` — ara return (0.0); if/else ile tek çıkış

  Şu an:
  ```cpp
  std::optional<double> missile_geometry::catch_time_left_s(const Missile& missile)
  {
      const double blast_radius_nm = feet_to_nmile(missile.profile.blast_radius_ft);
      const double gap_nm = missile.target.range_nm - blast_radius_nm;
      if (gap_nm <= 0.0)
      {
          return 0.0;   // hedef zaten patlama yarıçapının içinde
      }

      return accel_travel_time_s(gap_nm, missile.target.closure_kt, missile.profile.slowing_accel_kt_s);
  }
  ```

  Öneri:
  ```cpp
  std::optional<double> missile_geometry::catch_time_left_s(const Missile& missile)
  {
      const double blast_radius_nm = feet_to_nmile(missile.profile.blast_radius_ft);
      const double gap_nm = missile.target.range_nm - blast_radius_nm;

      std::optional<double> catch_time_s;
      if (gap_nm <= 0.0)
      {
          catch_time_s = 0.0;   // hedef zaten patlama yarıçapının içinde
      }
      else
      {
          catch_time_s = accel_travel_time_s(gap_nm, missile.target.closure_kt, missile.profile.slowing_accel_kt_s);
      }
      return catch_time_s;
  }
  ```

- [ ] **K1-10** `calculations/missile_geometry.cpp:64` — `missile_geometry::pitbull_time_left_s` — ara return (0.0); if/else ile tek çıkış

  Şu an:
  ```cpp
  std::optional<double> missile_geometry::pitbull_time_left_s(const Missile& missile)
  {
      const double gap_nm = missile.target.range_nm - missile.profile.pitbull_range_nm;
      if (missile.target.is_pitbull || gap_nm <= 0.0)
      {
          return 0.0;   // zaten pitbull
      }

      return accel_travel_time_s(gap_nm, missile.target.closure_kt, missile.profile.slowing_accel_kt_s);
  }
  ```

  Öneri:
  ```cpp
  std::optional<double> missile_geometry::pitbull_time_left_s(const Missile& missile)
  {
      const double gap_nm = missile.target.range_nm - missile.profile.pitbull_range_nm;

      std::optional<double> pitbull_time_s;
      if (missile.target.is_pitbull || gap_nm <= 0.0)
      {
          pitbull_time_s = 0.0;   // zaten pitbull
      }
      else
      {
          pitbull_time_s = accel_travel_time_s(gap_nm, missile.target.closure_kt, missile.profile.slowing_accel_kt_s);
      }
      return pitbull_time_s;
  }
  ```

- [x] ✅ uygulandı **K1-11** `calculations/missile_geometry.cpp:80` — `missile_geometry::catch_margin_nm` — ara return (-gap_nm); if/else ile tek çıkış

  Şu an:
  ```cpp
  double missile_geometry::catch_margin_nm(const Missile& missile)
  {
      const double blast_radius_nm = feet_to_nmile(missile.profile.blast_radius_ft);
      const double gap_nm = missile.target.range_nm - blast_radius_nm;
      const double closure_kt = missile.target.closure_kt;
      const double slowing_accel_kt_s = missile.profile.slowing_accel_kt_s;   // her zaman negatif
      if (closure_kt <= 0.0)
      {
          return -gap_nm;   // füze hedeften açılıyor: hiç yol alamaz
      }

      const double time_to_zero_closure_s = -closure_kt / slowing_accel_kt_s;
      const double reachable_nm = accel_travel_distance_nm(closure_kt, slowing_accel_kt_s, time_to_zero_closure_s);
      return reachable_nm - gap_nm;
  }
  ```

  Öneri:
  ```cpp
  double missile_geometry::catch_margin_nm(const Missile& missile)
  {
      const double blast_radius_nm = feet_to_nmile(missile.profile.blast_radius_ft);
      const double gap_nm = missile.target.range_nm - blast_radius_nm;
      const double closure_kt = missile.target.closure_kt;
      const double slowing_accel_kt_s = missile.profile.slowing_accel_kt_s;   // her zaman negatif

      double margin_nm = 0.0;
      if (closure_kt <= 0.0)
      {
          margin_nm = -gap_nm;   // füze hedeften açılıyor: hiç yol alamaz
      }
      else
      {
          const double time_to_zero_closure_s = -closure_kt / slowing_accel_kt_s;
          const double reachable_nm = accel_travel_distance_nm(closure_kt, slowing_accel_kt_s, time_to_zero_closure_s);
          margin_nm = reachable_nm - gap_nm;
      }
      return margin_nm;
  }
  ```

### calculations/threats.cpp

- [x] ✅ uygulandı **K1-12** `calculations/threats.cpp:103` — `danger_group (anonim namespace)` — üç return; sonuç değişkeni (varsayılan 1) ile if / else if zinciri

  Şu an:
  ```cpp

  ```

  Öneri:
  ```cpp
  int danger_group(const Missile& threat)   // 0: güdümlü ve yaklaşıyor, 1: güdümsüz ve yaklaşıyor, 2: uzaklaşıyor
  {
      int group = 1;
      if (threat.target.closure_kt <= 0.0)
      {
          group = 2;
      }
      else if (threat.target.is_guided)
      {
          group = 0;
      }
      return group;
  }
  ```

- [x] ✅ uygulandı **K1-13** `calculations/threats.cpp:135` — `threats::is_more_dangerous` — üç return; if / else if / else zinciri; süre hesapları yalnız son dalda yapılır (davranış aynı)

  Şu an:
  ```cpp

  ```

  Öneri:
  ```cpp
  bool threats::is_more_dangerous(const Missile& first, const Missile& second)
  {
      const int first_group = danger_group(first);
      const int second_group = danger_group(second);

      bool more_dangerous = false;
      if (first_group != second_group)
      {
          more_dangerous = (first_group < second_group);
      }
      else if (first_group == 2)
      {
          more_dangerous = (first.target.range_nm < second.target.range_nm);   // uzaklaşıyor: yakın olan önde
      }
      else
      {
          const double first_time_to_me_s = travel_time_s(first.target.range_nm, first.target.closure_kt);
          const double second_time_to_me_s = travel_time_s(second.target.range_nm, second.target.closure_kt);
          more_dangerous = (first_time_to_me_s < second_time_to_me_s);
      }
      return more_dangerous;
  }
  ```

### common/formulas.hpp

- [x] ✅ uygulandı **K1-14** `common/formulas.hpp:21` — `accel_travel_time_s` — iki ara return; sonuç değişkeni ile iç içe if (yalnız discriminant NaN ise `<` ile `>=` farklıdır, pratikte oluşmaz)

  Şu an:
  ```cpp
  inline std::optional<double> accel_travel_time_s(double distance_nm, double start_kt, double accel_kt_s)   // s; hız sıfıra inmeden erişilemezse yok
  {
      if (accel_kt_s == 0.0)
      {
          return travel_time_s(distance_nm, start_kt);   // ivme yok: sabit hız
      }

      const double distance_kt_s = distance_nm * SECONDS_PER_HOUR;
      const double discriminant = start_kt * start_kt + 2.0 * accel_kt_s * distance_kt_s;
      if (discriminant < 0.0)
      {
          return std::nullopt;                           // kök içi negatif: o yola erişilemez
      }
      return (-start_kt + std::sqrt(discriminant)) / accel_kt_s;
  }
  ```

  Öneri:
  ```cpp
  inline std::optional<double> accel_travel_time_s(double distance_nm, double start_kt, double accel_kt_s)   // s; hız sıfıra inmeden erişilemezse yok
  {
      std::optional<double> travel_time;   // kök içi negatifse o yola erişilemez, boş kalır
      if (accel_kt_s == 0.0)
      {
          travel_time = travel_time_s(distance_nm, start_kt);   // ivme yok: sabit hız
      }
      else
      {
          const double distance_kt_s = distance_nm * SECONDS_PER_HOUR;
          const double discriminant = start_kt * start_kt + 2.0 * accel_kt_s * distance_kt_s;
          if (discriminant >= 0.0)
          {
              travel_time = (-start_kt + std::sqrt(discriminant)) / accel_kt_s;
          }
      }
      return travel_time;
  }
  ```

### control/conditions.cpp

- [x] ✅ uygulandı **K1-15** `control/conditions.cpp:14` — `aspect_of (anonim namespace)` — dört return; sonuç değişkeni (varsayılan Cold) ile if / else if zinciri

  Şu an:
  ```cpp
      Aspect aspect_of(double angle_deg)   // açıyı (±180) sınıfa çevirir; yön değil büyüklük
      {
          const double size_deg = std::abs(angle_deg);

          if (size_deg <= HOT_MAX_DEG)
          {
              return Aspect::Hot;
          }
          if (size_deg <= FLANK_MAX_DEG)
          {
              return Aspect::Flank;
          }
          if (size_deg <= BEAM_MAX_DEG)
          {
              return Aspect::Beam;
          }
          return Aspect::Cold;
      }
  ```

  Öneri:
  ```cpp
  Aspect aspect_of(double angle_deg)   // açıyı (±180) sınıfa çevirir; yön değil büyüklük
  {
      const double size_deg = std::abs(angle_deg);

      Aspect aspect = Aspect::Cold;
      if (size_deg <= HOT_MAX_DEG)
      {
          aspect = Aspect::Hot;
      }
      else if (size_deg <= FLANK_MAX_DEG)
      {
          aspect = Aspect::Flank;
      }
      else if (size_deg <= BEAM_MAX_DEG)
      {
          aspect = Aspect::Beam;
      }
      return aspect;
  }
  ```

### control/fsm/decisions_fsm.cpp

- [x] ✅ uygulandı **K1-16** `control/fsm/decisions_fsm.cpp:15` — `is_pitbull_before_exit_range (anonim namespace)` — ara return (true); if/else ile tek çıkış, koşul aynen korunur

  Şu an:
  ```cpp
      bool is_pitbull_before_exit_range(const Aircraft& own, const Missile& my_missile, double exit_range_nm)   // füzem, ben exit_range_nm'ye varana kadar (LATE_PITBULL_MARGIN_S payıyla) pitbull olur mu
      {
          const std::optional<double> pitbull_time_left_s = my_missile.target.pitbull_time_left_s;
          const double closure_kt = own.picture.closure_kt;
          if (!pitbull_time_left_s || closure_kt <= 0.0)
          {
              return true;   // pitbull hesaplanamıyor ya da düşmana yaklaşmıyorum: geç kalıyor diyemem
          }

          const double distance_to_exit_range_nm = std::max(0.0, own.picture.range_3d_nm - exit_range_nm);   // mesafenin içindeysem 0
          const double time_to_exit_range_s = travel_time_s(distance_to_exit_range_nm, closure_kt);
          return (*pitbull_time_left_s <= time_to_exit_range_s + LATE_PITBULL_MARGIN_S);
      }
  ```

  Öneri:
  ```cpp
  bool is_pitbull_before_exit_range(const Aircraft& own, const Missile& my_missile, double exit_range_nm)   // füzem, ben exit_range_nm'ye varana kadar (LATE_PITBULL_MARGIN_S payıyla) pitbull olur mu
  {
      const std::optional<double> pitbull_time_left_s = my_missile.target.pitbull_time_left_s;
      const double closure_kt = own.picture.closure_kt;

      bool is_before_exit_range = true;
      if (!pitbull_time_left_s || closure_kt <= 0.0)
      {
          is_before_exit_range = true;   // pitbull hesaplanamıyor ya da düşmana yaklaşmıyorum: geç kalıyor diyemem
      }
      else
      {
          const double distance_to_exit_range_nm = std::max(0.0, own.picture.range_3d_nm - exit_range_nm);   // mesafenin içindeysem 0
          const double time_to_exit_range_s = travel_time_s(distance_to_exit_range_nm, closure_kt);
          is_before_exit_range = (*pitbull_time_left_s <= time_to_exit_range_s + LATE_PITBULL_MARGIN_S);
      }
      return is_before_exit_range;
  }
  ```

- [x] ✅ uygulandı **K1-17** `control/fsm/decisions_fsm.cpp:39` — `decide::next_after_my_missile` — `else` içinde return var; `!out_of_missiles` dalında return yok (taslak). Öneri tek return kullanır; füzem varken artık varsayılan Abort döner (eski hâlde dönüş değeri tanımsızdı, yani davranış değişimi yalnız bu taslak durumda)

  Şu an:
  ```cpp
  Decision<NextState> decide::next_after_my_missile(const Aircraft& own)
  {
      // TODO: füzem varken dal boş, return yok: 2. atış (Commit) / Out / …
      if(!condition::out_of_missiles(own))
      {
          void();
      }

      else
      {
          return {NextState::Abort , "Füze Kalmadı"};
      }
  }
  ```

  Öneri:
  ```cpp
  Decision<NextState> decide::next_after_my_missile(const Aircraft& own)
  {
      Decision<NextState> decision = {NextState::Abort, "Füze Kalmadı"};

      // TODO: füzem varken dal boş: 2. atış (Commit) / Out / …
      if (!condition::out_of_missiles(own))
      {
          void();
      }
      return decision;
  }
  ```

- [x] ✅ uygulandı **K1-18** `control/fsm/decisions_fsm.cpp:92` — `decide::when_to_stop_support` — sekiz return; if / else if zinciri, varsayılan son return. Dikkat: my_missile (active_missile() sorgusu) artık zincirden önce okunur; yan etkisiz sorgu olduğu için davranış aynı, null kontrolü sırası korunur

  Şu an:
  ```cpp
  Decision<SupportAction> decide::when_to_stop_support(const Aircraft& own)
  {
      if (condition::in_dor(own))
      {
          return {SupportAction::Out, "DOR'a ulaşıldı"};
      }
      if (own.weapons.launch_pending())
      {
          return {SupportAction::KeepSupporting, "füzem henüz uçmadı"};
      }

      const Missile* my_missile = own.weapons.active_missile(); //TODO:: bu aktif missile nın handle edilmesi lazım atılan füzenın takip edilmesi ve onun üzerinden işlem yapılması lazım havada 2 füze varken kafayı yiyebilir.

      if (my_missile == nullptr)
      {
          return {SupportAction::ReassessMidEngagement, "füzem bitti"};
      }
      if (my_missile->target.is_pitbull)
      {
          return {SupportAction::ReassessMidEngagement, "füzem pitbull"};
      }
      if (condition::enemy_cold(own))
      {
          return {SupportAction::ReassessEnemyCold, "düşman cold'a döndü"};
      }
      if (my_missile->target.catch_margin_nm < -CATCH_SHORTFALL_TOLERANCE_NM)
      {
          return {SupportAction::ReassessMidEngagement, "füzem düşmana yetişemiyor"};
      }
      if (!is_pitbull_before_exit_range(own, *my_missile, own.picture.dor_nm))
      {
          return {SupportAction::Out, "füzem DOR'dan önce pitbull olamıyor"};
      }
      return {SupportAction::KeepSupporting, "destek sürüyor"};
  }
  ```

  Öneri:
  ```cpp
  Decision<SupportAction> decide::when_to_stop_support(const Aircraft& own)
  {
      const Missile* my_missile = own.weapons.active_missile(); //TODO:: bu aktif missile nın handle edilmesi lazım atılan füzenın takip edilmesi ve onun üzerinden işlem yapılması lazım havada 2 füze varken kafayı yiyebilir.

      Decision<SupportAction> decision = {SupportAction::KeepSupporting, "destek sürüyor"};
      if (condition::in_dor(own))
      {
          decision = {SupportAction::Out, "DOR'a ulaşıldı"};
      }
      else if (own.weapons.launch_pending())
      {
          decision = {SupportAction::KeepSupporting, "füzem henüz uçmadı"};
      }
      else if (my_missile == nullptr)
      {
          decision = {SupportAction::ReassessMidEngagement, "füzem bitti"};
      }
      else if (my_missile->target.is_pitbull)
      {
          decision = {SupportAction::ReassessMidEngagement, "füzem pitbull"};
      }
      else if (condition::enemy_cold(own))
      {
          decision = {SupportAction::ReassessEnemyCold, "düşman cold'a döndü"};
      }
      else if (my_missile->target.catch_margin_nm < -CATCH_SHORTFALL_TOLERANCE_NM)
      {
          decision = {SupportAction::ReassessMidEngagement, "füzem düşmana yetişemiyor"};
      }
      else if (!is_pitbull_before_exit_range(own, *my_missile, own.picture.dor_nm))
      {
          decision = {SupportAction::Out, "füzem DOR'dan önce pitbull olamıyor"};
      }
      return decision;
  }
  ```

### control/fsm/otopilot_state.hpp

- [ ] **K1-19** `control/fsm/otopilot_state.hpp:327` — `state_name` — her case return; switch'te değişkene atanıp tek return, varsayılan "?"

  Şu an:
  ```cpp

  ```

  Öneri:
  ```cpp
  inline const char* state_name(OtopilotState state)   // kayıttaki ad
  {
      const char* name = "?";
      switch (state)
      {
      case OtopilotState::Commit: name = "COMMIT"; break;
      case OtopilotState::Support: name = "SUPPORT"; break;
      case OtopilotState::Support_w_Threat: name = "SUPPORT_W_THREAT"; break;
      case OtopilotState::Trade: name = "TRADE"; break;
      case OtopilotState::Defend: name = "DEFEND"; break;
      case OtopilotState::Out: name = "OUT"; break;
      case OtopilotState::Chase: name = "CHASE"; break;
      case OtopilotState::Recommit: name = "RECOMMIT"; break;
      case OtopilotState::ReassessMidEngagement: name = "REASSESS_MID_ENGAGEMENT"; break;
      case OtopilotState::ReassessAfterOut: name = "REASSESS_AFTER_OUT"; break;
      case OtopilotState::ReassessEnemyCold: name = "REASSESS_ENEMY_COLD"; break;
      case OtopilotState::Abort: name = "ABORT"; break;
      }
      return name;
  }
  ```

### control/maneuvers/beam.cpp

- [x] ✅ uygulandı **K1-20** `control/maneuvers/beam.cpp:31` — `Beam::status` — ara return; sonuç değişkeni ile tek çıkış

  Şu an:
  ```cpp
  ManeuverStatus Beam::status(const Aircraft& own) const
  {
      double target_ata_deg = -90.0;
      if (side_ == ManeuverSide::Left)
      {
          target_ata_deg = 90.0;
      }
      if (std::abs(wrap_180(target_ata_deg - own.picture.ata_deg)) <= ANGLE_TOLERANCE_DEG)
      {
          return ManeuverStatus::Satisfied;
      }
      return ManeuverStatus::Running;
  }
  ```

  Öneri:
  ```cpp
  ManeuverStatus Beam::status(const Aircraft& own) const
  {
      double target_ata_deg = -90.0;
      if (side_ == ManeuverSide::Left)
      {
          target_ata_deg = 90.0;
      }

      ManeuverStatus status = ManeuverStatus::Running;
      if (std::abs(wrap_180(target_ata_deg - own.picture.ata_deg)) <= ANGLE_TOLERANCE_DEG)
      {
          status = ManeuverStatus::Satisfied;
      }
      return status;
  }
  ```

### control/maneuvers/commit.cpp

- [x] ✅ uygulandı **K1-21** `control/maneuvers/commit.cpp:14` — `Commit::status` — ara return; sonuç değişkeni ile tek çıkış

  Şu an:
  ```cpp
  ManeuverStatus Commit::status(const Aircraft& own) const
  {
      if (std::abs(own.picture.ata_deg) <= ANGLE_TOLERANCE_DEG)
      {
          return ManeuverStatus::Satisfied;
      }
      return ManeuverStatus::Running;
  }
  ```

  Öneri:
  ```cpp
  ManeuverStatus Commit::status(const Aircraft& own) const
  {
      ManeuverStatus status = ManeuverStatus::Running;
      if (std::abs(own.picture.ata_deg) <= ANGLE_TOLERANCE_DEG)
      {
          status = ManeuverStatus::Satisfied;
      }
      return status;
  }
  ```

### control/maneuvers/crank.cpp

- [x] ✅ uygulandı **K1-22** `control/maneuvers/crank.cpp:9` — `crank_side_for (anonim namespace)` — ara return; sonuç değişkeni (varsayılan Right) ile if

  Şu an:
  ```cpp
      ManeuverSide crank_side_for(const Aircraft& own)
      {
          if (own.picture.ta_deg >= 0.0)
          {
              return ManeuverSide::Left;    // düşmanın burnunun sağındayım: sola dönerim
          }
          return ManeuverSide::Right;       // düşmanın burnunun solundayım: sağa dönerim
      }
  ```

  Öneri:
  ```cpp
  ManeuverSide crank_side_for(const Aircraft& own)
  {
      ManeuverSide side = ManeuverSide::Right;   // düşmanın burnunun solundayım: sağa dönerim
      if (own.picture.ta_deg >= 0.0)
      {
          side = ManeuverSide::Left;             // düşmanın burnunun sağındayım: sola dönerim
      }
      return side;
  }
  ```

- [x] ✅ uygulandı **K1-23** `control/maneuvers/crank.cpp:57` — `Crank::status` — ara return; sonuç değişkeni ile tek çıkış

  Şu an:
  ```cpp
  ManeuverStatus Crank::status(const Aircraft& own) const
  {
      double target_ata_deg = own.profile.radar_gimbal_deg - OFFSET_DEG;
      if (side_ == ManeuverSide::Right)
      {
          target_ata_deg = -target_ata_deg;
      }
      const double angle_error_deg = wrap_180(target_ata_deg - own.picture.ata_deg);
      if (in_radar_sight(own) && std::abs(angle_error_deg) <= ANGLE_TOLERANCE_DEG)
      {
          return ManeuverStatus::Satisfied;
      }
      return ManeuverStatus::Running;
  }
  ```

  Öneri:
  ```cpp
  ManeuverStatus Crank::status(const Aircraft& own) const
  {
      double target_ata_deg = own.profile.radar_gimbal_deg - OFFSET_DEG;
      if (side_ == ManeuverSide::Right)
      {
          target_ata_deg = -target_ata_deg;
      }
      const double angle_error_deg = wrap_180(target_ata_deg - own.picture.ata_deg);

      ManeuverStatus status = ManeuverStatus::Running;
      if (in_radar_sight(own) && std::abs(angle_error_deg) <= ANGLE_TOLERANCE_DEG)
      {
          status = ManeuverStatus::Satisfied;
      }
      return status;
  }
  ```

### control/maneuvers/drag.cpp

- [x] ✅ uygulandı **K1-24** `control/maneuvers/drag.cpp:33` — `Drag::status` — ara return; sonuç değişkeni ile tek çıkış

  Şu an:
  ```cpp
  ManeuverStatus Drag::status(const Aircraft& own) const
  {
      if (std::abs(escape_ata_deg(own)) >= 180.0 - ANGLE_TOLERANCE_DEG)   // tehdit 6 hizamda
      {
          return ManeuverStatus::Satisfied;
      }
      return ManeuverStatus::Running;
  }
  ```

  Öneri:
  ```cpp
  ManeuverStatus Drag::status(const Aircraft& own) const
  {
      ManeuverStatus status = ManeuverStatus::Running;
      if (std::abs(escape_ata_deg(own)) >= 180.0 - ANGLE_TOLERANCE_DEG)   // tehdit 6 hizamda
      {
          status = ManeuverStatus::Satisfied;
      }
      return status;
  }
  ```

### control/maneuvers/flank.cpp

- [x] ✅ uygulandı **K1-25** `control/maneuvers/flank.cpp:35` — `Flank::status` — ara return; sonuç değişkeni ile tek çıkış

  Şu an:
  ```cpp
  ManeuverStatus Flank::status(const Aircraft& own) const
  {
      const double angle_error_deg = wrap_180(target_ta_deg_ - own.picture.ta_deg);
      if (std::abs(angle_error_deg) <= tolerance_deg_)
      {
          return ManeuverStatus::Satisfied;
      }
      return ManeuverStatus::Running;
  }
  ```

  Öneri:
  ```cpp
  ManeuverStatus Flank::status(const Aircraft& own) const
  {
      const double angle_error_deg = wrap_180(target_ta_deg_ - own.picture.ta_deg);

      ManeuverStatus status = ManeuverStatus::Running;
      if (std::abs(angle_error_deg) <= tolerance_deg_)
      {
          status = ManeuverStatus::Satisfied;
      }
      return status;
  }
  ```

### control/maneuvers/fly_heading.cpp

- [x] ✅ uygulandı **K1-26** `control/maneuvers/fly_heading.cpp:27` — `FlyHeading::status` — ara return; sonuç değişkeni ile tek çıkış

  Şu an:
  ```cpp
  ManeuverStatus FlyHeading::status(const Aircraft& own) const
  {
      if (std::abs(wrap_180(heading_deg_ - own.kinematics.heading_deg)) <= ANGLE_TOLERANCE_DEG)
      {
          return ManeuverStatus::Satisfied;
      }
      return ManeuverStatus::Running;
  }
  ```

  Öneri:
  ```cpp
  ManeuverStatus FlyHeading::status(const Aircraft& own) const
  {
      ManeuverStatus status = ManeuverStatus::Running;
      if (std::abs(wrap_180(heading_deg_ - own.kinematics.heading_deg)) <= ANGLE_TOLERANCE_DEG)
      {
          status = ManeuverStatus::Satisfied;
      }
      return status;
  }
  ```

### control/maneuvers/hold.cpp

- [x] ✅ uygulandı **K1-27** `control/maneuvers/hold.cpp:28` — `Hold::status` — ara return; sonuç değişkeni ile tek çıkış

  Şu an:
  ```cpp
  ManeuverStatus Hold::status(const Aircraft& own) const
  {
      const double heading_error_deg = wrap_180(target_heading_deg_ - own.kinematics.heading_deg);
      const double altitude_error_ft = target_altitude_ft_ - own.kinematics.altitude_ft;
      if (has_target_ && std::abs(heading_error_deg) <= ANGLE_TOLERANCE_DEG
          && std::abs(altitude_error_ft) <= ALTITUDE_TOLERANCE_FT)
      {
          return ManeuverStatus::Satisfied;
      }
      return ManeuverStatus::Running;
  }
  ```

  Öneri:
  ```cpp
  ManeuverStatus Hold::status(const Aircraft& own) const
  {
      const double heading_error_deg = wrap_180(target_heading_deg_ - own.kinematics.heading_deg);
      const double altitude_error_ft = target_altitude_ft_ - own.kinematics.altitude_ft;

      ManeuverStatus status = ManeuverStatus::Running;
      if (has_target_ && std::abs(heading_error_deg) <= ANGLE_TOLERANCE_DEG
          && std::abs(altitude_error_ft) <= ALTITUDE_TOLERANCE_FT)
      {
          status = ManeuverStatus::Satisfied;
      }
      return status;
  }
  ```

### control/maneuvers/notch.cpp

- [x] ✅ uygulandı **K1-28** `control/maneuvers/notch.cpp:40` — `Notch::status` — ara return; sonuç değişkeni ile tek çıkış

  Şu an:
  ```cpp
  ManeuverStatus Notch::status(const Aircraft& own) const
  {
      if (std::abs(std::abs(escape_ata_deg(own)) - 90.0) <= ANGLE_TOLERANCE_DEG)   // tehdit 3 ya da 9 hizamda
      {
          return ManeuverStatus::Satisfied;
      }
      return ManeuverStatus::Running;
  }
  ```

  Öneri:
  ```cpp
  ManeuverStatus Notch::status(const Aircraft& own) const
  {
      ManeuverStatus status = ManeuverStatus::Running;
      if (std::abs(std::abs(escape_ata_deg(own)) - 90.0) <= ANGLE_TOLERANCE_DEG)   // tehdit 3 ya da 9 hizamda
      {
          status = ManeuverStatus::Satisfied;
      }
      return status;
  }
  ```

### control/maneuvers/offset.cpp

- [x] ✅ uygulandı **K1-29** `control/maneuvers/offset.cpp:33` — `Offset::status` — ara return; sonuç değişkeni ile tek çıkış

  Şu an:
  ```cpp
  ManeuverStatus Offset::status(const Aircraft& own) const
  {
      double target_ata_deg = -offset_deg_;
      if (side_ == ManeuverSide::Left)
      {
          target_ata_deg = offset_deg_;
      }
      if (std::abs(wrap_180(target_ata_deg - own.picture.ata_deg)) <= ANGLE_TOLERANCE_DEG)
      {
          return ManeuverStatus::Satisfied;
      }
      return ManeuverStatus::Running;
  }
  ```

  Öneri:
  ```cpp
  ManeuverStatus Offset::status(const Aircraft& own) const
  {
      double target_ata_deg = -offset_deg_;
      if (side_ == ManeuverSide::Left)
      {
          target_ata_deg = offset_deg_;
      }

      ManeuverStatus status = ManeuverStatus::Running;
      if (std::abs(wrap_180(target_ata_deg - own.picture.ata_deg)) <= ANGLE_TOLERANCE_DEG)
      {
          status = ManeuverStatus::Satisfied;
      }
      return status;
  }
  ```

### control/maneuvers/out.cpp

- [x] ✅ uygulandı **K1-30** `control/maneuvers/out.cpp:31` — `Out::status` — ara return; sonuç değişkeni ile tek çıkış

  Şu an:
  ```cpp
  ManeuverStatus Out::status(const Aircraft& own) const
  {
      const double enemy_angle_off_nose_deg = std::abs(own.picture.ata_deg);
      if (enemy_angle_off_nose_deg > DONE_ATA_DEG)   // düşman arkamda kaldı
      {
          return ManeuverStatus::Done;
      }
      return ManeuverStatus::Running;
  }
  ```

  Öneri:
  ```cpp
  ManeuverStatus Out::status(const Aircraft& own) const
  {
      const double enemy_angle_off_nose_deg = std::abs(own.picture.ata_deg);

      ManeuverStatus status = ManeuverStatus::Running;
      if (enemy_angle_off_nose_deg > DONE_ATA_DEG)   // düşman arkamda kaldı
      {
          status = ManeuverStatus::Done;
      }
      return status;
  }
  ```

### control/maneuvers/pursuit.cpp

- [x] ✅ uygulandı **K1-31** `control/maneuvers/pursuit.cpp:13` — `Pursuit::phase` — her case return + son return; switch'te değişkene atanıp tek return

  Şu an:
  ```cpp
  Phase Pursuit::phase() const
  {
      switch (mode_)
      {
      case PursuitMode::Pure: return Phase::PurePursuit;
      case PursuitMode::Lag:  return Phase::LagPursuit;
      case PursuitMode::Lead: return Phase::LeadPursuit;
      case PursuitMode::Collision: return Phase::Collision;
      }
      return Phase::PurePursuit;   // erişilmez; -Wswitch her mod için case ister
  }
  ```

  Öneri:
  ```cpp
  Phase Pursuit::phase() const
  {
      Phase phase = Phase::PurePursuit;   // erişilmez varsayılan; -Wswitch her mod için case ister
      switch (mode_)
      {
      case PursuitMode::Pure: phase = Phase::PurePursuit; break;
      case PursuitMode::Lag:  phase = Phase::LagPursuit; break;
      case PursuitMode::Lead: phase = Phase::LeadPursuit; break;
      case PursuitMode::Collision: phase = Phase::Collision; break;
      }
      return phase;
  }
  ```

- [x] ✅ uygulandı **K1-32** `control/maneuvers/pursuit.cpp:34` — `Pursuit::target_heading_deg` — Collision dalında ara return ve switch case'lerinde return; if/else + switch ile tek return. Collision dalı ile ahead_sign hesabı birbirinden ayrı kalır, davranış aynı (yerel değişken metot adıyla çakışmasın diye heading_deg)

  Şu an:
  ```cpp
  double Pursuit::target_heading_deg(const Aircraft& own) const
  {
      const double bearing_deg = own.picture.bearing_deg;
      if (mode_ == PursuitMode::Collision)
      {
          double base_heading_deg = own.kinematics.heading_deg;
          if (own.picture.closure_kt <= 0.0)
          {
              base_heading_deg = bearing_deg;   // kapanma yoksa önce hedefe yönel
          }
          return wrap_180(base_heading_deg + KP_S * own.picture.los_rate_deg_s);   // LOS sıfırlanınca mevcut kesişme yönünü koru
      }

      double ahead_sign = 0.0;   // LOS dönmüyorsa lag ve lead de doğrudan hedefe yönelir
      if (own.picture.los_rate_deg_s > 0.0)
      {
          ahead_sign = 1.0;
      }
      else if (own.picture.los_rate_deg_s < 0.0)
      {
          ahead_sign = -1.0;
      }

      switch (mode_)
      {
      case PursuitMode::Pure:
          return wrap_180(bearing_deg);
      case PursuitMode::Lag:
          return wrap_180(bearing_deg - ahead_sign * LAG_DEG);
      case PursuitMode::Lead:
          return wrap_180(bearing_deg + ahead_sign * LEAD_DEG);
      case PursuitMode::Collision:
          break;   // yukarıda döndü
      }
      return wrap_180(bearing_deg);
  }
  ```

  Öneri:
  ```cpp
  double Pursuit::target_heading_deg(const Aircraft& own) const
  {
      const double bearing_deg = own.picture.bearing_deg;

      double heading_deg = wrap_180(bearing_deg);
      if (mode_ == PursuitMode::Collision)
      {
          double base_heading_deg = own.kinematics.heading_deg;
          if (own.picture.closure_kt <= 0.0)
          {
              base_heading_deg = bearing_deg;   // kapanma yoksa önce hedefe yönel
          }
          heading_deg = wrap_180(base_heading_deg + KP_S * own.picture.los_rate_deg_s);   // LOS sıfırlanınca mevcut kesişme yönünü koru
      }
      else
      {
          double ahead_sign = 0.0;   // LOS dönmüyorsa lag ve lead de doğrudan hedefe yönelir
          if (own.picture.los_rate_deg_s > 0.0)
          {
              ahead_sign = 1.0;
          }
          else if (own.picture.los_rate_deg_s < 0.0)
          {
              ahead_sign = -1.0;
          }

          switch (mode_)
          {
          case PursuitMode::Pure:
              heading_deg = wrap_180(bearing_deg);
              break;
          case PursuitMode::Lag:
              heading_deg = wrap_180(bearing_deg - ahead_sign * LAG_DEG);
              break;
          case PursuitMode::Lead:
              heading_deg = wrap_180(bearing_deg + ahead_sign * LEAD_DEG);
              break;
          case PursuitMode::Collision:
              break;   // yukarıda ele alındı
          }
      }
      return heading_deg;
  }
  ```

- [x] ✅ uygulandı **K1-33** `control/maneuvers/pursuit.cpp:71` — `Pursuit::status` — Collision dalında ara return; if/else ile tek return; `closing` satırı da parantezlendi (K2 maddesi burada giderilir)

  Şu an:
  ```cpp
  ManeuverStatus Pursuit::status(const Aircraft& own) const
  {
      if (mode_ == PursuitMode::Collision)
      {
          const bool closing = own.picture.range_2d_nm > 0.0 && own.picture.closure_kt > 0.0;
          if (closing && std::abs(own.picture.los_rate_deg_s) <= LOS_RATE_TOLERANCE_DEG_S)
          {
              return ManeuverStatus::Satisfied;
          }
          return ManeuverStatus::Running;
      }
      const double heading_error_deg = wrap_180(target_heading_deg(own) - own.kinematics.heading_deg);
      if (std::abs(heading_error_deg) <= ANGLE_TOLERANCE_DEG)
      {
          return ManeuverStatus::Satisfied;
      }
      return ManeuverStatus::Running;
  }
  ```

  Öneri:
  ```cpp
  ManeuverStatus Pursuit::status(const Aircraft& own) const
  {
      ManeuverStatus status = ManeuverStatus::Running;
      if (mode_ == PursuitMode::Collision)
      {
          const bool closing = (own.picture.range_2d_nm > 0.0 && own.picture.closure_kt > 0.0);
          if (closing && std::abs(own.picture.los_rate_deg_s) <= LOS_RATE_TOLERANCE_DEG_S)
          {
              status = ManeuverStatus::Satisfied;
          }
      }
      else
      {
          const double heading_error_deg = wrap_180(target_heading_deg(own) - own.kinematics.heading_deg);
          if (std::abs(heading_error_deg) <= ANGLE_TOLERANCE_DEG)
          {
              status = ManeuverStatus::Satisfied;
          }
      }
      return status;
  }
  ```

### control/maneuvers/recommit.cpp

- [x] ✅ uygulandı **K1-34** `control/maneuvers/recommit.cpp:7` — `recommit_side_for (anonim namespace)` — ara return; sonuç değişkeni (varsayılan Left) ile if

  Şu an:
  ```cpp
      ManeuverSide recommit_side_for(const Aircraft& own)   // kısa taraf: düşman hangi tarafımdaysa o tarafa dön
      {
          if (own.picture.ata_deg >= 0.0)
          {
              return ManeuverSide::Right;
          }
          return ManeuverSide::Left;
      }
  ```

  Öneri:
  ```cpp
  ManeuverSide recommit_side_for(const Aircraft& own)   // kısa taraf: düşman hangi tarafımdaysa o tarafa dön
  {
      ManeuverSide side = ManeuverSide::Left;
      if (own.picture.ata_deg >= 0.0)
      {
          side = ManeuverSide::Right;
      }
      return side;
  }
  ```

- [x] ✅ uygulandı **K1-35** `control/maneuvers/recommit.cpp:52` — `Recommit::status` — ara return; sonuç değişkeni ile tek çıkış

  Şu an:
  ```cpp
  ManeuverStatus Recommit::status(const Aircraft& own) const
  {
      const double enemy_angle_off_nose_deg = std::abs(own.picture.ata_deg);
      if (enemy_angle_off_nose_deg <= own.profile.recommit_fire_ata_deg + DONE_TOLERANCE_DEG)   // atış açısına indi
      {
          return ManeuverStatus::Done;
      }
      return ManeuverStatus::Running;
  }
  ```

  Öneri:
  ```cpp
  ManeuverStatus Recommit::status(const Aircraft& own) const
  {
      const double enemy_angle_off_nose_deg = std::abs(own.picture.ata_deg);

      ManeuverStatus status = ManeuverStatus::Running;
      if (enemy_angle_off_nose_deg <= own.profile.recommit_fire_ata_deg + DONE_TOLERANCE_DEG)   // atış açısına indi
      {
          status = ManeuverStatus::Done;
      }
      return status;
  }
  ```

### io/command_writer.cpp

- [x] ✅ uygulandı **K1-36** `io/command_writer.cpp:38` — `CommandWriter::to_json` — ara return (Direct modda); if/else ile tek return. Else dalındaki `finite` satırı da parantezlendi (K2 maddesi burada giderilir). Direct dalında sonraki doğrulama/yazım çalışmaz, aynen korunur

  Şu an:
  ```cpp
  Json CommandWriter::to_json(const std::string& id, const FlightCommand& command)
  {
      if (command.mode() == CommandMode::Direct)
      {
          return to_direct_json(id, command);
      }

      const bool finite = std::isfinite(command.heading_deg()) && std::isfinite(command.altitude_ft())
                          && std::isfinite(command.throttle());   // aralığı setter'lar korur; NaN/sonsuz onlardan da geçer
      if (!finite)
      {
          throw std::runtime_error(id + ": komut sayi degil (NaN/sonsuz)");
      }

      Json json;
      json["id"] = id;
      json["mode"] = "target";
      json["heading_deg"] = wrap_360(command.heading_deg());          // ±180 -> 0..360
      json["altitude_m"] = feet_to_meter(command.altitude_ft());      // Python komutu metre bekler
      json["throttle"] = command.throttle();                          // 0..1

      if (const std::optional<double> g_limit = command.g_limit())   // yoksa alan yazılmaz, Python varsayılanı
      {
          if (!std::isfinite(*g_limit))
          {
              throw std::runtime_error(id + ": g_limit sayi degil (NaN/sonsuz)");
          }
          json["g_limit"] = *g_limit;
      }

      return json;
  }
  ```

  Öneri:
  ```cpp
  Json CommandWriter::to_json(const std::string& id, const FlightCommand& command)
  {
      Json json;
      if (command.mode() == CommandMode::Direct)
      {
          json = to_direct_json(id, command);
      }
      else
      {
          const bool finite = (std::isfinite(command.heading_deg()) && std::isfinite(command.altitude_ft())
                               && std::isfinite(command.throttle()));   // aralığı setter'lar korur; NaN/sonsuz onlardan da geçer
          if (!finite)
          {
              throw std::runtime_error(id + ": komut sayi degil (NaN/sonsuz)");
          }

          json["id"] = id;
          json["mode"] = "target";
          json["heading_deg"] = wrap_360(command.heading_deg());          // ±180 -> 0..360
          json["altitude_m"] = feet_to_meter(command.altitude_ft());      // Python komutu metre bekler
          json["throttle"] = command.throttle();                          // 0..1

          if (const std::optional<double> g_limit = command.g_limit())   // yoksa alan yazılmaz, Python varsayılanı
          {
              if (!std::isfinite(*g_limit))
              {
                  throw std::runtime_error(id + ": g_limit sayi degil (NaN/sonsuz)");
              }
              json["g_limit"] = *g_limit;
          }
      }
      return json;
  }
  ```

### io/connection.cpp

- [x] ✅ uygulandı **K1-37** `io/connection.cpp:129` — `Connection::Impl::read` — while(true) içinde return; satır hazır bayrağı ile döngü koşulundan çıkış, tek return. Decode döngüden sonra çağrılır, satır erase edildikten sonra olduğu gibi aynı sırada

  Şu an:
  ```cpp
  Message Connection::Impl::read()
  {
      while (true)
      {
          std::size_t newline = buffer_.find('\n');
          if (newline != std::string::npos)   // tamponda tam satır var: onu döndür, kalanı sakla
          {
              if (newline + 1 > MAX_MESSAGE_BYTES)
              {
                  throw std::runtime_error("Mesaj 1 MiB sinirini asiyor.");
              }

              std::string line = buffer_.substr(0, newline);
              buffer_.erase(0, newline + 1);
              return Message::decode(line);
          }

          if (buffer_.size() >= MAX_MESSAGE_BYTES)
          {
              throw std::runtime_error("Mesaj tamamlanmadi veya boyut sinirini asiyor.");
          }

          char chunk[4096];   // satır henüz tamamlanmadı: biraz daha oku
          int received = recv(socket_, chunk, sizeof(chunk), 0);

          if (received == SOCKET_ERROR)
          {
              throw std::runtime_error("TCP alim hatasi: " + std::to_string(WSAGetLastError()));
          }
          if (received == 0)
          {
              throw std::runtime_error("Python baglantiyi end mesajindan once kapatti.");
          }

          buffer_.append(chunk, static_cast<std::size_t>(received));
      }
  }
  ```

  Öneri:
  ```cpp
  Message Connection::Impl::read()
  {
      std::string line;
      bool has_line = false;
      while (!has_line)
      {
          std::size_t newline = buffer_.find('\n');
          if (newline != std::string::npos)   // tamponda tam satır var: onu al, kalanı sakla
          {
              if (newline + 1 > MAX_MESSAGE_BYTES)
              {
                  throw std::runtime_error("Mesaj 1 MiB sinirini asiyor.");
              }

              line = buffer_.substr(0, newline);
              buffer_.erase(0, newline + 1);
              has_line = true;
          }
          else
          {
              if (buffer_.size() >= MAX_MESSAGE_BYTES)
              {
                  throw std::runtime_error("Mesaj tamamlanmadi veya boyut sinirini asiyor.");
              }

              char chunk[4096];   // satır henüz tamamlanmadı: biraz daha oku
              int received = recv(socket_, chunk, sizeof(chunk), 0);

              if (received == SOCKET_ERROR)
              {
                  throw std::runtime_error("TCP alim hatasi: " + std::to_string(WSAGetLastError()));
              }
              if (received == 0)
              {
                  throw std::runtime_error("Python baglantiyi end mesajindan once kapatti.");
              }

              buffer_.append(chunk, static_cast<std::size_t>(received));
          }
      }
      return Message::decode(line);
  }
  ```

- [x] ✅ uygulandı **K1-38** `io/connection.cpp:191` — `Connection::receive` — iki ara return (finished_ ve "end"); if/else ile tek return. finished_ ise hiçbir kontrol/okuma yapılmaz, "end" ise awaiting_command_ true yapılmaz; aynen korunur

  Şu an:
  ```cpp
  bool Connection::receive(Message& message)   // Python "end" gönderdiyse false
  {
      if (impl_->finished_)
      {
          return false;
      }
      if (!impl_->hello_received_)
      {
          throw std::runtime_error("Olcumden once hello alinmali.");
      }
      if (impl_->awaiting_command_)
      {
          throw std::runtime_error("Yeni olcumden once onceki komut gonderilmeli.");
      }

      message = impl_->read();

      if (message.tick != impl_->expected_tick_)
      {
          throw std::runtime_error("Olcum adim sirasi yanlis.");
      }

      if (message.kind == "end")
      {
          impl_->finished_ = true;
          std::cout << "Simulasyon bitti. Son tick: " << message.tick << std::endl;
          return false;
      }

      if (message.kind != "state")
      {
          throw std::runtime_error("Olcum mesaji bekleniyordu.");
      }

      impl_->awaiting_command_ = true;
      return true;
  }
  ```

  Öneri:
  ```cpp
  bool Connection::receive(Message& message)   // Python "end" gönderdiyse false
  {
      bool has_state = false;
      if (!impl_->finished_)
      {
          if (!impl_->hello_received_)
          {
              throw std::runtime_error("Olcumden once hello alinmali.");
          }
          if (impl_->awaiting_command_)
          {
              throw std::runtime_error("Yeni olcumden once onceki komut gonderilmeli.");
          }

          message = impl_->read();

          if (message.tick != impl_->expected_tick_)
          {
              throw std::runtime_error("Olcum adim sirasi yanlis.");
          }

          if (message.kind == "end")
          {
              impl_->finished_ = true;
              std::cout << "Simulasyon bitti. Son tick: " << message.tick << std::endl;
          }
          else
          {
              if (message.kind != "state")
              {
                  throw std::runtime_error("Olcum mesaji bekleniyordu.");
              }

              impl_->awaiting_command_ = true;
              has_state = true;
          }
      }
      return has_state;
  }
  ```

### io/console_log.cpp

- [x] ✅ uygulandı **K1-39** `io/console_log.cpp:37` — `ConsoleLog::print` — bare `return;`; if ile tek çıkış. Aynı saniyedeyse last_print_s_ güncellenmez ve satır basılmaz, aynen korunur (karar satırları önce basılmaya devam eder)

  Şu an:
  ```cpp
  void ConsoleLog::print(const World& world)
  {
      print_decision(world.fighter, last_fighter_decision_, world.sim_time_s);
      print_decision(world.hostile, last_hostile_decision_, world.sim_time_s);

      const int second = static_cast<int>(world.sim_time_s);
      if (second == last_print_s_)
      {
          return;
      }

      last_print_s_ = second;
      std::cout << std::fixed << "t " << std::setw(3) << second << " s | ";
      print_aircraft(world.fighter);
      std::cout << " | ";
      print_aircraft(world.hostile);
      print_active_missiles(world.fighter);
      std::cout << '\n';
  }
  ```

  Öneri:
  ```cpp
  void ConsoleLog::print(const World& world)
  {
      print_decision(world.fighter, last_fighter_decision_, world.sim_time_s);
      print_decision(world.hostile, last_hostile_decision_, world.sim_time_s);

      const int second = static_cast<int>(world.sim_time_s);
      if (second != last_print_s_)
      {
          last_print_s_ = second;
          std::cout << std::fixed << "t " << std::setw(3) << second << " s | ";
          print_aircraft(world.fighter);
          std::cout << " | ";
          print_aircraft(world.hostile);
          print_active_missiles(world.fighter);
          std::cout << '\n';
      }
  }
  ```

- [x] ✅ uygulandı **K1-40** `io/console_log.cpp:57` — `ConsoleLog::print_decision` — bare `return;`; if ile tek çıkış

  Şu an:
  ```cpp
  void ConsoleLog::print_decision(const Aircraft& aircraft, std::string& last_decision, double sim_time_s)
  {
      if (aircraft.decision == last_decision)
      {
          return;
      }
      last_decision = aircraft.decision;
      std::cout << std::fixed << std::setprecision(1) << "t " << sim_time_s << " s | KARAR " << aircraft.id
                << ": " << aircraft.decision << '\n';
  }
  ```

  Öneri:
  ```cpp
  void ConsoleLog::print_decision(const Aircraft& aircraft, std::string& last_decision, double sim_time_s)
  {
      if (aircraft.decision != last_decision)
      {
          last_decision = aircraft.decision;
          std::cout << std::fixed << std::setprecision(1) << "t " << sim_time_s << " s | KARAR " << aircraft.id
                    << ": " << aircraft.decision << '\n';
      }
  }
  ```

### io/state_reader.cpp

- [x] ✅ uygulandı **K1-41** `io/state_reader.cpp:11` — `find_hello_aircraft (anonim namespace)` — döngü içinde return; std::find_if ile (ilk eşleşmede durur, davranış aynı). `#include <algorithm>` eklenmeli

  Şu an:
  ```cpp
      const Json& find_hello_aircraft(const Json& data, const std::string& id)   // hello aircraft listesinde id; yoksa hata
      {
          for (const Json& json : data.at("aircraft"))
          {
              if (json.at("id").get<std::string>() == id)
              {
                  return json;
              }
          }
          throw std::runtime_error("hello aircraft icinde ucak yok: " + id);
      }
  ```

  Öneri:
  ```cpp
  const Json& find_hello_aircraft(const Json& data, const std::string& id)   // hello aircraft listesinde id; yoksa hata
  {
      const Json& aircraft_list = data.at("aircraft");
      const auto found_aircraft = std::find_if(aircraft_list.begin(), aircraft_list.end(),
                                               [&id](const Json& json) { return (json.at("id").get<std::string>() == id); });
      if (found_aircraft == aircraft_list.end())
      {
          throw std::runtime_error("hello aircraft icinde ucak yok: " + id);
      }
      return *found_aircraft;
  }
  ```

- [x] ✅ uygulandı **K1-42** `io/state_reader.cpp:164` — `StateReader::read_missile_state` — üç ara return; if / else if / else zinciri (son else throw)

  Şu an:
  ```cpp
  MissileState StateReader::read_missile_state(const std::string& text)
  {
      if (text == "ready")
      {
          return MissileState::Ready;
      }
      if (text == "in_flight")
      {
          return MissileState::InFlight;
      }
      if (text == "ended")
      {
          return MissileState::Ended;
      }

      throw std::runtime_error("Bilinmeyen fuze durumu: " + text);
  }
  ```

  Öneri:
  ```cpp
  MissileState StateReader::read_missile_state(const std::string& text)
  {
      MissileState state = MissileState::Ready;
      if (text == "ready")
      {
          state = MissileState::Ready;
      }
      else if (text == "in_flight")
      {
          state = MissileState::InFlight;
      }
      else if (text == "ended")
      {
          state = MissileState::Ended;
      }
      else
      {
          throw std::runtime_error("Bilinmeyen fuze durumu: " + text);
      }
      return state;
  }
  ```

- [x] ✅ uygulandı **K1-43** `io/state_reader.cpp:182` — `StateReader::read_guidance_mode` — dört ara return; if / else if / else zinciri (son else throw)

  Şu an:
  ```cpp
  GuidanceMode StateReader::read_guidance_mode(const std::string& text)
  {
      if (text == "none")
      {
          return GuidanceMode::None;
      }
      if (text == "datalink")
      {
          return GuidanceMode::Datalink;
      }
      if (text == "inertial")
      {
          return GuidanceMode::Inertial;
      }
      if (text == "seeker")
      {
          return GuidanceMode::Seeker;
      }

      throw std::runtime_error("Bilinmeyen gudum kipi: " + text);
  }
  ```

  Öneri:
  ```cpp
  GuidanceMode StateReader::read_guidance_mode(const std::string& text)
  {
      GuidanceMode mode = GuidanceMode::None;
      if (text == "none")
      {
          mode = GuidanceMode::None;
      }
      else if (text == "datalink")
      {
          mode = GuidanceMode::Datalink;
      }
      else if (text == "inertial")
      {
          mode = GuidanceMode::Inertial;
      }
      else if (text == "seeker")
      {
          mode = GuidanceMode::Seeker;
      }
      else
      {
          throw std::runtime_error("Bilinmeyen gudum kipi: " + text);
      }
      return mode;
  }
  ```

- [x] ✅ uygulandı **K1-44** `io/state_reader.cpp:204` — `StateReader::read_outcome` — üç ara return (nullopt dahil); sonuç değişkeni ile if/else; null ise boş kalır, metin okuması yalnız null değilken yapılır

  Şu an:
  ```cpp
  std::optional<MissileOutcome> StateReader::read_outcome(const Json& json)
  {
      if (json.is_null())
      {
          return std::nullopt;
      }
      const std::string text = json.get<std::string>();
      if (text == "hit")
      {
          return MissileOutcome::Hit;
      }
      if (text == "lost")
      {
          return MissileOutcome::Lost;
      }

      throw std::runtime_error("Bilinmeyen fuze sonucu: " + text);
  }
  ```

  Öneri:
  ```cpp
  std::optional<MissileOutcome> StateReader::read_outcome(const Json& json)
  {
      std::optional<MissileOutcome> outcome;   // null ise boş kalır
      if (!json.is_null())
      {
          const std::string text = json.get<std::string>();
          if (text == "hit")
          {
              outcome = MissileOutcome::Hit;
          }
          else if (text == "lost")
          {
              outcome = MissileOutcome::Lost;
          }
          else
          {
              throw std::runtime_error("Bilinmeyen fuze sonucu: " + text);
          }
      }
      return outcome;
  }
  ```

### main.cpp

- [ ] **K1-45** `main.cpp:8` — `main` — catch içinde ara `return 1;`; çıkış kodu değişkeni ile tek return. Ternary parantezleri de eklendi (K2 maddesi burada giderilir)

  Şu an:
  ```cpp
  int main(int argc, char* argv[])   // kullanım: main.exe [IPv4] [port]; varsayılan scenario.yaml connection
  {
      try
      {
          const std::string host = argc > 1 ? argv[1] : "127.0.0.1";
          const int port = argc > 2 ? std::stoi(argv[2]) : 6000;

          Connection connection(host, static_cast<unsigned short>(port));
          Sim sim;
          sim.start(connection.receive_hello());   // uçaklar ve füze slotları

          Message state;
          while (connection.receive(state))        // Python "end" gönderince false
          {
              connection.send(sim.step(state));
          }
      }
      catch (const std::exception& error)
      {
          std::cerr << "Hata: " << error.what() << '\n';
          return 1;
      }
      return 0;
  }
  ```

  Öneri:
  ```cpp
  int main(int argc, char* argv[])   // kullanım: main.exe [IPv4] [port]; varsayılan scenario.yaml connection
  {
      int exit_code = 0;
      try
      {
          const std::string host = (argc > 1) ? argv[1] : "127.0.0.1";
          const int port = (argc > 2) ? std::stoi(argv[2]) : 6000;

          Connection connection(host, static_cast<unsigned short>(port));
          Sim sim;
          sim.start(connection.receive_hello());   // uçaklar ve füze slotları

          Message state;
          while (connection.receive(state))        // Python "end" gönderince false
          {
              connection.send(sim.step(state));
          }
      }
      catch (const std::exception& error)
      {
          std::cerr << "Hata: " << error.what() << '\n';
          exit_code = 1;
      }
      return exit_code;
  }
  ```

### model/phase.hpp

- [ ] **K1-46** `model/phase.hpp:25` — `phase_name` — her case return + son return; switch'te değişkene atanıp tek return, varsayılan "UNKNOWN"

  Şu an:
  ```cpp
  inline const char* phase_name(Phase phase)   // kayıttaki ad: enum adı büyük harf, kelimeler '_' ile
  {
      switch (phase)
      {
          case Phase::Hold: return "HOLD";
          case Phase::Out: return "OUT";
          case Phase::Commit: return "COMMIT";
          case Phase::Crank: return "CRANK";
          case Phase::Beam: return "BEAM";
          case Phase::Recommit: return "RECOMMIT";
          case Phase::Notch: return "NOTCH";
          case Phase::Drag: return "DRAG";
          case Phase::Offset: return "OFFSET";
          case Phase::Flank: return "FLANK";
          case Phase::Collision: return "COLLISION";
          case Phase::FlyHeading: return "FLY_HEADING";
          case Phase::PurePursuit: return "PURE_PURSUIT";
          case Phase::LagPursuit: return "LAG_PURSUIT";
          case Phase::LeadPursuit: return "LEAD_PURSUIT";
      }
      return "UNKNOWN";   // buraya gelinmez; eksik değeri -Wswitch uyarır
  }
  ```

  Öneri:
  ```cpp
  inline const char* phase_name(Phase phase)   // kayıttaki ad: enum adı büyük harf, kelimeler '_' ile
  {
      const char* name = "UNKNOWN";   // buraya gelinmez; eksik değeri -Wswitch uyarır
      switch (phase)
      {
          case Phase::Hold: name = "HOLD"; break;
          case Phase::Out: name = "OUT"; break;
          case Phase::Commit: name = "COMMIT"; break;
          case Phase::Crank: name = "CRANK"; break;
          case Phase::Beam: name = "BEAM"; break;
          case Phase::Recommit: name = "RECOMMIT"; break;
          case Phase::Notch: name = "NOTCH"; break;
          case Phase::Drag: name = "DRAG"; break;
          case Phase::Offset: name = "OFFSET"; break;
          case Phase::Flank: name = "FLANK"; break;
          case Phase::Collision: name = "COLLISION"; break;
          case Phase::FlyHeading: name = "FLY_HEADING"; break;
          case Phase::PurePursuit: name = "PURE_PURSUIT"; break;
          case Phase::LagPursuit: name = "LAG_PURSUIT"; break;
          case Phase::LeadPursuit: name = "LEAD_PURSUIT"; break;
      }
      return name;
  }
  ```

### model/profiles/aircraft_profiles.hpp

- [ ] **K1-47** `model/profiles/aircraft_profiles.hpp:37` — `aircraft_profile` — döngü içinde return; std::find_if ile. `#include <algorithm>` ve `<iterator>` eklenmeli

  Şu an:
  ```cpp
  inline const AircraftProfile& aircraft_profile(const std::string& type)   // hello'daki type → profil; tabloda yoksa hata
  {
      static const AircraftProfile* const table[] = {&F16, &SU57, &CUSTOM_AIRCRAFT};
      for (const AircraftProfile* profile : table)
      {
          if (profile->type == type)
          {
              return *profile;
          }
      }
      throw std::runtime_error("Bilinmeyen ucak tipi: " + type + " (aircraft_profiles.hpp'ye ekle)");
  }
  ```

  Öneri:
  ```cpp
  inline const AircraftProfile& aircraft_profile(const std::string& type)   // hello'daki type → profil; tabloda yoksa hata
  {
      static const AircraftProfile* const table[] = {&F16, &SU57, &CUSTOM_AIRCRAFT};
      const AircraftProfile* const* found_profile = std::find_if(std::begin(table), std::end(table),
                                                                 [&type](const AircraftProfile* profile) { return (profile->type == type); });
      if (found_profile == std::end(table))
      {
          throw std::runtime_error("Bilinmeyen ucak tipi: " + type + " (aircraft_profiles.hpp'ye ekle)");
      }
      return **found_profile;
  }
  ```

### model/profiles/missile_profiles.hpp

- [ ] **K1-48** `model/profiles/missile_profiles.hpp:65` — `missile_profile` — döngü içinde return; std::find_if ile. `#include <algorithm>` ve `<iterator>` eklenmeli

  Şu an:
  ```cpp
  inline const MissileProfile& missile_profile(const std::string& designation)   // hello'daki designation → profil; tabloda yoksa hata
  {
      static const MissileProfile* const table[] = {&AIM7M, &AIM9X, &AIM120C};
      for (const MissileProfile* profile : table)
      {
          if (profile->name == designation)
          {
              return *profile;
          }
      }
      throw std::runtime_error("Bilinmeyen fuze: " + designation + " (missile_profiles.hpp'ye ekle)");
  }
  ```

  Öneri:
  ```cpp
  inline const MissileProfile& missile_profile(const std::string& designation)   // hello'daki designation → profil; tabloda yoksa hata
  {
      static const MissileProfile* const table[] = {&AIM7M, &AIM9X, &AIM120C};
      const MissileProfile* const* found_profile = std::find_if(std::begin(table), std::end(table),
                                                                [&designation](const MissileProfile* profile) { return (profile->name == designation); });
      if (found_profile == std::end(table))
      {
          throw std::runtime_error("Bilinmeyen fuze: " + designation + " (missile_profiles.hpp'ye ekle)");
      }
      return **found_profile;
  }
  ```

### model/weapons.cpp

- [x] ✅ uygulandı **K1-49** `model/weapons.cpp:5` — `Weapons::fire` — ara return (false); koşul De Morgan ile ters çevrildi, `||` kısa devresi korunur (has_launch_order true iken missiles_left() çağrılmaz)

  Şu an:
  ```cpp
  bool Weapons::fire()
  {
      if (has_launch_order || missiles_left() == 0)
      {
          return false;
      }
      has_launch_order = true;
      return true;
  }
  ```

  Öneri:
  ```cpp
  bool Weapons::fire()
  {
      bool is_fired = false;   // bu step emir zaten verildiyse ya da füze kalmadıysa false
      if (!has_launch_order && missiles_left() != 0)
      {
          has_launch_order = true;
          is_fired = true;
      }
      return is_fired;
  }
  ```


## Kural 2 — koşul ifadesi parantezi

### calculations/engagement.cpp

- [ ] **K2-1** `calculations/engagement.cpp:57` — `engagement::in_wez` — bool atamaları ve dönüş

  Şu an:
  ```cpp
  const bool beyond_min = range_nm > own_wez.min_nm;
  const bool within_max = range_nm <= own_wez.max_nm;
  return beyond_min && within_max;
  ```

  Öneri:
  ```cpp
  const bool beyond_min = (range_nm > own_wez.min_nm);
  const bool within_max = (range_nm <= own_wez.max_nm);
  return (beyond_min && within_max);
  ```

- [ ] **K2-2** `calculations/engagement.cpp:128` — `engagement::in_tr` — dönüş

  Şu an:
  ```cpp
  return range_nm <= tr_nm(own, enemy);
  ```

  Öneri:
  ```cpp
  return (range_nm <= tr_nm(own, enemy));
  ```

- [ ] **K2-3** `calculations/engagement.cpp:156` — `engagement::in_msr` — dönüş

  Şu an:
  ```cpp
  return range_nm <= msr_nm(own, enemy);
  ```

  Öneri:
  ```cpp
  return (range_nm <= msr_nm(own, enemy));
  ```

- [ ] **K2-4** `calculations/engagement.cpp:165` — `engagement::in_nez` — dönüş

  Şu an:
  ```cpp
  return range_nm > min_nm && range_nm <= nez_nm(enemy, own);
  ```

  Öneri:
  ```cpp
  return (range_nm > min_nm && range_nm <= nez_nm(enemy, own));
  ```

- [ ] **K2-5** `calculations/engagement.cpp:301` — `engagement::in_mar` — dönüş

  Şu an:
  ```cpp
  return range_nm <= mar_nm(own, enemy);
  ```

  Öneri:
  ```cpp
  return (range_nm <= mar_nm(own, enemy));
  ```

- [ ] **K2-6** `calculations/engagement.cpp:344` — `engagement::in_dor` — dönüş

  Şu an:
  ```cpp
  return range_nm <= dor_nm(own, enemy);
  ```

  Öneri:
  ```cpp
  return (range_nm <= dor_nm(own, enemy));
  ```

### control/conditions.cpp

- [ ] **K2-7** `control/conditions.cpp:56` — `condition::enemy_in_my_tr_plus` — dönüş

  Şu an:
  ```cpp
  return own.weapons.tr_nm && own.picture.range_3d_nm <= *own.weapons.tr_nm + extra_nm;
  ```

  Öneri:
  ```cpp
  return (own.weapons.tr_nm && own.picture.range_3d_nm <= *own.weapons.tr_nm + extra_nm);
  ```

- [ ] **K2-8** `control/conditions.cpp:66` — `condition::enemy_in_my_r_cold` — dönüş

  Şu an:
  ```cpp
  return own.picture.range_3d_nm <= own.weapons.r_cold_nm;
  ```

  Öneri:
  ```cpp
  return (own.picture.range_3d_nm <= own.weapons.r_cold_nm);
  ```

- [ ] **K2-9** `control/conditions.cpp:71` — `condition::beyond_mrr` — dönüş

  Şu an:
  ```cpp
  return own.picture.range_3d_nm >= own.picture.mrr_nm;
  ```

  Öneri:
  ```cpp
  return (own.picture.range_3d_nm >= own.picture.mrr_nm);
  ```

- [ ] **K2-10** `control/conditions.cpp:86` — `condition::enemy_cold` — dönüş

  Şu an:
  ```cpp
  return enemy_aspect(own) == Aspect::Cold;
  ```

  Öneri:
  ```cpp
  return (enemy_aspect(own) == Aspect::Cold);
  ```

- [ ] **K2-11** `control/conditions.cpp:92` — `condition::enemy_hot` — dönüş

  Şu an:
  ```cpp
  return aspect == Aspect::Hot || aspect == Aspect::Flank;
  ```

  Öneri:
  ```cpp
  return (aspect == Aspect::Hot || aspect == Aspect::Flank);
  ```

- [ ] **K2-12** `control/conditions.cpp:97` — `condition::has_live_missile` — dönüş

  Şu an:
  ```cpp
  return own.weapons.launch_pending() || own.weapons.active_missile() != nullptr;
  ```

  Öneri:
  ```cpp
  return (own.weapons.launch_pending() || own.weapons.active_missile() != nullptr);
  ```

- [ ] **K2-13** `control/conditions.cpp:102` — `condition::out_of_missiles` — dönüş

  Şu an:
  ```cpp
  return own.weapons.missiles_left() == 0 && !has_live_missile(own);
  ```

  Öneri:
  ```cpp
  return (own.weapons.missiles_left() == 0 && !has_live_missile(own));
  ```

- [ ] **K2-14** `control/conditions.cpp:107` — `condition::has_alive_threat` — dönüş

  Şu an:
  ```cpp
  return !own.picture.threats.empty();
  ```

  Öneri:
  ```cpp
  return (!own.picture.threats.empty());
  ```

- [ ] **K2-15** `control/conditions.cpp:130` — `condition::supporting` — dönüş

  Şu an:
  ```cpp
  return own.weapons.launch_pending() || (missile != nullptr && !missile->target.is_pitbull);
  ```

  Öneri:
  ```cpp
  return (own.weapons.launch_pending() || (missile != nullptr && !missile->target.is_pitbull));
  ```

### control/maneuvers/crank.cpp

- [ ] **K2-16** `control/maneuvers/crank.cpp:54` — `Crank::in_radar_sight` — dönüş

  Şu an:
  ```cpp
  return std::abs(own.picture.ata_deg) < own.profile.radar_gimbal_deg;
  ```

  Öneri:
  ```cpp
  return (std::abs(own.picture.ata_deg) < own.profile.radar_gimbal_deg);
  ```

### control/maneuvers/maneuver.hpp

- [ ] **K2-17** `control/maneuvers/maneuver.hpp:34` — `Maneuver::is_satisfied` — dönüş

  Şu an:
  ```cpp
  return status(own) == ManeuverStatus::Satisfied;
  ```

  Öneri:
  ```cpp
  return (status(own) == ManeuverStatus::Satisfied);
  ```

### control/maneuvers/out.cpp

- [ ] **K2-18** `control/maneuvers/out.cpp:16` — `Out::update` — atama

  Şu an:
  ```cpp
  turn_done_ = turn_done_ || status(own) == ManeuverStatus::Done;   // bir kez bitince kalır: ATA titreşse de gaz değişmez
  ```

  Öneri:
  ```cpp
  turn_done_ = (turn_done_ || status(own) == ManeuverStatus::Done);   // bir kez bitince kalır: ATA titreşse de gaz değişmez
  ```

### io/command_writer.cpp

- [ ] **K2-19** `io/command_writer.cpp:75` — `CommandWriter::to_direct_json` — bool ataması

  Şu an:
  ```cpp
  const bool valid = std::isfinite(command.throttle())
                     && std::isfinite(bank_deg) && bank_deg >= -180.0 && bank_deg <= 180.0
                     && std::isfinite(g) && g >= DIRECT_G_MIN && g <= DIRECT_G_MAX;   // NaN setter'lardan geçer
  ```

  Öneri:
  ```cpp
  const bool valid = (std::isfinite(command.throttle())
                      && std::isfinite(bank_deg) && bank_deg >= -180.0 && bank_deg <= 180.0
                      && std::isfinite(g) && g >= DIRECT_G_MIN && g <= DIRECT_G_MAX);   // NaN setter'lardan geçer
  ```

### io/connection.cpp

- [ ] **K2-20** `io/connection.cpp:231` — `Connection::send` — bool atamaları

  Şu an:
  ```cpp
  bool is_command = message.kind == "command";
  bool same_tick = message.tick == impl_->expected_tick_;
  ```

  Öneri:
  ```cpp
  bool is_command = (message.kind == "command");
  bool same_tick = (message.tick == impl_->expected_tick_);
  ```

### io/messages.cpp

- [ ] **K2-21** `io/messages.cpp:18` — `Message::decode` — bool atamaları

  Şu an:
  ```cpp
  bool shape_ok = value.is_object() && value.size() == 3;   // tam olarak kind, tick ve data
  bool kind_ok = value.contains("kind") && value.at("kind").is_string();
  bool tick_ok = value.contains("tick") && value.at("tick").is_number_unsigned();
  bool data_ok = value.contains("data") && value.at("data").is_object();
  ```

  Öneri:
  ```cpp
  bool shape_ok = (value.is_object() && value.size() == 3);   // tam olarak kind, tick ve data
  bool kind_ok = (value.contains("kind") && value.at("kind").is_string());
  bool tick_ok = (value.contains("tick") && value.at("tick").is_number_unsigned());
  bool data_ok = (value.contains("data") && value.at("data").is_object());
  ```

- [ ] **K2-22** `io/messages.cpp:28` — `Message::decode` — bool ataması

  Şu an:
  ```cpp
  bool known_kind = kind == "hello" || kind == "state" || kind == "command" || kind == "end";
  ```

  Öneri:
  ```cpp
  bool known_kind = (kind == "hello" || kind == "state" || kind == "command" || kind == "end");
  ```

### io/state_reader.cpp

- [ ] **K2-23** `io/state_reader.cpp:141` — `StateReader::read_weapons` — bool ataması

  Şu an:
  ```cpp
  const bool was_ready = missile.state == MissileState::Ready;
  ```

  Öneri:
  ```cpp
  const bool was_ready = (missile.state == MissileState::Ready);
  ```

- [ ] **K2-24** `io/state_reader.cpp:156` — `StateReader::read_weapons` — bool ataması (`!`)

  Şu an:
  ```cpp
  missile.has_kinematics = !kinematics.is_null();                  // hazır slotta null
  ```

  Öneri:
  ```cpp
  missile.has_kinematics = (!kinematics.is_null());                  // hazır slotta null
  ```

### model/missile.hpp

- [ ] **K2-25** `model/missile.hpp:67` — `Missile::in_flight` — dönüş

  Şu an:
  ```cpp
  bool in_flight() const { return state == MissileState::InFlight; }   // havada mı
  ```

  Öneri:
  ```cpp
  bool in_flight() const { return (state == MissileState::InFlight); }   // havada mı
  ```

### model/weapons.cpp

- [ ] **K2-26** `model/weapons.cpp:60` — `Weapons::active_missiles` — sıralama karşılaştırıcısı

  Şu an:
  ```cpp
  [](const Missile* a, const Missile* b) { return a->fire_order < b->fire_order; });
  ```

  Öneri:
  ```cpp
  [](const Missile* a, const Missile* b) { return (a->fire_order < b->fire_order); });
  ```

- [ ] **K2-27** `model/weapons.cpp:69` — `Weapons::active_missile` — bool ataması

  Şu an:
  ```cpp
  const bool active = missile.in_flight() && missile.target.is_guided;   // active_missiles ile aynı ölçüt
  ```

  Öneri:
  ```cpp
  const bool active = (missile.in_flight() && missile.target.is_guided);   // active_missiles ile aynı ölçüt
  ```


## Özet

- Kural 1: **49** madde
- Kural 2: **27** madde
- Toplam: **76** madde

| Dosya | Kural 1 | Kural 2 |
|---|---|---|
| `calculations/engagement.cpp` | 4 | 6 |
| `calculations/geometry.cpp` | 3 | 0 |
| `calculations/missile_geometry.cpp` | 4 | 0 |
| `calculations/threats.cpp` | 2 | 0 |
| `common/formulas.hpp` | 1 | 0 |
| `control/conditions.cpp` | 1 | 9 |
| `control/fsm/decisions_fsm.cpp` | 3 | 0 |
| `control/fsm/otopilot_state.hpp` | 1 | 0 |
| `control/maneuvers/beam.cpp` | 1 | 0 |
| `control/maneuvers/commit.cpp` | 1 | 0 |
| `control/maneuvers/crank.cpp` | 2 | 1 |
| `control/maneuvers/drag.cpp` | 1 | 0 |
| `control/maneuvers/flank.cpp` | 1 | 0 |
| `control/maneuvers/fly_heading.cpp` | 1 | 0 |
| `control/maneuvers/hold.cpp` | 1 | 0 |
| `control/maneuvers/maneuver.hpp` | 0 | 1 |
| `control/maneuvers/notch.cpp` | 1 | 0 |
| `control/maneuvers/offset.cpp` | 1 | 0 |
| `control/maneuvers/out.cpp` | 1 | 1 |
| `control/maneuvers/pursuit.cpp` | 3 | 0 |
| `control/maneuvers/recommit.cpp` | 2 | 0 |
| `io/command_writer.cpp` | 1 | 1 |
| `io/connection.cpp` | 2 | 1 |
| `io/console_log.cpp` | 2 | 0 |
| `io/messages.cpp` | 0 | 2 |
| `io/state_reader.cpp` | 4 | 2 |
| `main.cpp` | 1 | 0 |
| `model/missile.hpp` | 0 | 1 |
| `model/phase.hpp` | 1 | 0 |
| `model/profiles/aircraft_profiles.hpp` | 1 | 0 |
| `model/profiles/missile_profiles.hpp` | 1 | 0 |
| `model/weapons.cpp` | 1 | 2 |
