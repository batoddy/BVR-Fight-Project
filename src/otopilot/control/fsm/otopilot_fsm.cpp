#include "control/fsm/otopilot_fsm.hpp"

#include "calculations/engagement.hpp"
#include "calculations/trade.hpp"
#include "control/conditions.hpp"

namespace
{
    constexpr double FLANK_TA_DEG = 40.0;   // derece, düşmanın burnunun sağı; KULLANIM.md örneği. TODO: açı kararla gelecek
}

void OtopilotFSM::step(Aircraft& own, double sim_time_s)
{
    transitioned_this_step_ = false;
    if (own.health <= 0.0)
    {
        record(own, "DEAD", "uçak vuruldu");
        own.state = "DEAD";
        return;
    }
    if (state_ != OtopilotState::Abort)
    {
        check_abort(own);
    }
    check_threat(own);

    const bool is_waiting_recommit = (state_ == OtopilotState::ReassessAfterOut || state_ == OtopilotState::ReassessAfterDefence);
    if (!is_waiting_recommit)
    {
        recommit_wait_start_s_.reset();
    }
    if (state_ != OtopilotState::ColdDefend)
    {
        cold_defend_out_done_ = false;
    }

    switch (state_)
    {
    case OtopilotState::Commit: step_commit(own); break;
    case OtopilotState::Support: step_support(own); break;
    case OtopilotState::Support_w_Threat: step_support_w_threat(own); break;
    case OtopilotState::Trade: step_trade(own); break;
    case OtopilotState::ColdDefend: step_cold_defend(own); break;
    case OtopilotState::Out: step_out(own); break;
    case OtopilotState::Chase: step_chase(own); break;
    case OtopilotState::Recommit: step_recommit(own); break;
    case OtopilotState::ReassessMidEngagement: step_reassess_mid_engagement(own); break;
    case OtopilotState::ReassessAfterOut: step_reassess_after_out(own, sim_time_s); break;
    case OtopilotState::ReassessAfterDefence: step_reassess_after_defence(own, sim_time_s); break;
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
        record_keep(own, " COMMIT: YAKLAŞ", decision.reason);
        break;

    case FireAction::FireAndSupportDor:
        support_exit_ = SupportExit::Dor;
        go_to(own, OtopilotState::Support, " COMMIT -> FIRE & SUPPORT (DOR)", decision.reason);
        own.weapons.fire();
        break;

    case FireAction::FireAndSupportMar:
        support_exit_ = SupportExit::Mar;
        go_to(own, OtopilotState::Support, " COMMIT -> FIRE & SUPPORT (MAR)", decision.reason);
        own.weapons.fire();
        break;

    case FireAction::Out:
        go_to(own, OtopilotState::Out, " COMMIT -> OUT", decision.reason);
        break;

    case FireAction::ReassessMidEngagement:
        go_to(own, OtopilotState::ReassessMidEngagement, " COMMIT -> REASSESS_MID_ENGAGEMENT", decision.reason);
        break;
    }

}

