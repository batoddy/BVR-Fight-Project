#include "control/fsm/otopilot_fsm.hpp"
#include "control/conditions.hpp"

namespace
{
    constexpr double FLANK_TA_DEG = 40.0;   // derece, düşmanın burnunun sağı; KULLANIM.md örneği. TODO: açı kararla gelecek
}

void OtopilotFSM::step(Aircraft& own)
{
    if (state_ != OtopilotState::Abort)
    {
        check_abort(own);
    }
    check_threat(own);

    switch (state_)
    {
    case OtopilotState::Commit: step_commit(own); break;
    case OtopilotState::Support: step_support(own); break;
    case OtopilotState::Support_w_Threat: step_support_w_threat(own); break;
    case OtopilotState::Trade: step_trade(own); break;
    case OtopilotState::HotDefend: step_hot_defend(own); break;
    case OtopilotState::ColdDefend: step_cold_defend(own); break;
    case OtopilotState::Out: step_out(own); break;
    case OtopilotState::Chase: step_chase(own); break;
    case OtopilotState::Recommit: step_recommit(own); break;
    case OtopilotState::ReassessMidEngagement: step_reassess_mid_engagement(own); break;
    case OtopilotState::ReassessAfterOut: step_reassess_after_out(own); break;
    case OtopilotState::ReassessAfterDefence: step_reassess_after_defence(own); break;
    case OtopilotState::ReassessEnemyCold: step_reassess_enemy_cold(own); break;
    case OtopilotState::Abort: step_abort(own); break;
    }
    own.state = state_name(state_);   // kayıt için: step sonundaki durum
}


void OtopilotFSM::step_commit(Aircraft& own)
{
    // TODO: YARIM karar — yaklaşma şimdilik hep PurePursuit
    const Decision<FireAction, ApproachMethod> decision = decide::fire_timing(own);

    switch (decision.choice)
    {
    case FireAction::HoldFire:
        fly_approach(own, decision.method);   // txt "0- Nasıl yaklaşacağım?"
        break;

    case FireAction::FireAndSupport:
        go_to(own, OtopilotState::Support, " COMMIT -> FIRE & SUPPORT", decision.reason);
        own.weapons.fire();
        break;

    case FireAction::ReassessMidEngagement:
        go_to(own, OtopilotState::ReassessMidEngagement, " COMMIT -> REASSESS_MID_ENGAGEMENT", decision.reason);
        break;
    }

}

void OtopilotFSM::step_support(Aircraft& own) // TODO: supportta çıkış mesafe sınırı ayarlanabilir yapılacak - şuan DOR isterse MAR da olabilir
{
    maneuvers_.fly(own, maneuvers_.crank);
    
    const Decision<SupportAction> decision = decide::when_to_stop_support(own);

    switch (decision.choice)
    {
    case SupportAction::KeepSupporting:
        break;

    case SupportAction::Out:
        go_to(own, OtopilotState::Out, " SUPPORT -> OUT", decision.reason);
        break;

    case SupportAction::ReassessMidEngagement:
        go_to(own, OtopilotState::ReassessMidEngagement, " SUPPORT -> REASSESS_MID_ENGAGEMENT", decision.reason);
        break;
    }
}

void OtopilotFSM::step_support_w_threat(Aircraft& own)
{
    maneuvers_.fly(own, maneuvers_.crank);
    // TODO: BOŞ karar — üst kurallar, füzem pitbull/lost
    const Decision<SupportWithThreatAction> decision = decide::when_to_stop_support_with_threat(own);

    switch (decision.choice)
    {
    case SupportWithThreatAction::KeepSupporting:
        break;

    case SupportWithThreatAction::ReassessMidEngagement:
        go_to(own, OtopilotState::ReassessMidEngagement, " SUPPORT_W_THREAT -> REASSESS_MID_ENGAGEMENT", decision.reason);
        break;

    case SupportWithThreatAction::ColdDefend:   // kaçma zamanı geldi
        go_to(own, OtopilotState::ColdDefend, " SUPPORT_W_THREAT -> COLD_DEFEND", decision.reason);
        break;
    }
}

