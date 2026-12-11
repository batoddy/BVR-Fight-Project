#include "calculations/engagement.hpp"

#include <algorithm>
#include <cmath>

#include "calculations/geometry.hpp"
#include "calculations/missile_geometry.hpp"
#include "calculations/turn.hpp"
#include "common/formulas.hpp"
#include "common/units.hpp"

namespace
{
    // kt, kaçış hızı: şimdilik dönüşte hız korunur kabul edilir (kaçış hızı = şu anki TAS).
    double escape_speed_kt(const Aircraft& own)
    {
        return own.kinematics.tas_kt;
    }

    constexpr double POLE_MARGIN_NM = 1.0;      // NM, A-pole, F-pole, TR ve MSR'nin güvenlik payı
    constexpr double RECOMMIT_MARGIN_NM = 0.5;  // NM, MRR ve DRR'ye eklenen güvenlik payı

    // Verilen hedef atış menziline (MSR ya da TR) recommit dönüşü sonunda ulaşmak için gereken mesafe.
    double recommit_range_for_nm(const Aircraft& own, const Aircraft& enemy, double target_fire_range_nm)
    {
        const double enemy_approach_nm = travel_distance_nm(enemy.kinematics.tas_kt, engagement::recommit_turn_s(own));
        const double recommit_range_nm = target_fire_range_nm + enemy_approach_nm + RECOMMIT_MARGIN_NM;
        return recommit_range_nm;
    }

    // Crank'te exit_range_nm + POLE_MARGIN_NM sınırına varmadan pitbull veren en kısa atış menzili.
    // Düşman dönerken menzil yapay olarak çökmesin diye düşman kapanması en az enemy_crank_closing_kt alınır.
    std::optional<double> launch_range_for_exit_nm(const Aircraft& own, double exit_range_nm)
    {
        const MissileProfile& missile = own.profile.main_weapon;
        const double my_closure_kt = engagement::crank_own_closure_kt(own);
        const double enemy_closing_kt = std::max(own.picture.enemy_closure_kt, own.picture.enemy_crank_closing_kt);
        const double total_closure_kt = my_closure_kt + enemy_closing_kt;
        const double target_exit_nm = exit_range_nm + POLE_MARGIN_NM;
        const double missile_gap_from_me_nm = target_exit_nm - missile.pitbull_range_nm;

        std::optional<double> min_launch_range_nm;
        if (missile_gap_from_me_nm >= 0.0)
        {
            const std::optional<double> pitbull_time_s = missile_geometry::time_to_close_s(missile.flight_table, 0.0, -my_closure_kt, missile_gap_from_me_nm);
            if (pitbull_time_s)
            {
                min_launch_range_nm = target_exit_nm + travel_distance_nm(total_closure_kt, *pitbull_time_s);
            }
        }
        return min_launch_range_nm;
    }
}

// WEZ: füzenin etkin menzil aralığı.
//   iç sınır = füzenin en kısa menzili
//   dış sınır = Rmax, azami kinematik menzil: füze hedefe enerjisi bitmeden erişir (isabet şart değil)
//     Rmax = füzenin kendi gittiği yol + füze uçarken düşmanın bana doğru aldığı yol
//     füzenin kendi yolu = (a + b·ln h) · (1 + k·(benim hızım − referans hız))    h: benim irtifam, km
//     uçuş süresi        = c + d·ln h
//     düşmanın aldığı yol = düşmanın bana doğru hızı × uçuş süresi
//   Düşman bana geliyorsa menzil uzar, benden kaçıyorsa (enemy_closure_kt < 0) kısalır.
// Katsayılar BVRGym füzesine karşı yapılan erişim taramasından: olcumler/wez/wez_sonuc.txt
Wez engagement::wez_nm(const Aircraft& own, const Aircraft& enemy)
{
    const MissileProfile& missile = own.profile.main_weapon;
    const RmaxFit& fit = missile.r_max;
    const double enemy_closure_kt = geometry::other_closure_kt(own.kinematics, enemy.kinematics);

    const double altitude_km = feet_to_meter(own.kinematics.altitude_ft) / 1000.0;
    const double ln_altitude = std::log(altitude_km);
    const double launch_speed_factor = 1.0 + fit.k * (own.kinematics.tas_kt - fit.launch_ref_kt);

    const double missile_path_nm = (fit.a + fit.b * ln_altitude) * launch_speed_factor;
    const double flight_time_s = fit.c + fit.d * ln_altitude;
    const double enemy_approach_nm = travel_distance_nm(enemy_closure_kt, flight_time_s);

    Wez result;
    result.min_nm = missile.min_range_nm;
    result.max_nm = missile_path_nm + enemy_approach_nm;
    return result;
}

