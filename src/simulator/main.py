"""Senaryo, simülasyon, TCP bağlantısı ve kaydı birleştiren giriş dosyası.

Workspace içinden: python src/simulator/main.py [--name ad] [--altitude m] [--throttle 0..1] [--range NM] [--duration s]
                  [--port n] [--live [--control-port n]]
Python ölçüm gönderir, C++ komutunu bekler, sonra bir tick ilerler (akış eski src/sim/sim_main.py ile aynı).
--live: operatör kontrolü (dosyanın sonundaki bölüm).
"""
import argparse
import math
import sys
import time
from contextlib import ExitStack
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))   # src/ : "simulator" paketini bulmak için

from simulator.connector import Message, TCPConnection
from simulator.flight_control.aml import AMLController
from simulator.recorder import Recorder
from simulator.scenario import WORKSPACE, load_scenario
from simulator.simulation import Simulation
from simulator.operator_control.live_control import OPERATOR_AIRCRAFT, LiveControl   # operatör kontrolü


def read_arguments():
    parser = argparse.ArgumentParser(description="Simülatörü C++ otopilotla çalıştır.")
    parser.add_argument("--name", help="Kayıt klasörü adı (recordings/<name>); yoksa tarih-saat.")
    parser.add_argument("--altitude", type=float, help="İki uçağın başlangıç irtifası, MSL metre.")
    parser.add_argument("--throttle", type=float, help="İki uçağın başlangıç gazı, 0..1.")
    parser.add_argument("--range", type=float, help="Başlangıç mesafesi, NM; red, blue'nun bu kadar kuzeyine konur.")
    parser.add_argument("--duration", type=float, help="Simülasyon süresi, s; YAML world.duration_s yerine.")
    add_operator_arguments(parser)                                # operatör kontrolü: --port, --live, --control-port
    arguments = parser.parse_args()
    if arguments.throttle is not None and not 0.0 <= arguments.throttle <= 1.0:
        parser.error("--throttle 0..1 aralığında olmalı.")
    if arguments.range is not None and arguments.range <= 0.0:
        parser.error("--range pozitif olmalı.")
    if arguments.duration is not None and (not math.isfinite(arguments.duration) or arguments.duration <= 0):
        parser.error("--duration pozitif ve sonlu olmalı.")
    return arguments


def apply_arguments(scenario, arguments):
    """Komut satırı değerlerini senaryonun üstüne yaz."""
    if arguments.duration is not None:
        scenario["world"]["duration_s"] = arguments.duration
    for settings in scenario["agents"].values():
        if arguments.altitude is not None:
            settings["spawn"]["alt"] = arguments.altitude   # ilk irtifa komutu da spawn'dan: uçak bu irtifayı korur
        if arguments.throttle is not None:
            settings["throttle"] = arguments.throttle
    if arguments.range is not None:
        agents = scenario["agents"]
        agents["red"]["spawn"]["lat"] = agents["blue"]["spawn"]["lat"] + arguments.range / 60.0   # 1 NM ≈ 1/60° enlem
    if arguments.port is not None:                                # operatör kontrolü: testte ikinci sim için
        scenario["connection"]["port"] = arguments.port


def main():
    arguments = read_arguments()
    scenario = load_scenario()
    apply_arguments(scenario, arguments)
    simulation = Simulation(scenario, controller_factory=AMLController)   # NASA AML uçuş kontrolü (flight_control/TASARIM.md)
    network = scenario["connection"]

    with Recorder(WORKSPACE / "recordings", scenario=scenario, name=arguments.name,
                  live=operator_live_info(arguments)) as recorder, ExitStack() as stack:   # operatör kontrolü: live, stack
        print("Kayıt:", recorder.directory, flush=True)
        live = start_operator_control(arguments, network, stack, recorder.directory)   # operatör kontrolü: --live yoksa None
        recorder.record(simulation)                                   # ilk ölçüm: C++ ilk kararını buna göre verir
        with TCPConnection(network["host"], network["port"]) as connection:
            connection.send(Message("hello", simulation.tick, simulation.hello()))   # protokol v2: bir kez
            while not simulation.finished():
                state = simulation.read_state()
                add_operator_order(live, recorder, state)             # operatör kontrolü: state'e operator alanı, emir kaydı
                connection.send(Message("state", simulation.tick, state))
                command = connection.receive()                        # C++ cevabını bekle; bu sırada fizik durur
                if command.kind != "command" or command.tick != simulation.tick:
                    raise ValueError("Komut türü veya adım numarası yanlış.")
                recorder.record_calculations(command.data.get("calculations"))   # gönderilen state'in zamanıyla
                wait_operator_turn(live, simulation)                  # operatör kontrolü: duraklatma ve gerçek zaman
                simulation.step(command.data.get("aircraft"), command.data.get("launch", []))
                recorder.record(simulation)
                if scenario["world"]["sleep_s"] > 0 and live is None:   # operatör kontrolü: canlı kipte saat bekletir
                    time.sleep(scenario["world"]["sleep_s"])
            connection.send(Message("end", simulation.tick, {}))
    print(f"Bitti. {recorder.snapshots} snapshot, {recorder.event_count} olay.")


# =============================================================================
# OPERATÖR KONTROLÜ (protokol v2.2, canlı kip) — bu kiple yönetmek için burası
# Yukarıda "operatör kontrolü" yorumlu satırlar buradaki fonksiyonları çağırır. --live yokken hepsi etkisizdir.
# =============================================================================

def add_operator_arguments(parser):
    parser.add_argument("--port", type=int, help="C++ bağlantı portu; YAML connection.port yerine.")
    parser.add_argument("--live", action="store_true",
                        help="Canlı kip: gerçek zamanlı, duraklatılmış başlar; red emirleri kontrol portundan (protokol v2.2).")
    parser.add_argument("--control-port", type=int, default=6001, help="Canlı kipte kontrol portu.")


def operator_live_info(arguments):
    """manifest.json'daki live alanı; normal koşuda None."""
    info = dict(operator=OPERATOR_AIRCRAFT, control_port=arguments.control_port) if arguments.live else None
    return info


def start_operator_control(arguments, network, stack, recording_directory):
    live = None
    if arguments.live:
        live = stack.enter_context(LiveControl(network["host"], arguments.control_port, recording_directory))
        print(f"Canlı kip: kontrol portu {network['host']}:{arguments.control_port}, duraklatılmış.", flush=True)
    return live


def wait_operator_turn(live, simulation):
    """C++ hesabı kaydedildikten sonra, fizik adımından önce: duraklatılmış anın bütün satırları kayıtta tamdır.
    Beklerken gelen emir bir sonraki state'le gider."""
    if live is not None:
        live.wait_turn(simulation.time_s)                                 # beklerken istekleri cevaplar


def add_operator_order(live, recorder, state):
    if live is not None:
        recorder.record_operator(OPERATOR_AIRCRAFT, live.take_events())   # emir, gönderildiği state'in zamanıyla
        state["operator"] = live.operator_packet()


if __name__ == "__main__":
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8")
    try:
        main()
    except KeyboardInterrupt:
        print("Simülasyon durduruldu; kayıtlar kapatıldı.")
    except (ConnectionError, OSError, ValueError) as error:
        sys.exit(f"Simülasyon durdu: {error}")
