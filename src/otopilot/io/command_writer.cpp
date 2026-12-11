#include "io/command_writer.hpp"

#include <cmath>
#include <stdexcept>

#include "common/angles.hpp"
#include "common/units.hpp"
#include "io/calculation_writer.hpp"

Message CommandWriter::write_hello_ack(std::uint64_t tick, const World& world)
{
    Json annotations;
    annotations[world.fighter.id] = {{"channels", CalculationWriter::channels()}};

    Json data;
    data["protocol"] = "3.0";
    data["controller"] = {{"name", "otopilot (C++ FSM)"}, {"kind", "cpp"}, {"version", "main"}};
    data["aircraft"] = Json::array({world.fighter.id});   // bir süreç = bir otopilot
    data["decision_every_ticks"] = 1;                     // her tick karar
    data["truth"] = "all";                                // World::update düşmanın gerçek paketini okur
    data["annotations"] = annotations;

    Message message;
    message.kind = "hello_ack";
    message.tick = tick;
    message.data = data;
    return message;
}

Message CommandWriter::write(std::uint64_t tick, const World& world)
{
    Json item;
    item["id"] = world.fighter.id;
    item["flight"] = to_json(world.fighter.id, world.fighter.command);
    item["launch"] = Json::array();
    if (world.fighter.weapons.has_launch_order)                          // 1v1: hedef hep karşı uçak; sim ilk hazır füzeyi atar
    {
        item["launch"].push_back({{"target_id", world.hostile.id}});
    }
    item["annotations"] = CalculationWriter::write(world);               // Python uygulamaz; kayda (annotations/<uçak>.csv) yazar

    Message message;
    message.kind = "command";
    message.tick = tick;   // Python aynı tick'i bekler
    message.data = {{"aircraft", Json::array({item})}};
    return message;
}

Json CommandWriter::to_json(const std::string& id, const FlightCommand& command)
{
    Json json;
    if (command.mode() == CommandMode::Direct)
    {
        json = to_direct_json(id, command);
    }
    else
    {
        const bool finite = (std::isfinite(command.heading_deg()) && std::isfinite(command.altitude_ft())
                             && std::isfinite(command.throttle()));   // aralığı setter'lar korur; NaN/sonsuz onlardan da geçer
        if (!finite)
        {
            throw std::runtime_error(id + ": komut sayi degil (NaN/sonsuz)");
        }

        json["mode"] = "target";
        json["heading_deg"] = wrap_360(command.heading_deg());          // ±180 -> 0..360
        json["altitude_m"] = feet_to_meter(command.altitude_ft());      // Python komutu metre bekler
        json["throttle"] = command.throttle();                          // 0..1

        if (const std::optional<double> g_limit = command.g_limit())   // yoksa alan yazılmaz, Python varsayılanı
        {
            if (!std::isfinite(*g_limit))
            {
                throw std::runtime_error(id + ": g_limit sayi degil (NaN/sonsuz)");
            }
            json["g_limit"] = *g_limit;
        }
    }
    return json;
}


Json CommandWriter::to_direct_json(const std::string& id, const FlightCommand& command)
{
    const double bank_deg = command.bank_deg();
    const double g = command.g();
    const bool valid = std::isfinite(command.throttle())
                       && std::isfinite(bank_deg) && bank_deg >= -180.0 && bank_deg <= 180.0
                       && std::isfinite(g) && g >= DIRECT_G_MIN && g <= DIRECT_G_MAX;   // NaN setter'lardan geçer
    if (!valid)
    {
        throw std::runtime_error(id + ": dogrudan komut gecersiz (bank -180..180, g -4..9)");
    }

    Json json;
    json["mode"] = "direct";
    json["bank_deg"] = bank_deg;              // derece, + sağ
    json["g"] = g;                            // g
    json["throttle"] = command.throttle();    // 0..1
    return json;
}
