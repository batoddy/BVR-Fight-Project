#include "io/state_reader.hpp"

#include <algorithm>
#include <stdexcept>
#include <vector>

#include "common/angles.hpp"
#include "common/units.hpp"

namespace
{
    const Json& find_hello_aircraft(const Json& data, const std::string& id)   // hello aircraft listesinde id; yoksa hata
    {
        const Json& aircraft_list = data.at("aircraft");
        const auto found_aircraft = std::find_if(aircraft_list.begin(), aircraft_list.end(),
                                                 [&id](const Json& json) { return (json.at("id").get<std::string>() == id); });
        if (found_aircraft == aircraft_list.end())
        {
            throw std::runtime_error("hello aircraft icinde ucak yok: " + id);
        }
        return *found_aircraft;
    }


    const Json& find_packet(const Json& data, const std::string& id)   // state aircraft nesnesinde id'nin paketi; yoksa hata
    {
        const Json& aircraft = data.at("aircraft");
        if (!aircraft.contains(id))   // sessizce 0'larla devam etme: otonomi 0,0 koordinatına göre karar verirdi
        {
            throw std::runtime_error("state aircraft icinde paket yok: " + id);
        }
        return aircraft.at(id);
    }

    std::string choose_own_id(const Json& data, const std::string& requested_id)   // istenen uçak boştaysa o; istenmediyse boştaki ilk uçak
    {
        const Json& available = data.at("available");
        std::string own_id = requested_id;
        if (own_id.empty() && !available.empty())
        {
            own_id = available.front().get<std::string>();
        }
        const bool is_available = std::any_of(available.begin(), available.end(),
                                              [&own_id](const Json& json) { return (json.get<std::string>() == own_id); });
        if (!is_available)
        {
            throw std::runtime_error("hello available icinde ucak yok: " + own_id);
        }
        return own_id;
    }

    std::string find_enemy_id(const Json& data, const std::string& own_id)   // 1v1: takımı benden farklı tek uçak; değilse hata
    {
        const std::string own_team = find_hello_aircraft(data, own_id).at("team").get<std::string>();
        std::vector<std::string> enemy_ids;
        for (const Json& aircraft : data.at("aircraft"))
        {
            if (aircraft.at("team").get<std::string>() != own_team)
            {
                enemy_ids.push_back(aircraft.at("id").get<std::string>());
            }
        }
        if (enemy_ids.size() != 1)
        {
            throw std::runtime_error("1v1 icin karsi takimda tek ucak olmali: " + own_id);
        }
        return enemy_ids.front();
    }
}

void StateReader::read_hello(const Json& data, const std::string& aircraft_id, World& world)
{
    const std::string protocol = data.at("protocol").get<std::string>();
    if (protocol != "3.0")
    {
        throw std::runtime_error("Sim protokolu " + protocol + "; bu otopilot 3.0 konusur");
    }
    const std::string own_id = choose_own_id(data, aircraft_id);
    read_hello_aircraft(find_hello_aircraft(data, own_id), world.fighter);
    read_hello_aircraft(find_hello_aircraft(data, find_enemy_id(data, own_id)), world.hostile);
}

void StateReader::read_hello_aircraft(const Json& json, Aircraft& aircraft)
{
    aircraft.id = json.at("id").get<std::string>();
    aircraft.name = json.at("name").get<std::string>();
    aircraft.team = json.at("team").get<std::string>();
    aircraft.type = json.at("type").get<std::string>();
    aircraft.profile = aircraft_profile(aircraft.type);   // tabloda yoksa hata

    aircraft.weapons.missiles.clear();
    for (const Json& weapon : json.at("weapons"))         // slot sırası scenario.yaml ammo sırası
    {
        Missile missile;
        missile.slot = weapon.at("slot").get<int>();
        if (missile.slot != static_cast<int>(aircraft.weapons.missiles.size()))
        {
            throw std::runtime_error(aircraft.id + ": hello slotlari 0'dan sirali degil");
        }
        missile.profile = missile_profile(weapon.at("designation").get<std::string>());   // tabloda yoksa hata
        aircraft.weapons.missiles.push_back(missile);
    }
}

