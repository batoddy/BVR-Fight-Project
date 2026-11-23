#include "control/fsm/otopilot_fsm.hpp"
#include "control/conditions.hpp"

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
    case OtopilotState::Defend: step_defend(own); break;
    case OtopilotState::Out: step_out(own); break;
    case OtopilotState::Chase: step_chase(own); break;
    case OtopilotState::Recommit: step_recommit(own); break;
    case OtopilotState::Reassess: step_reassess(own); break;
    case OtopilotState::Abort: step_abort(own); break;
    }
    own.state = state_name(state_);   // kayıt için: step sonundaki durum
}

void OtopilotFSM::step_reassess(Aircraft& own)
{
    maneuvers_.fly(own,maneuvers_.hold);
    const Decision<ReassessChoice> decision = decide::reassess_evaluate(own);
    switch (decision.choice)
    {
    case ReassessChoice::Abort:
        go_to(own, OtopilotState::Abort, " REASSESS -> ABORT", decision.reason);
        break;
    
    case ReassessChoice::Commit:
        go_to(own, OtopilotState::Commit, " REASSESS -> COMMIT", decision.reason);
        break;
    
    case ReassessChoice::Out:
        go_to(own, OtopilotState::Out, " REASSESS -> OUT", decision.reason);
        break;
    }
    
}

void OtopilotFSM::step_commit(Aircraft& own)
{
    maneuvers_.fly(own, maneuvers_.pursuit); // TODO: PURSUIT HANGI PURSUİT? pursuit.pure/.lead falan seçilebilmeli
    const Decision<CommitChoice> decision = decide::commit(own);

    switch (decision.choice)
    {
    case CommitChoice::Continue:
        break;

    case CommitChoice::Fire_n_Support:
        go_to(own, OtopilotState::Support, " COMMIT -> FIRE & SUPPORT", decision.reason);
        break;

    case CommitChoice::Reassess:
        go_to(own, OtopilotState::Reassess, " COMMIT -> REASSESS", decision.reason);
        break;
    }

}

void OtopilotFSM::step_support(Aircraft& own)
{
    maneuvers_.fly(own, maneuvers_.crank);
}

void OtopilotFSM::step_support_w_threat(Aircraft& own)
{
    maneuvers_.fly(own, maneuvers_.crank);
}

void OtopilotFSM::step_trade(Aircraft& own)
{
    (void)own;
}

void OtopilotFSM::step_defend(Aircraft& own)
{
    (void)own;
}

void OtopilotFSM::step_out(Aircraft& own)
{
    maneuvers_.fly(own, maneuvers_.out);
}

void OtopilotFSM::step_chase(Aircraft& own)
{
    (void)own;
}

void OtopilotFSM::step_recommit(Aircraft& own)
{
    (void)own;
}


void OtopilotFSM::check_abort(Aircraft& own)
{
    (void)own;
}

void OtopilotFSM::check_threat(Aircraft& own)
{
    const bool uninterruptible = state_ == OtopilotState::Out || state_ == OtopilotState::Abort;

    if (uninterruptible || condition::has_active_threat(own) == false)
    {
        return;
    }

    else
    {
        
    }
}


void OtopilotFSM::step_abort(Aircraft& own)
{
    maneuvers_.fly(own, maneuvers_.out);
}

// ========================================================================================================
// ORTAK
// ========================================================================================================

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
    own.decision = std::string(text) + " — " + reason + ")";
}

