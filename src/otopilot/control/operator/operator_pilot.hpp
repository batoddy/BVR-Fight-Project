#pragma once

#include <string>
#include <vector>

#include "control/maneuvers/maneuvers.hpp"
#include "control/operator/operator_order.hpp"
#include "model/aircraft.hpp"

// Operatör pilotu (protokol v2.2): FSM yerine emirdeki manevrayı uçar. Karar vermez; kendi biten manevra (Done) Hold'a döner,
// Out hariç: kaçış, yeni emre kadar sürer. Emirde gaz varsa manevranın gazının yerine geçer.
class OperatorPilot
{
public:
    void step(Aircraft& own, const OperatorOrder& order);   // yazdıkları: own.command, own.phase, own.state, own.decision, atış emri

private:
    Maneuver& select(const OperatorOrder& order);   // adı manevraya çevirir, parametreleri set eder; bilinmeyen adda hata

    Maneuvers maneuvers_;
    Maneuver* active_ = &maneuvers_.hold;   // emir gelene kadar Hold
    std::string label_ = "hold";            // decision'da görünen emir
    int applied_seq_ = 0;
    int applied_fire_seq_ = 0;              // her step en çok bir atış: hızlı iki basış iki ardışık step'te iki füze
};

// main.exe komut satırı: "--operator red" ayıklanır, kalanlar sırayla host ve port.
struct OperatorArguments
{
    OperatorArguments(int argc, char* argv[]);   // --operator red dışında bir değer alırsa hata

    bool is_hostile_by_operator = false;
    std::vector<std::string> positional;
};
