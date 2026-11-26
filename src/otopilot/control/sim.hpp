#pragma once

#include "control/fsm/otopilot_fsm.hpp"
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
    // TODO: görev yok: legacy'de fighter {Destroy, Aggressive, L&L yok, erken atış 0 NM}, hostile {Repel, Safe, L&L yok, erken atış 3 NM} idi; FSM'e nasıl verileceğine sonra bakılacak

    World world_;

    OtopilotFSM otopilot_fighter_;
    OtopilotFSM otopilot_hostile_;

    ConsoleLog log_;
};
