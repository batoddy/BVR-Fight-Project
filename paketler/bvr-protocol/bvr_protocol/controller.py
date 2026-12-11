"""Kontrolcü arayüzü (protokol v3'ün Python karşılığı). Simülatör, pilot kütüphaneleri ve RL bu tiplerle konuşur;
TCP'deki karşılığı hello_ack (ControllerInfo) ve command (ControllerOutput) mesajlarıdır.

  girdi  : uçağın paketi (protokol v3 state paketi: own, weapons, contacts, warnings, rwr, events) ve zaman
  çıktı  : ControllerOutput(flight, launch, annotations)
             flight      : uçuş komutu {mode: target, heading_deg, altitude_m, throttle, g_limit?} ya da
                           {mode: direct, bank_deg, g, throttle}
             launch      : atış emirleri [{target_id, request_id?}]
             annotations : kayda yazılacak kanal değerleri {anahtar: değer}; kanallar start'ta bildirilir
"""
from dataclasses import dataclass, field

PROTOCOL_VERSION = "3.0"


@dataclass
class ControllerInfo:
    """Kontrolcünün kendini tanıtması (TCP'de hello_ack). channels: {uçak id: [kanal]} (bvr-protocol kanal şeması)."""
    name: str
    kind: str                                   # cpp, python, rl, operator ...
    version: str = ""
    decision_every_ticks: int = 1               # karar sıklığı; aradaki tick'lerde son uçuş komutu sürer
    channels: dict = field(default_factory=dict)


@dataclass
class ControllerOutput:
    flight: dict
    launch: list = field(default_factory=list)
    annotations: dict = field(default_factory=dict)


class Controller:
    """Kontrolcü arayüzü. aircraft_ids: yönettiği uçaklar (bir C++ süreci tek uçak, bir Python kontrolcüsü bir ya da daha çok).
    wants_all_packets: True ise decide/observe bütün uçakların paketini alır (ör. düşmanın gerçek paketini okuyan C++).
    decision_every_ticks: None ise start'ta bildirilen sıklık; 1 ise her tick çağrılır, sıklığı kendisi yönetir (TCP geçidi)."""
    aircraft_ids = ()
    wants_all_packets = False
    decision_every_ticks = None

    def start(self, hello, packets):
        """Oturum başı: hello (zamanlama, uçaklar, silahlar) ve ilk paketler. ControllerInfo ya da {uçak id: ControllerInfo} döner."""
        raise NotImplementedError

    def decide(self, tick, time_s, packets):
        """Karar anı: {uçak id: paket} → {uçak id: ControllerOutput}."""
        raise NotImplementedError

    def observe(self, tick, time_s, packets):
        """Her fizik adımından sonra yeni paketler (karar anı olmasa da). İsteğe bağlı."""

    def finish(self, tick, outcome):
        """Oturum sonu: sonuç ve sebep."""
