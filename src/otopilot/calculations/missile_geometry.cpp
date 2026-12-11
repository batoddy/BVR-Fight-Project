#include "calculations/missile_geometry.hpp"

#include <algorithm>
#include <cmath>

#include "calculations/geometry.hpp"
#include "common/formulas.hpp"
#include "common/units.hpp"

namespace
{
    constexpr double UNGUIDED_THREAT_CONE_DEG = 40.0;   // derece, seeker yarı açısı (30°) + pay; kilitsiz füze bu konideyse hâlâ hedefe geliyor

    // Hedefin füzeye doğru ne kadar hızla geldiğini hesaplar.
    // Füzenin burnunun hedefe dönük olduğunu kabul eder.
    //   Parametre: missile: Havadaki füze.
    //   Döndürür:  Hedefin füzeye doğru hızı (kt). Hedef füzeye geliyorsa artı, füzeden kaçıyorsa eksidir.
    double target_closing_to_missile_kt(const Missile& missile)
    {
        const double target_closing_kt = missile.target.closure_kt - missile.kinematics.tas_kt;
        return target_closing_kt;
    }

    // Füze ile hedef arasındaki mesafenin belli bir sürede ne kadar kapanacağını hesaplar.
    // Kapanan mesafe, füzenin bu sürede aldığı yol ile ek hızın bu sürede aldığı yolun toplamıdır.
    //   Parametre: table: Füzenin uçuş tablosu.
    //              flight_time_s: Füzenin atıldığından beri geçen süre (s).
    //              flown_now_nm: Füzenin şu ana kadar aldığı yol (NM). Döngüde her seferinde yeniden hesaplanmasın diye dışarıdan verilir.
    //              added_speed_kt: Mesafeyi füzeden başka kapatan hız (kt). Artıysa mesafeyi kapatır, eksiyse açar.
    //              time_ahead_s: Şu andan sonra geçecek süre (s).
    //   Döndürür:  Bu sürede kapanan mesafe (NM).
    double closed_distance_nm(const MissileFlightTable& table, double flight_time_s, double flown_now_nm, double added_speed_kt, double time_ahead_s)
    {
        const double missile_path_nm = missile_geometry::flown_distance_nm(table, flight_time_s + time_ahead_s) - flown_now_nm;
        const double closed_nm = missile_path_nm + travel_distance_nm(added_speed_kt, time_ahead_s);
        return closed_nm;
    }
}

// Füze ile hedefi arasındaki mesafeyi hesaplar.
//   Parametre: missile: Havadaki füze.
//              target: Füzenin hedefi olan uçak.
//   Döndürür:  Füze ile hedef arasındaki 3 boyutlu mesafe (NM).
double missile_geometry::range_nm(const Missile& missile, const Aircraft& target)
{
    return geometry::range_3d_nm(missile.kinematics, target.kinematics);
}

// Füze ile hedefi arasındaki mesafenin ne kadar hızlı azaldığını hesaplar.
//   Parametre: missile: Havadaki füze.
//              target: Füzenin hedefi olan uçak.
//   Döndürür:  Mesafenin azalma hızı (kt). Füze hedefe yaklaşıyorsa artı, uzaklaşıyorsa eksidir.
double missile_geometry::closure_kt(const Missile& missile, const Aircraft& target)
{
    return geometry::closure_kt(missile.kinematics, target.kinematics);
}

// Füzenin atıldığından beri havada aldığı yolu tablodan okur.
// Süre tablodaki iki satırın arasına düşerse iki satırın arasından orantılı bir değer alır.
//   Parametre: table: Füzenin uçuş tablosu.
//              flight_time_s: Füzenin atıldığından beri geçen süre (s).
//   Döndürür:  Füzenin aldığı yol (NM). Füze bittiyse tablonun son değerini döndürür.
double missile_geometry::flown_distance_nm(const MissileFlightTable& table, double flight_time_s)
{
    const std::size_t last_index = table.distance_nm.size() - 1;
    const double index = std::clamp(flight_time_s / table.step_s, 0.0, static_cast<double>(last_index));
    const std::size_t lower_index = static_cast<std::size_t>(index);
    const std::size_t upper_index = std::min(lower_index + 1, last_index);
    const double fraction = index - static_cast<double>(lower_index);
    const double flown_nm = table.distance_nm[lower_index] + fraction * (table.distance_nm[upper_index] - table.distance_nm[lower_index]);
    return flown_nm;
}

