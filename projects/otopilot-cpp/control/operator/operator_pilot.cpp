#include "control/operator/operator_pilot.hpp"

#include <cmath>
#include <stdexcept>

#include "io/roles.hpp"

void OperatorPilot::step(Aircraft& own, const OperatorOrder& order)
{
    if (order.seq != applied_seq_)
    {
        active_ = &select(order);
        applied_seq_ = order.seq;
        label_ = order.maneuver;
    }
    else if (active_ != &maneuvers_.out && active_->status(own) == ManeuverStatus::Done)   // Recommit kendi biter; Out'ta kaçış sürer
    {
        active_ = &maneuvers_.hold;
        label_ = order.maneuver + " bitti → hold";
    }
    maneuvers_.fly(own, *active_);

    std::string throttle_text;
    if (order.throttle_norm)
    {
        own.command.set_throttle(*order.throttle_norm);   // manevranın yazdığı gazın üstüne
        throttle_text = " · gaz %" + std::to_string(std::lround(*order.throttle_norm * 100.0));
    }

    std::string fire_text;
    if (order.fire_seq > applied_fire_seq_)
    {
        applied_fire_seq_ += 1;
        fire_text = own.weapons.fire() ? " · atış emri" : " · atış yok: füze kalmadı";
    }
    own.state = "OPERATOR";
    own.decision = "OPERATÖR · " + label_ + throttle_text + fire_text;
}

Maneuver& OperatorPilot::select(const OperatorOrder& order)
{
    Maneuver* selected = nullptr;
    if (order.maneuver == "hold")
    {
        selected = &maneuvers_.hold;
    }
    else if (order.maneuver == "commit")
    {
        selected = &maneuvers_.commit;
    }
    else if (order.maneuver == "out")
    {
        selected = &maneuvers_.out;
    }
    else if (order.maneuver == "crank")
    {
        selected = &maneuvers_.crank;
    }
    else if (order.maneuver == "beam")
    {
        selected = &maneuvers_.beam;
    }
    else if (order.maneuver == "notch")
    {
        selected = &maneuvers_.notch;
    }
    else if (order.maneuver == "drag")
    {
        selected = &maneuvers_.drag;
    }
    else if (order.maneuver == "recommit")
    {
        selected = &maneuvers_.recommit;
    }
    else if (order.maneuver == "pursuit")
    {
        const PursuitMode mode = (order.mode == "lag") ? PursuitMode::Lag
                               : (order.mode == "lead") ? PursuitMode::Lead
                               : (order.mode == "collision") ? PursuitMode::Collision
                               : PursuitMode::Pure;
        maneuvers_.pursuit.set(mode);
        selected = &maneuvers_.pursuit;
    }
    else if (order.maneuver == "flank")
    {
        maneuvers_.flank.set(order.angle_deg);
        selected = &maneuvers_.flank;
    }
    else if (order.maneuver == "offset")
    {
        maneuvers_.offset.set(order.angle_deg, (order.side == "right") ? ManeuverSide::Right : ManeuverSide::Left);
        selected = &maneuvers_.offset;
    }
    else if (order.maneuver == "fly_heading")
    {
        maneuvers_.fly_heading.set(order.heading_deg);
        selected = &maneuvers_.fly_heading;
    }
    else
    {
        throw std::runtime_error("Bilinmeyen operator manevrasi: " + order.maneuver);
    }
    return *selected;
}

OperatorArguments::OperatorArguments(int argc, char* argv[])
{
    for (int index = 1; index < argc; ++index)
    {
        const std::string argument = argv[index];
        if (argument == "--operator")
        {
            const bool is_red = (index + 1 < argc && std::string(argv[index + 1]) == HOSTILE_ID);
            if (!is_red)
            {
                throw std::runtime_error("--operator yalniz red alir");
            }
            is_hostile_by_operator = true;
            index += 1;
        }
        else
        {
            positional.push_back(argument);
        }
    }
}
