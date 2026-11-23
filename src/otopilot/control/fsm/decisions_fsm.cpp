#include "control/fsm/decisions_fsm.hpp"

#include <optional>

#include "control/conditions.hpp"
#include "model/missile.hpp"

// ========================================================================================================
// KESİNTİLER
// ========================================================================================================

// ========================================================================================================
// REASSESS  —  taahhüt bitti: savunma, destek ya da kovalama
// ========================================================================================================

Decision<ReassessChoice> decide::reassess_evaluate(const Aircraft& own)
{
    if(condition::out_of_missiles(own))
    {
        void();
    }

    else
    {
        return {ReassessChoice::Abort , "Füze Kalmadı"};
    }
}


// Havada füzem yoksa riske göre karşı atış; füzem pitbull değilse TRADE; diğer durumda savunma.
Decision<ThreatResponse> decide::threat_response(const Aircraft& own)
{

}

// ========================================================================================================
// COMMIT  —  ilk atış noktası: TR + görevin erken atış payı (Pk ikinci aşamada)
// ========================================================================================================

// TR + early_shot_nm, Rmax'tan büyükse WEZ girişinde atılır (WEZ şartı önce bakılır).
Decision<CommitChoice> decide::commit(const Aircraft& own)
{

}

// ========================================================================================================
// SUPPORT  —  füzem havada, tehdit yok
// ========================================================================================================

// İmha + Riskli MSR'de 2. füzeyi atar ve en yeni füzeyi pitbull'a kadar destekler.
// Diğerleri füzem pitbull olunca ya da DOR'da (pitbull olmasa da) çıkar.
Decision<SupportChoice> decide::support(const Aircraft& own)
{

}

// ========================================================================================================
// TRADE  —  iki füze havada, benimki pitbull değil
// ========================================================================================================

// Crank'i en geç t_kritik'te bırakırım:  t_kritik = t_vur_tehdit − (out dönüşü + pay)
//   A  (her risk)    : t_pb_ben ≤ t_kritik                              füzem kritik andan önce pitbull
//   B2 (Dengeli+)    : t_kritik_düşman < t_pb_tehdit ve
//                      t_kritik_düşman + pay < t_kritik                düşman benden önce kırmak zorunda, füzesi ölür
//                      t_kritik_düşman = t_vur_ben − (düşmanın out dönüşü + pay)
//   B1 (Riskli)      : t_vur_ben + pay < t_pb_tehdit                    füzem tehdit pitbull olmadan vurur
// Tehdit zaten pitbull ise yalnız A. Hiçbiri tutmazsa da t_kritik'e kadar crank sürer: bu sırada düşman kırabilir.
Decision<TradeChoice> decide::trade(const Aircraft& own)
{

}

// ========================================================================================================
// DEFEND  —  kaçış payına göre savunma tipi
// ========================================================================================================

// Kaçış payı (picture.threat_escape_margin_nm): şimdi out + drag yapsam füze ölene kadar aramda kalan mesafe.
//   pay > BEAM_MARGIN_NM, Güvenli değil      : Beam, menzili koru
//   0 ≤ pay                                   : Drag, kaçarım
//   pay < 0, tehdide kalan ≤ notch dönüşü + pay : Notch, son çare
//   pay < 0                                   : Drag, füzenin enerjisini tüket
Decision<Defense> decide::defense(const Aircraft& own)
{

}



// ========================================================================================================
// COLD  —  cold ops: MRR'ye açıl, recommit anını bekle
// ========================================================================================================

// Recommit kaçış payı (picture.threat_recommit_margin_nm): havada bana gelen füze varken dönsem yetişir mi.
Decision<ColdChoice> decide::cold(const Aircraft& own, bool gave_up_chase)
{

}

// ========================================================================================================
// CHASE  —  İmha, düşman kaçıyor
// ========================================================================================================

Decision<ChaseChoice> decide::chase(const Aircraft& own)
{

}
