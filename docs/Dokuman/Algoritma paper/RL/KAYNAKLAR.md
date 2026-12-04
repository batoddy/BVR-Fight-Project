# RL Kaynakları — BVR Karar Verme

Dosya adı düzeni: `yıl-başlık.pdf`. Yıl, yayımlandığı dergi ya da konferansın yılıdır; yayımlanmamışsa ilk arXiv sürümünün yılı.
Açıklamalar özet ve giriş bölümlerinden çıkarıldı; makalelerin tam metni okunmadı. "Bizim için" satırı, makalenin projedeki hangi kararla ilgili olduğunu söyler.

**Önerilen okuma sırası:** 01/2026-Hierarchical-Hybrid → 01/2025-Dynamic-and-Adaptive → 02/2023-Self-Play-and-State-Stacking → 01/2024-Improved-Self-Play → 03/2020-Calculated-Moves → 05/2026-BVR-Sim

---

## 00 — En alakalı

Aşağıdaki klasörlerden kopyalar; açıklamaları kendi bölümlerinde.

| Dosya | Neden burada |
|---|---|
| [2026-Hierarchical-Hybrid-Action-RL-for-BVR-Decision-Making](00-en-alakali/2026-Hierarchical-Hybrid-Action-RL-for-BVR-Decision-Making.pdf) | Planımıza en yakın: FSM rakip, öğretmenle başlatma, manevra ve atış birlikte |
| [2025-Dynamic-and-Adaptive-Learning-for-BVR-Decision-Making](00-en-alakali/2025-Dynamic-and-Adaptive-Learning-for-BVR-Decision-Making.pdf) | Rakip havuzu ve rakip seçimi |
| [2024-BVR-Decision-Making-Improved-Self-Play-DRL](00-en-alakali/2024-BVR-Decision-Making-Improved-Self-Play-DRL.pdf) | Seyrek ödül ve self-play |
| [2023-Hierarchical-RL-for-Air-Combat-AlphaDogfight](00-en-alakali/2023-Hierarchical-RL-for-Air-Combat-AlphaDogfight.pdf) | Hiyerarşik seçici, uzman bilgisinin aktarımı |
| [2023-Self-Play-and-State-Stacking-Noisy-Air-Combat](00-en-alakali/2023-Self-Play-and-State-Stacking-Noisy-Air-Combat.pdf) | Kısıtlı ve gürültülü sensörle eğitim |
| [2024-Situation-Awareness-for-Multiple-Missiles-Evasion](00-en-alakali/2024-Situation-Awareness-for-Multiple-Missiles-Evasion.pdf) | Risk tabanlı füze savunması kararı |
| [2024-BVR-Gym](00-en-alakali/2024-BVR-Gym.pdf) | Bizim sim'in atası |
| [2026-BVR-Sim](00-en-alakali/2026-BVR-Sim.pdf) | Taktik eylem katmanı ve eğitim hızı |

---

## 01 — Karar odaklı BVR RL