// Her uçak kendi paketinden: own ve weapons. warnings, events, contacts ve rwr okunmaz: düşman gerçek kinematiğiyle (World::update).
void StateReader::read_world(const Json& data, World& world)
{
    if (world.fighter.id.empty() || world.hostile.id.empty())
    {
        throw std::runtime_error("state'ten once hello okunmali");
    }

    world.sim_time_s = data.at("time_s").get<double>();   // s

    read_packet(find_packet(data, world.fighter.id), world.fighter);    // hello_ack truth "all": düşmanın paketi de gelir
    read_packet(find_packet(data, world.hostile.id), world.hostile);
}

void StateReader::read_packet(const Json& packet, Aircraft& aircraft)
{
    const Json& own = packet.at("own");
    if (own.at("id").get<std::string>() != aircraft.id)
    {
        throw std::runtime_error("Paket baska ucaga ait: " + own.at("id").get<std::string>());
    }

    aircraft.health = own.at("health").get<double>();   // 0..1
    read_kinematics(own.at("kinematics"), aircraft.kinematics);
    aircraft.command = read_flight_command(own.at("applied_command"));

    read_weapons(packet.at("weapons"), aircraft);
}

FlightCommand StateReader::read_flight_command(const Json& json)
{
    FlightCommand command;   // g_limit okunmaz: her step yok başlar, manevra koyar
    command.set_heading_deg(json.at("heading_deg").get<double>())                // 0..360 -> ±180; direct modda da son hedef gelir
           .set_altitude_ft(meter_to_feet(json.at("altitude_m").get<double>()))  // m → ft
           .set_throttle(json.at("throttle").get<double>());                    // 0..1

    if (json.value("mode", "target") == "direct")   // alan yoksa target (v2)
    {
        command.set_bank_deg(json.at("bank_deg").get<double>())   // derece
               .set_g(json.at("g").get<double>());                // g
    }
    return command;
}

void StateReader::read_kinematics(const Json& json, Kinematics& kinematics)
{
    kinematics.lat_deg = json.at("lat_deg").get<double>();                      // derece
    kinematics.lon_deg = json.at("lon_deg").get<double>();                      // derece
    kinematics.altitude_ft = meter_to_feet(json.at("alt_m").get<double>());     // m → ft
    kinematics.heading_deg = wrap_180(json.at("yaw_deg").get<double>());        // 0..360 -> ±180
    kinematics.pitch_deg = json.at("pitch_deg").get<double>();                  // derece
    kinematics.roll_deg = json.at("roll_deg").get<double>();                    // derece
    kinematics.tas_kt = mps_to_knot(json.at("tas_mps").get<double>());          // m/s → kt
    kinematics.mach = json.at("mach").get<double>();                            // birimsiz

    const Json& velocity = json.at("velocity_ned_mps");                         // m/s → kt, üç bileşen
    kinematics.velocity_ned_kt.north = mps_to_knot(velocity.at(0).get<double>());
    kinematics.velocity_ned_kt.east = mps_to_knot(velocity.at(1).get<double>());
    kinematics.velocity_ned_kt.down = mps_to_knot(velocity.at(2).get<double>());
}

