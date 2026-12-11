#include "control/legacy/otopilot_legacy.hpp"

#include <string>

#include "control/conditions.hpp"

namespace
{
    constexpr PursuitMode CHASE_MODE = PursuitMode::Pure;   // kovalama takibi: Pure, Lag ya da Lead
}

// Gazı ve g sınırını manevralar yazar; Shot yalnız atış emri verir, manevra uçmaz.
void Otopilot_legacy::step(Aircraft& own)
{
    if (condition::enemy_hot(own))
    {
        gave_up_chase_ = false;   // düşman döndü: kaçarsa yeniden kovalanabilir
    }

    if (state_ != OtopilotState_legacy::Abort)
    {
        check_abort(own);
    }
    react_to_threat(own);

    switch (state_)
    {
    case OtopilotState_legacy::Commit: step_commit(own); break;
    case OtopilotState_legacy::Shot: step_shot(own); break;
    case OtopilotState_legacy::Support: step_support(own); break;
    case OtopilotState_legacy::Trade: step_trade(own); break;
    case OtopilotState_legacy::Defend: step_defend(own); break;
    case OtopilotState_legacy::Out: step_out(own); break;
    case OtopilotState_legacy::Cold: step_cold(own); break;
    case OtopilotState_legacy::Recommit: step_recommit(own); break;
    case OtopilotState_legacy::Chase: step_chase(own); break;
    case OtopilotState_legacy::Abort: step_abort(own); break;
    }
    own.state = state_name(state_);   // kayıt için: step sonundaki durum
}

// ========================================================================================================
// FAZLAR
// ========================================================================================================

void Otopilot_legacy::step_commit(Aircraft& own)
{
    maneuvers_.fly(own, maneuvers_.commit);
    const Decision_legacy<CommitChoice_legacy> decision = decide_legacy::commit(own, mission_);
    switch (decision.choice)
    {
    case CommitChoice_legacy::Continue:
        break;
    case CommitChoice_legacy::Fire:
        go_to(own, OtopilotState_legacy::Shot, "COMMIT: ateş", decision.reason);
        break;
    case CommitChoice_legacy::Reassess:
        record(own, "COMMIT", decision.reason);
        reassess(own);
        break;
    }
}

// Emir kabul edilmezse (önceki emir henüz uçmadı) aynı durumda kalınır; füze kalmadıysa atmadan geçilir.
void Otopilot_legacy::step_shot(Aircraft& own)
{
    if (own.weapons.fire() || own.weapons.missiles_left() == 0)
    {
        go_to(OtopilotState_legacy::Support);
    }
}

void Otopilot_legacy::step_support(Aircraft& own)
{
    maneuvers_.fly(own, support_maneuver(own));
    const Decision_legacy<SupportChoice_legacy> decision = decide_legacy::support(own, mission_);
    switch (decision.choice)
    {
    case SupportChoice_legacy::Continue:
        break;
    case SupportChoice_legacy::SecondShot:
        go_to(own, OtopilotState_legacy::Shot, "SUPPORT: 2. atış", decision.reason);
        break;
    case SupportChoice_legacy::Out:
        go_to(own, OtopilotState_legacy::Out, "SUPPORT → OUT", decision.reason);
        break;
    case SupportChoice_legacy::Abort:
        go_to(own, OtopilotState_legacy::Abort, "SUPPORT → ABORT (L&L)", decision.reason);
        break;
    case SupportChoice_legacy::Reassess:
        record(own, "SUPPORT", decision.reason);
        reassess(own);
        break;
    }
}

void Otopilot_legacy::step_trade(Aircraft& own)
{
    maneuvers_.fly(own, maneuvers_.crank);
    const Decision_legacy<TradeChoice_legacy> decision = decide_legacy::trade(own, mission_);
    switch (decision.choice)
    {
    case TradeChoice_legacy::Continue:
        break;
    case TradeChoice_legacy::Support:
        go_to(own, OtopilotState_legacy::Support, "TRADE → SUPPORT", decision.reason);
        break;
    case TradeChoice_legacy::Defend:
        start_defense(own, decision.reason);
        break;
    }
}