| Dosya | Yazar, yayın | Ne yapıyor | Bizim için |
|---|---|---|---|
| [2026-Hierarchical-Hybrid-Action-RL-for-BVR-Decision-Making](01-karar-odakli-bvr-rl/2026-Hierarchical-Hybrid-Action-RL-for-BVR-Decision-Making.pdf) | Guo ve ark. (Beihang), *Defence Technology* | Manevra ve atış kararını birlikte öğrenen hiyerarşik, karma (sürekli + ayrık) eylemli PPO. Radar ve füze modelleri var. Alt seviye PID verisiyle ön eğitilip RL ile ince ayarlanıyor. Rakip FSM tabanlı bir uzman | Planımıza en yakın çalışma: FSM rakip, öğretmenle başlatma, karma eylem uzayı |
| [2025-Dynamic-and-Adaptive-Learning-for-BVR-Decision-Making](01-karar-odakli-bvr-rl/2025-Dynamic-and-Adaptive-Learning-for-BVR-Decision-Making.pdf) | Wang ve ark., *Aerospace Science and Technology* 163 | Manevra ile atış kararının birbirine bağlılığı, rakip stratejisine uyum ve rakip seçiminde denge (opponent learning) | Rakip havuzu ve self-play tasarımı |
| [2024-BVR-Decision-Making-Improved-Self-Play-DRL](01-karar-odakli-bvr-rl/2024-BVR-Decision-Making-Improved-Self-Play-DRL.pdf) | Zhao ve ark., IEEE MLNLP 2024 | Seyrek ödüle karşı süreç yönlendirici ödüller ve iyileştirilmiş self-play. Kural tabanlı uzmana karşı ~%79 kazanma | Ödül şekillendirme |
| [2025-Hierarchical-RL-Decision-Generation-for-BVR](01-karar-odakli-bvr-rl/2025-Hierarchical-RL-Decision-Generation-for-BVR.pdf) | Li ve ark., IEEE CEC 2025 | Hiyerarşik RL (LSTM-DQN) ile davranış ağacı (behavior tree) birleşimi | Kural yapısıyla öğrenmenin birlikte kullanımı |
| [2021-DRL-Maneuver-Planning-of-BVR-Air-Combat](01-karar-odakli-bvr-rl/2021-DRL-Maneuver-Planning-of-BVR-Air-Combat.pdf) | Hu ve ark., *IEEE Access* | Karar katmanı ile kontrol katmanının ayrıldığı LSTM-DQN. Füze öldürme zarfını (kill envelope) kullanıyor | Katmanlı mimari örneği, WEZ benzeri özelliklerin kullanımı |
| [2023-Hierarchical-RL-for-Air-Combat-AlphaDogfight](01-karar-odakli-bvr-rl/2023-Hierarchical-RL-for-Air-Combat-AlphaDogfight.pdf) | Pope ve ark. (Lockheed Martin), *IEEE Trans. on AI*, arXiv 2105.00990 | AlphaDogfight ajanı: bir üst seçici, uzmanlaşmış alt politikalar (bölge kontrolü, temkinli atıcı, agresif atıcı) arasında seçim yapıyor. Uzman bilgisi ödül şekillendirmesiyle aktarılmış | Hiyerarşik seçici, uzman bilgisinin RL'e aktarımı. Not: senaryosu it dalaşı |
| [2023-Autonomous-Agent-for-BVR-Air-Combat-DRL](01-karar-odakli-bvr-rl/2023-Autonomous-Agent-for-BVR-Air-Combat-DRL.pdf) | Dantas, Maximo, Yoneyama (ITA, Brezilya), arXiv 2304.09669 | Operasyonel metriklere dayalı ödülle BVR ajanı (DQN ailesi), self-play ile taktik arama hedefi | Ödülü operasyonel ölçütlere bağlamak |
| [2025-Hierarchical-MARL-Aerial-Combat-Tactics](01-karar-odakli-bvr-rl/2025-Hierarchical-MARL-Aerial-Combat-Tactics.pdf) | Selmonaj ve ark. (IDSIA / armasuisse), arXiv 2505.08995 | Farklı tipte uçaklar için hiyerarşik çok ajanlı RL ve müfredatla öğrenme | Müfredat tasarımı, ileride çoklu uçak |

## 02 — Sensör ve durum farkındalığı

| Dosya | Yazar, yayın | Ne yapıyor | Bizim için |
|---|---|---|---|
| [2023-Self-Play-and-State-Stacking-Noisy-Air-Combat](02-sensor-ve-durum-farkindaligi/2023-Self-Play-and-State-Stacking-Noisy-Air-Combat.pdf) | Taşbaş, Şahin, Üre (İTÜ / ASELSAN), AIAA SciTech 2023 | Gürültülü gözlemle self-play. Durum yığma (state stacking) ile kısmi gözlemin üstesinden geliniyor. Rakip periyodik olarak ajanın dondurulmuş bir kopyası | Kısıtlı ve gürültülü sensörle eğitim |
| [2025-DRL-Agents-Collective-Situational-Awareness-BVR](02-sensor-ve-durum-farkindaligi/2025-DRL-Agents-Collective-Situational-Awareness-BVR.pdf) | Dantas ve ark., *IEEE Access* | 2v2 BVR, ortak durum farkındalığı, AsaGym kütüphanesi | Durum farkındalığının gözleme nasıl konduğu |
| [2011-Situation-and-Threat-Assessment-in-BVR-Combat](02-sensor-ve-durum-farkindaligi/2011-Situation-and-Threat-Assessment-in-BVR-Combat.pdf) | Rao ve ark. (NAL Hindistan), AIAA GNC 2011 | Belirsizlik altında BVR durum ve tehdit değerlendirmesi. RL değil | Kritiğe ve gözleme verilecek özelliklerin tasarımı |
| [2021-Engagement-Decision-Support-for-BVR](02-sensor-ve-durum-farkindaligi/2021-Engagement-Decision-Support-for-BVR.pdf) | Dantas ve ark., arXiv 2111.03059 | Savunmacı karşı hava görevlerinde, simülasyon verisiyle eğitilmiş angajman karar destek aracı | Angajmana girmeli miyim kararı |
| [2025-PoKER-Probability-of-Kill-Estimation](02-sensor-ve-durum-farkindaligi/2025-PoKER-Probability-of-Kill-Estimation.pdf) | Dantas ve ark., *J. of Defense Modeling and Simulation* | Makine öğrenmesiyle füze isabet olasılığı (Pk) tahmini, WEZ'in olasılıksal hali | Kritiğe ya da atış kararına girdi olabilecek bir özellik |

## 03 — Atış kararı ve öğretme

