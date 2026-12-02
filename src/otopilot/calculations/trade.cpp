#include "calculations/trade.hpp"

#include <algorithm>
#include <cmath>

#include "calculations/engagement.hpp"
#include "calculations/missile_geometry.hpp"
#include "calculations/turn.hpp"
#include "common/formulas.hpp"
#include "common/units.hpp"

namespace
{
    constexpr double TURN_TO_FIRE_G = 4.0;   // g, atış açısına dönerken kullanılan yük faktörü (Pursuit::G_LIMIT ile aynı)

    // Burnum atış limitinin dışındaysa, atış limitine dönmek için gereken süreyi hesaplar.
    double turn_to_fire_time_s(const Aircraft& own, double fire_ata_limit_deg)
    {
        const double speed_kt = own.kinematics.tas_kt;
        const double turn_g = std::min(TURN_TO_FIRE_G, own.profile.max_g);
        const double radius_m = turn::radius_m(speed_kt, turn_g);
        const double extra_ata_deg = std::max(0.0, std::abs(own.picture.ata_deg) - fire_ata_limit_deg);
        const double turn_duration_s = turn::time_s(extra_ata_deg, radius_m, speed_kt);
        return turn_duration_s;
    }
}

// Crank'i en geç ne zaman bırakıp kaçabileceğimi bulur.
// Bekleme süresini tablonun adımıyla 0'dan başlayarak artırır. Her bekleme süresi için şunu sınar:
//   1. Bu süre kadar crank'te kalırım. Bu sürede tehdit tablodaki kadar yol alır, ben de ona crank kapanmamla yaklaşırım.
//   2. Sonra out dönüşü yaparım. Dönüş out planındaki süre kadar sürer. Bu sırada tehdit yol almaya devam eder,
//      ben de out planındaki kadar yaklaşırım.
//   3. Sonra out planındaki kaçış hızıyla kaçarım. Tehdit bitene kadar kapatabileceği en büyük yol,
//      dönüş sonundaki aradan en az escape_safety_nm kısaysa kaçabilirim: füze arkamda en az bu kadar mesafede biter.
// Kaçabildiğim en uzun bekleme süresini döndürür. Kaçamadığım ilk süreden sonra aramayı bırakır.
//   Parametre: own: Benim uçağım. picture.out (out planı) bu adımda hesaplanmış olmalıdır.
//              threat: Bana gelen füze. Mesafesi ve uçuş süresi bu adımda güncellenmiş olmalıdır.
//              escape_safety_nm: Emniyet mesafesi (NM). Kararlar verir.
//   Döndürür:  Crank'te kalabileceğim en uzun süre (s). Şimdi bile bu emniyetle kaçamıyorsam boş döndürür.
//              Tehdit, dönüşümü bitirmeden ölüyorsa, tehdidin ömrü boyunca kaçabildiğim en uzun süreyi döndürür.
std::optional<double> trade::latest_break_time_left_s(const Aircraft& own, const Missile& threat, double escape_safety_nm)
{
    const MissileFlightTable& table = threat.profile.flight_table;
    const double threat_flight_time_s = threat.flight_time_s;
    const double gap_now_nm = threat.target.range_nm - feet_to_nmile(threat.profile.blast_radius_ft);
    const double my_crank_closing_kt = engagement::crank_own_closure_kt(own);
    const double out_turn_time_s = own.picture.out.turn.time_s;
    const double out_turn_approach_nm = own.picture.out.approach_nm;
    const double escape_kt = own.picture.out.escape_kt;

    std::optional<double> latest_break_time_left;
    bool can_escape = true;
    double crank_time_s = 0.0;
    while (can_escape && threat_flight_time_s + crank_time_s < table.flight_end_s)
    {
        const double break_flight_time_s = threat_flight_time_s + crank_time_s;           // crank'i bıraktığım an tehdidin uçuş süresi
        const double turn_end_flight_time_s = break_flight_time_s + out_turn_time_s;      // dönüşü bitirdiğim an tehdidin uçuş süresi

        const double threat_path_in_crank_nm = missile_geometry::flown_distance_nm(table, break_flight_time_s) - missile_geometry::flown_distance_nm(table, threat_flight_time_s);
        const double gap_at_break_nm = gap_now_nm - threat_path_in_crank_nm - travel_distance_nm(my_crank_closing_kt, crank_time_s);
        const double threat_path_in_turn_nm = missile_geometry::flown_distance_nm(table, turn_end_flight_time_s) - missile_geometry::flown_distance_nm(table, break_flight_time_s);
        const double gap_after_turn_nm = gap_at_break_nm - threat_path_in_turn_nm - out_turn_approach_nm;
        const double threat_reach_in_escape_nm = missile_geometry::most_closed_nm(table, turn_end_flight_time_s, -escape_kt);

        can_escape = (threat_reach_in_escape_nm < gap_after_turn_nm - escape_safety_nm);
        if (can_escape)
        {
            latest_break_time_left = crank_time_s;
        }
        crank_time_s += table.step_s;
    }
    return latest_break_time_left;
}

