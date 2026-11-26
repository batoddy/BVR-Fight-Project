#pragma once

#include "model/aircraft.hpp"
#include "control/legacy/mission_legacy.hpp"

// Karar noktaları: otopilot hangi fazda olduğunu bilir, bu fonksiyonlar o fazda ne yapılacağını seçer.
// Her fonksiyon saf sorgudur: own ve mission'ı okur, seçimi ve nedenini döndürür; akışı otopilot değiştirir.
// Kurallar, metrikler ve geçiş şeması: control/KARAR_TASARIMI.md
enum class NoMethod { None };   // uygulama yolu olmayan kararlar için

template <typename Choice, typename Method = NoMethod>
struct Decision
{
    Choice choice;
    const char* reason;          // karar kaydında görünen neden
    Method method = Method{};    // kararın nasıl uygulanacağı
};

enum class ApproachMethod { PurePursuit, LeadPursuit, LagPursuit, CollisionPursuit, Flank };   // yaklaşma manevrası; TODO: method'a hız, irtifa ve heading eklenecek

enum class AfterMyMissileAction { Reengage, Out, Abort };   // füzem bitti/pitbull/yetişemiyor: tekrar angajman (2. atış), çık, ya da füzem kalmadı
enum class AfterOutAction { Recommit, Abort };              // out bitti: geri dönmek mi istiyorum, angajmanı mı bırakıyorum
enum class AfterDefenseAction { Reengage, Out, Abort };     // savunma bitti: tekrar angajman, çık, ya da bırak
enum class EnemyColdAction { Chase, LetGo, Abort };         // düşman cold: kovala, bırak (→ Out), ya da füzem yok
enum class AbortDecision{ KeepEngaging, Abort };
enum class ThreatResponse {Trade, Defend };
enum class FireAction { HoldFire, FireAndSupport, ReassessMidEngagement };
enum class SupportAction { KeepSupporting, Out, ReassessMidEngagement };
enum class SupportWithThreatAction { KeepSupporting, ReassessMidEngagement, Defend };
enum class TradeAction { Defend, SupportWithThreat, WaitToFire, FireAndSupportWithThreat };
enum class FireIntent { WantToFire, DontWantToFire };   // düşmana füze atmak istiyor muyum
enum class DefenseType { HotDefend, Drag, Notch, FireAndSupportWithThreat, ColdDefend, EndDefense };   // HotDefend: crank; ColdDefend: out
enum class RecommitAction { Wait, Recommit };
enum class ChaseAction { KeepChasing, FireAndSupport, EnemyTurnedHot, GiveUp };   // kovala, at, düşman bana döndü (→ Commit), bırak (→ Out)

namespace decide
{
    Decision<AbortDecision> is_abort_needed(const Aircraft& own);                   // kesinti: MAR ihlali
    Decision<ThreatResponse> trade_or_defend(const Aircraft& own);                  // kesinti: bana gelen güdümlü füzeye karşılıklı vuruşma mı savunma mı
    Decision<FireAction, ApproachMethod> fire_timing(const Aircraft& own);          // şimdi ateş mi, beklemek mi, vazgeçmek mi; beklerken nasıl yaklaşacağım; TR + mission.early_shot_nm
    Decision<SupportAction> when_to_stop_support(const Aircraft& own);              // desteğe devam mı, out mu, reassess mi
    Decision<SupportWithThreatAction> when_to_stop_support_with_threat(const Aircraft& own);   // tehdit altında desteğe devam mı, reassess mi, savunma mı
    Decision<AfterMyMissileAction> next_after_my_missile(const Aircraft& own);      // füzem bitti/pitbull/yetişemiyor: tekrar angajman, out ya da abort
    Decision<AfterOutAction> recommit_or_leave(const Aircraft& own);                // out bitti: recommit etmek mi istiyorum, angajmanı mı bırakıyorum
    Decision<AfterDefenseAction> next_after_defence(const Aircraft& own);           // savunma bitti: tekrar angajman, out ya da abort
    Decision<EnemyColdAction> chase_or_let_go(const Aircraft& own);                 // düşman cold: kovalamak mı, bırakmak mı

    Decision<TradeAction, ApproachMethod> trade_break_point(const Aircraft& own);   // trade: şimdi mi sonra mı atış, desteğe mi savunmaya mı; beklerken nasıl yaklaşacağım
    Decision<FireIntent> want_to_fire_at_enemy(const Aircraft& own);                // düşmana füze atmak istiyor muyum; hot defend'i seçtirir
    Decision<DefenseType> defense_type(const Aircraft& own);                            // füze etkisiz mi, crank ile savunabilir miyim, savunurken trade'i kazanır hale geldim mi
    Decision<RecommitAction> recommit_timing(const Aircraft& own, bool gave_up_chase);  // recommit istendi: şimdi dönebilir miyim, nasıl döneceğim; gave_up_chase: kovalamayı bırakıp mı geldim
    Decision<ChaseAction, ApproachMethod> keep_chasing(const Aircraft& own);        // kaçan düşmanı kovalamaya devam mı, atış mı, düşman döndü mü, bırakıyor muyum; nasıl kovalayacağım
}
