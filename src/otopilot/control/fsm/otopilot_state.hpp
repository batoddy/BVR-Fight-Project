#pragma once

// Yeni FSM'in durumları. Akış: control/fsm_kararlar.txt
enum class OtopilotState
{
    Commit,             // yaklaş, atış kararı
    Support,            // atış sonrası destek
    Support_w_Threat,   // atış sonrası havada düşman füzesi varken destek
    Trade,              // karşılıklı vuruşma
    HotDefend,          // crank ile savun: atmak istiyorum
    ColdDefend,         // kaç
    Out,                // çıkış manevrası
    Chase,              // düşman cold: kovala
    Recommit,           // out sonrası yeniden angajman
    ReassessMidEngagement,   // angajman ortası: füzem bitti, pitbull ya da yetişemiyor; sonraki state seçilir
    ReassessAfterOut,        // out tamamlandı: sonraki state seçilir
    ReassessAfterDefence,    // savunma bitti: füze öldü ya da etkisiz kaldı; sonraki state seçilir
                             // TODO: etkisiz füze (yetişemiyor/zararsız) durumunda da buraya gelinecek; havada etkisiz tehdit
                             //       varken ne yapılacağı (recommit, out sürdürme, bekleme) bu reassess'te kararlaştırılacak
    ReassessEnemyCold,       // düşman cold'a döndü: sonraki state seçilir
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
    case OtopilotState::HotDefend: return "HOT_DEFEND";
    case OtopilotState::ColdDefend: return "COLD_DEFEND";
    case OtopilotState::Out: return "OUT";
    case OtopilotState::Chase: return "CHASE";
    case OtopilotState::Recommit: return "RECOMMIT";
    case OtopilotState::ReassessMidEngagement: return "REASSESS_MID_ENGAGEMENT";
    case OtopilotState::ReassessAfterOut: return "REASSESS_AFTER_OUT";
    case OtopilotState::ReassessAfterDefence: return "REASSESS_AFTER_DEFENCE";
    case OtopilotState::ReassessEnemyCold: return "REASSESS_ENEMY_COLD";
    case OtopilotState::Abort: return "ABORT";
    }
    return "?";
}