| Dosya | Yazar, yayın | Ne yapıyor | Bizim için |
|---|---|---|---|
| [2025-Imitative-RL-Pursuit-Lock-Launch](03-atis-karari-ve-ogretme/2025-Imitative-RL-Pursuit-Lock-Launch.pdf) | Li ve ark. (HIT), arXiv 2406.11562 | Taklitle öğrenme ile RL'in birleşimi: takip, kilit ve atış. Senaryosu görüş içi (WVR) | Kuralları ve gösterimleri RL'e aktarma (kickstarting benzeri) |
| [2022-Supervised-ML-for-Effective-Missile-Launch-BVR](03-atis-karari-ve-ogretme/2022-Supervised-ML-for-Effective-Missile-Launch-BVR.pdf) | Dantas ve ark., Winter Simulation Conference 2022 | Atış anını gözetimli öğrenmeyle seçmek | Atış zamanlaması için bir taban çizgisi |
| [2020-Calculated-Moves-Generating-Air-Combat-Behaviour](03-atis-karari-ve-ogretme/2020-Calculated-Moves-Generating-Air-Combat-Behaviour.pdf) | Toubman, doktora tezi (Leiden / NLR) | Hollanda Hava Kuvvetleri BVR eğitim simülatörü için dynamic scripting: kural tabanlı FSM parçalarını öğrenmeyle yeniden birleştiriyor, okunabilirliği koruyor. ~250 sayfa | Kuraldan öğrenmeye geçişte bir ara yol |

## 04 — Füze savunması

| Dosya | Yazar, yayın | Ne yapıyor | Bizim için |
|---|---|---|---|
| [2026-Missile-Avoidance-KAN-Lambda-PPO](04-fuze-savunmasi/2026-Missile-Avoidance-KAN-Lambda-PPO.pdf) | Deng ve ark., *Defence Technology* 56 | Orta ve uzun menzilli füzeden kaçma. KAN ağları, λ-return PPO, katastrofik unutmaya karşı önlem | Müfredatın "yalnız füzeden kaçma" aşaması |
| [2024-Situation-Awareness-for-Multiple-Missiles-Evasion](04-fuze-savunmasi/2024-Situation-Awareness-for-Multiple-Missiles-Evasion.pdf) | Scukins, Klein, Kroon, Ögren (SAAB / KTH), arXiv 2402.10101 | Çoklu füzeye karşı seçeneklerin riskini değerlendirip en az riskli eylemi öneren bir karar destek aracı | Risk tabanlı savunma kararı |
| [2025-Multi-Stage-Evasion-of-Short-Distance-Missile](04-fuze-savunmasi/2025-Multi-Stage-Evasion-of-Short-Distance-Missile.pdf) | Niu, Zhou, Xiong (HIT Shenzhen), IEEE TAES | Kısa mesafede tespit edilen füzeden çok aşamalı RL ile kaçma. Kontrol ağırlıklı | Son anda yapılan manevralar |

## 05 — Ortamlar

| Dosya | Yazar, yayın | Ne yapıyor | Bizim için |
|---|---|---|---|
| [2024-BVR-Gym](05-ortamlar/2024-BVR-Gym.pdf) | Scukins, Klein, Kroon, Ögren (SAAB / KTH), arXiv 2403.17533 | JSBSim tabanlı BVR RL ortamı, Gym arayüzü, davranış ağacıyla politika tasarımı. Atış kararı ajana bırakılmamış, koşullar sağlanınca otomatik atılıyor | Bizim sim'in atası. Atışı neden ajana bırakmadıklarına bakılmalı |
| [2026-BVR-Sim](05-ortamlar/2026-BVR-Sim.pdf) | arXiv 2608.25419, kod: github.com/lizi-Margin/bvr_sim | Birden fazla JSBSim uçağı, iç kontrolcülerin üstünde ortak bir taktik eylem katmanı, C++ arka uç, 0,4 s karar aralığı, gerçek zamandan ~100 kat hızlı, MAPPO/HAPPO | Taktik eylem katmanı mimarisi, eğitim hızı. **Not:** bu PDF yazdırılarak alınmış, metin araması çalışmaz. arXiv numarası doğrulanmadı |

## 06 — Yakın muharebe ve kontrol

Karar odaklı değil. Kod yapısı ve self-play kurulumu için referans olarak duruyor.

| Dosya | Yazar, yayın | Ne yapıyor |
|---|---|---|
| [2022-Hierarchical-DRL-6DOF-UCAV-Air-Combat](06-yakin-muharebe-ve-kontrol/2022-Hierarchical-DRL-6DOF-UCAV-Air-Combat.pdf) | Chai ve ark. (CASIA), arXiv 2212.03830 | 6 serbestlik dereceli İHA hava muharebesi için hiyerarşik DRL ve self-play |
| [2022-Maneuver-Decision-RL-and-MCTS](06-yakin-muharebe-ve-kontrol/2022-Maneuver-Decision-RL-and-MCTS.pdf) | Zhang ve ark., *Frontiers in Neurorobotics* | RL ile MCTS'in birleşimi, insan bilgisi olmadan self-play ile manevra kararı. Görüş içi muharebe |

---

`_kopyalar/` klasöründe birebir aynı içerikli dört kopya duruyor; silinebilir.
