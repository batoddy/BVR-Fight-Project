#pragma once

#include "model/aircraft.hpp"
#include "control/legacy/mission_legacy.hpp"

// Karar noktaları: otopilot hangi fazda olduğunu bilir, bu fonksiyonlar o fazda ne yapılacağını seçer.
// Her fonksiyon saf sorgudur: own ve mission'ı okur, seçimi ve nedenini döndürür; akışı otopilot değiştirir.
// Kurallar, metrikler ve geçiş şeması: control/legacy/KARAR_TASARIMI.md
template <typename Choice>
struct Decision_legacy
{
    Choice choice;
    const char* reason;   // karar kaydında görünen neden
};

enum class AbortChoice_legacy { Continue, Abort };
enum class ThreatResponse_legacy { Continue, CounterFire, Trade, Defend };
enum class CommitChoice_legacy { Continue, Fire, Reassess };
enum class SupportChoice_legacy { Continue, SecondShot, Out, Abort, Reassess };
enum class TradeChoice_legacy { Continue, Support, Defend };
enum class Defense_legacy { Beam, Drag, Notch };                  // artan aciliyet sırasıyla; savunma yalnız ileri gider
enum class ReassessChoice_legacy { Abort, Chase, Cold, Out, Recommit };
enum class ColdChoice_legacy { Run, Hold, Recommit, Chase };      // Run: out yönünde kaçmaya devam, Hold: rotayı koru
enum class ChaseChoice_legacy { Continue, Fire, Commit, Out, GiveUp };

namespace decide_legacy
{
    Decision_legacy<AbortChoice_legacy> abort(const Aircraft& own);                                          // kesinti: füzem bitti ya da MAR ihlali
    Decision_legacy<ThreatResponse_legacy> threat_response(const Aircraft& own, const Mission_legacy& mission);     // kesinti: bana gelen güdümlü füze
    Decision_legacy<CommitChoice_legacy> commit(const Aircraft& own, const Mission_legacy& mission);                // COMMIT: ilk atış noktası, TR + mission.early_shot_nm
    Decision_legacy<SupportChoice_legacy> support(const Aircraft& own, const Mission_legacy& mission);              // SUPPORT: 2. atış ve destek sonu
    Decision_legacy<TradeChoice_legacy> trade(const Aircraft& own, const Mission_legacy& mission);                  // TRADE: crank'i ne kadar tutarım
    Decision_legacy<Defense_legacy> defense(const Aircraft& own, const Mission_legacy& mission);                    // DEFEND: kaçış payına göre savunma tipi
    Decision_legacy<ReassessChoice_legacy> reassess(const Aircraft& own, const Mission_legacy& mission);            // REASSESS: taahhüt bitti, sırada ne var
    Decision_legacy<ColdChoice_legacy> cold(const Aircraft& own, const Mission_legacy& mission, bool gave_up_chase); // COLD: recommit anı
    Decision_legacy<ChaseChoice_legacy> chase(const Aircraft& own);                                          // CHASE: kovala, at ya da vazgeç
}
