#pragma once

// Otopilot_legacy durum makinesinin fazları. Akış ve kurallar: control/legacy/KARAR_TASARIMI.md
// Shot faz değil eylemdir: atış emri kabul edilene kadar tekrar denenir, manevra değişmez, sonra Support.
// REASSESS durum değildir: taahhüt bitince Otopilot_legacy::reassess anında yeni fazı seçer.
enum class OtopilotState_legacy
{
    Commit,      // düşmana git, atış noktasını bekle
    Shot,        // atış emri; sonra Support
    Support,     // füzem havada, tehdit yok: düşman hot ise crank, cold ise kovalama
    Support_w_Threat,
    Trade,       // iki füze havada, benimki pitbull değil: crank
    Defend,      // tehdit var, destek yok: Beam → Drag → Notch
    Out,         // düşmanı arkaya al
    Cold,        // cold ops: MRR'ye açıl, recommit anını bekle
    Recommit,    // hot'a dön
    Chase,       // İmha, düşman kaçıyor: kovala
    Abort,       // kalıcı çıkış: out, recommit yok
};

inline const char* state_name(OtopilotState_legacy state)   // kayıttaki ad: enum adı büyük harf
{
    switch (state)
    {
    case OtopilotState_legacy::Commit: return "COMMIT";
    case OtopilotState_legacy::Shot: return "SHOT";
    case OtopilotState_legacy::Support: return "SUPPORT";
    case OtopilotState_legacy::Trade: return "TRADE";
    case OtopilotState_legacy::Defend: return "DEFEND";
    case OtopilotState_legacy::Out: return "OUT";
    case OtopilotState_legacy::Cold: return "COLD";
    case OtopilotState_legacy::Recommit: return "RECOMMIT";
    case OtopilotState_legacy::Chase: return "CHASE";
    case OtopilotState_legacy::Abort: return "ABORT";
    }
    return "?";
}
