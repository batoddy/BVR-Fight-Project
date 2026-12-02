#include "control/fsm/decisions_fsm.hpp"

#include <optional>

#include "calculations/trade.hpp"
#include "control/conditions.hpp"
#include "model/missile.hpp"

// Politika sayıları (ESCAPE_SAFETY_NM ...) decisions_fsm.hpp'de: kaynaksız, testte ayarlanacak; görev konsepti gelince göreve bağlanacak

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

// Sıra: atacak füzem kalmadı → Reassess; istediğim atış noktasındayım ve burun limitindeyim → at; yoksa yaklaş.
Decision<FireAction, ApproachMethod> decide::fire_timing(const Aircraft& own)
{
    const bool is_enemy_cold = condition::enemy_cold(own);
    const bool is_at_fire_point = condition::in_desired_fire_range(own, FIRE_OFFSET_NM);
    const bool is_nose_in_fire_limit = condition::in_fire_ata_limit(own, FIRING_ATA_LIMIT_DEG);

    Decision<FireAction, ApproachMethod> decision = {FireAction::HoldFire, "atış noktasına yaklaşıyorum", ApproachMethod::PurePursuit};
    if (own.weapons.missiles_left() == 0)
    {
        decision = {FireAction::ReassessMidEngagement, "atacak füzem kalmadı"};
    }
    else if (is_at_fire_point && is_nose_in_fire_limit)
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
    const std::optional<double> time_to_dor_s = trade::time_to_exit_range_in_crank_s(own, own.picture.dor_nm);
    const std::optional<double> my_pitbull_time_left_s = (my_missile != nullptr) ? my_missile->target.pitbull_time_left_s : std::nullopt;
    const bool is_pitbull_after_dor = (time_to_dor_s && (!my_pitbull_time_left_s
                                       || *my_pitbull_time_left_s > *time_to_dor_s + LATE_PITBULL_MARGIN_S));   // DOR'a varmadan (payla) pitbull olmuyor; boşsa hiç olmuyor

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
    else if (is_pitbull_after_dor)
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

    const std::optional<double> latest_break_time_left_s = (threat != nullptr) ? trade::latest_break_time_left_s(own, *threat, ESCAPE_SAFETY_NM) : std::nullopt;   // t_kritik, mesafe payıyla
    const std::optional<double> threat_pitbull_time_left_s = (threat != nullptr) ? trade::threat_pitbull_time_left_if_i_crank_s(own, *threat) : std::nullopt;   // senaryo: ben crank
    const std::optional<double> my_pitbull_time_left_s = (my_missile != nullptr) ? trade::my_pitbull_time_left_if_enemy_cranks_s(own, *my_missile) : std::nullopt;   // senaryo: düşman crank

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

// Sırayla: tehdit etkisiz → kaçış zorunlu → pitbull füzem yetişiyor → istediğim menzilde at/dön → crank sönümlüyorsa crank → zaman payı varsa pursuit → son pencerede at/dön → kaç
// Senaryo: tehdit için "ben crank" (latest_break_time_left_s, crank_defends), füzem için "ikimiz crank".
Decision<TradeAction, TradeManeuver> decide::trade_decision(const Aircraft& own)
{
    const Missile* threat = own.picture.threat;
    const Missile* my_missile = own.weapons.active_missile();

    const std::optional<double> latest_break_time_left_s = (threat != nullptr) ? trade::latest_break_time_left_s(own, *threat, ESCAPE_SAFETY_NM) : std::nullopt;
    const bool crank_defends = (threat != nullptr && trade::crank_defends(own, *threat, ESCAPE_SAFETY_NM));
    const bool can_crank_defend_after_fire = (threat != nullptr && trade::crank_defends_after_turn_to_fire(own, *threat, ESCAPE_SAFETY_NM, FIRING_ATA_LIMIT_DEG));
    const std::optional<double> fire_slack_s = (threat != nullptr) ? trade::fire_slack_time_s(own, *threat, ESCAPE_SAFETY_NM, FIRING_ATA_LIMIT_DEG) : std::nullopt;
    const double my_catch_if_fire_now_nm = trade::my_catch_margin_if_fire_now_nm(own);

    const bool is_threat_gone = (!condition::has_active_threat_if_i_go_hot(own));   // hot payı: Trade pursuit de uçar, çıkışı Reassess_Mid → Commit'e gidebilir
    const bool is_threat_pitbull = (threat != nullptr && threat->target.is_pitbull);
    const bool is_escape_required_now = ((is_threat_pitbull || !latest_break_time_left_s) && !crank_defends);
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
    const bool should_fire_at_last_window = (has_missile_to_fire && can_support_if_fire_now);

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
    else if (should_drain_with_crank)
    {
        decision = {TradeAction::KeepTrading, "uzaktayım, crank tehdidi sönümlüyor", TradeManeuver::Crank};
    }
    else if (should_close_in_with_pursuit)
    {
        decision = {TradeAction::KeepTrading, "zaman payım var: atış menziline yaklaşıyorum", TradeManeuver::PurePursuit};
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

Decision<ColdDefenseAction> decide::keep_cold_defending(const Aircraft& own)
{
    // TODO: YARIM — drag / notch seçimi yok. "Tehdit bitti" crank payıyla; Recommit'ten önce After_Defence hot payına bakar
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
    const bool is_enemy_cold = (condition::enemy_aspect(own) == Aspect::Cold);
    const bool is_in_dor = (condition::in_dor(own));

    Decision<AfterMyMissileAction> decision = {AfterMyMissileAction::Out, "düşman hot, DOR içindeyim: out"};
    if (is_enemy_hit)
    {
        decision = {AfterMyMissileAction::Abort, "düşman vuruldu"};
    }
    else if (has_catching_pitbull_missile && double_shooting && has_missile_to_fire && !is_enemy_cold && !is_in_dor)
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
    else if (!is_in_dor)
    {
        decision = {AfterMyMissileAction::Reengage, "düşman hot, DOR dışındayım: tekrar angajman"};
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
    else if (condition::has_active_threat_if_i_go_hot(own))
    {
        decision = {AfterOutAction::Wait, "tehdit hot'ta yetişebilir: açılmaya devam"};
    }
    return decision;
}

// Kaçarak savunma bitti (ColdDefend'den): tehdit etkisiz kaldı, düşman arkamda.
// Sırayla: düşman vuruldu → füzem kalmadı → temas kayboldu → pitbull füzem yetişiyor: bekle → MRR içinde: açıl → recommit
Decision<AfterDefenseAction> decide::next_after_defence(const Aircraft& own)
{
    const Missile* my_missile = own.weapons.active_missile();

    const bool is_enemy_hit = (own.picture.enemy_health <= 0.0);
    const bool has_catching_pitbull_missile = (my_missile != nullptr && my_missile->target.is_pitbull
                                               && my_missile->target.catch_margin_nm >= -CATCH_SHORTFALL_TOLERANCE_NM);

    Decision<AfterDefenseAction> decision = {AfterDefenseAction::Recommit, "MRR dışındayım: recommit"};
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
    else if (!condition::beyond_mrr(own))
    {
        decision = {AfterDefenseAction::KeepRunning, "MRR içindeyim: açılmaya devam"};
    }
    else if (condition::has_active_threat_if_i_go_hot(own))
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


