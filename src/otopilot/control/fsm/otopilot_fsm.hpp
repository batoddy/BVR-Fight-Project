#pragma once

#include <optional>

#include "control/fsm/decisions_fsm.hpp"
#include "control/maneuvers/maneuvers.hpp"
#include "model/aircraft.hpp"
#include "control/fsm/otopilot_state.hpp"


// TODO: görev (mission) yok: hedef, risk, erken atış gibi görev bilgileri FSM'e ve kararlara nasıl verilecek, sonra bakılacak
class OtopilotFSM
{
public:
    void step(Aircraft& own, double sim_time_s);   // yazdıkları: own.command, own.state, atış emri

private:
    void step_commit(Aircraft& own);
    void step_support(Aircraft& own);
    void step_support_w_threat(Aircraft& own);
    void step_trade(Aircraft& own);
    void step_cold_defend(Aircraft& own);
    void step_out(Aircraft& own);
    void step_chase(Aircraft& own);
    void step_recommit(Aircraft& own);
    void step_reassess_mid_engagement(Aircraft& own);
    void step_reassess_after_out(Aircraft& own, double sim_time_s);
    void step_reassess_after_defence(Aircraft& own, double sim_time_s);
    void step_reassess_enemy_cold(Aircraft& own);
    void step_abort(Aircraft& own);

    void check_abort(Aircraft& own);       // üst kural: enemy_range ≤ MAR → Abort
    void check_threat(Aircraft& own);   // üst kural: bana tehlikeli füze geliyor → desteklediğim füzem varsa Support_w_Threat, yoksa Trade

    void fly_approach(Aircraft& own, ApproachMethod method);   // kararın seçtiği yaklaşma manevrasını uçar

    void go_to(OtopilotState next);                    // yalnız durumu değiştirir
    void go_to(Aircraft& own, OtopilotState next, const char* text, const char* reason);   // kaydı yazar ve durumu değiştirir
    void record(Aircraft& own, const char* text, const char* reason) const;   // own.decision = "text — reason (görev)"
    void record_keep(Aircraft& own, const char* text, const char* reason) const;   // bu adımda geçiş yoksa devam kararını yazar

    Maneuvers maneuvers_;
    OtopilotState state_ = OtopilotState::Commit;
    SupportExit support_exit_ = SupportExit::Dor;   // son atışın tehditsiz destek çıkış sınırı
    std::optional<double> recommit_wait_start_s_;   // s, ReassessAfterOut/Defence beklemesinin başladığı sim saati
    bool cold_defend_out_done_ = false;             // ColdDefend'de ilk out dönüşü tamamlandı mı; tamamlanınca Drag'a geçilir
    bool transitioned_this_step_ = false;   // bu adımda geçiş yazıldı; devam kaydı onu ezmesin
};
