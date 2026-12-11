#pragma once

#include <optional>
#include <string>

// Operatör emri (protokol v2.2, sim --live): state'in operator.<id> alanı | StateReader::read_operator
// Adlar metin olarak kalır; manevraya çevirmek OperatorPilot'un işi.
struct OperatorOrder
{
    bool is_present = false;        // state'te bu uçak için operator alanı var mı
    int seq = 0;                    // yeni emirde artar
    std::string maneuver = "hold";  // hold, commit, out, crank, beam, notch, drag, recommit, pursuit, flank, offset, fly_heading
    double angle_deg = 0;           // flank: −180..180 (+ sağ, − sol); offset: 0..180
    std::string side;               // offset: "left" / "right"
    std::string mode;               // pursuit: "pure" / "lag" / "lead" / "collision"
    double heading_deg = 0;         // fly_heading: 0..360
    int fire_seq = 0;               // atış isteğinde artar
    std::optional<double> throttle_norm;   // 0..1, manevranın gazının yerine geçer; boşsa gazı manevra belirler
};