void StateReader::read_weapons(const Json& weapons, Aircraft& aircraft)
{
    std::vector<Missile>& missiles = aircraft.weapons.missiles;
    if (weapons.size() != missiles.size())
    {
        throw std::runtime_error(aircraft.id + ": state'te " + std::to_string(weapons.size()) + " slot var, hello'da "
                                 + std::to_string(missiles.size()));
    }

    for (const Json& json : weapons)
    {
        const int slot = json.at("slot").get<int>();
        if (slot < 0 || slot >= static_cast<int>(missiles.size()))
        {
            throw std::runtime_error(aircraft.id + ": gecersiz slot " + std::to_string(slot));
        }
        Missile& missile = missiles[slot];

        const bool was_ready = missile.state == MissileState::Ready;
        missile.state = read_missile_state(json.at("state").get<std::string>());
        if (was_ready && missile.state != MissileState::Ready)   // C++'ın emri olmadan atılan da sayılır
        {
            aircraft.weapons.record_launch(missile);
        }
        missile.guidance_mode = read_guidance_mode(json.at("guidance_mode").get<std::string>());
        missile.outcome = read_outcome(json.at("outcome"));
        missile.target.is_pitbull = json.at("is_pitbull").get<bool>();   // sim'de bir kez true olunca kalır
        missile.target.is_guided = json.at("is_locked").get<bool>();     // datalink ya da seeker
        const Json& flight_time = json.at("flight_time_s");
        missile.flight_time_s = (flight_time.is_null()) ? 0.0 : flight_time.get<double>();   // hazır slotta null

        const Json& target_id = json.at("target_id");
        missile.target_id = target_id.is_string() ? target_id.get<std::string>() : "";

        const Json& kinematics = json.at("kinematics");
        missile.has_kinematics = !kinematics.is_null();                  // hazır slotta null
        if (missile.has_kinematics)
        {
            read_kinematics(kinematics, missile.kinematics);
        }
    }
}

MissileState StateReader::read_missile_state(const std::string& text)
{
    MissileState state = MissileState::Ready;
    if (text == "ready")
    {
        state = MissileState::Ready;
    }
    else if (text == "in_flight")
    {
        state = MissileState::InFlight;
    }
    else if (text == "ended")
    {
        state = MissileState::Ended;
    }
    else
    {
        throw std::runtime_error("Bilinmeyen fuze durumu: " + text);
    }
    return state;
}


GuidanceMode StateReader::read_guidance_mode(const std::string& text)
{
    GuidanceMode mode = GuidanceMode::None;
    if (text == "none")
    {
        mode = GuidanceMode::None;
    }
    else if (text == "datalink")
    {
        mode = GuidanceMode::Datalink;
    }
    else if (text == "inertial")
    {
        mode = GuidanceMode::Inertial;
    }
    else if (text == "seeker")
    {
        mode = GuidanceMode::Seeker;
    }
    else
    {
        throw std::runtime_error("Bilinmeyen gudum kipi: " + text);
    }
    return mode;
}


std::optional<MissileOutcome> StateReader::read_outcome(const Json& json)
{
    std::optional<MissileOutcome> outcome;   // null ise boş kalır
    if (!json.is_null())
    {
        const std::string text = json.get<std::string>();
        if (text == "hit")
        {
            outcome = MissileOutcome::Hit;
        }
        else if (text == "lost")
        {
            outcome = MissileOutcome::Lost;
        }
        else
        {
            throw std::runtime_error("Bilinmeyen fuze sonucu: " + text);
        }
    }
    return outcome;
}

// =============================================================================
// OPERATÖR KONTROLÜ (protokol v2.2, sim --live) — bu kiple yönetmek için burası
// =============================================================================

void StateReader::read_operator(const Json& data, const std::string& id, OperatorOrder& order)
{
    const bool is_present = (data.contains("operator") && data.at("operator").contains(id));
    order.is_present = is_present;
    if (is_present)
    {
        const Json& json = data.at("operator").at(id);
        order.seq = json.at("seq").get<int>();
        order.maneuver = json.at("maneuver").get<std::string>();
        order.angle_deg = json.value("angle_deg", 0.0);           // yalnız flank ve offset'te var
        order.side = json.value("side", std::string());
        order.mode = json.value("mode", std::string());
        order.heading_deg = json.value("heading_deg", 0.0);
        order.fire_seq = json.at("fire_seq").get<int>();
        order.throttle_norm = json.contains("throttle_norm") ? std::optional<double>(json.at("throttle_norm").get<double>()) : std::nullopt;   // yoksa gaz otomatik
    }
}