bool engagement::in_wez(const Aircraft& own, const Aircraft& enemy)
{
    const Wez own_wez = engagement::wez_nm(own, enemy);
    const double range_nm = geometry::range_3d_nm(own.kinematics, enemy.kinematics);

    const bool beyond_min = range_nm > own_wez.min_nm;
    const bool within_max = range_nm <= own_wez.max_nm;
    return beyond_min && within_max;
}

// Pole'lar own.picture'dan (menzil, kapanma) okur: World::update'te compute_picture'dan sonra çağrılır.
// Füze uçuş tablosuyla uçar (atış anı t_f = 0); düşman füzeye doğru enemy_closure_kt ile gelir; iki uçak arası kapanma şu anki closure_kt ile sürer.
// POLE_MARGIN_NM (1 NM) A-pole, F-pole, TR ve MSR'de aynı güvenlik payıdır.

// A-pole: füze pitbull olduğu anda iki uçak arasında kalan mesafe.
//   füze–düşman: menzil − x(t) − düşmanın_kapanması·t = pitbull   → t
//   A-pole = menzil − kapanma·t − pay
std::optional<double> engagement::a_pole_nm(const Aircraft& own, const Aircraft& enemy)
{
    (void)enemy;   // menzil ve kapanma own.picture'da
    const double range_nm = own.picture.range_3d_nm;
    const MissileProfile& missile = own.profile.main_weapon;
    const std::optional<double> pitbull_time_s = missile_geometry::time_to_close_s(missile.flight_table, 0.0, own.picture.enemy_closure_kt, range_nm - missile.pitbull_range_nm);

    std::optional<double> range_at_pitbull_nm;   // füze o mesafeye erişemezse yok
    if (pitbull_time_s)
    {
        range_at_pitbull_nm = range_nm - travel_distance_nm(own.picture.closure_kt, *pitbull_time_s) - POLE_MARGIN_NM;
    }
    return range_at_pitbull_nm;
}

// F-pole: füze hedefe vardığında iki uçak arasında kalan mesafe.
//   füze–düşman: menzil − x(t) − düşmanın_kapanması·t = 0   → t
//   F-pole = menzil − kapanma·t − pay
std::optional<double> engagement::f_pole_nm(const Aircraft& own, const Aircraft& enemy)
{
    (void)enemy;   // menzil ve kapanma own.picture'da
    const double range_nm = own.picture.range_3d_nm;
    const std::optional<double> impact_time_s = missile_geometry::time_to_close_s(own.profile.main_weapon.flight_table, 0.0, own.picture.enemy_closure_kt, range_nm);

    std::optional<double> range_at_impact_nm;   // füze o mesafeye erişemezse yok
    if (impact_time_s)
    {
        range_at_impact_nm = range_nm - travel_distance_nm(own.picture.closure_kt, *impact_time_s) - POLE_MARGIN_NM;
    }
    return range_at_impact_nm;
}

