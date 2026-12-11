"""bvr-pilots: protokol v3 paketinden çalışan Python pilotları. RL'siz de kullanılır (sim'e kontrolcü olarak, ya da bir
RL görevinin rakibi olarak). Yalnız bvr-protocol'e bağlıdır.

  picture     Picture: uçağın paketinden kurulan durum (kendisi, düşman, füzeler, tehditler, savaş irtifası)
  geometry    açı, menzil, kerteriz, kinematik yardımcıları
  engagement  R_cold, NEZ, MAR, DOR, WEZ tahminleri (C++ calculations/engagement.cpp'nin Python karşılığı)
  profiles    uçak ve füze profilleri, gaz sabitleri
  maneuvers   manevralar (C++ maneuvers'ın Python karşılığı; farklar maneuvers.py başında)
  pilots      kurallı pilotlar: NormalPilot, ReactingPilot, ShooterPilot, AfterLaunchPilot, ManeuverPilot
  operator    görüntüleyiciden uçurulan operatör pilotu
  controller  PilotController (pilot → sim kontrolcü arayüzü), operator_controller (sim fabrikası)
"""
