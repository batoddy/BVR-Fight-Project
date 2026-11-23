#pragma once

// Görev konsepti: karar noktaları (control/legacy/decisions) eşiklerini buna göre seçer. Şimdilik C++'ta sabit.
enum class MissionGoal_legacy
{
    Repel,     // püskürt: düşman dönerse yeterli
    Destroy,   // imha: isabet öncelikli, daha yakında atılır
};

// Mühimmat idaresi de bunun içindedir: güvenli tutumlu, riskli bol kullanır.
enum class RiskLevel_legacy
{
    Safe,         // erken at, sınırlardan pay bırak
    Balanced,
    Aggressive,   // yakında at, sınıra dayan
};

struct Mission_legacy
{
    MissionGoal_legacy goal = MissionGoal_legacy::Destroy;
    RiskLevel_legacy risk = RiskLevel_legacy::Balanced;
    bool leave_after_support = false;   // L&L: destek bitince out yerine ABORT, savaşa dönülmez
    double early_shot_nm = 0.0;         // NM, COMMIT'te TR'nin bu kadar dışından at (ör. Güvenli görevde 3); 0: TR'de
};

inline const char* goal_name(MissionGoal_legacy goal)   // karar kaydı için
{
    return goal == MissionGoal_legacy::Repel ? "Püskürt" : "İmha";
}

inline const char* risk_name(RiskLevel_legacy risk)     // karar kaydı için
{
    switch (risk)
    {
    case RiskLevel_legacy::Safe: return "Güvenli";
    case RiskLevel_legacy::Balanced: return "Dengeli";
    case RiskLevel_legacy::Aggressive: return "Riskli";
    }
    return "?";
}
