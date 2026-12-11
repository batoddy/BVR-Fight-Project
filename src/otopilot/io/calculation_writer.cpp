#include "io/calculation_writer.hpp"

#include <optional>
#include <string>

#include "model/missile.hpp"

Json CalculationWriter::write(const World& world)
{
    return to_json(world.fighter, world.hostile);
}

namespace
{
    Json channel(const std::string& key, const std::string& type, const std::string& label, const std::string& group,
                 const std::string& unit = "")   // bir kanal tanımı; unit boşsa yazılmaz
    {
        Json json = {{"key", key}, {"type", type}, {"label", label}, {"group", group}};
        if (!unit.empty())
        {
            json["unit"] = unit;
        }
        return json;
    }

    Json ring(const std::string& key, const std::string& label, const std::string& style, const std::string& center)   // haritada halka, NM
    {                                                                                                                 // center: self (kendi uçağım) / target (hedef)
        Json json = channel(key, "ring", label, "geometri", "NM");
        json["center"] = center;
        json["style"] = style;
        return json;
    }
}

// Sıra kayıttaki sütun sırasıdır. Anahtarlar to_json'daki adlarla aynı olmalı.
Json CalculationWriter::channels()
{
    Json radar = channel("radar", "cone", "Radar", "geometri");   // sütunu yok: menzil ve yarım açı kanallarından çizilir
    radar["center"] = "self";
    radar["range_key"] = "radar_range_nm";
    radar["half_angle_key"] = "radar_gimbal_deg";

    return Json::array({
        channel("target_id", "text", "Hedef", "karar"),
        channel("state", "text", "Durum", "karar"),
        channel("phase", "text", "Manevra", "karar"),
        channel("decision", "text", "Karar", "karar"),
        channel("range_2d_nm", "number", "Menzil (yatay)", "angajman", "NM"),
        channel("range_3d_nm", "number", "Menzil", "angajman", "NM"),
        channel("ata_deg", "number", "ATA", "angajman", "deg"),
        channel("aspect_deg", "number", "Aspect", "angajman", "deg"),
        channel("bearing_deg", "number", "Kerteriz", "angajman", "deg"),
        channel("rate_of_closure_kt", "number", "Yaklaşma hızı", "angajman", "kt"),
        channel("enemy_closing_kt", "number", "Düşmanın yaklaşma hızı", "angajman", "kt"),
        channel("los_north_nm", "number", "Görüş hattı kuzey", "angajman", "NM"),
        channel("los_east_nm", "number", "Görüş hattı doğu", "angajman", "NM"),
        channel("los_down_nm", "number", "Görüş hattı aşağı", "angajman", "NM"),
        channel("a_pole_nm", "number", "A-pole", "angajman", "NM"),
        channel("f_pole_nm", "number", "F-pole", "angajman", "NM"),

        channel("wez_min_range_nm", "number", "WEZ en az", "angajman", "NM"),
        channel("enemy_in_my_wez", "flag", "Düşman WEZ'imde", "angajman"),
        channel("me_in_enemy_wez", "flag", "Ben düşman WEZ'inde", "angajman"),
        ring("wez_max_range_nm", "WEZ", "wez", "self"),
        ring("stern_wez_nm", "Stern WEZ", "stern_wez", "target"),
        ring("nez_nm", "NEZ", "nez", "target"),
        ring("mar_nm", "MAR", "mar", "target"),
        ring("dr_nm", "DR", "dr", "target"),
        ring("dor_nm", "DOR", "dor", "target"),
        ring("tr_nm", "TR", "tr", "target"),
        ring("msr_nm", "MSR", "msr", "target"),
        channel("radar_range_nm", "number", "Radar menzili", "geometri", "NM"),
        channel("radar_gimbal_deg", "number", "Radar yarım açısı", "geometri", "deg"),
        radar,
        channel("threat_range_nm", "number", "Tehdit füzesi menzili", "tehdit", "NM"),
        channel("threat_mach", "number", "Tehdit füzesi Mach", "tehdit"),
        channel("threat_pitbull", "flag", "Tehdit pitbull", "tehdit"),
        channel("pitbull_missile_slots", "json", "Pitbull füze slotları", "tehdit"),
    });
}

