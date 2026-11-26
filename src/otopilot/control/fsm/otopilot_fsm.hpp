#pragma once

#include "control/fsm/decisions_fsm.hpp"
#include "control/maneuvers/maneuvers.hpp"
#include "model/aircraft.hpp"
#include "control/fsm/otopilot_state.hpp"


// TODO: görev (mission) yok: hedef, risk, erken atış gibi görev bilgileri FSM'e ve kararlara nasıl verilecek, sonra bakılacak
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
    void step_reassess_mid_engagement(Aircraft& own);
    void step_reassess_after_out(Aircraft& own);
    void step_reassess_after_defence(Aircraft& own);
    void step_reassess_enemy_cold(Aircraft& own);
    void step_abort(Aircraft& own);

    void check_abort(Aircraft& own);       // üst kural: enemy_range ≤ MAR → Abort
    void check_threat(Aircraft& own);   // üst kural: füze_range + hız ≤ kritik_mesafe → Out

    void fly_approach(Aircraft& own, ApproachMethod method);   // kararın seçtiği yaklaşma manevrasını uçar

    void go_to(OtopilotState next);                    // yalnız durumu değiştirir
    void go_to(Aircraft& own, OtopilotState next, const char* text, const char* reason);   // kaydı yazar ve durumu değiştirir
    void record(Aircraft& own, const char* text, const char* reason) const;   // own.decision = "text — reason (görev)"

    Maneuvers maneuvers_;
    OtopilotState state_ = OtopilotState::Commit;
    bool gave_up_chase_ = false;   // kovalamayı bırakıp out'a mı çıktım; recommit_timing okur, Commit'e dönünce sıfırlanır
};
