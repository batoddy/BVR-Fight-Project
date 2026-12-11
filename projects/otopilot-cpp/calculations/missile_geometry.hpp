#pragma once

#include <optional>

#include "model/aircraft.hpp"
#include "model/missile.hpp"
#include "model/profiles/missile_profiles.hpp"

// Füze hesapları. Saf fonksiyonlar.
//   missile: atılmış füze (has_kinematics true olmalı), target: füzenin hedefi olan uçak
// Mesafe ve kapanma geometry'nin aynı fonksiyonlarıyla, füzenin Kinematics'i üzerinden bulunur.
// Uçuş tablosu (model/profiles/missile_flight_table.hpp): füzenin atıştan itibaren havada aldığı yol x(t), boost dahil.
// Önümüzdeki τ saniyede kapanan yol: x(t_f + τ) − x(t_f) + ek_hız·τ   (t_f: füzenin uçuş süresi, atılmamışsa 0)
// A-pole, F-pole, TR ve MSR de aynı tabloyu kullanır (olcumler/fuze_ucus_tablosu.md).
namespace missile_geometry
{
    double range_nm(const Missile& missile, const Aircraft& target);       // NM, füze ile hedef arası 3B mesafe
    double closure_kt(const Missile& missile, const Aircraft& target);     // kt, füze-hedef mesafesinin azalma hızı; + yaklaşıyor

    double flown_distance_nm(const MissileFlightTable& table, double flight_time_s);   // NM, atıştan flight_time_s sonra alınan yol; füze bittiyse son değer
    std::optional<double> time_to_close_s(const MissileFlightTable& table, double flight_time_s, double added_speed_kt, double distance_nm);   // s, kapanan yol distance_nm'ye ulaşana kadar; füze biterse yok
    double most_closed_nm(const MissileFlightTable& table, double flight_time_s, double added_speed_kt);   // NM, füze bitene kadar kapanabilecek en büyük yol

    std::optional<double> catch_time_left_s(const Missile& missile);       // s, hedefe yetişmesine kalan süre; yetişemezse yok. target.range/closure ve flight_time_s'ten sonra

    // Pitbull'a kalan süre (s); erişemezse yok.
    std::optional<double> pitbull_time_left_s(const MissileProfile& profile, double flight_time_s, double range_nm, double target_closing_kt);   // s, genel: atılmamış füze için flight_time_s = 0
    std::optional<double> pitbull_time_left_s(const Missile& missile, double target_closing_kt);   // s, havadaki füze, hedef target_closing_kt ile gelirse; pitbull ise 0
    std::optional<double> pitbull_time_left_s(const Missile& missile);                             // s, havadaki füze, hedefin mevcut hızıyla; pitbull ise 0

    // Hedefe yetişme payı (NM); + yetişir, − eksik kalır.
    double catch_margin_nm(const MissileProfile& profile, double flight_time_s, double range_nm, double target_closing_kt);   // NM, genel: atılmamış füze için flight_time_s = 0
    double catch_margin_nm(const Missile& missile, double target_closing_kt);                                                 // NM, havadaki füze, hedef target_closing_kt ile gelirse
    double catch_margin_nm(const Missile& missile);                                                                           // NM, havadaki füze, hedefin mevcut hızıyla

    bool is_threat_tracking_or_aimed(const Missile& threat, const Aircraft& target);   // kilitli ya da kilitsizken (inertial/none) burnu hedefe dönük (≤ 40°)
}
