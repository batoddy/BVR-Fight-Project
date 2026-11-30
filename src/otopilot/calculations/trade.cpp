#include "calculations/trade.hpp"

#include <algorithm>

#include "calculations/engagement.hpp"
#include "calculations/missile_geometry.hpp"
#include "common/formulas.hpp"
#include "common/units.hpp"
#include "model/aircraft.hpp"
#include "model/missile.hpp"

// Crank'i en geç ne zaman bırakıp kaçabileceğimi bulur.
// Bekleme süresini tablonun adımıyla 0'dan başlayarak artırır. Her bekleme süresi için şunu sınar:
//   1. Bu süre kadar crank'te kalırım. Bu sürede tehdit tablodaki kadar yol alır, ben de ona crank kapanmamla yaklaşırım.
//   2. Sonra out dönüşü yaparım. Dönüş out planındaki süre kadar sürer. Bu sırada tehdit yol almaya devam eder,
//      ben de out planındaki kadar yaklaşırım.
//   3. Sonra out planındaki kaçış hızıyla kaçarım. Tehdit bitene kadar kapatabileceği en büyük yol,
//      dönüş sonundaki aradan kısaysa kaçabilirim.
// Kaçabildiğim en uzun bekleme süresini döndürür. Kaçamadığım ilk süreden sonra aramayı bırakır.
// Kaçış payı burada yok; kararlar decide::break_time_left_with_margin_s ile payı düşer.
//   Parametre: own: Benim uçağım. picture.out (out planı) bu adımda hesaplanmış olmalıdır.
//              threat: Bana gelen füze. Mesafesi ve uçuş süresi bu adımda güncellenmiş olmalıdır.
//   Döndürür:  Crank'te kalabileceğim en uzun süre (s). Şimdi bile kaçamıyorsam boş döndürür.
//              Tehdit, dönüşümü bitirmeden ölüyorsa, tehdidin ömrü boyunca kaçabildiğim en uzun süreyi döndürür.
std::optional<double> trade::latest_break_time_left_s(const Aircraft& own, const Missile& threat)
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
    while (can_escape && threat_flight_time_s + crank_time_s + out_turn_time_s < table.flight_end_s)
    {
        const double break_flight_time_s = threat_flight_time_s + crank_time_s;           // crank'i bıraktığım an tehdidin uçuş süresi
        const double turn_end_flight_time_s = break_flight_time_s + out_turn_time_s;      // dönüşü bitirdiğim an tehdidin uçuş süresi

        const double threat_path_in_crank_nm = missile_geometry::flown_distance_nm(table, break_flight_time_s) - missile_geometry::flown_distance_nm(table, threat_flight_time_s);
        const double gap_at_break_nm = gap_now_nm - threat_path_in_crank_nm - travel_distance_nm(my_crank_closing_kt, crank_time_s);
        const double threat_path_in_turn_nm = missile_geometry::flown_distance_nm(table, turn_end_flight_time_s) - missile_geometry::flown_distance_nm(table, break_flight_time_s);
        const double gap_after_turn_nm = gap_at_break_nm - threat_path_in_turn_nm - out_turn_approach_nm;
        const double threat_reach_in_escape_nm = missile_geometry::most_closed_nm(table, turn_end_flight_time_s, -escape_kt);

        can_escape = (threat_reach_in_escape_nm < gap_after_turn_nm);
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
//   Döndürür:  Tehdit bitene kadar kapatabileceği en büyük yol aradaki mesafeden kısaysa true döndürür.
bool trade::crank_defends(const Aircraft& own, const Missile& threat)
{
    const double gap_now_nm = threat.target.range_nm - feet_to_nmile(threat.profile.blast_radius_ft);
    const double threat_reach_nm = missile_geometry::most_closed_nm(threat.profile.flight_table, threat.flight_time_s, engagement::crank_own_closure_kt(own));
    const bool is_defended = (threat_reach_nm < gap_now_nm);
    return is_defended;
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
//   Parametre: enemy: Düşman uçağı. Crank kapanması onun profilinden ve hızından hesaplanır.
//              my_missile: Havadaki füzem. Mesafesi, pitbull durumu ve uçuş süresi bu adımda güncellenmiş olmalıdır.
//   Döndürür:  Pitbull'a kalan süre (s). Füzem zaten pitbull olduysa 0 döndürür.
//              Füzem bitene kadar pitbull mesafesine gelemezse boş döndürür.
std::optional<double> trade::my_pitbull_time_left_if_enemy_cranks_s(const Aircraft& enemy, const Missile& my_missile)
{
    std::optional<double> pitbull_time_left = 0.0;
    if (!my_missile.target.is_pitbull)
    {
        const double gap_nm = my_missile.target.range_nm - my_missile.profile.pitbull_range_nm;
        pitbull_time_left = missile_geometry::time_to_close_s(my_missile.profile.flight_table, my_missile.flight_time_s, engagement::crank_own_closure_kt(enemy), gap_nm);
    }
    return pitbull_time_left;
}

// Şimdi atarsam füzemin kaç saniye sonra pitbull olacağını hesaplar.
//   Parametre: own: Benim uçağım. Ana silahımın uçuş tablosu ve düşmana mesafem kullanılır.
//              enemy_closing_kt: Düşmanın bana (füzeme) doğru hızı (kt). Senaryoyu bu seçer: bugünkü ya da crank'teki hızı.
//   Döndürür:  Pitbull'a kalan süre (s). Füze bitene kadar pitbull mesafesine gelemezse boş döndürür.
std::optional<double> trade::pitbull_time_left_if_fire_now_s(const Aircraft& own, double enemy_closing_kt)
{
    const MissileProfile& missile = own.profile.main_weapon;
    const double gap_nm = own.picture.range_3d_nm - missile.pitbull_range_nm;
    const std::optional<double> pitbull_time_left = missile_geometry::time_to_close_s(missile.flight_table, 0.0, enemy_closing_kt, gap_nm);
    return pitbull_time_left;
}

// Crank'te güvenle kalabileceğim süreyi hesaplar: en geç kaçış anından emniyet payını düşer.
//   Parametre: own: Benim uçağım. picture.trade bu adımda hesaplanmış olmalıdır.
//              safety_s: Emniyet payı (s). Kararlar verir.
//   Döndürür:  Süre (s). Şimdi bile kaçamıyorsam ya da süre paydan kısaysa boş döndürür: kaçış anı geldi.
std::optional<double> trade::safe_break_time_left_s(const Aircraft& own, double safety_s)
{
    const std::optional<double> latest_break_time_left_s = own.picture.trade.latest_break_time_left_s;
    std::optional<double> safe_break_time_left;
    if (latest_break_time_left_s && *latest_break_time_left_s >= safety_s)
    {
        safe_break_time_left = *latest_break_time_left_s - safety_s;
    }
    return safe_break_time_left;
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
