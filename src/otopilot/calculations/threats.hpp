#pragma once

#include <vector>

#include "model/aircraft.hpp"
#include "model/missile.hpp"

// Bana gelen düşman füzeleri ve hangisinin daha tehlikeli olduğu. Saf fonksiyonlar.
// Füze bilgileri (missile.target) bunlardan önce hesaplanmış olmalı (World::update, compute_missile_info).
namespace threats
{
    std::vector<const Missile*> incoming(const Aircraft& own, const Aircraft& enemy);   // enemy'nin bana uçan füzeleri, en tehlikeliden en az tehlikeliye sıralı
    bool is_more_dangerous(const Missile& first, const Missile& second);               // önce grup (güdümlü/güdümsüz yaklaşan, uzaklaşan), sonra bana ulaşma süresi
}