// TR: en kısa konforlu atış menzili; buradan atarsam füze pitbull olduğunda aramızda crank DOR + pay kalır.
std::optional<double> engagement::tr_nm(const Aircraft& own, const Aircraft& enemy)
{
    const double crank_dor_nm = engagement::dor_nm(own, enemy, engagement::crank_ata_deg(own));
    const std::optional<double> shortest_launch_range_nm = launch_range_for_exit_nm(own, crank_dor_nm);
    return shortest_launch_range_nm;
}

bool engagement::in_tr(const Aircraft& own, const Aircraft& enemy)
{
    const double range_nm = geometry::range_3d_nm(own.kinematics, enemy.kinematics);
    const bool is_within_tr = (range_nm <= tr_nm(own, enemy));
    return is_within_tr;
}

// Crank: destekte düşmanı gimbal sınırının profile.crank_gimbal_offset_deg içinde tutarım. Manevra ve TR/MSR/destek hesapları aynı açıyı kullanır.
double engagement::crank_ata_deg(const Aircraft& own)
{
    const double crank_ata = own.profile.radar_gimbal_deg - own.profile.crank_gimbal_offset_deg;
    return crank_ata;
}

double engagement::crank_own_closure_kt(const Aircraft& own)
{
    const double own_closure_kt = own.kinematics.tas_kt * std::cos(crank_ata_deg(own) * DEG_TO_RAD);
    return own_closure_kt;
}

double engagement::crank_closure_kt(const Aircraft& own)
{
    const double closure_kt = own.picture.enemy_closure_kt + crank_own_closure_kt(own);
    return closure_kt;
}

// MSR: son desteklenebilir atış menzili; buradan atarsam füze pitbull olduğunda aramızda crank MAR + pay kalır.
std::optional<double> engagement::msr_nm(const Aircraft& own, const Aircraft& enemy)
{
    const double crank_mar_nm = engagement::mar_nm(own, enemy, engagement::crank_ata_deg(own));
    const std::optional<double> min_shot_range_nm = launch_range_for_exit_nm(own, crank_mar_nm);
    return min_shot_range_nm;
}

bool engagement::in_msr(const Aircraft& own, const Aircraft& enemy)
{
    const double range_nm = geometry::range_3d_nm(own.kinematics, enemy.kinematics);
    const bool is_within_msr = (range_nm <= msr_nm(own, enemy));
    return is_within_msr;
}


// NEZ'imde mi: düşman şimdi out yapsa füzemden kaçamaz. NEZ benim füzeme karşı düşmanın kaçış NEZ'idir.
bool engagement::in_nez(const Aircraft& own, const Aircraft& enemy)
{
    const double range_nm = geometry::range_3d_nm(own.kinematics, enemy.kinematics);
    const double min_nm = own.profile.main_weapon.min_range_nm;
    const bool is_within_nez = (range_nm > min_nm && range_nm <= nez_nm(enemy, own));
    return is_within_nez;
}


// Out planı: şimdi out yapsam ne olur.
//   Dönüş:       düşmanın bearing'i + 180°'ye (düşmanı tam arkama alacak yöne), kısa taraftan, profildeki out g'siyle.
//   Kaçış hızı:  şimdilik dönüşte hız korunur kabul edilir (kaçış hızı = şu anki TAS).
//   Yaklaşma:    dönüş bitince düşmana olan yatay mesafe ne kadar azaldı.
//                Dönüş boyunca ben yer değiştiririm; düşman yerinde kabul edilir.
// Açısız sürüm şu anki ATA'yı kullanır. Açılı sürüm: düşman burnuma göre ata_deg'deyken out yapsam ne olur.

OutPlan engagement::out_plan(const Aircraft& own, const Aircraft& enemy)
{
    return out_plan(own, enemy, geometry::ata_deg(own.kinematics, enemy.kinematics));
}

