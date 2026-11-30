#include "control/fsm/decisions_fsm.hpp"

#include <algorithm>
#include <cmath>
#include <optional>

#include "calculations/engagement.hpp"
#include "common/formulas.hpp"
#include "control/conditions.hpp"
#include "model/missile.hpp"

namespace //TODO::  şimdi burada kalsın daha sonra missile_geometry'e taşınacak
{
    constexpr double CATCH_SHORTFALL_TOLERANCE_NM = 0.5;   // NM, füzem bundan fazla eksik kalıyorsa destek bırakılır; ufak hatada bırakılmaz
    constexpr double FIRE_OFFSET_NM = 1.0;   // NM, TR'nin bu kadar dışında atılır
    constexpr double LATE_PITBULL_MARGIN_S = 5.0;   // s, füzem çıkış mesafesine varmamdan bu kadar sonrasına kadar pitbull olacaksa yetişiyor sayılır; 1-2 s'lik farkla bırakılmaz

    bool is_pitbull_before_exit_range(const Aircraft& own, const Missile& my_missile, double exit_range_nm)   // füzem, ben exit_range_nm'ye varana kadar (LATE_PITBULL_MARGIN_S payıyla) pitbull olur mu
    {
        const std::optional<double> pitbull_time_left_s = my_missile.target.pitbull_time_left_s;
        const double closure_kt = engagement::crank_closure_kt(own);   // destekte crank'teyim (TR ile aynı)

        bool is_before_exit_range = true;
        if (!pitbull_time_left_s || closure_kt <= 0.0)
        {
            is_before_exit_range = true;   // pitbull hesaplanamıyor ya da düşmana yaklaşmıyorum: geç kalıyor diyemem
        }
        else
        {
            const double distance_to_exit_range_nm = std::max(0.0, own.picture.range_3d_nm - exit_range_nm);   // mesafenin içindeysem 0
            const double time_to_exit_range_s = travel_time_s(distance_to_exit_range_nm, closure_kt);
            is_before_exit_range = (*pitbull_time_left_s <= time_to_exit_range_s + LATE_PITBULL_MARGIN_S);
        }
        return is_before_exit_range;
    }

}

// ========================================================================================================
// KESİNTİLER
// ========================================================================================================

// Üst kural (txt): enemy_range ≤ MAR → Abort. Füze bitmesi reassess'lerde ayrıca Abort'a gider.
Decision<AbortDecision> decide::is_abort_needed(const Aircraft& own)
{
    Decision<AbortDecision> decision = {AbortDecision::KeepEngaging, "MAR dışındayım"};
    if (condition::in_mar(own))
    {
        decision = {AbortDecision::Abort, "MAR ihlali"};
    }
    return decision;
}

// ========================================================================================================
// COMMIT  —  ilk atış noktası: TR + görevin erken atış payı (Pk ikinci aşamada)
// ========================================================================================================

// Sıra: atacak füzem kalmadı → Reassess; atış noktasındayım (cold: R_cold, hot/flank/beam: WEZ ve TR + ofset) ve burun limitindeyim → at; yoksa yaklaş.
Decision<FireAction, ApproachMethod> decide::fire_timing(const Aircraft& own)
{
    const double firing_ata_deg_limit = 15.0;
    const bool is_enemy_cold = (condition::enemy_aspect(own) == Aspect::Cold);
    const bool is_at_tail_fire_point = (condition::enemy_in_my_r_cold(own));                                                        // cold: tail WEZ
    const bool is_at_front_fire_point = (condition::enemy_in_my_wez(own) && condition::enemy_in_my_tr_plus(own, FIRE_OFFSET_NM));   // hot/flank/beam: TR + ofset
    const bool is_at_fire_point = (is_enemy_cold) ? is_at_tail_fire_point : is_at_front_fire_point;
    const bool is_enemy_in_fire_limit = (std::abs(own.picture.ata_deg) <= firing_ata_deg_limit);   

    Decision<FireAction, ApproachMethod> decision = {FireAction::HoldFire, "atış noktasına yaklaşıyorum", ApproachMethod::PurePursuit};
    if (own.weapons.missiles_left() == 0)
    {
        decision = {FireAction::ReassessMidEngagement, "atacak füzem kalmadı"};
    }
    else if (is_at_fire_point && is_enemy_in_fire_limit)
    {
        decision = {FireAction::FireAndSupport, (is_enemy_cold) ? "düşman cold, tail WEZ'de" : "TR + ofsete girdim"};
    }
    return decision;
}

// ========================================================================================================
// SUPPORT  —  füzem havada, tehdit yok
// ========================================================================================================

