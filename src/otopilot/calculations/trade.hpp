#pragma once

#include <optional>

struct Aircraft;   // model/aircraft.hpp; picture.hpp bu dosyayı içerdiği için burada yalnız ileri bildirim
struct Missile;    // model/missile.hpp

// Trade ve Support_w_Threat kararlarının ortak sayıları | World::update (trade::)
// Bugünkü kapanmayla olan değerler füze bilgisinde (missile.target.pitbull_time_left_s ...); burada yalnız senaryolar var.
// Tehdit: picture.threat (en tehlikeli füze). Tehdit yoksa tehditle ilgili alanlar boş kalır.
struct TradePicture
{
    std::optional<double> latest_break_time_left_s;                  // s, t_kritik: crank'te en fazla bu kadar kalıp sonra out ile kaçabilirim; şimdi bile kaçamıyorsam yok
    bool crank_defends = false;                                      // crank'te kalırsam tehdit bana yetişemiyor
    std::optional<double> threat_pitbull_time_left_if_i_crank_s;     // s, ben crank'teyken tehdidin pitbull'a kalan süresi
    std::optional<double> my_pitbull_time_left_if_enemy_cranks_s;    // s, havadaki füzemin, düşman crank'teyken pitbull'a kalan süresi
    std::optional<double> my_pitbull_time_left_if_fire_now_s;        // s, şimdi atarsam, düşman bugünkü gibi gelirse pitbull'a kalan süre
    std::optional<double> my_pitbull_time_left_if_fire_now_enemy_cranks_s;   // s, şimdi atarsam, düşman crank'teyken pitbull'a kalan süre
};

// Trade hesapları: bana gelen füzeye karşı crank'te ne kadar kalabilirim, füzem ne zaman pitbull olur. Saf fonksiyonlar.
// Füzeler uçuş tablosuyla uçar (missile_geometry::time_to_close_s). Crank kapanması engagement::crank_own_closure_kt.
// Yaklaşım: tehdidin bana geldiği hat ile düşmanın bana göre hattı aynı kabul edilir.
namespace trade
{
    std::optional<double> latest_break_time_left_s(const Aircraft& own, const Missile& threat);                       // s, t_kritik; şimdi bile kaçamıyorsam yok
    bool crank_defends(const Aircraft& own, const Missile& threat);                                                    // crank'te kalırsam tehdit bana yetişemiyor
    std::optional<double> threat_pitbull_time_left_if_i_crank_s(const Aircraft& own, const Missile& threat);          // s, ben crank'teyken tehdidin pitbull'a kalan süresi
    std::optional<double> my_pitbull_time_left_if_enemy_cranks_s(const Aircraft& enemy, const Missile& my_missile);   // s, havadaki füzemin, düşman crank'teyken pitbull'a kalan süresi
    std::optional<double> pitbull_time_left_if_fire_now_s(const Aircraft& own, double enemy_closing_kt);              // s, şimdi atarsam pitbull'a kalan süre; düşman bana enemy_closing_kt ile gelir
    std::optional<double> safe_break_time_left_s(const Aircraft& own, double safety_s);                               // s, picture.trade.latest_break_time_left_s − safety_s; boşsa kaçış anı geldi
    std::optional<double> time_to_exit_range_in_crank_s(const Aircraft& own, double exit_range_nm);                   // s, crank'le desteklerken exit_range_nm'ye varma süresi; içindeysem 0, yaklaşmıyorsam yok
}
