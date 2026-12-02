#pragma once

#include <optional>

#include "model/aircraft.hpp"
#include "model/missile.hpp"

// Trade hesapları: bana gelen füzeye karşı crank'te ne kadar kalabilirim, füzem ne zaman pitbull olur. Saf fonksiyonlar.
// Kararlar gerektiğinde çağırır; sonuçlar picture'da tutulmaz. Politika sayısı (escape_safety_nm) kararlardan gelir.
// Füzeler uçuş tablosuyla uçar (missile_geometry). Crank kapanması: benim için engagement::crank_own_closure_kt(own),
// düşman için own.picture.enemy_crank_closing_kt.
// Yaklaşım: tehdidin bana geldiği hat ile düşmanın bana göre hattı aynı kabul edilir.
namespace trade
{
    // Bana gelen füze; senaryo: ben crank'teyim
    std::optional<double> latest_break_time_left_s(const Aircraft& own, const Missile& threat, double escape_safety_nm);   // s, t_kritik: crank'te en fazla bu kadar kalıp kaçarsam füze arkamda en az escape_safety_nm'de biter; şimdi bile kaçamıyorsam yok
    bool crank_defends(const Aircraft& own, const Missile& threat, double escape_safety_nm);                               // crank'te kalırsam füze bana en az escape_safety_nm kala biter
    bool crank_defends_after_turn_to_fire(const Aircraft& own, const Missile& threat, double escape_safety_nm, double fire_ata_limit_deg);   // burnumu atış açısına çevirip ateş ettikten sonra crank'te kalırsam tehdit en az escape_safety_nm kala biter
    std::optional<double> threat_pitbull_time_left_if_i_crank_s(const Aircraft& own, const Missile& threat);              // s, tehdidin pitbull'a kalan süresi; pitbull ise 0, erişemezse yok

    // Benim füzem; senaryo: düşman crank'te
    std::optional<double> my_pitbull_time_left_if_enemy_cranks_s(const Aircraft& own, const Missile& my_missile);         // s, havadaki füzemin pitbull'a kalan süresi; pitbull ise 0, erişemezse yok
    std::optional<double> my_pitbull_time_left_if_fire_now_s(const Aircraft& own);                                        // s, şimdi atarsam pitbull'a kalan süre; erişemezse yok
    double my_catch_margin_if_fire_now_nm(const Aircraft& own);                                                            // NM, şimdi atarsam düşman crank'teyken füzemin yetişme payı; + yetişir, − yetişemez
    std::optional<double> fire_slack_time_s(const Aircraft& own, const Missile& threat, double escape_safety_nm, double fire_ata_limit_deg);   // s, son kaçış anı − (atış açısına dönüş + pitbull süresi); erişemez ya da kaçamazsam yok

    // Destek; senaryo: ben crank'teyim
    std::optional<double> time_to_exit_range_in_crank_s(const Aircraft& own, double exit_range_nm);                       // s, çıkış mesafesine varma süresi; içindeysem 0, yaklaşmıyorsam yok
}
