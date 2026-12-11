#include "control/sim.hpp"

#include "io/command_writer.hpp"
#include "io/state_reader.hpp"

#include <iostream>                                           // operatör kontrolü: uyarı
#include "io/roles.hpp"                                       // operatör kontrolü: HOSTILE_ID

Message Sim::start(const Message& hello, const std::string& aircraft_id)
{
    StateReader::read_hello(hello.data, aircraft_id, world_);
    return CommandWriter::write_hello_ack(hello.tick, world_);
}

Message Sim::step(const Message& state)
{
    StateReader::read_world(state.data, world_);             // 1. ölçümler ve Python'un son uyguladığı komutlar
    world_.update();                                          // 2. düşman ataması, füze bilgileri, picture, weapons

    world_.fighter.weapons.has_launch_order = false;          // önceki step'in emri gitti; bu step'in emri yoksa gönderilmez
    world_.hostile.weapons.has_launch_order = false;
    otopilot_fighter_.step(world_.fighter, world_.sim_time_s);   // 3. her otopilot komutunu, fazını ve atış emrini yazar
    if (!is_hostile_by_operator_)                                 // operatör kontrolü: red operatördeyse FSM'i çalışmaz
    {
        otopilot_hostile_.step(world_.hostile, world_.sim_time_s);
    }
    step_operator(state);                                     // operatör kontrolü: --operator red değilse etkisiz
    if (PRINT_LOG)
    {
        log_.print(world_);                                   // bu step'in kararıyla
    }

    return CommandWriter::write(state.tick, world_);          // 4. uçuş komutları, atış emirleri ve hesaplar
}

// =============================================================================
// OPERATÖR KONTROLÜ (protokol v2.2) — bu kiple yönetmek için burası
// --operator red iken red'in FSM'i hiç çalışmaz (step'teki koşul); komut, faz, durum, karar ve atışı OperatorPilot yazar.
// =============================================================================

void Sim::set_hostile_by_operator(bool is_hostile_by_operator)
{
    is_hostile_by_operator_ = is_hostile_by_operator;
}

void Sim::step_operator(const Message& state)
{
    if (is_hostile_by_operator_)
    {
        StateReader::read_operator(state.data, HOSTILE_ID, hostile_order_);
        if (!hostile_order_.is_present && !warned_missing_order_)
        {
            std::cerr << "Uyari: state'te operator alani yok (sim --live degil); red Hold'da kalir.\n";
            warned_missing_order_ = true;
        }
        operator_hostile_.step(world_.hostile, hostile_order_);
    }
}