void OtopilotFSM::step_trade(Aircraft& own)
{
    // TODO: BOŞ karar — füzem var: pitbull mu, önce pitbull'a sokar mıyım; yok: trade_hesapla
    const Decision<TradeAction, ApproachMethod> decision = decide::trade_break_point(own);

    switch (decision.choice)
    {
    case TradeAction::WaitToFire:   // şimdi atarsam yetişmiyor, yaklaşmaya devam
        fly_approach(own, decision.method);   // flank mı pursuit mi, karar seçti
        break;

    case TradeAction::FireAndSupportWithThreat:   // şimdi atarsam yetişiyor
        go_to(own, OtopilotState::Support_w_Threat, " TRADE -> FIRE & SUPPORT_W_THREAT", decision.reason);
        own.weapons.fire();
        break;

    case TradeAction::SupportWithThreat:   // füzem düşman füzesinden önce ya da vurulmadan önce pitbull olur
        go_to(own, OtopilotState::Support_w_Threat, " TRADE -> SUPPORT_W_THREAT", decision.reason);
        break;

    case TradeAction::HotDefend:    // atarsam vuramam ama atmak istiyorum
        go_to(own, OtopilotState::HotDefend, " TRADE -> HOT_DEFEND", decision.reason);
        break;

    case TradeAction::ColdDefend:   // pitbull'a sokamadan kaçmam gerekiyor ya da füzem pitbull
        go_to(own, OtopilotState::ColdDefend, " TRADE -> COLD_DEFEND", decision.reason);
        break;
    }
}

void OtopilotFSM::step_hot_defend(Aircraft& own)
{
    // TODO: BOŞ karar — füze etkisiz mi, trade'i kazandım mı, crank yetiyor mu
    const Decision<HotDefenseAction> decision = decide::keep_hot_defending(own);

    switch (decision.choice)
    {
    case HotDefenseAction::KeepCranking:
        maneuvers_.fly(own, maneuvers_.crank);
        break;

    case HotDefenseAction::FireAndSupportWithThreat:   // füze etkisiz olmadan trade'i kazandım
        go_to(own, OtopilotState::Support_w_Threat, " HOT_DEFEND -> FIRE & SUPPORT_W_THREAT", decision.reason);
        own.weapons.fire();
        break;

    case HotDefenseAction::GoCold:   // crank yetmiyor
        go_to(own, OtopilotState::ColdDefend, " HOT_DEFEND -> COLD_DEFEND", decision.reason);
        break;

    case HotDefenseAction::EndDefense:   // füze etkisiz: savaş planı
        go_to(own, OtopilotState::ReassessAfterDefence, " HOT_DEFEND -> REASSESS_AFTER_DEFENCE", decision.reason);
        break;
    }
}

void OtopilotFSM::step_cold_defend(Aircraft& own)   // HotDefend'e geri dönüş yok
{
    // TODO: DİKKAT döngü — "füze etkisiz" has_active_threat ile aynı tanım olmalı; yoksa Reassess'te check_threat uçağı yeniden Trade'e atar
    const Decision<ColdDefenseAction> decision = decide::keep_cold_defending(own);

    switch (decision.choice)
    {
    case ColdDefenseAction::KeepRunning:
        maneuvers_.fly(own, maneuvers_.out);   // düşmanı kuyruğa al, kaç
        break;

    case ColdDefenseAction::Drag:   // şimdilik seçenek olarak duruyor
        maneuvers_.fly(own, maneuvers_.drag);
        break;

    case ColdDefenseAction::Notch:   // şimdilik seçenek olarak duruyor
        maneuvers_.fly(own, maneuvers_.notch);
        break;

    case ColdDefenseAction::EndDefense:   // füze etkisiz: açıl, recommit ya da bırak
        go_to(own, OtopilotState::ReassessAfterOut, " COLD_DEFEND -> REASSESS_AFTER_OUT", decision.reason);
        break;
    }
}

void OtopilotFSM::step_out(Aircraft& own)
{
    maneuvers_.fly(own, maneuvers_.out);
    const bool turn_done = (maneuvers_.out.status(own) == ManeuverStatus::Done);   // düşman arkamda

    if (turn_done && condition::has_active_threat(own)) // TODO: buraya hıza göre değil de bana gelene kadar hızı düşecek olanları da ekleyebiliriz, bakılacak
    {
        go_to(own, OtopilotState::ColdDefend, " OUT -> COLD_DEFEND", "out bitti, tehdit sürüyor");
    }
    else if (turn_done)
    {
        go_to(own, OtopilotState::ReassessAfterOut, " OUT -> REASSESS_AFTER_OUT", "out bitti");
    }
}

