#include "calculations/missile_geometry.hpp"

#include <algorithm>
#include <cmath>

#include "calculations/geometry.hpp"
#include "common/formulas.hpp"
#include "common/units.hpp"

double missile_geometry::range_nm(const Missile& missile, const Aircraft& target)
{
    return geometry::range_3d_nm(missile.kinematics, target.kinematics);
}

double missile_geometry::closure_kt(const Missile& missile, const Aircraft& target)
{
    return geometry::closure_kt(missile.kinematics, target.kinematics);
}

// Füzenin sabit ivmeli uçuş uyumu (boost bitişinden sayılır).
//   hız v(t) = v0 + a·t         (kt, a: kt/s, negatif)
//   yol x(t) = v0·t + a·t²/2    (kt·s; NM için 3600'e bölünür)

double missile_geometry::speed_at_time_kt(const MissileProfile& missile_profile, double t_s)
{
    return missile_profile.start_speed_kt + missile_profile.slowing_accel_kt_s * t_s;
}

double missile_geometry::distance_at_time_nm(const MissileProfile& missile_profile, double t_s)
{
    return accel_travel_distance_nm(missile_profile.start_speed_kt, missile_profile.slowing_accel_kt_s, t_s);
}

std::optional<double> missile_geometry::time_at_distance_s(const MissileProfile& missile_profile, double distance_nm)
{
    if (distance_nm < 0.0)
    {
        return std::nullopt;   // negatif yol: füze zaten geçmiş
    }

    return accel_travel_time_s(distance_nm, missile_profile.start_speed_kt, missile_profile.slowing_accel_kt_s);   // hız sıfıra inmeden erişemezse yok
}