// Öncelik sırasıyla: DOR → füze uçmadı → füze bitti → pitbull → yetişemiyor → pitbull DOR'dan sonra.
// TODO: supporttan ne zaman çıkılacağı görevden seçilebilen üst policy olacak (görev konsepti); şimdilik sıra sabit
Decision<SupportAction> decide::when_to_stop_support(const Aircraft& own)
{
    const Missile* my_missile = own.weapons.active_missile(); //TODO:: bu aktif missile nın handle edilmesi lazım atılan füzenın takip edilmesi ve onun üzerinden işlem yapılması lazım havada 2 füze varken kafayı yiyebilir.

    Decision<SupportAction> decision = {SupportAction::KeepSupporting, "destek sürüyor"};
    if (condition::in_dor(own)) // değiştirilebilir !!
    {
        decision = {SupportAction::Out, "DOR'a ulaşıldı"};
    }
    else if (own.weapons.launch_pending())
    {
        decision = {SupportAction::KeepSupporting, "füzem henüz uçmadı"};
    }
    else if (my_missile == nullptr)
    {
        decision = {SupportAction::ReassessMidEngagement, "füzem bitti"};
    }
    else if (my_missile->target.is_pitbull)
    {
        decision = {SupportAction::ReassessMidEngagement, "füzem pitbull"};
    }
    else if (my_missile->target.catch_margin_nm < -CATCH_SHORTFALL_TOLERANCE_NM)
    {
        decision = {SupportAction::ReassessMidEngagement, "füzem düşmana yetişemiyor"};
    }
    else if (!is_pitbull_before_exit_range(own, *my_missile, own.picture.dor_nm))
    {
        decision = {SupportAction::Out, "füzem DOR'dan önce pitbull olamıyor"};
    }
    return decision;
}

// ========================================================================================================
// SUPPORT_W_THREAT  —  füzem havada, bana gelen füze de var
// ========================================================================================================

// Sırayla: füzem uçmadı → füzem bitti / pitbull / yetişemiyor → tehdit etkisiz → tehdit pitbull ya da kaçış anı geçti → desteğe devam → kaç
// Senaryo: tehdit için "ben crank", füzem için "ikimiz crank".
Decision<SupportWithThreatAction> decide::when_to_stop_support_with_threat(const Aircraft& own)
{
    const Missile* threat = own.picture.threat;
    const Missile* my_missile = own.weapons.active_missile();

    const std::optional<double> latest_break_time_left_s = own.picture.trade.latest_break_time_left_s;
    const std::optional<double> my_pitbull_time_left_s = own.picture.trade.my_pitbull_time_left_if_enemy_cranks_s;      // senaryo: ikimiz crank (bugünkü: my_missile->target.pitbull_time_left_s)
    const std::optional<double> threat_pitbull_time_left_s = own.picture.trade.threat_pitbull_time_left_if_i_crank_s;   // senaryo: ben crank (bugünkü: threat->target.pitbull_time_left_s)

    const bool is_threat_gone = (!condition::has_active_threat(own));
    const bool is_threat_pitbull = (threat != nullptr && threat->target.is_pitbull);
    const bool is_my_pitbull_before_threat = (my_pitbull_time_left_s && threat_pitbull_time_left_s
                                              && *my_pitbull_time_left_s <= *threat_pitbull_time_left_s);   // füzem tehditten önce aktif olur
    const bool is_my_pitbull_before_break = (my_pitbull_time_left_s && latest_break_time_left_s
                                             && *my_pitbull_time_left_s <= *latest_break_time_left_s);      // füzem kaçmam gerekmeden pitbull olur

    Decision<SupportWithThreatAction> decision = {SupportWithThreatAction::ColdDefend, "füzem vaktinde pitbull olmuyor: kaç"};
    if (own.weapons.launch_pending())
    {
        decision = {SupportWithThreatAction::KeepSupporting, "füzem henüz uçmadı"};
    }
    else if (my_missile == nullptr)
    {
        decision = {SupportWithThreatAction::ReassessMidEngagement, "füzem bitti"};
    }
    else if (my_missile->target.is_pitbull)
    {
        decision = {SupportWithThreatAction::ReassessMidEngagement, "füzem pitbull"};
    }
    else if (my_missile->target.catch_margin_nm < -CATCH_SHORTFALL_TOLERANCE_NM)
    {
        decision = {SupportWithThreatAction::ReassessMidEngagement, "füzem düşmana yetişemiyor"};
    }
    else if (is_threat_gone)
    {
        decision = {SupportWithThreatAction::Support, "tehdit etkisiz kaldı: desteğe devam"};
    }
    else if (!latest_break_time_left_s)
    {
        decision = {SupportWithThreatAction::ColdDefend, (is_threat_pitbull) ? "tehdit pitbull: kaç" : "kaçış anı geldi: kaç"};
    }
    else if (is_my_pitbull_before_threat || is_my_pitbull_before_break)
    {
        decision = {SupportWithThreatAction::KeepSupporting, (is_my_pitbull_before_threat) ? "füzem tehditten önce pitbull olur" : "füzem kaçmam gerekmeden pitbull olur"};
    }
    return decision;
}