OutPlan engagement::out_plan(const Aircraft& own, const Aircraft& enemy, double ata_deg)
{
    OutPlan out;
    out.escape_kt = escape_speed_kt(own);

    const double bearing_deg = geometry::bearing_deg(own.kinematics, enemy.kinematics);
    const double away_from_enemy_deg = bearing_deg + 180.0;

    // ATA = bearing − heading: yalnız başlık planlanan açıya göre değişir, konum ve hız aynı kalır.
    Kinematics planned = own.kinematics;
    planned.heading_deg = bearing_deg - ata_deg;
    out.turn = turn::to_heading(planned, away_from_enemy_deg, own.profile.out_g, out.escape_kt);

    // Düşmanın bana göre konumu (kuzey, doğu): şimdi ve dönüş bittiğinde.
    const Ned enemy_now_nm = geometry::los_nm(own.kinematics, enemy.kinematics);
    const double enemy_after_north_nm = enemy_now_nm.north - out.turn.displacement_nm.north;
    const double enemy_after_east_nm = enemy_now_nm.east - out.turn.displacement_nm.east;

    // Yatay mesafe, Pisagor: √(kuzey² + doğu²)
    const double range_now_nm = std::sqrt(enemy_now_nm.north * enemy_now_nm.north
                                          + enemy_now_nm.east * enemy_now_nm.east);
    const double range_after_nm = std::sqrt(enemy_after_north_nm * enemy_after_north_nm
                                            + enemy_after_east_nm * enemy_after_east_nm);

    out.approach_nm = range_now_nm - range_after_nm;   // + ise dönüşte düşmana yaklaştım
    return out;
}



// R_cold: baştan kaçıyor olsaydık düşman füzesinin bize yetişebileceği en büyük mesafe.
//   R_cold = güvenlik × e^(a + b·x + c·y + d·x·y)
//     x = benim irtifam − 10 km
//     y = benim kaçış hızım − 700 kt
// Katsayılar (a, b, c, d, güvenlik) düşmanın ana silahının uyumundan: olcumler/r_cold/r_cold_formulu.md
//
// Ne anlatır: düşman füzeyi attığı anda ben kuyruğumu dönmüş, y hızıyla düz kaçıyorsam, füze en fazla
// R_cold uzaktan atılırsa bana yetişir. Daha uzaktan atılan füze yolda Mach 1'in altına düşer, kaybolur.
// Füzenin zamana göre nerede olduğunu VERMEZ; yalnız "yetişir / yetişemez" sınırıdır.
//
// Nasıl bulundu: BVRGym'de 36 kaçış senaryosunda (4-10 km, farklı kaçış hızları) her biri için
// "yetişti / yetişemedi" sınırı ikiye bölme ile ölçüldü; ln(R_cold) bu ölçümlere doğrusal uyduruldu.
// Geçerli aralık: 4-10 km, 570-1000 kt.

double engagement::r_cold_nm(const Aircraft& own, const Aircraft& enemy)
{
    // Düşmanın ana silahına ait katsayılar (her füze tipinin kendi uyumu olur).
    const RColdFit& fit = enemy.profile.main_weapon.r_cold;

    // x: irtifa farkı, km. Merkez 10 km; x = 0 iken formül 10 km'deki değeri verir.
    //    Yükseklik arttıkça hava seyrelir, füze daha az yavaşlar, R_cold büyür (b > 0).
    const double altitude_km = feet_to_meter(own.kinematics.altitude_ft) / 1000.0;
    const double x = altitude_km - 10.0;

    // y: kaçış hızı farkı, kt. Merkez 700 kt; y = 0 iken formül 700 kt'deki değeri verir.
    //    Daha hızlı kaçarsam füzenin kapatması gereken yol uzar, R_cold küçülür (c < 0).
    const double y = escape_speed_kt(own) - 700.0;

    // Üs: a  → 10 km ve 700 kt'deki ln(R_cold)       (e^2.646 ≈ 14.1 NM)
    //     b·x → irtifa etkisi
    //     c·y → kaçış hızı etkisi
    //     d·x·y → hız etkisinin irtifayla değişimi (alçakta hız daha az fark ettirir)
    const double exponent = fit.a + fit.b * x + fit.c * y + fit.d * x * y;

    // Güvenlik çarpanı (1.1): formül bazı noktalarda gerçeğinden küçük çıkıyordu; kaçış hesabı güvenli tarafta kalsın.
    const double max_reach_while_fleeing_nm = fit.safety * std::exp(exponent);
    return max_reach_while_fleeing_nm;
}



