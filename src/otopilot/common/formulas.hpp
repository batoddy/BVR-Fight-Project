#pragma once

#include <cmath>
#include <optional>

#include "common/units.hpp"

// Genel hareket formülleri. Birimler units.hpp'deki gibi: mesafe NM, hız kt, ivme kt/s, süre s.
// kt "saatte NM" olduğu için süre saniyeden saate çevrilir (SECONDS_PER_HOUR).
//   sabit hız:   yol = hız × süre

inline constexpr double travel_distance_nm(double speed_kt, double time_s) { return speed_kt * time_s / SECONDS_PER_HOUR; }    // NM
inline constexpr double travel_time_s(double distance_nm, double speed_kt) { return SECONDS_PER_HOUR * distance_nm / speed_kt; } // s