// ========================================================================================================
// TRADE  —  bana tehlikeli füze geliyor, desteklediğim füzem yok
// ========================================================================================================

// Sırayla: tehdit etkisiz → tehdit pitbull ya da kaçış anı geçti → pitbull füzem yetişiyor → şimdi at → yaklaş → crank ile savun → kaç
// Senaryo: tehdit için "ben crank" (latest_break_time_left_s, crank_defends), füzem için "ikimiz crank".
// "Atabilirim" şimdilik ATA sınırı içermez; TurnToFire eklenecek. TODO: pursuit ↔ crank gidip gelmesi için histerezis.
Decision<TradeAction, TradeManeuver> decide::trade_decision(const Aircraft& own)
{
    const TradePicture& trade_picture = own.picture.trade;
    const Missile* threat = own.picture.threat;
    const Missile* my_missile = own.weapons.active_missile();

    const std::optional<double> latest_break_time_left_s = trade_picture.latest_break_time_left_s;
    const std::optional<double> my_pitbull_time_left_if_fire_now_s = trade_picture.my_pitbull_time_left_if_fire_now_enemy_cranks_s;   // senaryo: ikimiz crank (bugünkü: my_pitbull_time_left_if_fire_now_s)

    const bool is_threat_gone = (!condition::has_active_threat(own));
    const bool is_threat_pitbull = (threat != nullptr && threat->target.is_pitbull);
    const bool has_catching_pitbull_missile = (my_missile != nullptr && my_missile->target.is_pitbull
                                               && my_missile->target.catch_margin_nm >= -CATCH_SHORTFALL_TOLERANCE_NM);   // ikinci atış yok
    const bool has_missile_to_fire = (own.weapons.missiles_left() > 0);
    const bool is_enemy_in_wez = (condition::enemy_in_my_wez(own));
    const bool is_fire_in_time = (my_pitbull_time_left_if_fire_now_s && latest_break_time_left_s
                                  && *my_pitbull_time_left_if_fire_now_s <= *latest_break_time_left_s);   // şimdi atarsam kaçmam gerekmeden pitbull olur

    Decision<TradeAction, TradeManeuver> decision = {TradeAction::ColdDefend, "savunamıyorum: kaç"};
    if (is_threat_gone)
    {
        decision = {TradeAction::ThreatGone, "tehdit etkisiz kaldı"};
    }
    else if (is_threat_pitbull || !latest_break_time_left_s)
    {
        decision = {TradeAction::ColdDefend, (is_threat_pitbull) ? "tehdit pitbull: kaç" : "kaçış anı geldi: kaç"};
    }
    else if (has_catching_pitbull_missile)
    {
        decision = (trade_picture.crank_defends) ? Decision<TradeAction, TradeManeuver>{TradeAction::KeepTrading, "pitbull füzem yetişiyor, crank savunuyor", TradeManeuver::Crank}
                                                 : Decision<TradeAction, TradeManeuver>{TradeAction::ColdDefend, "pitbull füzem yetişiyor, crank savunmuyor: kaç"};
    }
    else if (has_missile_to_fire && is_enemy_in_wez && is_fire_in_time)
    {
        decision = {TradeAction::FireAndSupportWithThreat, "şimdi atarsam kaçmadan pitbull olur"};
    }
    else if (has_missile_to_fire && !is_enemy_in_wez)
    {
        decision = {TradeAction::KeepTrading, "WEZ dışındayım, kaçış anına vakit var: yaklaş", TradeManeuver::PurePursuit};
    }
    else if (has_missile_to_fire && trade_picture.crank_defends)
    {
        decision = {TradeAction::KeepTrading, "atmak istiyorum, crank savunuyor", TradeManeuver::Crank};
    }
    return decision;
}

// ========================================================================================================
// COLD DEFEND  —  kaç
// ========================================================================================================

Decision<ColdDefenseAction> decide::keep_cold_defending(const Aircraft& own)
{
    // TODO: YARIM — "füze etkisiz" has_active_threat ile aynı tanım (tehlikeli füze tanımı sonra); drag / notch seçimi yok
    Decision<ColdDefenseAction> decision = {ColdDefenseAction::KeepRunning, "tehdit sürüyor: kaçmaya devam"};
    if (!condition::has_active_threat(own))
    {
        decision = {ColdDefenseAction::EndDefense, "tehdit kalmadı"};
    }
    return decision;
}



