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
    const double missile_speed_kt = missile_profile.start_speed_kt + missile_profile.slowing_accel_kt_s * t_s;
    return missile_speed_kt;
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

// Füzenin hedefe yetişmesine kalan süre. Hedefin hareketi kapanma hızıyla hesaba girer:
//   kapatılacak yol = füze ile hedef arası mesafe − patlama yarıçapı
//   kapanma şu an target.closure_kt; füze uyumdaki gibi yavaşlar, hedef hızını korur kabul edilir
//   t = accel_travel_time_s(kapatılacak yol, kapanma, yavaşlama)
// Kapanma, yol kapanmadan sıfıra inerse füze yetişemez: std::nullopt.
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

// Pitbull'a kalan süre: catch_time_left_s ile aynı uyum, yol pitbull mesafesine kadar.
//   kapatılacak yol = füze–hedef mesafesi − pitbull_range_nm
//   t = accel_travel_time_s(kapatılacak yol, kapanma, yavaşlama)
std::optional<double> missile_geometry::pitbull_time_left_s(const Missile& missile)
{
    const double gap_nm = missile.target.range_nm - missile.profile.pitbull_range_nm;
    if (missile.target.is_pitbull || gap_nm <= 0.0)
    {
        return 0.0;   // zaten pitbull
    }

    return accel_travel_time_s(gap_nm, missile.target.closure_kt, missile.profile.slowing_accel_kt_s);
}

// Füzenin hedefe yetişme payı: kapanma sıfıra inene kadar alabileceği yol − kapatılacak yol.
//   kapatılacak yol = füze–hedef mesafesi − patlama yarıçapı
//   kapanmanın sıfıra indiği an = −kapanma / yavaşlama
//   alınabilen yol = accel_travel_distance_nm(kapanma, yavaşlama, o an)
// catch_time_left_s ile aynı uyum: füze uyumdaki gibi yavaşlar, hedef hızını korur.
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