// Verilen mesafenin kaç saniyede kapanacağını hesaplar.
// Süreyi tablonun adımıyla (1 s) ilerletir. Mesafe iki adımın arasında kapanırsa iki adımın arasından orantılı bir süre alır.
//   Parametre: table: Füzenin uçuş tablosu.
//              flight_time_s: Füzenin atıldığından beri geçen süre (s). Füze henüz atılmadıysa 0 verilir.
//              added_speed_kt: Mesafeyi füzeden başka kapatan hız (kt). Örneğin hedefin füzeye doğru hızı. Artıysa mesafeyi kapatır, eksiyse açar.
//              distance_nm: Kapatılacak mesafe (NM).
//   Döndürür:  Mesafenin şu andan itibaren kapanma süresi (s).
//              Mesafe 0 ya da daha küçükse 0 döndürür.
//              Füze bitene kadar mesafe kapanmazsa boş döndürür.
std::optional<double> missile_geometry::time_to_close_s(const MissileFlightTable& table, double flight_time_s, double added_speed_kt, double distance_nm)
{
    const double flown_now_nm = flown_distance_nm(table, flight_time_s);
    const double time_left_s = table.flight_end_s - flight_time_s;

    std::optional<double> time_to_close;
    if (distance_nm <= 0.0)
    {
        time_to_close = 0.0;   // zaten kapanmış
    }
    double time_ahead_s = 0.0;
    double closed_nm = 0.0;
    while (!time_to_close && time_ahead_s < time_left_s)
    {
        const double next_ahead_s = std::min(time_ahead_s + table.step_s, time_left_s);
        const double next_closed_nm = closed_distance_nm(table, flight_time_s, flown_now_nm, added_speed_kt, next_ahead_s);
        if (next_closed_nm >= distance_nm)
        {
            const double fraction = (distance_nm - closed_nm) / (next_closed_nm - closed_nm);
            time_to_close = time_ahead_s + fraction * (next_ahead_s - time_ahead_s);
        }
        time_ahead_s = next_ahead_s;
        closed_nm = next_closed_nm;
    }
    return time_to_close;
}

// Füze bitene kadar en fazla ne kadar mesafe kapanabileceğini hesaplar.
// Hedef kaçıyorsa kapanan mesafe önce artar, füze yavaşlayınca azalır. Bu yüzden en büyük değeri arar.
//   Parametre: table: Füzenin uçuş tablosu.
//              flight_time_s: Füzenin atıldığından beri geçen süre (s). Füze henüz atılmadıysa 0 verilir.
//              added_speed_kt: Mesafeyi füzeden başka kapatan hız (kt). Artıysa mesafeyi kapatır, eksiyse açar.
//   Döndürür:  Kapanabilecek en büyük mesafe (NM). Mesafe hiç kapanmıyorsa 0 döndürür.
double missile_geometry::most_closed_nm(const MissileFlightTable& table, double flight_time_s, double added_speed_kt)
{
    const double flown_now_nm = flown_distance_nm(table, flight_time_s);
    const double time_left_s = table.flight_end_s - flight_time_s;

    double most_closed = 0.0;
    double time_ahead_s = 0.0;
    while (time_ahead_s < time_left_s)
    {
        time_ahead_s = std::min(time_ahead_s + table.step_s, time_left_s);
        most_closed = std::max(most_closed, closed_distance_nm(table, flight_time_s, flown_now_nm, added_speed_kt, time_ahead_s));
    }
    return most_closed;
}

// Füzenin hedefe kaç saniyede yetişeceğini hesaplar.
// Kapatılacak mesafe, füze ile hedef arasındaki mesafeden patlama yarıçapı çıkarılarak bulunur.
// Hedefin hızını değiştirmeden füzeye doğru gelmeye devam ettiğini kabul eder.
//   Parametre: missile: Havadaki füze. Füzenin hedefe olan mesafesi, kapanma hızı ve uçuş süresi bu adımda güncellenmiş olmalıdır.
//   Döndürür:  Füzenin hedefe yetişmesine kalan süre (s).
//              Hedef patlama yarıçapının içindeyse 0 döndürür.
//              Füze bitene kadar yetişemezse boş döndürür.
std::optional<double> missile_geometry::catch_time_left_s(const Missile& missile)
{
    const double gap_nm = missile.target.range_nm - feet_to_nmile(missile.profile.blast_radius_ft);
    const std::optional<double> catch_time_left = time_to_close_s(missile.profile.flight_table, missile.flight_time_s, target_closing_to_missile_kt(missile), gap_nm);
    return catch_time_left;
}