// ========================================================================================================
// COLD  —  cold ops: MRR'ye açıl, recommit anını bekle
// ========================================================================================================


// ========================================================================================================
// CHASE  —  İmha, düşman kaçıyor
// ========================================================================================================

Decision<ChaseAction, ApproachMethod> decide::keep_chasing(const Aircraft& own)
{
    // TODO: BOŞ — nasıl kovalayacağım, menzile girdi mi, ne zaman atacağım, düşman hot'a döndü mü, ne zaman bırakacağım
    // GEÇİCİ — BAKILACAK: PROGRAM ÇÖKMESİN DİYE HEP BIRAKIYOR
    Decision<ChaseAction, ApproachMethod> decision = {ChaseAction::GiveUp, "GEÇİCİ: kovalama kararı yazılmadı"};
    return decision;
}

// ========================================================================================================
// REASSESS  —  taahhüt bitti: savunma, destek ya da kovalama
// ========================================================================================================

// Angajman ortası: füzem bitti, pitbull oldu ya da yetişemiyor. //puanlamalı karar
Decision<AfterMyMissileAction> decide::next_after_my_missile(const Aircraft& own)
{
    // TODO: füzem varken karar yazılmadı: 2. atış (Reengage) / Out / …; şimdilik geçici olarak Out
    Decision<AfterMyMissileAction> decision = {AfterMyMissileAction::Out, "füzem var: karar henüz yazılmadı"};
    if (own.weapons.missiles_left() == 0)
    {
        decision = {AfterMyMissileAction::Abort, "atacak füzem kalmadı: kaçıyorum"};
    }
    return decision;
}

// Out tamamlandı, güvendeyim. //puanlamalı karar
Decision<AfterOutAction> decide::recommit_or_leave(const Aircraft& own)
{
    Decision<AfterOutAction> decision = {AfterOutAction::Recommit, "MRR dışındayım: recommit"};
    if (own.weapons.missiles_left() == 0)
    {
        decision = {AfterOutAction::Abort, "atacak füzem kalmadı"};
    }
    else if (own.picture.range_3d_nm > own.profile.radar_range_nm)
    {
        decision = {AfterOutAction::Abort, "düşman radar menzilimin dışında: temas kayboldu"};
    }
    else if (!condition::beyond_mrr(own))
    {
        decision = {AfterOutAction::Wait, "MRR içindeyim: açılmaya devam"};
    }
    return decision;
}

// Kaçarak savunma bitti (ColdDefend'den): tehdit etkisiz kaldı.
Decision<AfterDefenseAction, ApproachMethod> decide::next_after_defence(const Aircraft& own)
{
    // TODO: KARAR BOŞ — atacak füzem kalmadı → Abort (kaç); refire_timing Fire → FireAndSupport; Out'un koşulu; beklerken Approach + yaklaşma yolu
    // GEÇİCİ — BAKILACAK: PROGRAM ÇÖKMESİN DİYE FÜZEM VARSA OUT (SONRA AFTER_OUT → RECOMMIT), YOKSA ABORT
    Decision<AfterDefenseAction, ApproachMethod> decision = {AfterDefenseAction::Out, "GEÇİCİ: savunma sonrası karar yazılmadı"};
    if (own.weapons.missiles_left() == 0)
    {
        decision = {AfterDefenseAction::Abort, "atacak füzem kalmadı"};
    }
    return decision;
}

Decision<RefireAction> decide::refire_timing(const Aircraft& own)
{
    // TODO: KARAR BOŞ — düşmanın ve benim durumuma göre şimdi mi atarım, beklerim mi (Reassess_Mid de kullanabilir)
    // GEÇİCİ — BAKILACAK: PROGRAM ÇÖKMESİN DİYE HEP BEKLE (ŞU AN HİÇBİR YERDEN ÇAĞRILMIYOR)
    Decision<RefireAction> decision = {RefireAction::HoldFire, "GEÇİCİ: tekrar atış kararı yazılmadı"};
    return decision;
}

// Düşman cold'a döndü.
Decision<EnemyColdAction> decide::chase_or_let_go(const Aircraft& own)
{
    // TODO: BOŞ — kovalamaya değer mi: menzil, düşman hızı, füzem var mı
    // GEÇİCİ — BAKILACAK: PROGRAM ÇÖKMESİN DİYE HEP BIRAKIYOR (ABORT)
    Decision<EnemyColdAction> decision = {EnemyColdAction::Abort, "GEÇİCİ: kovalama kararı yazılmadı"};
    return decision;
}


