#pragma once

#include <cstdint>
#include <string>

#include "io/messages.hpp"
#include "model/flight_command.hpp"
#include "model/world.hpp"

// C++ emirleri -> protokol v3 mesajları (packages/bvr-protocol). Bu süreç yalnız world.fighter'ı yönetir.
class CommandWriter
{
public:
    static Message write_hello_ack(std::uint64_t tick, const World& world);   // yönettiğim uçak, karar sıklığı, truth, kanal bildirimi
    static Message write(std::uint64_t tick, const World& world);             // fighter'ın uçuş komutu, atış emri, kanal değerleri

private:
    static Json to_json(const std::string& id, const FlightCommand& command);         // {"mode": "target", "heading_deg", "altitude_m", "throttle", ["g_limit"]}; ft → m
    static Json to_direct_json(const std::string& id, const FlightCommand& command);  // {"mode": "direct", "bank_deg", "g", "throttle"}
};