// Füzenin kaç saniye sonra pitbull olacağını hesaplar.
// Kapatılacak mesafe, füze ile hedef arasındaki mesafeden pitbull mesafesi (10 NM) çıkarılarak bulunur.
//   Parametre: profile: Füze profili (uçuş tablosu ve pitbull mesafesi).
//              flight_time_s: Füzenin atıldığından beri geçen süre (s). Henüz atılmadıysa 0 verilir.
//              range_nm: Füze ile hedef arasındaki mesafe (NM).
//              target_closing_kt: Hedefin füzeye doğru hızı (kt). Artıysa yaklaşır, eksiyse uzaklaşır.
//   Döndürür:  Füzenin pitbull olmasına kalan süre (s). Pitbull mesafesinin içindeyse 0, erişemezse boş döndürür.
std::optional<double> missile_geometry::pitbull_time_left_s(const MissileProfile& profile, double flight_time_s, double range_nm, double target_closing_kt)
{
    const double gap_nm = range_nm - profile.pitbull_range_nm;
    const std::optional<double> pitbull_time_left = time_to_close_s(profile.flight_table, flight_time_s, target_closing_kt, gap_nm);
    return pitbull_time_left;
}

std::optional<double> missile_geometry::pitbull_time_left_s(const Missile& missile, double target_closing_kt)
{
    std::optional<double> pitbull_time_left = 0.0;   // zaten pitbull
    if (!missile.target.is_pitbull)
    {
        pitbull_time_left = pitbull_time_left_s(missile.profile, missile.flight_time_s, missile.target.range_nm, target_closing_kt);
    }
    return pitbull_time_left;
}

std::optional<double> missile_geometry::pitbull_time_left_s(const Missile& missile)
{
    const std::optional<double> pitbull_time_left = pitbull_time_left_s(missile, target_closing_to_missile_kt(missile));
    return pitbull_time_left;
}

// Füzenin hedefe ne kadar farkla yetiştiğini ya da yetişemediğini hesaplar.
// Füzenin bitene kadar kapatabileceği en büyük mesafeden (mesafe − patlama yarıçapı) çıkarılır.
//   Parametre: profile: Füze profili (uçuş tablosu ve patlama yarıçapı).
//              flight_time_s: Füzenin atıldığından beri geçen süre (s). Henüz atılmadıysa 0 verilir.
//              range_nm: Füze ile hedef arasındaki mesafe (NM).
//              target_closing_kt: Hedefin füzeye doğru hızı (kt). Senaryoyu bu seçer: crank'te TAS·cos(crank ATA), hot'ta TAS.
//   Döndürür:  Yetişme payı (NM). Artıysa füze bu kadar farkla yetişir, eksiyse bu kadar eksik kalır.
double missile_geometry::catch_margin_nm(const MissileProfile& profile, double flight_time_s, double range_nm, double target_closing_kt)
{
    const double gap_nm = range_nm - feet_to_nmile(profile.blast_radius_ft);
    const double margin_nm = most_closed_nm(profile.flight_table, flight_time_s, target_closing_kt) - gap_nm;
    return margin_nm;
}

double missile_geometry::catch_margin_nm(const Missile& missile, double target_closing_kt)
{
    const double margin_nm = catch_margin_nm(missile.profile, missile.flight_time_s, missile.target.range_nm, target_closing_kt);
    return margin_nm;
}

double missile_geometry::catch_margin_nm(const Missile& missile)
{
    const double margin_nm = catch_margin_nm(missile, target_closing_to_missile_kt(missile));
    return margin_nm;
}

// Füzenin hedefe kilitli ya da kilitsizken burnunun hedefe dönük olup olmadığını kontrol eder.
//   Parametre: threat: Havadaki düşman füzesi.
//              target: Füzenin hedefi olan uçak.
//   Döndürür:  Füze kilitliyse ya da kilitsizken (inertial/none) burnu hedefe UNGUIDED_THREAT_CONE_DEG içinde dönükse true döndürür.
bool missile_geometry::is_threat_tracking_or_aimed(const Missile& threat, const Aircraft& target)
{
    const double missile_ata_deg = std::abs(geometry::ata_deg(threat.kinematics, target.kinematics));
    const bool is_aimed_at_target = (threat.target.is_guided || missile_ata_deg <= UNGUIDED_THREAT_CONE_DEG);
    return is_aimed_at_target;
}
