#include "calculations/threats.hpp"

#include <algorithm>

#include "common/formulas.hpp"

namespace
{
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
              [](const Missile* first, const Missile* second) { return is_more_dangerous(*first, *second); });
    return incoming_missiles;
}

// Önce gruba, grup içinde bana ulaşma süresine (mesafe / kapanma) göre; uzaklaşanlar mesafeye göre.
// TODO: füze işlerinde ulaşma süresi catch_time_left_s olacak, yetişemeyenler (catch_margin_nm) sona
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