void OtopilotFSM::step_support(Aircraft& own)
{
    maneuvers_.fly(own, maneuvers_.crank);
    
    const Decision<SupportAction> decision = decide::when_to_stop_support(own, support_exit_);

    switch (decision.choice)
    {
    case SupportAction::KeepSupporting:
        record_keep(own, " SUPPORT: DESTEĞE DEVAM", decision.reason);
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
    const Decision<SupportWithThreatAction> decision = decide::when_to_stop_support_with_threat(own);

    switch (decision.choice)
    {
    case SupportWithThreatAction::KeepSupporting:
        record_keep(own, " SUPPORT_W_THREAT: DESTEĞE DEVAM", decision.reason);
        break;

    case SupportWithThreatAction::Support:   // tehdit etkisiz kaldı: tehditsiz desteğe devam
        go_to(own, OtopilotState::Support, " SUPPORT_W_THREAT -> SUPPORT", decision.reason);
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
    const Decision<TradeAction, TradeManeuver> decision = decide::trade_decision(own);

    switch (decision.choice)
    {
    case TradeAction::KeepTrading:   // atış anını bekle: yaklaş, crank ile savun ya da atışa burun çevir
        if (decision.method == TradeManeuver::Crank)
        {
            maneuvers_.fly(own, maneuvers_.crank);
            record_keep(own, " TRADE: CRANK", decision.reason);
        }
        else if (decision.method == TradeManeuver::TurnToFire)
        {
            fly_approach(own, ApproachMethod::PurePursuit);
            record_keep(own, " TRADE: TURN TO FIRE", decision.reason);
        }
        else
        {
            fly_approach(own, ApproachMethod::PurePursuit);
            record_keep(own, " TRADE: PURE PURSUIT", decision.reason);
        }
        break;

    case TradeAction::FireAndSupportWithThreat:
        support_exit_ = (!condition::enemy_cold(own) && own.weapons.enemy_in_tr) ? SupportExit::Mar : SupportExit::Dor;
        go_to(own, OtopilotState::Support_w_Threat, " TRADE -> FIRE & SUPPORT_W_THREAT", decision.reason);
        own.weapons.fire();
        break;

    case TradeAction::ColdDefend:
        go_to(own, OtopilotState::ColdDefend, " TRADE -> COLD_DEFEND", decision.reason);
        break;

    case TradeAction::ThreatGone:   // out yapmadan savundum: angajman ortası değerlendirme
        go_to(own, OtopilotState::ReassessMidEngagement, " TRADE -> REASSESS_MID_ENGAGEMENT", decision.reason);
        break;
    }
}

void OtopilotFSM::step_cold_defend(Aircraft& own)   // Trade'e geri dönüş yok
{
    // DİKKAT döngü: her "tehdit bitti" çıkışı, gidilen state'in check_threat payıyla tutarlı olmalı (crank / hot)
    if (maneuvers_.out.status(own) == ManeuverStatus::Done)
    {
        cold_defend_out_done_ = true;
    }
    const Decision<ColdDefenseAction> decision = decide::keep_cold_defending(own, cold_defend_out_done_);

    switch (decision.choice)
    {
    case ColdDefenseAction::KeepRunning:
        maneuvers_.fly(own, maneuvers_.out);   // düşmanı kuyruğa al, kaç
        record_keep(own, " COLD_DEFEND: KAÇ", decision.reason);
        break;

    case ColdDefenseAction::Drag:   // şimdilik seçenek olarak duruyor
        maneuvers_.fly(own, maneuvers_.drag);
        record_keep(own, " COLD_DEFEND: DRAG", decision.reason);
        break;

    case ColdDefenseAction::Notch:   // şimdilik seçenek olarak duruyor
        maneuvers_.fly(own, maneuvers_.notch);
        record_keep(own, " COLD_DEFEND: NOTCH", decision.reason);
        break;

    case ColdDefenseAction::EndDefense:   // out ile savundum: savunma sonrası değerlendirme
        go_to(own, OtopilotState::ReassessAfterDefence, " COLD_DEFEND -> REASSESS_AFTER_DEFENCE", decision.reason);
        break;
    }
}

void OtopilotFSM::step_out(Aircraft& own)
{
    maneuvers_.fly(own, maneuvers_.out);
    const bool turn_done = (maneuvers_.out.status(own) == ManeuverStatus::Done);   // düşman arkamda

    if (turn_done && condition::has_active_threat(own, engagement::crank_ata_deg(own)))   // crank'teyken yetişebilen tehdit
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
        record_keep(own, " CHASE: KOVALA", decision.reason);
        break;

    case ChaseAction::FireAndSupport:
        support_exit_ = SupportExit::Dor;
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
    const Decision<AfterMyMissileAction> decision = decide::next_after_my_missile(own);
    if (decision.choice == AfterMyMissileAction::Watch)
    {
        maneuvers_.fly(own, maneuvers_.crank);   // füzem pitbull: crank'le sonucu izle
    }
    else
    {
        maneuvers_.fly(own, maneuvers_.hold);    // geçiş adımı: yönü tut
    }

    switch (decision.choice)
    {
    case AfterMyMissileAction::Watch:
        record_keep(own, " REASSESS_MID_ENGAGEMENT: İZLE (CRANK)", decision.reason);
        break;

    case AfterMyMissileAction::Reengage:
        go_to(own, OtopilotState::Commit, " REASSESS_MID_ENGAGEMENT -> COMMIT", decision.reason);
        break;

    case AfterMyMissileAction::Out:
        go_to(own, OtopilotState::Out, " REASSESS_MID_ENGAGEMENT -> OUT", decision.reason);
        break;

    case AfterMyMissileAction::EnemyCold:
        go_to(own, OtopilotState::ReassessEnemyCold, " REASSESS_MID_ENGAGEMENT -> REASSESS_ENEMY_COLD", decision.reason);
        break;

    case AfterMyMissileAction::Abort:
        go_to(own, OtopilotState::Abort, " REASSESS_MID_ENGAGEMENT -> ABORT", decision.reason);
        break;
    }
}

void OtopilotFSM::step_reassess_after_out(Aircraft& own, double sim_time_s)
{
    maneuvers_.fly(own, maneuvers_.out);   // düşmanı kuyrukta tutup açılmaya devam (tekrar alçalmaz)
    if (!recommit_wait_start_s_)
    {
        recommit_wait_start_s_ = sim_time_s;
    }
    const double wait_elapsed_s = sim_time_s - *recommit_wait_start_s_;
    // menzil > radar menzili → Abort; füzem kalmadı → Abort; DRR/MRR içinde → bekle; yoksa Recommit
    const Decision<AfterOutAction> decision = decide::recommit_or_leave(own, wait_elapsed_s);
    switch (decision.choice)
    {
    case AfterOutAction::Wait:
        record_keep(own, " REASSESS_AFTER_OUT: BEKLE", decision.reason);
        break;

    case AfterOutAction::Recommit:
        go_to(own, OtopilotState::Recommit, " REASSESS_AFTER_OUT -> RECOMMIT", decision.reason);
        break;

    case AfterOutAction::Abort:
        go_to(own, OtopilotState::Abort, " REASSESS_AFTER_OUT -> ABORT", decision.reason);
        break;
    }
}

void OtopilotFSM::step_reassess_after_defence(Aircraft& own, double sim_time_s)   // kaçarak savunma bitti (ColdDefend'den)
{
    maneuvers_.fly(own, maneuvers_.out);   // kaçış yönünde açılmaya devam (tekrar alçalmaz)
    if (!recommit_wait_start_s_)
    {
        recommit_wait_start_s_ = sim_time_s;
    }
    const double wait_elapsed_s = sim_time_s - *recommit_wait_start_s_;
    const Decision<AfterDefenseAction> decision = decide::next_after_defence(own, wait_elapsed_s);

    switch (decision.choice)
    {
    case AfterDefenseAction::KeepRunning:
        record_keep(own, " REASSESS_AFTER_DEFENCE: AÇILMAYA DEVAM", decision.reason);
        break;

    case AfterDefenseAction::Recommit:
        go_to(own, OtopilotState::Recommit, " REASSESS_AFTER_DEFENCE -> RECOMMIT", decision.reason);
        break;

    case AfterDefenseAction::Abort:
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

void OtopilotFSM::check_threat(Aircraft& own)   // tehdit gelince: kaçış anı geçtiyse ColdDefend; desteklediğim füzem varsa Support_w_Threat, yoksa Trade
{
    const bool uninterruptible = (state_ == OtopilotState::Out || state_ == OtopilotState::Abort
                               || state_ == OtopilotState::ColdDefend || state_ == OtopilotState::Trade
                               || state_ == OtopilotState::Support_w_Threat);   // tehdit zaten biliniyor
    const bool is_flying_hot = (state_ == OtopilotState::Commit || state_ == OtopilotState::Chase
                             || state_ == OtopilotState::Recommit);   // füzeye doğru uçuyorum: hot payı
    const double threat_check_ata_deg = (is_flying_hot) ? 0.0 : engagement::crank_ata_deg(own);   // füzeye doğru uçuyorsam 0° (hot), değilsem crank açısı
    const bool has_threat = condition::has_active_threat(own, threat_check_ata_deg);

    if (!uninterruptible && has_threat)
    {
        const bool crank_defends = (!condition::has_active_threat(own, engagement::crank_ata_deg(own), decide::ESCAPE_SAFETY_NM));
        const bool is_break_time_passed = (!crank_defends && !trade::latest_break_time_left_s(own, decide::ESCAPE_SAFETY_NM));   // kritik mesafe: şimdi kaçmazsam füze payın içinde biter
        if (is_break_time_passed)
        {
            go_to(own, OtopilotState::ColdDefend, " -> COLD_DEFEND", "kaçış anı geldi: kaç");
        }
        else if (condition::supporting(own, decide::CATCH_SHORTFALL_TOLERANCE_NM))   // atış emrim bekliyor ya da yetişebilen aktif füzem henüz pitbull değil
        {
            go_to(own, OtopilotState::Support_w_Threat, " -> SUPPORT_W_THREAT", "desteklerken bana tehlikeli füze geliyor");
        }
        else
        {
            go_to(own, OtopilotState::Trade, " -> TRADE", "bana tehlikeli füze geliyor");
        }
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
    const std::string earlier_decisions = (transitioned_this_step_) ? own.decision + " | " : "";   // aynı step'teki önceki geçişler ezilmesin
    record(own, text, reason);
    own.decision = earlier_decisions + own.decision;
    state_ = next;
    transitioned_this_step_ = true;
}

void OtopilotFSM::record(Aircraft& own, const char* text, const char* reason) const
{
    own.decision = std::string(text) + " — " + "(" + reason + ")";
}

void OtopilotFSM::record_keep(Aircraft& own, const char* text, const char* reason) const
{
    if (!transitioned_this_step_)
    {
        record(own, text, reason);
    }
}