// NEZ (No Escape Zone): füze dönüşe başladığımız an atılırsa, bu mesafenin içinde kaçamayız.
// Füze dönüşümüz boyunca uçar; biz o sürede kaçamayız, dönüş bitince kaçmaya başlarız.
//   NEZ = R_cold + yaklaşma + dönerken kaçamadığımız yol
//     yaklaşma:                   dönüşte düşmana yaklaşmamız (out planı)
//     dönerken kaçamadığımız yol: kaçış hızı × dönüş süresi
double engagement::nez_nm(const Aircraft& own, const Aircraft& enemy)
{
    return nez_nm(own, enemy, geometry::ata_deg(own.kinematics, enemy.kinematics));
}

double engagement::nez_nm(const Aircraft& own, const Aircraft& enemy, double ata_deg)
{
    const OutPlan out = out_plan(own, enemy, ata_deg);

    const double lost_while_turning_nm = travel_distance_nm(out.escape_kt, out.turn.time_s);
    const double no_escape_range_nm = r_cold_nm(own, enemy) + out.approach_nm + lost_while_turning_nm;
    return no_escape_range_nm;
}



// MAR (Minimum Abort Range): dönüşün herhangi bir anında atılan füzeden kaçabileceğimiz en kısa mesafe.
// Düşman dönüş boyunca herhangi bir anda atabilir. İki uç durum:
//   1) dönüş başında atar: füze dönüş boyunca uçmuş, biz kaçamamışız   → NEZ
//   2) dönüş sonunda atar: düşman dönüş boyunca bize yaklaşmış         → R_cold + yaklaşma + düşmanın yaklaştığı yol
// Arası doğrusal değişir; en kötüsü iki uçtan büyük olanıdır.
//   MAR = en kötü durum + patlama yarıçapı + out payı

double engagement::mar_nm(const Aircraft& own, const Aircraft& enemy)
{
    return mar_nm(own, enemy, geometry::ata_deg(own.kinematics, enemy.kinematics));
}

double engagement::mar_nm(const Aircraft& own, const Aircraft& enemy, double ata_deg)
{
    const OutPlan out = out_plan(own, enemy, ata_deg);
    const double enemy_closure_kt = geometry::other_closure_kt(own.kinematics, enemy.kinematics);

    const double fire_at_start_nm = nez_nm(own, enemy, ata_deg);

    const double enemy_approach_nm = travel_distance_nm(enemy_closure_kt, out.turn.time_s);
    const double fire_at_end_nm = r_cold_nm(own, enemy) + out.approach_nm + enemy_approach_nm;

    const double worst_case_nm = std::max(fire_at_start_nm, fire_at_end_nm);
    const double blast_radius_nm = feet_to_nmile(enemy.profile.main_weapon.blast_radius_ft);
    const double minimum_abort_range_nm = worst_case_nm + blast_radius_nm + own.profile.out_offset_nm;
    return minimum_abort_range_nm;
}

bool engagement::in_mar(const Aircraft& own, const Aircraft& enemy)
{
    const double range_nm = geometry::range_3d_nm(own.kinematics, enemy.kinematics);
    const bool is_within_mar = (range_nm <= mar_nm(own, enemy));
    return is_within_mar;
}

// MRR (Minimum Recommit Range): Cold Ops'ta (out sonrası düşmanı arkada tutup uzaklaşırken) bakılır:
// buradan dönüp recommit yaptığımda MSR dışında kalıp ateş edip destekleyebileceğim en kısa mesafe.
double engagement::mrr_nm(const Aircraft& own, const Aircraft& enemy)
{
    const double fallback_mar_nm = mar_nm(own, enemy, own.profile.recommit_fire_ata_deg);
    const double min_fire_range_nm = msr_nm(own, enemy).value_or(fallback_mar_nm);
    const double minimum_recommit_range_nm = recommit_range_for_nm(own, enemy, min_fire_range_nm);
    return minimum_recommit_range_nm;
}

