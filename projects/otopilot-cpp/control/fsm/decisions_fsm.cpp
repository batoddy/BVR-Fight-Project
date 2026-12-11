#include "control/fsm/decisions_fsm.hpp"

#include <optional>

#include "calculations/engagement.hpp"
#include "calculations/missile_geometry.hpp"
#include "calculations/trade.hpp"
#include "control/conditions.hpp"
#include "model/missile.hpp"

// Politika sayıları (ESCAPE_SAFETY_NM ...) decisions_fsm.hpp'de: kaynaksız, testte ayarlanacak; görev konsepti gelince göreve bağlanacak

namespace
{
    bool has_pitbull_threat_in_crank(const Aircraft& own, double crank_ata_deg, double escape_safety_nm)
    {
        bool is_any_pitbull = false;
        for (const Missile* threat : own.picture.threats)
        {
            if (threat->target.is_pitbull && condition::is_dangerous_threat(own, *threat, crank_ata_deg, escape_safety_nm))
            {
                is_any_pitbull = true;
            }
        }
        return is_any_pitbull;
    }

    // Düşman cold ise MRR'de, hot ise önce DRR'de; DRR_RECOMMIT_WAIT_MAX_S dolduysa MRR'de recommit izni verir.
    bool is_ready_to_recommit_range(const Aircraft& own, double wait_elapsed_s)
    {
        const bool is_cold_or_timed_out = (condition::enemy_cold(own) || wait_elapsed_s >= decide::DRR_RECOMMIT_WAIT_MAX_S);
        const bool is_at_drr = condition::beyond_drr(own);
        const bool is_at_mrr = (is_cold_or_timed_out && condition::beyond_mrr(own));
        const bool is_ready = (is_at_drr || is_at_mrr);
        return is_ready;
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

// Sıra: atacak füzem kalmadı → Reassess; MSR içindeyim → Out; atış bandındayım ve burun limitindeyim → TR içindeyse MAR destekli, dışındaysa DOR destekli at; yoksa yaklaş.
Decision<FireAction, ApproachMethod> decide::fire_timing(const Aircraft& own)
{
    const bool is_enemy_cold = condition::enemy_cold(own);
    const bool is_too_close_for_shot = (!is_enemy_cold && (!own.weapons.msr_nm.has_value() || condition::enemy_in_my_msr(own)));
    const bool is_at_fire_point = condition::in_desired_fire_range(own, FIRE_OFFSET_NM);
    const bool is_nose_in_fire_limit = condition::in_fire_ata_limit(own, FIRING_ATA_LIMIT_DEG);
    const bool is_inside_tr = (!is_enemy_cold && own.weapons.enemy_in_tr);

    Decision<FireAction, ApproachMethod> decision = {FireAction::HoldFire, "atış noktasına yaklaşıyorum", ApproachMethod::PurePursuit};
    if (own.weapons.missiles_left() == 0)
    {
        decision = {FireAction::ReassessMidEngagement, "atacak füzem kalmadı"};
    }
    else if (is_too_close_for_shot)
    {
        decision = {FireAction::Out, "MSR içindeyim: mesafe açmak için out"};
    }
    else if (is_at_fire_point && is_nose_in_fire_limit && is_inside_tr)
    {
        decision = {FireAction::FireAndSupportMar, "TR-MSR bandındayım: MAR destekli atış"};
    }
    else if (is_at_fire_point && is_nose_in_fire_limit)
    {
        decision = {FireAction::FireAndSupportDor, (is_enemy_cold) ? "düşman cold, tail WEZ'de" : "TR + ofsete girdim"};
    }
    return decision;
}

// ========================================================================================================
// SUPPORT  —  füzem havada, tehdit yok
// ========================================================================================================

// Öncelik sırasıyla: çıkış sınırı (DOR ya da MAR + pay) → füze uçmadı → füze bitti → pitbull → yetişemiyor → pitbull çıkış sınırından sonra.
Decision<SupportAction> decide::when_to_stop_support(const Aircraft& own, SupportExit exit_mode)
{
    const Missile* my_missile = own.weapons.active_missile(); //TODO:: bu aktif missile nın handle edilmesi lazım atılan füzenın takip edilmesi ve onun üzerinden işlem yapılması lazım havada 2 füze varken kafayı yiyebilir.
    const bool is_mar_exit = (exit_mode == SupportExit::Mar);
    const double current_exit_nm = (is_mar_exit) ? (own.picture.mar_nm + SUPPORT_MAR_MARGIN_NM) : own.picture.dor_nm;
    const double crank_exit_nm = (is_mar_exit) ? (own.picture.crank_mar_nm + SUPPORT_MAR_MARGIN_NM) : own.picture.crank_dor_nm;
    const bool is_in_exit_range = (own.picture.range_3d_nm <= current_exit_nm);
    const std::optional<double> time_to_exit_s = trade::time_to_exit_range_in_crank_s(own, crank_exit_nm);
    const std::optional<double> my_pitbull_time_left_s = (my_missile != nullptr) ? my_missile->target.pitbull_time_left_s : std::nullopt;
    const bool is_pitbull_after_exit = (time_to_exit_s && (!my_pitbull_time_left_s
                                        || *my_pitbull_time_left_s > *time_to_exit_s + LATE_PITBULL_MARGIN_S));   // çıkış mesafesine varmadan (payla) pitbull olmuyor; boşsa hiç olmuyor

    Decision<SupportAction> decision = {SupportAction::KeepSupporting, "destek sürüyor"};
    if (is_in_exit_range)
    {
        decision = {SupportAction::Out, (is_mar_exit) ? "MAR + emniyete ulaşıldı" : "DOR'a ulaşıldı"};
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
    else if (is_pitbull_after_exit)
    {
        decision = {SupportAction::Out, (is_mar_exit) ? "füzem MAR'dan önce pitbull olamıyor" : "füzem DOR'dan önce pitbull olamıyor"};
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

    const double crank_ata_deg = engagement::crank_ata_deg(own);
    const double my_crank_closing_kt = engagement::crank_own_closure_kt(own);
    const std::optional<double> latest_break_time_left_s = trade::latest_break_time_left_s(own, ESCAPE_SAFETY_NM);   // t_kritik, tüm crank tehditleri için en dar süre
    const std::optional<double> threat_pitbull_time_left_s = (threat != nullptr) ? missile_geometry::pitbull_time_left_s(*threat, my_crank_closing_kt) : std::nullopt;   // senaryo: ben crank
    const std::optional<double> my_pitbull_time_left_s = (my_missile != nullptr) ? missile_geometry::pitbull_time_left_s(*my_missile, own.picture.enemy_crank_closing_kt) : std::nullopt;   // senaryo: düşman crank

    const bool is_threat_gone = (!condition::has_active_threat(own, crank_ata_deg));
    const bool crank_defends = (!condition::has_active_threat(own, crank_ata_deg, ESCAPE_SAFETY_NM));
    const bool is_threat_pitbull = has_pitbull_threat_in_crank(own, crank_ata_deg, ESCAPE_SAFETY_NM);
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
    else if (crank_defends)
    {
        decision = {SupportWithThreatAction::KeepSupporting, "crank tehdidi sönümlüyor: desteğe devam"};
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

// Sırayla: tehdit etkisiz → kaçış zorunlu → pitbull füzem yetişiyor → istediğim menzilde at/dön → crank sönümlüyorsa crank → zaman payı varsa pursuit → son pencerede at/dön → kaç
// Senaryo: tehdit için "ben crank" (latest_break_time_left_s, crank_defends), füzem için "ikimiz crank".
Decision<TradeAction, TradeManeuver> decide::trade_decision(const Aircraft& own)
{
    const Missile* my_missile = own.weapons.active_missile();

    const double crank_ata_deg = engagement::crank_ata_deg(own);
    const std::optional<double> latest_break_time_left_s = trade::latest_break_time_left_s(own, ESCAPE_SAFETY_NM);
    const bool crank_defends = (!condition::has_active_threat(own, crank_ata_deg, 1.0));
    const bool can_crank_defend_after_fire = trade::crank_defends_after_turn_to_fire(own, ESCAPE_SAFETY_NM, FIRING_ATA_LIMIT_DEG);
    const std::optional<double> fire_slack_s = trade::fire_slack_time_s(own, ESCAPE_SAFETY_NM, FIRING_ATA_LIMIT_DEG);
    const double my_catch_if_fire_now_nm = missile_geometry::catch_margin_nm(own.profile.main_weapon, 0.0, own.picture.range_3d_nm, own.picture.enemy_crank_closing_kt);

    const bool is_threat_gone = (!condition::has_active_threat(own));   // hot (0°) payı: Trade pursuit de uçar, çıkışı Reassess_Mid → Commit'e gidebilir
    const bool is_threat_pitbull = has_pitbull_threat_in_crank(own, crank_ata_deg, ESCAPE_SAFETY_NM);
    const bool is_escape_required_now = (!crank_defends && (is_threat_pitbull || !latest_break_time_left_s));
    const bool has_catching_pitbull_missile = (my_missile != nullptr && my_missile->target.is_pitbull
                                               && my_missile->target.catch_margin_nm >= -CATCH_SHORTFALL_TOLERANCE_NM);   // ikinci atış yok

    const bool has_missile_to_fire = (own.weapons.missiles_left() > 0);
    const bool is_enemy_in_wez = condition::enemy_in_my_wez(own);
    const bool is_at_desired_range = condition::in_desired_fire_range(own, FIRE_OFFSET_NM);
    const bool is_nose_in_fire_limit = condition::in_fire_ata_limit(own, FIRING_ATA_LIMIT_DEG);
    const bool can_my_missile_catch = (my_catch_if_fire_now_nm >= MIN_FIRE_CATCH_MARGIN_NM);
    const bool can_support_if_fire_now = (can_my_missile_catch && (can_crank_defend_after_fire || (fire_slack_s && *fire_slack_s >= 0.0)));
    const bool has_time_to_close_in = (fire_slack_s && *fire_slack_s > FIRE_SLACK_MIN_S);

    const bool should_fire_at_desired_range = (has_missile_to_fire && is_at_desired_range && can_support_if_fire_now);
    const bool should_drain_with_crank = (has_missile_to_fire && !is_at_desired_range && crank_defends);
    const bool should_close_in_with_pursuit = (has_missile_to_fire && is_enemy_in_wez && !is_at_desired_range && has_time_to_close_in);
    const bool should_fire_at_last_window = (has_missile_to_fire && is_enemy_in_wez && can_support_if_fire_now);

    Decision<TradeAction, TradeManeuver> decision = {TradeAction::ColdDefend, "savunamıyorum: kaç"};
    if (is_threat_gone)
    {
        decision = {TradeAction::ThreatGone, "tehdit etkisiz kaldı"};
    }
    else if (is_escape_required_now)
    {
        decision = {TradeAction::ColdDefend, (is_threat_pitbull) ? "tehdit pitbull: kaç" : "kaçış anı geldi: kaç"};
    }
    else if (has_catching_pitbull_missile)
    {
        decision = (crank_defends) ? Decision<TradeAction, TradeManeuver>{TradeAction::KeepTrading, "pitbull füzem yetişiyor, crank savunuyor", TradeManeuver::Crank}
                                   : Decision<TradeAction, TradeManeuver>{TradeAction::ColdDefend, "pitbull füzem yetişiyor, crank savunmuyor: kaç"};
    }
    else if (should_fire_at_desired_range && is_nose_in_fire_limit)
    {
        decision = {TradeAction::FireAndSupportWithThreat, "istediğim menzildeyim: ateş"};
    }
    else if (should_fire_at_desired_range)
    {
        decision = {TradeAction::KeepTrading, "istediğim menzildeyim: atış için burun çeviriyorum", TradeManeuver::TurnToFire};
    }
    else if (should_close_in_with_pursuit)
    {
        decision = {TradeAction::KeepTrading, "zaman payım var: atış menziline yaklaşıyorum", TradeManeuver::PurePursuit};
    }
    else if (should_drain_with_crank)
    {
        decision = {TradeAction::KeepTrading, "uzaktayım, crank tehdidi sönümlüyor", TradeManeuver::Crank};
    }
    else if (should_fire_at_last_window && is_nose_in_fire_limit)
    {
        decision = {TradeAction::FireAndSupportWithThreat, "son güvenli pencere: ateş"};
    }
    else if (should_fire_at_last_window)
    {
        decision = {TradeAction::KeepTrading, "son güvenli pencere: atış için burun çeviriyorum", TradeManeuver::TurnToFire};
    }
    else if (crank_defends)
    {
        decision = {TradeAction::KeepTrading, "atış penceresi yok, crank savunuyor", TradeManeuver::Crank};
    }
    return decision;
}

// ========================================================================================================
// COLD DEFEND  —  kaç
// ========================================================================================================

Decision<ColdDefenseAction> decide::keep_cold_defending(const Aircraft& own, bool is_out_turn_done)
{
    // İlk dönüş out ile yapılır; dönüş bitince tehdit sürüyorsa drag ile füzeye sırt dönülür.
    Decision<ColdDefenseAction> decision = {ColdDefenseAction::Drag, "tehdit sürüyor: drag ile kaçmaya devam"};
    if (!condition::has_active_threat(own, engagement::crank_ata_deg(own)))
    {
        decision = {ColdDefenseAction::EndDefense, "tehdit kalmadı"};
    }
    else if (!is_out_turn_done)
    {
        decision = {ColdDefenseAction::KeepRunning, "ilk kaçış dönüşü: out"};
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

// Angajman ortası: füzem bitti, pitbull oldu ya da yetişemiyor; ya da Trade'de tehdit etkisiz kaldı.
// Sırayla: düşman vuruldu → pitbull füzem yetişiyor (çift atış / izle / out) → füzem kalmadı → düşman cold → hot: DOR dışında tekrar angajman, içinde out
Decision<AfterMyMissileAction> decide::next_after_my_missile(const Aircraft& own)
{
    const bool double_shooting = true;   // true: pitbull füzem yetişirken düşman hot ve DOR dışındaysam izlemeden 2. füzeyi atarım; false: önce sonucu izlerim
    const Missile* my_missile = own.weapons.active_missile();

    const bool is_enemy_hit = (own.picture.enemy_health <= 0.0);
    const bool has_catching_pitbull_missile = (my_missile != nullptr && my_missile->target.is_pitbull
                                               && my_missile->target.catch_margin_nm >= -CATCH_SHORTFALL_TOLERANCE_NM);
    const bool has_missile_to_fire = (own.weapons.missiles_left() > 0);
    const bool is_enemy_cold = condition::enemy_cold(own);
    const bool is_in_dor = condition::in_dor(own);
    const bool can_reengage_front = (own.weapons.msr_nm.has_value() && !condition::enemy_in_my_msr(own));

    Decision<AfterMyMissileAction> decision = {AfterMyMissileAction::Out, "düşman hot, MSR içindeyim: out"};
    if (is_enemy_hit)
    {
        decision = {AfterMyMissileAction::Abort, "düşman vuruldu"};
    }
    else if (has_catching_pitbull_missile && double_shooting && has_missile_to_fire && !is_enemy_cold && can_reengage_front)
    {
        decision = {AfterMyMissileAction::Reengage, "çift atış: pitbull füzem yetişiyor, ikinciyi atıyorum"};
    }
    else if (has_catching_pitbull_missile && !is_in_dor)
    {
        decision = {AfterMyMissileAction::Watch, "pitbull füzem yetişiyor: crank'le izliyorum"};
    }
    else if (has_catching_pitbull_missile)
    {
        decision = {AfterMyMissileAction::Out, "pitbull füzem yetişiyor, DOR içindeyim: out"};
    }
    else if (!has_missile_to_fire)
    {
        decision = {AfterMyMissileAction::Abort, "atacak füzem kalmadı"};
    }
    else if (is_enemy_cold)
    {
        decision = {AfterMyMissileAction::Reengage, "düşman cold: baskı için yaklaşıyorum"};
    }
    else if (can_reengage_front)
    {
        decision = {AfterMyMissileAction::Reengage, "düşman hot, MSR dışındayım: tekrar angajman"};
    }
    return decision;
}

// Out tamamlandı, güvendeyim. //puanlamalı karar
Decision<AfterOutAction> decide::recommit_or_leave(const Aircraft& own, double wait_elapsed_s)
{
    const bool is_waiting_for_drr = (!condition::enemy_cold(own) && wait_elapsed_s < DRR_RECOMMIT_WAIT_MAX_S);
    const char* recommit_reason = (condition::beyond_drr(own)) ? "DRR dışındayım: recommit" : "MRR dışındayım: recommit";
    Decision<AfterOutAction> decision = {AfterOutAction::Recommit, recommit_reason};
    if (own.weapons.missiles_left() == 0)
    {
        decision = {AfterOutAction::Abort, "atacak füzem kalmadı"};
    }
    else if (condition::has_active_threat(own, 0.0, ESCAPE_SAFETY_NM))
    {
        decision = {AfterOutAction::Wait, "tehdit hot'ta yetişebilir: açılmaya devam"};
    }
    else if (own.picture.range_3d_nm > own.profile.radar_range_nm)
    {
        decision = {AfterOutAction::Abort, "düşman radar menzilimin dışında: temas kayboldu"};
    }
    else if (!is_ready_to_recommit_range(own, wait_elapsed_s))
    {
        decision = {AfterOutAction::Wait, (is_waiting_for_drr) ? "DRR içindeyim: açılmaya devam" : "MRR içindeyim: açılmaya devam"};
    }

    return decision;
}

// Kaçarak savunma bitti (ColdDefend'den): tehdit etkisiz kaldı, düşman arkamda.
// Sırayla: düşman vuruldu → füzem kalmadı → pitbull füzem yetişiyor: bekle → DRR/MRR içinde: açıl → tehdit hot'ta yetişebilir: açıl → recommit
Decision<AfterDefenseAction> decide::next_after_defence(const Aircraft& own, double wait_elapsed_s)
{
    const Missile* my_missile = own.weapons.active_missile();

    const bool is_enemy_hit = (own.picture.enemy_health <= 0.0);
    const bool has_catching_pitbull_missile = (my_missile != nullptr && my_missile->target.is_pitbull
                                               && my_missile->target.catch_margin_nm >= -CATCH_SHORTFALL_TOLERANCE_NM);
    const bool is_waiting_for_drr = (!condition::enemy_cold(own) && wait_elapsed_s < DRR_RECOMMIT_WAIT_MAX_S);
    const char* recommit_reason = (condition::beyond_drr(own)) ? "DRR dışındayım: recommit" : "MRR dışındayım: recommit";

    Decision<AfterDefenseAction> decision = {AfterDefenseAction::Recommit, recommit_reason};
    if (is_enemy_hit)
    {
        decision = {AfterDefenseAction::Abort, "düşman vuruldu"};
    }
    else if (own.weapons.missiles_left() == 0)
    {
        decision = {AfterDefenseAction::Abort, "atacak füzem kalmadı"};
    }
    else if (has_catching_pitbull_missile)
    {
        decision = {AfterDefenseAction::KeepRunning, "pitbull füzem yetişiyor: sonucu bekliyorum"};
    }
    else if (!is_ready_to_recommit_range(own, wait_elapsed_s))
    {
        decision = {AfterDefenseAction::KeepRunning, (is_waiting_for_drr) ? "DRR içindeyim: açılmaya devam" : "MRR içindeyim: açılmaya devam"};
    }
    else if (condition::has_active_threat(own, 0.0, ESCAPE_SAFETY_NM))
    {
        decision = {AfterDefenseAction::KeepRunning, "tehdit hot'ta yetişebilir: açılmaya devam"};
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
    Decision<EnemyColdAction> decision = {EnemyColdAction::Chase, "GEÇİCİ: kovalama kararı yazılmadı"};
    return decision;
}


