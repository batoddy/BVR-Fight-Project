#include "control/conditions.hpp"

#include <algorithm>
#include <cmath>

#include "model/missile.hpp"

namespace
{
    constexpr double HOT_MAX_DEG = 30.0;     // derece, bu açıya kadar hot
    constexpr double FLANK_MAX_DEG = 70.0;   // derece, bu açıya kadar flank
    constexpr double BEAM_MAX_DEG = 110.0;   // derece, bu açıya kadar beam; ötesi cold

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

}

bool condition::in_mar(const Aircraft& own)
{
    return own.picture.is_in_mar;
}

bool condition::in_dor(const Aircraft& own)
{
    return own.picture.is_in_dor;
}

bool condition::enemy_in_my_wez(const Aircraft& own)
{
    return own.weapons.enemy_in_wez;
}

bool condition::enemy_in_my_tr(const Aircraft& own)
{
    return own.weapons.enemy_in_tr;
}

bool condition::enemy_in_my_tr_plus(const Aircraft& own, double extra_nm)
{
    const bool is_enemy_within_tr_plus = (own.weapons.tr_nm && own.picture.range_3d_nm <= *own.weapons.tr_nm + extra_nm);
    return is_enemy_within_tr_plus;
}

bool condition::enemy_in_my_msr(const Aircraft& own)
{
    return own.weapons.enemy_in_msr;
}

bool condition::enemy_in_my_r_cold(const Aircraft& own)
{
    const bool is_enemy_within_r_cold = (own.picture.range_3d_nm <= own.weapons.r_cold_nm);
    return is_enemy_within_r_cold;
}

bool condition::in_desired_fire_range(const Aircraft& own, double tr_offset_nm)
{
    const bool is_cold_fire_range = (enemy_cold(own) && enemy_in_my_r_cold(own));
    const bool is_front_fire_range = (!enemy_cold(own) && enemy_in_my_wez(own) && enemy_in_my_tr_plus(own, tr_offset_nm));
    const bool is_in_desired_range = (is_cold_fire_range || is_front_fire_range);
    return is_in_desired_range;
}

bool condition::in_fire_ata_limit(const Aircraft& own, double fire_ata_limit_deg)
{
    const bool is_nose_aligned = (std::abs(own.picture.ata_deg) <= fire_ata_limit_deg);
    return is_nose_aligned;
}

bool condition::beyond_mrr(const Aircraft& own)
{
    const bool is_beyond_mrr = (own.picture.range_3d_nm >= own.picture.mrr_nm);
    return is_beyond_mrr;
}

Aspect condition::enemy_aspect(const Aircraft& own)
{
    return aspect_of(own.picture.ta_deg);
}

Aspect condition::my_aspect(const Aircraft& own)
{
    return aspect_of(own.picture.ata_deg);
}

bool condition::enemy_cold(const Aircraft& own)
{
    const bool is_enemy_cold = (enemy_aspect(own) == Aspect::Cold);
    return is_enemy_cold;
}

bool condition::enemy_hot(const Aircraft& own)
{
    const Aspect aspect = enemy_aspect(own);
    const bool is_enemy_hot = (aspect == Aspect::Hot || aspect == Aspect::Flank);
    return is_enemy_hot;
}

bool condition::has_live_missile(const Aircraft& own)
{
    const bool is_my_missile_live = (own.weapons.launch_pending() || own.weapons.active_missile() != nullptr);
    return is_my_missile_live;
}

bool condition::out_of_missiles(const Aircraft& own)
{
    const bool is_out_of_missiles = (own.weapons.missiles_left() == 0 && !has_live_missile(own));
    return is_out_of_missiles;
}

bool condition::has_alive_threat(const Aircraft& own)
{
    const bool is_any_threat_in_air = (!own.picture.threats.empty());
    return is_any_threat_in_air;
}

bool condition::is_harmless_threat(const Aircraft& own, const Missile& threat)
{
    const bool is_threat_slower_than_me = ((threat.kinematics.tas_kt < own.kinematics.tas_kt));
    return is_threat_slower_than_me;
}

bool condition::is_dangerous_threat(const Missile& threat)   // crank'teyken bana yetişebiliyor
{
    const bool can_reach_me_in_crank = (threat.target.catch_margin_if_target_cranks_nm >= 0.0);
    const bool is_threat_dangerous = (threat.target.is_guided && can_reach_me_in_crank);
    return is_threat_dangerous;
}

bool condition::has_active_threat(const Aircraft& own)
{
    const std::vector<const Missile*>& threats = own.picture.threats;
    const bool is_any_threat_dangerous = std::any_of(threats.begin(), threats.end(),
                                                     [](const Missile* threat) { return is_dangerous_threat(*threat); });
    return is_any_threat_dangerous;
}

bool condition::is_dangerous_threat_if_i_go_hot(const Missile& threat)   // füzeye doğru dönsem bana yetişebiliyor; yavaş füze de çarpabilir
{
    const bool can_reach_me_hot = (threat.target.catch_margin_if_target_hot_nm >= 0.0);
    const bool is_threat_dangerous = (threat.target.is_guided && can_reach_me_hot);
    return is_threat_dangerous;
}

bool condition::has_active_threat_if_i_go_hot(const Aircraft& own)
{
    const std::vector<const Missile*>& threats = own.picture.threats;
    const bool is_any_threat_dangerous = std::any_of(threats.begin(), threats.end(),
                                                     [](const Missile* threat) { return is_dangerous_threat_if_i_go_hot(*threat); });
    return is_any_threat_dangerous;
}

bool condition::supporting(const Aircraft& own, double shortfall_tolerance_nm)
{
    const Missile* missile = own.weapons.active_missile();
    const bool is_missile_supporting = (missile != nullptr && !missile->target.is_pitbull
                                        && missile->target.catch_margin_nm >= -shortfall_tolerance_nm);
    const bool is_supporting = (own.weapons.launch_pending() || is_missile_supporting);
    return is_supporting;
}