// Tehdit bitene, güdümünü kaybedene ya da zararsız olana kadar savunmada kalınır; yetişemiyor olması yetmez.
void Otopilot_legacy::step_defend(Aircraft& own)
{
    maneuvers_.fly(own, defense_maneuver());
    if (!condition::has_guided_threat(own))
    {
        record(own, "DEFEND", "tehdit bitti");
        reassess(own);
        return;
    }
    if (condition::threat_harmless(own))
    {
        record(own, "DEFEND", "füze benden yavaş, recommit payı var");
        reassess(own);
        return;
    }
    update_defense(own);
}

void Otopilot_legacy::step_out(Aircraft& own)
{
    maneuvers_.fly(own, maneuvers_.out);
    if (maneuvers_.out.status(own) == ManeuverStatus::Done)
    {
        go_to(own, OtopilotState_legacy::Cold, "OUT → COLD", "düşman arkada");
    }
}

// Out'tan gelindiyse aynı out manevrası (art yakıcı) sürer; bekleme kararında hold.
void Otopilot_legacy::step_cold(Aircraft& own)
{
    const Decision_legacy<ColdChoice_legacy> decision = decide_legacy::cold(own, mission_, gave_up_chase_);
    if (decision.choice == ColdChoice_legacy::Hold)
    {
        maneuvers_.fly(own, maneuvers_.hold);
    }
    else
    {
        maneuvers_.fly(own, maneuvers_.out);
    }

    switch (decision.choice)
    {
    case ColdChoice_legacy::Run:
    case ColdChoice_legacy::Hold:
        break;
    case ColdChoice_legacy::Recommit:
        go_to(own, OtopilotState_legacy::Recommit, "COLD → RECOMMIT", decision.reason);
        break;
    case ColdChoice_legacy::Chase:
        go_to(own, OtopilotState_legacy::Chase, "COLD → CHASE", decision.reason);
        break;
    }
}

void Otopilot_legacy::step_recommit(Aircraft& own)
{
    maneuvers_.fly(own, maneuvers_.recommit);
    if (condition::in_dor(own))
    {
        go_to(own, OtopilotState_legacy::Out, "RECOMMIT → OUT", "dönerken DOR'a girildi");
        return;
    }
    if (maneuvers_.recommit.status(own) == ManeuverStatus::Done)
    {
        go_to(own, OtopilotState_legacy::Commit, "RECOMMIT → COMMIT", "atış açısındayım");
    }
}

void Otopilot_legacy::step_chase(Aircraft& own)
{
    maneuvers_.fly(own, chase_maneuver());
    const Decision_legacy<ChaseChoice_legacy> decision = decide_legacy::chase(own);
    switch (decision.choice)
    {
    case ChaseChoice_legacy::Continue:
        break;
    case ChaseChoice_legacy::Fire:
        go_to(own, OtopilotState_legacy::Shot, "CHASE: ateş", decision.reason);
        break;
    case ChaseChoice_legacy::Commit:
        go_to(own, OtopilotState_legacy::Commit, "CHASE → COMMIT", decision.reason);
        break;
    case ChaseChoice_legacy::Out:
        go_to(own, OtopilotState_legacy::Out, "CHASE → OUT", decision.reason);
        break;
    case ChaseChoice_legacy::GiveUp:
        gave_up_chase_ = true;
        go_to(own, OtopilotState_legacy::Cold, "CHASE → COLD", decision.reason);
        break;
    }
}

// Kalıcı: tehdit gelse de out sürer.
void Otopilot_legacy::step_abort(Aircraft& own)
{
    maneuvers_.fly(own, maneuvers_.out);
}

// ========================================================================================================
// KESİNTİLER VE REASSESS
// ========================================================================================================

void Otopilot_legacy::check_abort(Aircraft& own)
{
    const Decision_legacy<AbortChoice_legacy> decision = decide_legacy::abort(own);
    if (decision.choice == AbortChoice_legacy::Abort)
    {
        go_to(own, OtopilotState_legacy::Abort, "ABORT", decision.reason);
    }
}