// Anahtar adları CSV sütun adı olur; birim adın sonunda (_nm, _kt, _deg). Sütunlar her step aynı kalmalı (recorder.py).
// Tel biçimi şimdilik eski adlarla: aspect_deg, rate_of_closure_kt, enemy_closing_kt, stern_wez_nm. Değeri olmayan hesap 0 yazılır.
Json CalculationWriter::to_json(const Aircraft& own, const Aircraft& enemy)
{
    const Picture& picture = own.picture;

    Json json;
    json["target_id"] = enemy.id;
    json["phase"] = phase_name(own.phase);         // ad: "CRANK", "OUT" ... (model/phase.hpp)
    json["decision"] = own.decision;               // metin; henüz karar yoksa boş
    json["state"] = own.state;                     // karar makinesinin durumu: "SUPPORT", "DEFEND" ... (otopilot_state.hpp)

    json["range_2d_nm"] = picture.range_2d_nm;
    json["range_3d_nm"] = picture.range_3d_nm;
    json["bearing_deg"] = picture.bearing_deg;
    json["ata_deg"] = picture.ata_deg;
    json["aspect_deg"] = picture.ta_deg;   // tel adı değişmedi: görüntüleyici ve eski kayıtlar bunu okur
    json["los_north_nm"] = picture.los_nm.north;
    json["los_east_nm"] = picture.los_nm.east;
    json["los_down_nm"] = picture.los_nm.down;
    json["rate_of_closure_kt"] = picture.closure_kt;
    json["enemy_closing_kt"] = picture.enemy_closure_kt;
    json["enemy_in_my_wez"] = own.weapons.enemy_in_wez;
    json["me_in_enemy_wez"] = picture.me_in_enemy_wez;
    json["stern_wez_nm"] = picture.r_cold_nm;
    json["nez_nm"] = picture.nez_nm;
    json["mar_nm"] = picture.mar_nm;
    json["dr_nm"] = picture.dr_nm;
    json["dor_nm"] = picture.dor_nm;
    json["a_pole_nm"] = own.weapons.a_pole_nm.value_or(0.0);
    json["f_pole_nm"] = own.weapons.f_pole_nm.value_or(0.0);
    json["tr_nm"] = own.weapons.tr_nm.value_or(0.0);
    json["msr_nm"] = own.weapons.msr_nm.value_or(0.0);

    const Missile* threat = picture.threat;                                    // füze yoksa 0
    json["threat_range_nm"] = threat ? threat->target.range_nm : 0.0;
    json["threat_mach"] = threat ? threat->kinematics.mach : 0.0;
    json["threat_pitbull"] = (threat && threat->target.is_pitbull) ? 1 : 0;   // 0/1: okuyucu sayı bekler

    json["radar_gimbal_deg"] = own.profile.radar_gimbal_deg;   // görüntüleyici radar konisini çizer; yarım açı (60 = ±60)
    json["radar_range_nm"] = own.profile.radar_range_nm;
    json["wez_min_range_nm"] = own.weapons.wez.min_nm;         // main_weapon'a göre, bu step'in WEZ'i
    json["wez_max_range_nm"] = own.weapons.wez.max_nm;         // düşmanın yönüne göre değişir

    Json pitbull_slots = Json::array();                        // tek metin alanı: mühimmat sayısı değişse de sütunlar sabit
    for (const Missile& missile : own.weapons.missiles)
    {
        if (missile.target.is_pitbull)
        {
            pitbull_slots.push_back(missile.slot);
        }
    }
    json["pitbull_missile_slots"] = pitbull_slots.dump();
    return json;
}