void OtopilotFSM::step_chase(Aircraft& own) // bakılacak
{
    // TODO: BOŞ karar — nasıl kovalayacağım, menzile girdi mi, düşman döndü mü, ne zaman bırakacağım
    const Decision<ChaseAction, ApproachMethod> decision = decide::keep_chasing(own);

    switch (decision.choice)
    {
    case ChaseAction::KeepChasing:
        fly_approach(own, decision.method);
        break;

    case ChaseAction::FireAndSupport:
        go_to(own, OtopilotState::Support, " CHASE -> FIRE & SUPPORT", decision.reason);
        own.weapons.fire();
        break;

    case ChaseAction::EnemyTurnedHot:
        go_to(own, OtopilotState::Commit, " CHASE -> COMMIT", decision.reason);
        break;

    case ChaseAction::GiveUp:   // pes ettim
        go_to(own, OtopilotState::Abort, " CHASE -> ABORT", decision.reason);
        break;
    }
}

void OtopilotFSM::step_recommit(Aircraft& own)   // karar yok: ne zaman recommit edileceğine Reassess karar verdi, burada yalnız dönülür
{
    maneuvers_.fly(own, maneuvers_.recommit);   // kısa taraf, atış açısına
    if (maneuvers_.recommit.status(own) == ManeuverStatus::Done)
    {
        go_to(own, OtopilotState::Commit, " RECOMMIT -> COMMIT", "recommit dönüşü bitti");
    }
}


// ===================================== REASSESS ==================================================================

// Her reassess kendi kararını verir: state amacına ulaştı, sırada ne var.
void OtopilotFSM::step_reassess_mid_engagement(Aircraft& own)
{
    maneuvers_.fly(own, maneuvers_.hold);
    // TODO: YARIM karar — füzem varken geçici olarak Out dönüyor
    const Decision<AfterMyMissileAction> decision = decide::next_after_my_missile(own);
    switch (decision.choice)
    {
    case AfterMyMissileAction::Reengage:
        go_to(own, OtopilotState::Commit, " REASSESS_MID_ENGAGEMENT -> COMMIT", decision.reason);
        break;

    case AfterMyMissileAction::Out:
        go_to(own, OtopilotState::Out, " REASSESS_MID_ENGAGEMENT -> OUT", decision.reason);
        break;

    case AfterMyMissileAction::Abort:
        go_to(own, OtopilotState::Abort, " REASSESS_MID_ENGAGEMENT -> ABORT", decision.reason);
        break;
    }
}

void OtopilotFSM::step_reassess_after_out(Aircraft& own)
{
    maneuvers_.fly(own, maneuvers_.hold);
    // menzil > radar menzili → Abort; füzem kalmadı → Abort; MRR içinde → bekle; yoksa Recommit
    const Decision<AfterOutAction> decision = decide::recommit_or_leave(own);
    switch (decision.choice)
    {
    case AfterOutAction::Wait:   // hold: out yönünde açılmaya devam
        break;

    case AfterOutAction::Recommit:
        go_to(own, OtopilotState::Recommit, " REASSESS_AFTER_OUT -> RECOMMIT", decision.reason);
        break;

    case AfterOutAction::Abort:
        go_to(own, OtopilotState::Abort, " REASSESS_AFTER_OUT -> ABORT", decision.reason);
        break;
    }
}

void OtopilotFSM::step_reassess_after_defence(Aircraft& own)   // hot savunma bitti: savaş planı
{
    // TODO: BOŞ karar — savaş planı, atış anı (refire_timing)
    // TODO: DİKKAT döngü — HotDefend'in EndDefense dediği füze has_active_threat'te hâlâ aktifse check_threat uçağı yeniden Trade'e atar
    const Decision<AfterDefenseAction, ApproachMethod> decision = decide::next_after_defence(own);

    switch (decision.choice)
    {
    case AfterDefenseAction::Approach:   // atış anını bekle
        fly_approach(own, decision.method);
        break;

    case AfterDefenseAction::FireAndSupport:
        go_to(own, OtopilotState::Support, " REASSESS_AFTER_DEFENCE -> FIRE & SUPPORT", decision.reason);
        own.weapons.fire();
        break;

    case AfterDefenseAction::Out:
        go_to(own, OtopilotState::Out, " REASSESS_AFTER_DEFENCE -> OUT", decision.reason);
        break;

    case AfterDefenseAction::Abort:   // atacak füzem kalmadı: kaç
        go_to(own, OtopilotState::Abort, " REASSESS_AFTER_DEFENCE -> ABORT", decision.reason);
        break;
    }
}

