#include "control/fsm/decisions_fsm.hpp"

#include <algorithm>
#include <cmath>
#include <optional>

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
        const double closure_kt = own.picture.closure_kt;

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
// REASSESS  —  taahhüt bitti: savunma, destek ya da kovalama
// ========================================================================================================

// Angajman ortası: füzem bitti, pitbull oldu ya da yetişemiyor. //puanlamalı karar
Decision<AfterMyMissileAction> decide::next_after_my_missile(const Aircraft& own)
{
    // TODO: füzem varken karar yazılmadı: 2. atış (Reengage) / Out / …; şimdilik geçici olarak Out
    Decision<AfterMyMissileAction> decision = {AfterMyMissileAction::Out, "füzem var: karar henüz yazılmadı"};
    if (condition::out_of_missiles(own))
    {
        decision = {AfterMyMissileAction::Abort, "Füze Kalmadı"};
    }
    return decision;
}

// Out tamamlandı, güvendeyim. //puanlamalı karar
Decision<AfterOutAction> decide::recommit_or_leave(const Aircraft& own)
{
    // TODO: BOŞ — recommit etmek mi istiyorum, angajmanı mı bırakıyorum (ne zaman/nasıl dönüleceği recommit_timing'de)

}

// Savunma bitti: füze öldü ya da etkisiz kaldı.
Decision<AfterDefenseAction> decide::next_after_defence(const Aircraft& own)
{
    // TODO: BOŞ — etkisiz füze (yetişemiyor/zararsız) havadayken ne yapılacağı da burada (recommit, out sürdürme, bekleme)

}

// Düşman cold'a döndü.
Decision<EnemyColdAction> decide::chase_or_let_go(const Aircraft& own)
{
    // TODO: BOŞ — kovalamaya değer mi: menzil, düşman hızı, füzem var mı

}


// Havada füzem yoksa riske göre karşı atış; füzem pitbull değilse TRADE; diğer durumda savunma. //puanlamalı karar
Decision<ThreatResponse> decide::trade_or_defend(const Aircraft& own)
{
    // TODO: BOŞ — havada füzem yoksa karşı atış mı savunma mı; füzem pitbull değilse Trade

}

// ========================================================================================================
// COMMIT  —  ilk atış noktası: TR + görevin erken atış payı (Pk ikinci aşamada)
// ========================================================================================================

// Sıra: atacak füzem kalmadı → Reassess; atış noktasındayım (cold: R_cold, hot/flank/beam: WEZ ve TR + ofset) ve burun limitindeyim → at; yoksa yaklaş.
Decision<FireAction, ApproachMethod> decide::fire_timing(const Aircraft& own)
{
    const bool is_enemy_cold = (condition::enemy_aspect(own) == Aspect::Cold);
    const bool is_at_tail_fire_point = (condition::enemy_in_my_r_cold(own));                                                        // cold: tail WEZ
    const bool is_at_front_fire_point = (condition::enemy_in_my_wez(own) && condition::enemy_in_my_tr_plus(own, FIRE_OFFSET_NM));   // hot/flank/beam: TR + ofset
    const bool is_at_fire_point = (is_enemy_cold) ? is_at_tail_fire_point : is_at_front_fire_point;
    const bool is_enemy_in_fire_limit = (std::abs(own.picture.ata_deg) <= own.profile.radar_gimbal_deg);   // radar hedefi görüyor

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
    if (condition::in_dor(own))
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

Decision<SupportWithThreatAction> decide::when_to_stop_support_with_threat(const Aircraft& own)
{
    // TODO: BOŞ — üst kurallar sağlandı mı (→ Defend), füzem pitbull/lost mu (→ ReassessMidEngagement)

}


// ========================================================================================================
// TRADE —  iki füze havada, benimki pitbull değil
// ========================================================================================================

// Crank'i en geç t_kritik'te bırakırım:  t_kritik = t_vur_tehdit − (out dönüşü + pay)
//   A  (her risk)    : t_pb_ben ≤ t_kritik                              füzem kritik andan önce pitbull
//   B2 (Dengeli+)    : t_kritik_düşman < t_pb_tehdit ve
//                      t_kritik_düşman + pay < t_kritik                düşman benden önce kırmak zorunda, füzesi ölür
//                      t_kritik_düşman = t_vur_ben − (düşmanın out dönüşü + pay)
//   B1 (Riskli)      : t_vur_ben + pay < t_pb_tehdit                    füzem tehdit pitbull olmadan vurur
// Tehdit zaten pitbull ise yalnız A. Hiçbiri tutmazsa da t_kritik'e kadar crank sürer: bu sırada düşman kırabilir.
Decision<TradeAction, ApproachMethod> decide::trade_break_point(const Aircraft& own)
{
    // TODO: BOŞ — füzem var: pitbull mu, düşman füzesinden önce pitbull'a sokar mıyım (A/B1/B2); yok: trade_hesapla, şimdi/sonra atış, nasıl yaklaşacağım
    void();
}

// ========================================================================================================
// DEFEND  —  hot defend (crank) mı cold defend (out) mı
// ========================================================================================================

Decision<FireIntent> decide::want_to_fire_at_enemy(const Aircraft& own)
{
    // TODO: BOŞ — düşmana füze atmak istiyor muyum
    void();
}

// Sıra: füze etkisiz → EndDefense; atmak istiyorum ve crank ile savunabiliyorum → (trade'i kazanır hale geldiysem FireAndSupportWithThreat) HotDefend; değilse ColdDefend.
// Drag / Notch şimdilik seçenek olarak duruyor.
Decision<DefenseType> decide::defense_type(const Aircraft& own)
{
    // TODO: BOŞ — "füze etkisiz" has_active_threat ile aynı tanım; "trade'i kazanır hale geldim" Trade'in "şimdi atarsam yetişir mi" hesabıyla aynı
    void();
}



// ========================================================================================================
// COLD  —  cold ops: MRR'ye açıl, recommit anını bekle
// ========================================================================================================

// Recommit kaçış payı (picture.threat_recommit_margin_nm): havada bana gelen füze varken dönsem yetişir mi.
Decision<RecommitAction> decide::recommit_timing(const Aircraft& own, bool gave_up_chase)
{
    // TODO: BOŞ — şimdi recommit edebilir miyim (Wait / Recommit), nasıl recommit edeceğim
    void();
}

// ========================================================================================================
// CHASE  —  İmha, düşman kaçıyor
// ========================================================================================================

Decision<ChaseAction, ApproachMethod> decide::keep_chasing(const Aircraft& own)
{
    // TODO: BOŞ — nasıl kovalayacağım, menzile girdi mi, ne zaman atacağım, düşman hot'a döndü mü, ne zaman bırakacağım
    void();
}
