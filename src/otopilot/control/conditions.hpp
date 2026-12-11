#pragma once

#include "model/aircraft.hpp"

// Bir uçağın burnunun diğer uçağa göre durumu. Yalnız açının büyüklüğüne bakılır; sağ/sol ayrılmaz.
enum class Aspect
{
    Hot,     // |açı| <= 30°: burnu karşıya dönük, üstüne geliyor
    Flank,   // 30° < |açı| <= 70°: çaprazdan geliyor
    Beam,    // 70° < |açı| <= 110°: yana uçuyor
    Cold,    // |açı| > 110°: sırtı dönük, uzaklaşıyor
};

// Otopilot geçiş koşulları: isimli, saf sorgular. Karar yapısı (switch, karar ağacı, ...) değişse de
// koşullar aynı kalır. own'un picture, weapons ve tehdit uçuş bilgilerini okur; durum değiştirmez.
namespace condition
{
    bool in_mar(const Aircraft& own);              // menzil MAR'ımın içinde: şimdi out yapmazsam kaçamayabilirim
    bool in_dor(const Aircraft& own);              // menzil DOR'umun içinde
    bool enemy_in_my_wez(const Aircraft& own);     // düşman benim WEZ'imde
    bool enemy_in_my_tr_plus(const Aircraft& own, double extra_nm);   // menzil ≤ TR + extra_nm; TR yoksa false
    bool enemy_in_my_msr(const Aircraft& own);     // menzil ≤ MSR (weapons.enemy_in_msr)
    bool enemy_in_my_r_cold(const Aircraft& own);  // menzil ≤ R_cold'um: kaçan düşmana füzem yetişir
    bool in_desired_fire_range(const Aircraft& own, double tr_offset_nm);     // istediğim atış menzilindeyim: cold'da R_cold, diğerlerinde WEZ ve MSR < menzil ≤ TR + tr_offset_nm
    bool in_fire_ata_limit(const Aircraft& own, double fire_ata_limit_deg);   // burnum atış açısı içinde: |ATA| ≤ fire_ata_limit_deg
    bool beyond_mrr(const Aircraft& own);          // menzil ≥ MRR: recommit yapıp atarsam sonraki out'ta kaçabilirim
    bool beyond_drr(const Aircraft& own);          // menzil ≥ DRR: recommit yapınca TR dışında kalıp DOR destekli atabilirim
    Aspect enemy_aspect(const Aircraft& own);      // düşmanın burnu bana göre (picture.ta_deg)
    Aspect my_aspect(const Aircraft& own);         // benim burnum düşmana göre (picture.ata_deg)
    bool enemy_cold(const Aircraft& own);          // düşman kaçıyor: Cold bandı (TA > 110°)
    bool enemy_hot(const Aircraft& own);           // düşman bana dönük: Hot ya da Flank (TA ≤ 70°); aradaki Beam bandı histerezis
    bool has_live_missile(const Aircraft& own);    // atış emrim bekliyor ya da aktif füzem var (weapons.launch_pending, active_missile)
    bool out_of_missiles(const Aircraft& own);     // atılacak füzem kalmadı ve canlı füzem yok
    bool has_alive_threat(const Aircraft& own);                                                                    // bana gelen havada füze var (kilitli ya da inertial; picture.threats)
    bool is_dangerous_threat(const Aircraft& own, const Missile& threat);                                          // hot (0°): füzeye doğru uçsam güdümlü tehdit yetişebiliyor
    bool is_dangerous_threat(const Aircraft& own, const Missile& threat, double ata_deg, double safety_nm = 0.0);  // verilen ATA açısında (örn. crank) güdümlü tehdit safety_nm payıyla yetişebiliyor
    bool has_active_threat(const Aircraft& own);                                                                   // hot (0°): threats içinde bana yetişebilen güdümlü tehdit var
    bool has_active_threat(const Aircraft& own, double ata_deg, double safety_nm = 0.0);                           // verilen ATA açısında threats içinde safety_nm payıyla yetişebilen güdümlü tehdit var
    bool supporting(const Aircraft& own, double shortfall_tolerance_nm);                                           // atış emrim bekliyor ya da yetişebilen aktif füzem henüz pitbull değil
}