// Crank'te kalırsam tehdidin bana yetişip yetişemeyeceğini hesaplar.
// Crank'te tehdide crank kapanmamla yaklaşmaya devam ederim. Bu hız, tehdidin kapattığı yola eklenir.
//   Parametre: own: Benim uçağım.
//              threat: Bana gelen füze. Mesafesi ve uçuş süresi bu adımda güncellenmiş olmalıdır.
//              escape_safety_nm: Emniyet mesafesi (NM). Kararlar verir.
//   Döndürür:  Tehdit bitene kadar kapatabileceği en büyük yol aradaki mesafeden en az escape_safety_nm kısaysa true döndürür.
bool trade::crank_defends(const Aircraft& own, const Missile& threat, double escape_safety_nm)
{
    const double gap_now_nm = threat.target.range_nm - feet_to_nmile(threat.profile.blast_radius_ft);
    const double threat_reach_nm = missile_geometry::most_closed_nm(threat.profile.flight_table, threat.flight_time_s, engagement::crank_own_closure_kt(own));
    const bool is_defended = (threat_reach_nm < gap_now_nm - escape_safety_nm);
    return is_defended;
}

// Burnumu atış açısına çevirip ateş ettikten sonra crank'te kalırsam tehdidin bana yetişip yetişemeyeceğini hesaplar.
// Dönüş boyunca tehdide kendi hızımla yaklaşırım, tehdit de uçuş tablosuna göre yol alır.
// Dönüş sonunda kalan mesafe için, crank'te tehdidin kapatabileceği en büyük yol emniyet payından kısaysa güvendeyim.
//   Parametre: own: Benim uçağım.
//              threat: Bana gelen füze. Mesafesi ve uçuş süresi bu adımda güncellenmiş olmalıdır.
//              escape_safety_nm: Emniyet mesafesi (NM). Kararlar verir.
//              fire_ata_limit_deg: Atış için azami burun açısı (derece). Kararlar verir.
//   Döndürür:  Atışa dönüp ateş ettikten sonra crank'te kalırsam tehdit en az escape_safety_nm kala bitiyorsa true döndürür.
bool trade::crank_defends_after_turn_to_fire(const Aircraft& own, const Missile& threat, double escape_safety_nm, double fire_ata_limit_deg)
{
    const MissileFlightTable& table = threat.profile.flight_table;
    const double nose_turn_s = turn_to_fire_time_s(own, fire_ata_limit_deg);
    const double flight_time_after_turn_s = threat.flight_time_s + nose_turn_s;

    const double gap_now_nm = threat.target.range_nm - feet_to_nmile(threat.profile.blast_radius_ft);
    const double threat_path_in_turn_nm = missile_geometry::flown_distance_nm(table, flight_time_after_turn_s) - missile_geometry::flown_distance_nm(table, threat.flight_time_s);
    const double own_approach_in_turn_nm = travel_distance_nm(own.kinematics.tas_kt, nose_turn_s);
    const double gap_after_turn_nm = gap_now_nm - threat_path_in_turn_nm - own_approach_in_turn_nm;

    const double threat_reach_after_turn_nm = missile_geometry::most_closed_nm(table, flight_time_after_turn_s, engagement::crank_own_closure_kt(own));
    const bool is_defended_after_fire = (threat_reach_after_turn_nm < gap_after_turn_nm - escape_safety_nm);
    return is_defended_after_fire;
}

// Ben crank'teyken tehdidin kaç saniye sonra pitbull olacağını hesaplar.
//   Parametre: own: Benim uçağım.
//              threat: Bana gelen füze. Mesafesi, pitbull durumu ve uçuş süresi bu adımda güncellenmiş olmalıdır.
//   Döndürür:  Pitbull'a kalan süre (s). Tehdit zaten pitbull olduysa 0 döndürür.
//              Tehdit bitene kadar pitbull mesafesine gelemezse boş döndürür.
std::optional<double> trade::threat_pitbull_time_left_if_i_crank_s(const Aircraft& own, const Missile& threat)
{
    std::optional<double> pitbull_time_left = 0.0;
    if (!threat.target.is_pitbull)
    {
        const double gap_nm = threat.target.range_nm - threat.profile.pitbull_range_nm;
        pitbull_time_left = missile_geometry::time_to_close_s(threat.profile.flight_table, threat.flight_time_s, engagement::crank_own_closure_kt(own), gap_nm);
    }
    return pitbull_time_left;
}

