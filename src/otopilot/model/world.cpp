#include "model/world.hpp"

#include "calculations/engagement.hpp"
#include "calculations/geometry.hpp"
#include "calculations/missile_geometry.hpp"
#include "calculations/threats.hpp"
#include "calculations/trade.hpp"

namespace
{
    void compute_missile_info(Aircraft& own, const Aircraft& target)   // own'un havadaki füzeleri: missile.target'ın hesaplanan alanları; own atan uçak
    {
        for (Missile& missile : own.weapons.missiles)
        {
            if (missile.has_kinematics && missile.in_flight() && missile.target_id == target.id)   // atılmamış/bitmiş füzede son değerler kalır
            {
                MissileTargetInfo& info = missile.target;
                info.range_nm = missile_geometry::range_nm(missile, target);
                info.closure_kt = missile_geometry::closure_kt(missile, target);
                info.catch_time_left_s = missile_geometry::catch_time_left_s(missile);                      // range ve closure'dan sonra
                info.pitbull_time_left_s = missile_geometry::pitbull_time_left_s(missile);                  // is_pitbull sim'den (StateReader)
                info.catch_margin_nm = missile_geometry::catch_margin_nm(missile);                          // range ve closure'dan sonra
                info.catch_margin_if_target_cranks_nm = missile_geometry::catch_margin_if_target_closes_nm(missile, engagement::crank_own_closure_kt(target));
                info.catch_margin_if_target_hot_nm = missile_geometry::catch_margin_if_target_closes_nm(missile, target.kinematics.tas_kt);
            }
        }
    }

    void compute_picture(Aircraft& own, const Aircraft& enemy)   // own.picture'ın geometri ve kaçış alanları
    {
        const Kinematics& own_k = own.kinematics;
        const Kinematics& enemy_k = enemy.kinematics;
        Picture& picture = own.picture;

        picture.range_2d_nm = geometry::range_2d_nm(own_k, enemy_k);
        picture.range_3d_nm = geometry::range_3d_nm(own_k, enemy_k);
        picture.bearing_deg = geometry::bearing_deg(own_k, enemy_k);
        picture.ata_deg = geometry::ata_deg(own_k, enemy_k);
        picture.ta_deg = geometry::ta_deg(own_k, enemy_k);
        picture.los_nm = geometry::los_nm(own_k, enemy_k);
        picture.los_unit = geometry::los_unit(own_k, enemy_k);
        picture.closure_kt = geometry::closure_kt(own_k, enemy_k);
        picture.enemy_closure_kt = geometry::other_closure_kt(own_k, enemy_k);
        picture.los_rate_deg_s = geometry::los_rate_deg_s(own_k, enemy_k);
        picture.enemy_velocity_ned_kt = enemy_k.velocity_ned_kt;
        picture.enemy_health = enemy.health;

        picture.out = engagement::out_plan(own, enemy);           // kaçış: düşmanın ana silahından
        picture.r_cold_nm = engagement::r_cold_nm(own, enemy);
        picture.nez_nm = engagement::nez_nm(own, enemy);
        picture.mar_nm = engagement::mar_nm(own, enemy);
        picture.is_in_mar = engagement::in_mar(own, enemy);
        picture.dr_nm = engagement::dr_nm(own, enemy);
        picture.dor_nm = engagement::dor_nm(own, enemy);
        picture.is_in_dor = engagement::in_dor(own, enemy);
        picture.mrr_nm = engagement::mrr_nm(own, enemy);
        picture.notch_turn_s = engagement::notch_turn_s(own);
        picture.enemy_out_turn_s = engagement::out_plan(enemy, own).turn.time_s;
    }

    void compute_threats(Aircraft& own, const Aircraft& enemy)   // düşmanın bana gelen füzeleri, en tehlikeliden sıralı; füze bilgilerinden sonra
    {
        Picture& picture = own.picture;
        picture.threats = threats::incoming(own, enemy);
        picture.threat = (picture.threats.empty()) ? nullptr : picture.threats.front();
    }

