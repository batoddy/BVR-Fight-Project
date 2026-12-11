#include "control/maneuvers/crank.hpp"

#include <cmath>

#include "calculations/engagement.hpp"
#include "common/angles.hpp"

namespace
{
    ManeuverSide crank_side_for(const Aircraft& own)
    {
        ManeuverSide side = ManeuverSide::Right;   // düşmanın burnunun solundayım: sağa dönerim
        if (own.picture.ta_deg >= 0.0)
        {
            side = ManeuverSide::Left;             // düşmanın burnunun sağındayım: sola dönerim
        }
        return side;
    }

}

void Crank::enter(const Aircraft& own)
{
    side_ = crank_side_for(own);
}

// ATA = bearing − heading. Right: düşman burnun solunda kalır (ATA −), Left: sağında (ATA +).
FlightCommand Crank::update(const Aircraft& own)
{
    const double ta_deg = own.picture.ta_deg;
    const bool is_clearly_left_of_nose = (ta_deg < -SIDE_SWITCH_TA_DEG && ta_deg > -(180.0 - SIDE_SWITCH_TA_DEG));   // düşmanın burnunun solundayım; tam önünde ya da arkasında değil
    const bool is_clearly_right_of_nose = (ta_deg > SIDE_SWITCH_TA_DEG && ta_deg < 180.0 - SIDE_SWITCH_TA_DEG);     // düşmanın burnunun sağındayım; tam önünde ya da arkasında değil
    if (side_ == ManeuverSide::Left && is_clearly_left_of_nose)
    {
        side_ = ManeuverSide::Right;   // düşmanın burnunun soluna geçtim
    }
    else if (side_ == ManeuverSide::Right && is_clearly_right_of_nose)
    {
        side_ = ManeuverSide::Left;    // düşmanın burnunun sağına geçtim
    }

    const double limit_deg = engagement::crank_ata_deg(own);
    FlightCommand command = own.command;   // irtifa aynı
    command.set_throttle(THROTTLE)
           .set_g_limit(G_LIMIT, own.profile.max_g);
    if (side_ == ManeuverSide::Right)
    {
        command.set_heading_deg(own.picture.bearing_deg + limit_deg);
    }
    else
    {
        command.set_heading_deg(own.picture.bearing_deg - limit_deg);
    }
    return command;
}

bool Crank::in_radar_sight(const Aircraft& own) const
{
    const bool is_enemy_in_gimbal = (std::abs(own.picture.ata_deg) < own.profile.radar_gimbal_deg);
    return is_enemy_in_gimbal;
}

ManeuverStatus Crank::status(const Aircraft& own) const
{
    double target_ata_deg = engagement::crank_ata_deg(own);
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

