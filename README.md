# BVR Fight Project

İki uçağın görüş ötesi (BVR) hava muharebesi için bir simülatör, ona bağlanan kontrolcüler (C++ kurallı otopilot, Python
pilotları, RL ajanı, insan operatör), bir RL eğitim çerçevesi ve uçuş kayıtlarını 2D/3D oynatan bir görüntüleyici.
Parçalar birbirinin kodunu değil yalnız ortak sözleşmeyi bilir: mesaj protokolü v3 ve kayıt spesifikasyonu v1
(`packages/bvr-protocol`). Böylece simülatör başka bir istemciyle, görüntüleyici başka bir projenin kaydıyla, RL çerçevesi
başka bir görevle kullanılabilir.

```mermaid
flowchart LR
    subgraph Kontrolcüler
        CPP[C++ otopilot<br/>TCP]
        PY[Python pilotu<br/>aynı süreç]
        RL[RL modeli / eğitim<br/>aynı süreç]
        OP[Operatör<br/>görüntüleyiciden]
    end
    Kontrolcüler -- "protokol v3: uçak paketi → uçuş komutu, atış, kanallar" --> SIM[bvr-sim<br/>JSBSim, füze, oturum]
    SIM -- "kayıt spesifikasyonu v1" --> REC[(recordings/)]
    REC --> VIEW[bvr-viewer]
```

## Depo düzeni

| Klasör | Ne | Bağımlı olduğu |
|---|---|---|
| [packages/bvr-protocol](packages/bvr-protocol/README.md) | Sözleşme: v3 mesaj şeması, kayıt spesifikasyonu v1, kanal şeması, manevra kataloğu, kontrolcü tipleri | — |
| [packages/bvr-sim](packages/bvr-sim/simulator/README.md) | Simülatör: JSBSim F-16, uçuş kontrolü, füze ve güdüm, oturum döngüsü, TCP kontrolcüleri, kaydedici | bvr-protocol |
| [packages/bvr-viewer](packages/bvr-viewer/README.md) | Görüntüleyici: kayıt kütüphanesi, 2D/3D sahne, kanallardan paneller, canlı izleme, operatör paneli, eski kayıt dönüştürücüsü | bvr-protocol |
| [packages/bvr-pilots](packages/bvr-pilots/README.md) | Python pilotları: Picture, geometri, NEZ/MAR/DOR, manevralar, kurallı pilotlar, operatör | bvr-protocol |
| [packages/rl-kit](packages/rl-kit/README.md) | Müfredatlı PPO eğitim çerçevesi (Stable-Baselines3), eylem maskeli politika | — |
| [projects/bvr-rl](projects/bvr-rl/otopilot_agent/AJAN_REFERANS.md) | Bu projenin RL görevi: ortam, gözlem, ödül, kırmızı pilotlar, aşamalar (`run.py`) | hepsi |
| [projects/otopilot-cpp](projects/otopilot-cpp/README.md) | C++ kurallı otopilot (FSM); TCP'den protokol v3 konuşur | yalnız şema |
| [docs/mimari](docs/mimari/MODULER_MIMARI_TASLAK.md) | Mimari belgesi (tasarım, geçiş planı) | |
| [tests/karakterizasyon](tests/karakterizasyon/uretim.py) | Bütün sistemin davranışını sabitleyen testler (C++ koşusu + RL bölümleri) | |
| `recordings/` | Uçuş ve deney kayıtları (git dışı; `BVR_RECORDINGS` ile değiştirilebilir) | |

## Rehberler

| Rehber | Örnek |
|---|---|
| [Simülatörü kendi kontrolcünle kullan](docs/rehberler/01_kendi_kontrolcun.md) (Python, aynı süreç ya da başka bir dilden TCP) | [kendi_kontrolcum.py](examples/kendi_kontrolcum.py), [tcp_istemci.py](examples/tcp_istemci.py) |
| [Kaydını görüntüleyicide aç](docs/rehberler/02_kayit_ve_goruntuleyici.md) (kayıt spesifikasyonu v1, kanallar) | [kendi_kaydim.py](examples/kendi_kaydim.py) |
| [RL görevi yaz](docs/rehberler/03_rl_gorevi.md) (rl-kit, eylem maskesi, BVR aşaması eklemek) | [rl_kit_ornek.py](examples/rl_kit_ornek.py) |

## Kurulum (Windows, Python 3.11)

```powershell
python -m venv .venv
.venv\Scripts\python.exe -m pip install -r requirements-lock.txt
foreach ($p in "packages\bvr-protocol","packages\bvr-pilots","packages\rl-kit","packages\bvr-sim","projects\bvr-rl") {
    .venv\Scripts\python.exe -m pip install --no-deps -e $p
}
```

C++ otopilot (CMake + MinGW; kullanıcı klasörünün yolunda boşluk varsa kısa yol gerekir, ayrıntı
[projects/otopilot-cpp/KULLANIM.md](projects/otopilot-cpp/KULLANIM.md)):

```powershell
cmake -S projects\otopilot-cpp -B projects\otopilot-cpp\build -G "MinGW Makefiles"
cmake --build projects\otopilot-cpp\build          # çıktı: projects\otopilot-cpp\main.exe
```

## Çalıştırma

Her uçağı bir kontrolcü yönetir: `--controller <uçak>=tcp | operator | stage:<aşama> | model:<yol.zip> | python:<modül:fonksiyon>`
(verilmezse ikisi de `tcp`).

```powershell
# C++'a karşı C++: sim + iki C++ süreci (bir süreç bir uçak)
.venv\Scripts\python.exe packages\bvr-sim\simulator\main.py --name deneme --range 30
projects\otopilot-cpp\main.exe --aircraft blue
projects\otopilot-cpp\main.exe --aircraft red

# C++'a karşı RL modeli ya da kurallı Python pilotu
.venv\Scripts\python.exe packages\bvr-sim\simulator\main.py --controller red=model:recordings\agent\<deney>\<aşama>\modeller\best_model.zip
.venv\Scripts\python.exe packages\bvr-sim\simulator\main.py --controller red=stage:6_normal_dusman

# Operatör olarak uç (görüntüleyici kontrol kipinde)
.venv\Scripts\python.exe packages\bvr-viewer\viewer.py --mode control
.venv\Scripts\python.exe packages\bvr-sim\simulator\main.py --live --controller red=operator

# Kayıtları izle
.venv\Scripts\python.exe packages\bvr-viewer\viewer.py --recording recordings      # http://127.0.0.1:8765

# RL eğitimi (aşamalar ve başlangıç modeli run.py'de)
.venv\Scripts\python.exe projects\bvr-rl\otopilot_agent\run.py <deney adı>      # → recordings\agent\<deney adı>\
```

Eski biçimdeki kayıtlar bir kez çevrilir: `python packages\bvr-viewer\kayit_donustur.py <eski kayıt ya da kök> <hedef>`.

## Testler

```powershell
.venv\Scripts\python.exe -m pytest packages\bvr-protocol\tests packages\bvr-viewer\tests packages\bvr-sim\simulator\tests tests\karakterizasyon -q
```

Karakterizasyon testi C++'ı da koşar (`projects\otopilot-cpp\main.exe` derlenmiş olmalı; MinGW `bin` klasörü PATH'te).
Bilerek davranış değiştirildiğinde başvuru `tests\karakterizasyon\kaydet.py` ile yenilenir.