// Düşman crank'teyken havadaki füzemin kaç saniye sonra pitbull olacağını hesaplar.
//   Parametre: own: Benim uçağım. Düşmanın crank'teki hızı picture.enemy_crank_closing_kt'den okunur.
//              my_missile: Havadaki füzem. Mesafesi, pitbull durumu ve uçuş süresi bu adımda güncellenmiş olmalıdır.
//   Döndürür:  Pitbull'a kalan süre (s). Füzem zaten pitbull olduysa 0 döndürür.
//              Füzem bitene kadar pitbull mesafesine gelemezse boş döndürür.
std::optional<double> trade::my_pitbull_time_left_if_enemy_cranks_s(const Aircraft& own, const Missile& my_missile)
{
    std::optional<double> pitbull_time_left = 0.0;
    if (!my_missile.target.is_pitbull)
    {
        const double gap_nm = my_missile.target.range_nm - my_missile.profile.pitbull_range_nm;
        pitbull_time_left = missile_geometry::time_to_close_s(my_missile.profile.flight_table, my_missile.flight_time_s, own.picture.enemy_crank_closing_kt, gap_nm);
    }
    return pitbull_time_left;
}

// Şimdi atarsam, düşman crank'teyken füzemin kaç saniye sonra pitbull olacağını hesaplar.
//   Parametre: own: Benim uçağım. Ana silahımın uçuş tablosu, düşmana mesafem ve düşmanın crank'teki hızı
//              (picture.enemy_crank_closing_kt) kullanılır.
//   Döndürür:  Pitbull'a kalan süre (s). Füze bitene kadar pitbull mesafesine gelemezse boş döndürür.
std::optional<double> trade::my_pitbull_time_left_if_fire_now_s(const Aircraft& own)
{
    const MissileProfile& missile = own.profile.main_weapon;
    const double gap_nm = own.picture.range_3d_nm - missile.pitbull_range_nm;
    const std::optional<double> pitbull_time_left = missile_geometry::time_to_close_s(missile.flight_table, 0.0, own.picture.enemy_crank_closing_kt, gap_nm);
    return pitbull_time_left;
}

// Şimdi atarsam, düşman crank'teyken füzemin düşmana ne kadar farkla yetişeceğini hesaplar.
//   Parametre: own: Benim uçağım. Ana silahımın uçuş tablosu, düşmana mesafem ve düşmanın crank'teki hızı kullanılır.
//   Döndürür:  Yetişme payı (NM). Artıysa füzem bu kadar farkla yetişir, eksiyse düşman crank'teyken yetişemez.
double trade::my_catch_margin_if_fire_now_nm(const Aircraft& own)
{
    const MissileProfile& missile = own.profile.main_weapon;
    const double gap_nm = own.picture.range_3d_nm - feet_to_nmile(missile.blast_radius_ft);
    const double reachable_nm = missile_geometry::most_closed_nm(missile.flight_table, 0.0, own.picture.enemy_crank_closing_kt);
    const double margin_nm = reachable_nm - gap_nm;
    return margin_nm;
}

// Şimdi atışa yönelip ateş edersem, füzem pitbull olduktan sonra son kaçış anına kaç saniye pay kalacağını hesaplar.
// Burnum atış açısının dışındaysa önce o açıya dönüş süresini ekler.
//   Parametre: own: Benim uçağım.
//              threat: Bana gelen füze.
//              escape_safety_nm: Kaçış emniyet mesafesi (NM). Kararlar verir.
//              fire_ata_limit_deg: Atış için azami burun açısı (derece). Kararlar verir.
//   Döndürür:  Zaman payı (s). Sıfır ya da artıysa atıp pitbull'a kadar destekleyip kaçabilirim.
//              Füzem pitbull'a erişemiyorsa ya da şimdi bile kaçamıyorsam boş döndürür.
std::optional<double> trade::fire_slack_time_s(const Aircraft& own, const Missile& threat, double escape_safety_nm, double fire_ata_limit_deg)
{
    const std::optional<double> latest_break_s = latest_break_time_left_s(own, threat, escape_safety_nm);
    const std::optional<double> my_pitbull_s = my_pitbull_time_left_if_fire_now_s(own);
    const double nose_turn_s = turn_to_fire_time_s(own, fire_ata_limit_deg);

    std::optional<double> slack_time_s;
    if (latest_break_s && my_pitbull_s)
    {
        slack_time_s = *latest_break_s - (nose_turn_s + *my_pitbull_s);
    }
    return slack_time_s;
}

// Füzemi crank'le desteklerken çıkış mesafesine kaç saniyede varacağımı hesaplar.
//   Parametre: own: Benim uçağım.
//              exit_range_nm: Çıkış mesafesi (NM), örneğin DOR.
//   Döndürür:  Süre (s). Zaten içindeysem 0 döndürür. Düşmana yaklaşmıyorsam boş döndürür: hiç varmam.
std::optional<double> trade::time_to_exit_range_in_crank_s(const Aircraft& own, double exit_range_nm)
{
    const double closure_kt = engagement::crank_closure_kt(own);
    std::optional<double> time_to_exit_range;
    if (closure_kt > 0.0)
    {
        const double distance_to_exit_range_nm = std::max(0.0, own.picture.range_3d_nm - exit_range_nm);   // mesafenin içindeysem 0
        time_to_exit_range = travel_time_s(distance_to_exit_range_nm, closure_kt);
    }
    return time_to_exit_range;
}
