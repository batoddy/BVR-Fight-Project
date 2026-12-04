#include "calculations/trade.hpp"

#include <algorithm>
#include <cmath>

#include "calculations/engagement.hpp"
#include "calculations/missile_geometry.hpp"
#include "calculations/turn.hpp"
#include "common/formulas.hpp"
#include "common/units.hpp"
#include "model/missile.hpp"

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

    // Tek bir tehdit için crank'i en geç ne zaman bırakıp kaçabileceğimi bulur.
    std::optional<double> single_latest_break_time_left_s(const Aircraft& own, const Missile& threat, double escape_safety_nm)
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

    // Tek bir tehdit için, atışa dönüp ateş ettikten sonra crank'te kalırsam güvende miyim.
    bool single_crank_defends_after_turn_to_fire(const Aircraft& own, const Missile& threat, double escape_safety_nm, double fire_ata_limit_deg)
    {
        const MissileFlightTable& table = threat.profile.flight_table;
        const double nose_turn_s = turn_to_fire_time_s(own, fire_ata_limit_deg);
        const double flight_time_after_turn_s = threat.flight_time_s + nose_turn_s;

        const double threat_path_in_turn_nm = missile_geometry::flown_distance_nm(table, flight_time_after_turn_s) - missile_geometry::flown_distance_nm(table, threat.flight_time_s);
        const double own_approach_in_turn_nm = travel_distance_nm(own.kinematics.tas_kt, nose_turn_s);
        const double range_after_turn_nm = threat.target.range_nm - threat_path_in_turn_nm - own_approach_in_turn_nm;

        const double margin_after_turn_nm = missile_geometry::catch_margin_nm(threat.profile, flight_time_after_turn_s, range_after_turn_nm, engagement::crank_own_closure_kt(own));
        const bool is_defended_after_fire = (margin_after_turn_nm < -escape_safety_nm);
        return is_defended_after_fire;
    }
}

// Crank'te escape_safety_nm payıyla tehlikeli olan tüm güdümlü tehditler için en dar kaçış süresini bulur.
//   Parametre: own: Benim uçağım. picture.out ve picture.threats bu adımda güncellenmiş olmalıdır.
//              escape_safety_nm: Emniyet mesafesi (NM). Kararlar verir.
//   Döndürür:  Crank'te kalabileceğim en uzun süre (s). Tehditlerden biri için bile kaçış anı geçtiyse
//              ya da crank'te tehlikeli füze yoksa boş döndürür.
std::optional<double> trade::latest_break_time_left_s(const Aircraft& own, double escape_safety_nm)
{
    const double my_crank_closing_kt = engagement::crank_own_closure_kt(own);
    std::optional<double> earliest_break_s;
    bool any_break_passed = false;

    for (const Missile* threat : own.picture.threats)
    {
        const bool is_crank_threat = (threat->target.is_guided
                                      && missile_geometry::catch_margin_nm(*threat, my_crank_closing_kt) >= -escape_safety_nm);
        if (is_crank_threat)
        {
            const std::optional<double> threat_break_s = single_latest_break_time_left_s(own, *threat, escape_safety_nm);
            if (!threat_break_s)
            {
                any_break_passed = true;
            }
            else if (!earliest_break_s || *threat_break_s < *earliest_break_s)
            {
                earliest_break_s = threat_break_s;
            }
        }
    }
    if (any_break_passed)
    {
        earliest_break_s = std::nullopt;
    }
    return earliest_break_s;
}

// Burnumu atış açısına çevirip ateş ettikten sonra crank'te kalırsam tüm güdümlü tehditlerden güvende miyim.
//   Parametre: own: Benim uçağım. picture.threats bu adımda güncellenmiş olmalıdır.
//              escape_safety_nm: Emniyet mesafesi (NM). Kararlar verir.
//              fire_ata_limit_deg: Atış için azami burun açısı (derece). Kararlar verir.
//   Döndürür:  Tüm güdümlü tehditler atış dönüşünden sonra crank'te en az escape_safety_nm kala bitiyorsa true döndürür.
bool trade::crank_defends_after_turn_to_fire(const Aircraft& own, double escape_safety_nm, double fire_ata_limit_deg)
{
    bool is_all_defended = true;
    for (const Missile* threat : own.picture.threats)
    {
        if (threat->target.is_guided && !single_crank_defends_after_turn_to_fire(own, *threat, escape_safety_nm, fire_ata_limit_deg))
        {
            is_all_defended = false;
        }
    }
    return is_all_defended;
}

// Şimdi atışa yönelip ateş edersem, füzem pitbull olduktan sonra son kaçış anına kaç saniye pay kalacağını hesaplar.
// Burnum atış açısının dışındaysa önce o açıya dönüş süresini ekler.
//   Parametre: own: Benim uçağım.
//              escape_safety_nm: Kaçış emniyet mesafesi (NM). Kararlar verir.
//              fire_ata_limit_deg: Atış için azami burun açısı (derece). Kararlar verir.
//   Döndürür:  Zaman payı (s). Sıfır ya da artıysa atıp pitbull'a kadar destekleyip kaçabilirim.
//              Füzem pitbull'a erişemiyorsa ya da kaçış süresi yoksa boş döndürür.
std::optional<double> trade::fire_slack_time_s(const Aircraft& own, double escape_safety_nm, double fire_ata_limit_deg)
{
    const std::optional<double> latest_break_s = latest_break_time_left_s(own, escape_safety_nm);
    const std::optional<double> my_pitbull_s = missile_geometry::pitbull_time_left_s(own.profile.main_weapon, 0.0, own.picture.range_3d_nm, own.picture.enemy_crank_closing_kt);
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
