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
enum class AfterOutAction { Wait, Recommit, Abort };        // out bitti: açılmaya devam, recommit zamanı geldi, angajmanı bırak
enum class AfterDefenseAction { Approach, FireAndSupport, Out, Abort };   // hot savunma bitti: yaklaş (atış anını bekle), at, çık, füzem kalmadı: kaç
enum class RefireAction { HoldFire, Fire };                               // tekrar atış anı
enum class EnemyColdAction { Chase, Abort };                // düşman cold: kovala, ya da bırak (pes ettim / füzem yok)
enum class AbortDecision{ KeepEngaging, Abort };
enum class FireAction { HoldFire, FireAndSupport, ReassessMidEngagement };
enum class SupportAction { KeepSupporting, Out, ReassessMidEngagement };
enum class SupportWithThreatAction { KeepSupporting, Support, ReassessMidEngagement, ColdDefend };   // Support: tehdit etkisiz kaldı, tehditsiz desteğe devam
enum class TradeAction { KeepTrading, FireAndSupportWithThreat, ColdDefend, ThreatGone };   // ThreatGone: tehdit etkisiz kaldı (→ Reassess_Mid)
enum class TradeManeuver { PurePursuit, Crank };                                            // KeepTrading'de ne uçulacağı: yaklaş ya da crank ile savun
enum class ColdDefenseAction { KeepRunning, Drag, Notch, EndDefense };                       // out ile kaç, drag / notch (şimdilik seçenek), füze etkisiz
enum class ChaseAction { KeepChasing, FireAndSupport, EnemyTurnedHot, GiveUp };   // kovala, at, düşman bana döndü (→ Commit), pes ettim (→ Abort)

namespace decide
{
    Decision<AbortDecision> is_abort_needed(const Aircraft& own);                   // kesinti: MAR ihlali
    Decision<FireAction, ApproachMethod> fire_timing(const Aircraft& own);          // şimdi ateş mi, beklemek mi, vazgeçmek mi; beklerken nasıl yaklaşacağım; TR + mission.early_shot_nm
    Decision<SupportAction> when_to_stop_support(const Aircraft& own);              // desteğe devam mı, out mu, reassess mi
    Decision<SupportWithThreatAction> when_to_stop_support_with_threat(const Aircraft& own);   // tehdit altında desteğe devam mı, reassess mi, savunma mı
    Decision<AfterMyMissileAction> next_after_my_missile(const Aircraft& own);      // füzem bitti/pitbull/yetişemiyor: tekrar angajman, out ya da abort
    Decision<AfterOutAction> recommit_or_leave(const Aircraft& own);                // out bitti: ne zaman recommit, ya da bırak
    Decision<AfterDefenseAction, ApproachMethod> next_after_defence(const Aircraft& own);   // hot savunma bitti: savaş planı; beklerken nasıl yaklaşacağım
    Decision<RefireAction> refire_timing(const Aircraft& own);                       // tekrar atış anı: şimdi at mı, bekle mi
    Decision<EnemyColdAction> chase_or_let_go(const Aircraft& own);                 // düşman cold: kovalamak mı, bırakmak mı

    Decision<TradeAction, TradeManeuver> trade_decision(const Aircraft& own);       // tehdit altında, desteklediğim füze yok: at, yaklaş, crank ile savun, kaç
    Decision<ColdDefenseAction> keep_cold_defending(const Aircraft& own);           // kaçarken: devam mı, bitti mi
    Decision<ChaseAction, ApproachMethod> keep_chasing(const Aircraft& own);        // kaçan düşmanı kovalamaya devam mı, atış mı, düşman döndü mü, bırakıyor muyum; nasıl kovalayacağım
}
