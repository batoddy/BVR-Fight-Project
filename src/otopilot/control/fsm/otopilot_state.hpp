#pragma once

// Yeni FSM'in durumları. Akış: control/fsm_kararlar.txt
enum class OtopilotState
{
    Commit,             // yaklaş, atış kararı
    Support,            // atış sonrası destek
    Support_w_Threat,   // atış sonrası havada düşman füzesi varken destek
    Trade,              // karşılıklı vuruşma
    Defend,             // gelen füzeye savunma
    Out,                // çıkış manevrası
    Chase,              // düşman cold: kovala
    Recommit,           // out sonrası yeniden angajman
    Reassess,           // state amacına ulaştı: sonraki state seçilir
    Abort,              // angajmandan çık
};

inline const char* state_name(OtopilotState state)   // kayıttaki ad
{
    switch (state)
    {
    case OtopilotState::Commit: return "COMMIT";
    case OtopilotState::Support: return "SUPPORT";
    case OtopilotState::Support_w_Threat: return "SUPPORT_W_THREAT";
    case OtopilotState::Trade: return "TRADE";
    case OtopilotState::Defend: return "DEFEND";
    case OtopilotState::Out: return "OUT";
    case OtopilotState::Chase: return "CHASE";
    case OtopilotState::Recommit: return "RECOMMIT";
    case OtopilotState::Reassess: return "REASSESS";
    case OtopilotState::Abort: return "ABORT";
    }
    return "?";
}