// DRR (Desired Recommit Range): Cold Ops'ta düşman hot iken hedeflenen konforlu dönüş mesafesi:
// buradan dönüp recommit yaptığımda TR dışında kalıp DOR destekli ateş edebileceğim mesafe.
double engagement::drr_nm(const Aircraft& own, const Aircraft& enemy)
{
    const double fallback_dor_nm = dor_nm(own, enemy, own.profile.recommit_fire_ata_deg);
    const double desired_fire_range_nm = tr_nm(own, enemy).value_or(fallback_dor_nm);
    const double desired_recommit_range_nm = recommit_range_for_nm(own, enemy, desired_fire_range_nm);
    return desired_recommit_range_nm;
}

// DR (Decision Range): STERN WEZ + düşmanın notch beklemesi boyunca yaklaştığı yol + mesafe payı.
//   STERN WEZ = R_cold; notch beklemesi profile.dr_notch_time_s (15 s), ek pay sabit 0,5 NM.
//   Düşmanın yaklaşması TAS'ıyla hesaplanır: en kötü durum, düşman tam bana doğru geliyor kabul edilir.
double engagement::dr_nm(const Aircraft& own, const Aircraft& enemy)
{
    const double stern_wez_nm = engagement::r_cold_nm(own, enemy);
    const double enemy_approach_nm = travel_distance_nm(enemy.kinematics.tas_kt, own.profile.dr_notch_time_s);
    const double decision_range_nm = stern_wez_nm + enemy_approach_nm + 0.5;
    return decision_range_nm;
}

// DOR = MAR + recommit dönüşüm boyunca düşmanın yaklaşması + 0,5 NM.
//   Recommit dönüşü: (180 − recommit_fire_ata_deg)°, şu anki hızımla ve out_g ile.
//   Düşmanın yaklaşması TAS'ıyla (en kötü durum: tam bana doğru geliyor).
double engagement::dor_nm(const Aircraft& own, const Aircraft& enemy)
{
    return dor_nm(own, enemy, geometry::ata_deg(own.kinematics, enemy.kinematics));
}

double engagement::dor_nm(const Aircraft& own, const Aircraft& enemy, double ata_deg)
{
    const double enemy_approach_nm = travel_distance_nm(enemy.kinematics.tas_kt, recommit_turn_s(own));
    const double out_decision_range_nm = engagement::mar_nm(own, enemy, ata_deg) + enemy_approach_nm + 0.5;
    return out_decision_range_nm;
}

bool engagement::in_dor(const Aircraft& own, const Aircraft& enemy)
{
    const double range_nm = geometry::range_3d_nm(own.kinematics, enemy.kinematics);
    const bool is_within_dor = (range_nm <= dor_nm(own, enemy));
    return is_within_dor;
}

// Sabit g'li dönüş süresi, şu anki hızımla: Δt = |Δψ| · r / V   (r = V² / (g·√(n²−1)), turn::)
double engagement::recommit_turn_s(const Aircraft& own)
{
    const double speed_kt = own.kinematics.tas_kt;
    const double radius_m = turn::radius_m(speed_kt, own.profile.out_g);
    const double recommit_turn_time_s = turn::time_s(180 - own.profile.recommit_fire_ata_deg, radius_m, speed_kt);
    return recommit_turn_time_s;
}

double engagement::notch_turn_s(const Aircraft& own)
{
    const double speed_kt = own.kinematics.tas_kt;
    const double radius_m = turn::radius_m(speed_kt, own.profile.out_g);
    const double notch_turn_time_s = turn::time_s(90, radius_m, speed_kt);
    return notch_turn_time_s;
}
