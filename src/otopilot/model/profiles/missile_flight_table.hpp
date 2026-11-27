#pragma once

#include <vector>

// Füzenin atıştan itibaren havada aldığı yol. Boost dahil; füzenin bittiği anda (Mach 0.6 altı) biter.
// Kaynak: olcumler/faz4_olcum/hiz_zaman.csv 10000 m (simulator/tools/menzil_tarama.py, yeni sim, atan 300 m/s); 0.5 s hızların yamuk toplamı, 1 s'de bir değer.
struct MissileFlightTable
{
    double step_s = 1.0;               // s, değerler arası süre
    double flight_end_s = 0;           // s, füzenin bittiği an
    std::vector<double> distance_nm;   // NM, [i]: atıştan i·step_s saniye sonra alınan yol
};

// AIM-120C, 10 km
inline const MissileFlightTable AIM120C_FLIGHT_TABLE = {1.0, 109.5, {
    0, 0.19, 0.438, 0.744, 1.112, 1.543, 2.039, 2.602, 3.228, 3.865,
    4.487, 5.095, 5.688, 6.268, 6.836, 7.391, 7.933, 8.464, 8.984, 9.493,
    9.991, 10.479, 10.957, 11.425, 11.884, 12.334, 12.775, 13.208, 13.632, 14.048,
    14.456, 14.856, 15.249, 15.634, 16.013, 16.384, 16.749, 17.107, 17.458, 17.804,
    18.143, 18.476, 18.803, 19.124, 19.44, 19.751, 20.055, 20.355, 20.65, 20.939,
    21.224, 21.503, 21.778, 22.048, 22.314, 22.575, 22.832, 23.084, 23.332, 23.576,
    23.816, 24.052, 24.284, 24.512, 24.737, 24.957, 25.174, 25.388, 25.597, 25.804,
    26.006, 26.206, 26.402, 26.595, 26.785, 26.971, 27.155, 27.336, 27.514, 27.69,
    27.863, 28.034, 28.203, 28.369, 28.532, 28.694, 28.853, 29.011, 29.166, 29.32,
    29.471, 29.62, 29.768, 29.914, 30.058, 30.2, 30.34, 30.479, 30.616, 30.752,
    30.885, 31.017, 31.148, 31.277, 31.404, 31.53, 31.655, 31.777, 31.899, 32.019
}};
