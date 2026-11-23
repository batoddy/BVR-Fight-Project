#pragma once

#include "control/fsm/decisions_fsm.hpp"
#include "control/maneuvers/maneuvers.hpp"
#include "model/aircraft.hpp"
#include "control/fsm/otopilot_state.hpp"


class OtopilotFSM
{
public:
    void step(Aircraft& own);   // yazdıkları: own.command, own.state, atış emri

private:
    void step_commit(Aircraft& own);
    void step_support(Aircraft& own);
    void step_support_w_threat(Aircraft& own);
    void step_trade(Aircraft& own);
    void step_defend(Aircraft& own);
    void step_out(Aircraft& own);
    void step_chase(Aircraft& own);
    void step_recommit(Aircraft& own);
    void step_reassess(Aircraft& own);
    void step_abort(Aircraft& own);

    void check_abort(Aircraft& own);       // üst kural: enemy_range ≤ MAR → Abort
    void check_threat(Aircraft& own);   // üst kural: füze_range + hız ≤ kritik_mesafe → Out

    void go_to(OtopilotState next);                    // yalnız durumu değiştirir
    void go_to(Aircraft& own, OtopilotState next, const char* text, const char* reason);   // kaydı yazar ve durumu değiştirir
    void record(Aircraft& own, const char* text, const char* reason) const;   // own.decision = "text — reason (görev)"

    Maneuvers maneuvers_;
    OtopilotState state_ = OtopilotState::Reassess;
};