void OtopilotFSM::step_reassess_enemy_cold(Aircraft& own)
{
    maneuvers_.fly(own, maneuvers_.hold);
    // TODO: BOŞ karar — kovalamaya değer mi
    const Decision<EnemyColdAction> decision = decide::chase_or_let_go(own);
    switch (decision.choice)
    {
    case EnemyColdAction::Chase:
        go_to(own, OtopilotState::Chase, " REASSESS_ENEMY_COLD -> CHASE", decision.reason);
        break;

    case EnemyColdAction::Abort:
        go_to(own, OtopilotState::Abort, " REASSESS_ENEMY_COLD -> ABORT", decision.reason);
        break;
    }
}
// =================================================================================================================

void OtopilotFSM::check_abort(Aircraft& own)
{
    const Decision<AbortDecision> decision = decide::is_abort_needed(own);
    switch (decision.choice)
    {
    case AbortDecision::KeepEngaging:
        break;

    case AbortDecision::Abort:
        go_to(own, OtopilotState::Abort, " -> ABORT", decision.reason);
        break;
    }
}

void OtopilotFSM::check_threat(Aircraft& own)   // tehdit gelince her zaman Trade; hot mu cold mu savunacağıma Trade karar verir
{
    const bool uninterruptible = (state_ == OtopilotState::Out || state_ == OtopilotState::Abort
                               || state_ == OtopilotState::HotDefend || state_ == OtopilotState::ColdDefend
                               || state_ == OtopilotState::Trade || state_ == OtopilotState::Support_w_Threat);   // tehdit zaten biliniyor

    // TODO: "füze menzili + hızı ≤ kritik mesafe → Out" üst kuralı yok
    if (!uninterruptible && condition::has_active_threat(own))
    {
        go_to(own, OtopilotState::Trade, " -> TRADE", "bana tehlikeli füze geliyor");
    }
}


void OtopilotFSM::step_abort(Aircraft& own)
{
    maneuvers_.fly(own, maneuvers_.out);   // son state: çıkışı yok
}

// ========================================================================================================
// ORTAK
// ========================================================================================================

void OtopilotFSM::fly_approach(Aircraft& own, ApproachMethod method)
{
    switch (method)
    {
    case ApproachMethod::PurePursuit:
        maneuvers_.pursuit.set(PursuitMode::Pure);
        maneuvers_.fly(own, maneuvers_.pursuit);
        break;

    case ApproachMethod::LeadPursuit:
        maneuvers_.pursuit.set(PursuitMode::Lead);
        maneuvers_.fly(own, maneuvers_.pursuit);
        break;

    case ApproachMethod::LagPursuit:
        maneuvers_.pursuit.set(PursuitMode::Lag);
        maneuvers_.fly(own, maneuvers_.pursuit);
        break;

    case ApproachMethod::CollisionPursuit:
        maneuvers_.pursuit.set(PursuitMode::Collision);
        maneuvers_.fly(own, maneuvers_.pursuit);
        break;

    case ApproachMethod::Flank:
        maneuvers_.flank.set(FLANK_TA_DEG);   // TODO: flank TA açısı eklenecek, şimdilik sabit
        maneuvers_.fly(own, maneuvers_.flank);
        break;
    }
}

void OtopilotFSM::go_to(OtopilotState next)
{
    state_ = next;
}

void OtopilotFSM::go_to(Aircraft& own, OtopilotState next, const char* text, const char* reason)
{
    record(own, text, reason);
    state_ = next;
}

void OtopilotFSM::record(Aircraft& own, const char* text, const char* reason) const
{
    own.decision = std::string(text) + " — " + "(" + reason + ")";
}