void Otopilot_legacy::react_to_threat(Aircraft& own)
{
    const bool interruptible = state_ == OtopilotState_legacy::Commit || state_ == OtopilotState_legacy::Support
                               || state_ == OtopilotState_legacy::Out || state_ == OtopilotState_legacy::Cold
                               || state_ == OtopilotState_legacy::Recommit || state_ == OtopilotState_legacy::Chase;
    if (!interruptible)
    {
        return;
    }

    const Decision_legacy<ThreatResponse_legacy> decision = decide_legacy::threat_response(own, mission_);
    switch (decision.choice)
    {
    case ThreatResponse_legacy::Continue:
        break;
    case ThreatResponse_legacy::CounterFire:
        go_to(own, OtopilotState_legacy::Shot, "TEHDİT: karşı atış", decision.reason);
        break;
    case ThreatResponse_legacy::Trade:
        go_to(own, OtopilotState_legacy::Trade, "TEHDİT → TRADE", decision.reason);
        break;
    case ThreatResponse_legacy::Defend:
        start_defense(own, decision.reason);
        break;
    }
}

void Otopilot_legacy::reassess(Aircraft& own)
{
    const Decision_legacy<ReassessChoice_legacy> decision = decide_legacy::reassess(own, mission_);
    switch (decision.choice)
    {
    case ReassessChoice_legacy::Abort:
        go_to(own, OtopilotState_legacy::Abort, "REASSESS → ABORT", decision.reason);
        break;
    case ReassessChoice_legacy::Chase:
        go_to(own, OtopilotState_legacy::Chase, "REASSESS → CHASE", decision.reason);
        break;
    case ReassessChoice_legacy::Cold:
        go_to(own, OtopilotState_legacy::Cold, "REASSESS → COLD", decision.reason);
        break;
    case ReassessChoice_legacy::Out:
        go_to(own, OtopilotState_legacy::Out, "REASSESS → OUT", decision.reason);
        break;
    case ReassessChoice_legacy::Recommit:
        go_to(own, OtopilotState_legacy::Recommit, "REASSESS → RECOMMIT", decision.reason);
        break;
    }
}

// ========================================================================================================
// SAVUNMA
// ========================================================================================================

void Otopilot_legacy::start_defense(Aircraft& own, const char* text)
{
    const Decision_legacy<Defense_legacy> decision = decide_legacy::defense(own, mission_);
    defense_ = decision.choice;
    go_to(own, OtopilotState_legacy::Defend, (std::string("DEFEND: ") + text).c_str(), decision.reason);
}

void Otopilot_legacy::update_defense(Aircraft& own)
{
    const Decision_legacy<Defense_legacy> decision = decide_legacy::defense(own, mission_);
    if (static_cast<int>(decision.choice) > static_cast<int>(defense_))
    {
        defense_ = decision.choice;
        record(own, "DEFEND: acilleşti", decision.reason);
    }
}

Maneuver& Otopilot_legacy::defense_maneuver()
{
    switch (defense_)
    {
    case Defense_legacy::Beam: return maneuvers_.beam;
    case Defense_legacy::Drag: return maneuvers_.drag;
    case Defense_legacy::Notch: return maneuvers_.notch;
    }
    return maneuvers_.drag;   // erişilmez; -Wswitch her değer için case ister
}

Maneuver& Otopilot_legacy::support_maneuver(const Aircraft& own)
{
    if (condition::enemy_cold(own))
    {
        return chase_maneuver();
    }
    return maneuvers_.crank;
}

Maneuver& Otopilot_legacy::chase_maneuver()
{
    maneuvers_.pursuit.set(CHASE_MODE, throttle::MRT);
    return maneuvers_.pursuit;
}

// ========================================================================================================
// ORTAK
// ========================================================================================================

void Otopilot_legacy::go_to(OtopilotState_legacy next)
{
    state_ = next;
}

void Otopilot_legacy::go_to(Aircraft& own, OtopilotState_legacy next, const char* text, const char* reason)
{
    record(own, text, reason);
    state_ = next;
}

void Otopilot_legacy::record(Aircraft& own, const char* text, const char* reason) const
{
    own.decision = std::string(text) + " — " + reason + " (" + goal_name(mission_.goal) + " / " + risk_name(mission_.risk) + ")";
}
