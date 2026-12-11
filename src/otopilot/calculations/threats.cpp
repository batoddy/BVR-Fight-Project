#include "calculations/threats.hpp"

#include <algorithm>
#include <optional>

#include "calculations/engagement.hpp"
#include "calculations/missile_geometry.hpp"
#include "common/units.hpp"

namespace
{
    // 0: güdümlü ve crank'te yetişiyor, 1: güdümlü ve yalnız hot'ta yetişiyor,
    // 2: güdümsüz (inertial) ve hot'ta yetişiyor, 3: hot'ta bile yetişemiyor
    int danger_group(const Aircraft& own, const Missile& threat)
    {
        const double crank_margin_nm = missile_geometry::catch_margin_nm(threat, engagement::crank_own_closure_kt(own));
        const double hot_margin_nm = missile_geometry::catch_margin_nm(threat, own.kinematics.tas_kt);

        int group = 3;
        if (threat.target.is_guided && crank_margin_nm >= 0.0)
        {
            group = 0;
        }
        else if (threat.target.is_guided && hot_margin_nm >= 0.0)
        {
            group = 1;
        }
        else if (hot_margin_nm >= 0.0)
        {
            group = 2;
        }
        return group;
    }

    std::optional<double> catch_time_in_group_s(const Aircraft& own, const Missile& threat, int group)
    {
        std::optional<double> time_left_s;
        if (group <= 2)
        {
            const double closing_kt = (group == 0) ? engagement::crank_own_closure_kt(own) : own.kinematics.tas_kt;
            const double gap_nm = threat.target.range_nm - feet_to_nmile(threat.profile.blast_radius_ft);
            time_left_s = missile_geometry::time_to_close_s(threat.profile.flight_table, threat.flight_time_s, closing_kt, gap_nm);
        }
        return time_left_s;
    }
}

std::vector<const Missile*> threats::incoming(const Aircraft& own, const Aircraft& enemy)
{
    std::vector<const Missile*> incoming_missiles;
    for (const Missile& missile : enemy.weapons.missiles)   // kilitsiz (inertial) füze de tehdit: tahmine uçar, pitbull'da yeniden yakalayabilir
    {
        if (missile.has_kinematics && missile.in_flight() && missile.target_id == own.id)
        {
            incoming_missiles.push_back(&missile);
        }
    }

    std::sort(incoming_missiles.begin(), incoming_missiles.end(),
              [&own](const Missile* first, const Missile* second) { return is_more_dangerous(own, *first, *second); });
    return incoming_missiles;
}

// Önce gruba (crank'te yetişen güdümlü → hot'ta yetişen güdümlü → hot'ta yetişen güdümsüz → yetişemeyen),
// aynı grup içinde uçuş tablosuna göre daha erken yetişene; yetişemeyenlerde daha yakın olana göre sıralar.
bool threats::is_more_dangerous(const Aircraft& own, const Missile& first, const Missile& second)
{
    const int first_group = danger_group(own, first);
    const int second_group = danger_group(own, second);

    bool more_dangerous = false;
    if (first_group != second_group)
    {
        more_dangerous = (first_group < second_group);
    }
    else if (first_group <= 2)
    {
        const std::optional<double> first_time_s = catch_time_in_group_s(own, first, first_group);
        const std::optional<double> second_time_s = catch_time_in_group_s(own, second, second_group);
        if (first_time_s && second_time_s)
        {
            more_dangerous = (*first_time_s < *second_time_s);
        }
        else if (first_time_s.has_value() != second_time_s.has_value())
        {
            more_dangerous = first_time_s.has_value();
        }
        else
        {
            more_dangerous = (first.target.range_nm < second.target.range_nm);
        }
    }
    else
    {
        more_dangerous = (first.target.range_nm < second.target.range_nm);
    }
    return more_dangerous;
}