    void compute_trade(Aircraft& own, const Aircraft& enemy)   // own.picture.trade; picture, tehditler ve out planından sonra
    {
        TradePicture& trade_picture = own.picture.trade;
        trade_picture = TradePicture{};   // tehdit yoksa tehditle ilgili alanlar boş kalır

        const Missile* threat = own.picture.threat;
        if (threat != nullptr)
        {
            trade_picture.latest_break_time_left_s = trade::latest_break_time_left_s(own, *threat);
            trade_picture.crank_defends = trade::crank_defends(own, *threat);
            trade_picture.threat_pitbull_time_left_if_i_crank_s = trade::threat_pitbull_time_left_if_i_crank_s(own, *threat);
        }

        const Missile* my_missile = own.weapons.active_missile();
        if (my_missile != nullptr)
        {
            trade_picture.my_pitbull_time_left_if_enemy_cranks_s = trade::my_pitbull_time_left_if_enemy_cranks_s(enemy, *my_missile);
        }

        trade_picture.my_pitbull_time_left_if_fire_now_s = trade::pitbull_time_left_if_fire_now_s(own, own.picture.enemy_closure_kt);
        trade_picture.my_pitbull_time_left_if_fire_now_enemy_cranks_s = trade::pitbull_time_left_if_fire_now_s(own, engagement::crank_own_closure_kt(enemy));
    }

    void compute_weapons(Aircraft& own, const Aircraft& enemy)   // own.weapons'ın hesaplanan alanları; picture'dan sonra (pole'lar ve TR okur)
    {
        Weapons& weapons = own.weapons;

        weapons.wez = engagement::wez_nm(own, enemy);
        weapons.enemy_in_wez = engagement::in_wez(own, enemy);
        weapons.a_pole_nm = engagement::a_pole_nm(own, enemy);
        weapons.f_pole_nm = engagement::f_pole_nm(own, enemy);
        weapons.tr_nm = engagement::tr_nm(own, enemy);
        weapons.enemy_in_tr = engagement::in_tr(own, enemy);
        weapons.msr_nm = engagement::msr_nm(own, enemy);
        weapons.enemy_in_msr = engagement::in_msr(own, enemy);
        weapons.enemy_in_nez = engagement::in_nez(own, enemy);
    }
}

// Hesap sırası:
//   1. füze bilgileri: tehdit seçimi karşı tarafın füze bilgisini kullanır
//   2. picture, tehditler ve trade (trade tehditleri ve out planını okur), 3. weapons: pole'lar ve TR picture'ı okur
//   4. karşı tarafın değerlerinin kopyası: ikisi de bu step hesaplandıktan sonra; önce kopyalansa önceki step'in değeri gelirdi
void World::update()
{
    fighter.enemy_id = hostile.id;   // 1v1: düşmanlar sabit; çok uçakta düşman seçimi yalnız burada değişir
    hostile.enemy_id = fighter.id;

    compute_missile_info(fighter, hostile);
    compute_missile_info(hostile, fighter);

    compute_picture(fighter, hostile);
    compute_picture(hostile, fighter);
    compute_threats(fighter, hostile);
    compute_threats(hostile, fighter);
    compute_trade(fighter, hostile);
    compute_trade(hostile, fighter);

    compute_weapons(fighter, hostile);
    compute_weapons(hostile, fighter);

    fighter.picture.me_in_enemy_wez = hostile.weapons.enemy_in_wez;   // "ben onun WEZ'inde miyim" = onun "düşman WEZ'imde mi"
    hostile.picture.me_in_enemy_wez = fighter.weapons.enemy_in_wez;
    fighter.weapons.r_cold_nm = hostile.picture.r_cold_nm;             // benim R_cold'um = düşmanın benden kaçarken R_cold'u
    hostile.weapons.r_cold_nm = fighter.picture.r_cold_nm;
}
