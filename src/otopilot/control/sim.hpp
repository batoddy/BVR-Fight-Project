#pragma once

#include "control/legacy/otopilot_legacy.hpp"
#include "io/console_log.hpp"
#include "io/messages.hpp"
#include "model/world.hpp"

// Bir step: ölçümü okur, ortak hesapları günceller, iki otopilotu çalıştırır ve komut mesajını oluşturur.
class Sim
{
public:
    void start(const Message& hello);     // hello mesajı: uçak kimlikleri, profiller ve füze slotları; ilk step'ten önce bir kez
    Message step(const Message& state);   // state mesajını işler, Python'a gidecek command mesajını döner

private:
    static constexpr bool PRINT_LOG = false;   // true: terminale saniyede bir durum satırı (ConsoleLog)
    static constexpr Mission_legacy FIGHTER_MISSION = {MissionGoal_legacy::Destroy,   RiskLevel_legacy::Aggressive,  false,  0.0};   // {hedef, risk, L&L, erken atış NM}
    static constexpr Mission_legacy HOSTILE_MISSION = {MissionGoal_legacy::Repel,     RiskLevel_legacy::Safe,        false,  3.0};

    World world_;

    Otopilot_legacy otopilot_fighter_{FIGHTER_MISSION};
    Otopilot_legacy otopilot_hostile_{HOSTILE_MISSION};

    ConsoleLog log_;
};
