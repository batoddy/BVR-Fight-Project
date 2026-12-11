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

enum class AfterMyMissileAction { Watch, Reengage, Out, EnemyCold, Abort };   // füzem bitti/pitbull/yetişemiyor: izle (crank), tekrar angajman, çık, düşman cold, bırak
enum class AfterOutAction { Wait, Recommit, Abort };        // out bitti: açılmaya devam, recommit zamanı geldi, angajmanı bırak
enum class AfterDefenseAction { KeepRunning, Recommit, Abort };   // kaçarak savunma bitti: açılmaya devam, recommit, bırak
enum class RefireAction { HoldFire, Fire };                               // tekrar atış anı
enum class EnemyColdAction { Chase, Abort };                // düşman cold: kovala, ya da bırak (pes ettim / füzem yok)
enum class AbortDecision{ KeepEngaging, Abort };
enum class SupportExit { Dor, Mar };                                                        // tehditsiz destekte çıkış sınırı
enum class FireAction { HoldFire, FireAndSupportDor, FireAndSupportMar, Out, ReassessMidEngagement };
enum class SupportAction { KeepSupporting, Out, ReassessMidEngagement };
enum class SupportWithThreatAction { KeepSupporting, Support, ReassessMidEngagement, ColdDefend };   // Support: tehdit etkisiz kaldı, tehditsiz desteğe devam
enum class TradeAction { KeepTrading, FireAndSupportWithThreat, ColdDefend, ThreatGone };   // ThreatGone: tehdit etkisiz kaldı (→ Reassess_Mid)
enum class TradeManeuver { PurePursuit, Crank, TurnToFire };                                // KeepTrading'de ne uçulacağı: yaklaş, crank ile savun ya da atış için burun çevir
enum class ColdDefenseAction { KeepRunning, Drag, Notch, EndDefense };                       // out ile kaç, drag / notch (şimdilik seçenek), füze etkisiz
enum class ChaseAction { KeepChasing, FireAndSupport, EnemyTurnedHot, GiveUp };   // kovala, at, düşman bana döndü (→ Commit), pes ettim (→ Abort)

namespace decide
{
    inline constexpr double CATCH_SHORTFALL_TOLERANCE_NM = 0.5;   // NM, füzem bundan fazla eksik kalıyorsa destek bırakılır; ufak hatada bırakılmaz
    inline constexpr double FIRE_OFFSET_NM = 1.0;                 // NM, TR'nin bu kadar dışında atılır
    inline constexpr double FIRING_ATA_LIMIT_DEG = 25.0;          // derece, atış için azami |ATA|
    inline constexpr double MIN_FIRE_CATCH_MARGIN_NM = 1.0;       // NM, Trade'de atacağım füze düşman crank yapsa bile en az bu payla yetişmeli
    inline constexpr double FIRE_SLACK_MIN_S = 3.0;               // s, Trade'de son güvenli atış penceresi ve pursuit → crank dönüş payı
    inline constexpr double SUPPORT_MAR_MARGIN_NM = 1.0;          // NM, MAR destekli yakın atışta MAR'ın bu kadar dışında out'a çıkılır
    inline constexpr double LATE_PITBULL_MARGIN_S = 5.0;   // s, füzem çıkış mesafesine varmamdan bu kadar sonrasına kadar pitbull olacaksa yetişiyor sayılır; 1-2 s'lik farkla bırakılmaz
    inline constexpr double ESCAPE_SAFETY_NM = 1.0;   // NM, politika, kaynaksız: kaçarken füze arkamda en az bu kadar mesafede bitmeli (2026-11-07 "zararsız füze ≥ 1 NM" başlangıcı); simde ölçülüp ayarlanacak; Trade, SWT ve check_threat kullanır
    inline constexpr double DRR_RECOMMIT_WAIT_MAX_S = 45.0;   // s, düşman hot iken DRR'ye açılmak için en fazla bekleme süresi; dolunca MRR'ye düşer

    Decision<AbortDecision> is_abort_needed(const Aircraft& own);                   // kesinti: MAR ihlali
    Decision<FireAction, ApproachMethod> fire_timing(const Aircraft& own);          // şimdi ateş mi (DOR / MAR destekli), beklemek mi, out mu; beklerken nasıl yaklaşacağım
    Decision<SupportAction> when_to_stop_support(const Aircraft& own, SupportExit exit_mode);   // desteğe devam mı, out mu, reassess mi
    Decision<SupportWithThreatAction> when_to_stop_support_with_threat(const Aircraft& own);   // tehdit altında desteğe devam mı, reassess mi, savunma mı
    Decision<AfterMyMissileAction> next_after_my_missile(const Aircraft& own);      // füzem bitti/pitbull/yetişemiyor: tekrar angajman, out ya da abort
    Decision<AfterOutAction> recommit_or_leave(const Aircraft& own, double wait_elapsed_s);                // out bitti: ne zaman recommit, ya da bırak
    Decision<AfterDefenseAction> next_after_defence(const Aircraft& own, double wait_elapsed_s);           // kaçarak savunma bitti: açılmaya devam, recommit ya da bırak
    Decision<RefireAction> refire_timing(const Aircraft& own);                       // tekrar atış anı: şimdi at mı, bekle mi
    Decision<EnemyColdAction> chase_or_let_go(const Aircraft& own);                 // düşman cold: kovalamak mı, bırakmak mı

    Decision<TradeAction, TradeManeuver> trade_decision(const Aircraft& own);       // tehdit altında, desteklediğim füze yok: at, yaklaş, crank ile savun, kaç
    Decision<ColdDefenseAction> keep_cold_defending(const Aircraft& own, bool is_out_turn_done);  // ilk dönüş out, sonra tehdit varsa drag, bitince EndDefense
    Decision<ChaseAction, ApproachMethod> keep_chasing(const Aircraft& own);        // kaçan düşmanı kovalamaya devam mı, atış mı, düşman döndü mü, bırakıyor muyum; nasıl kovalayacağım
}
