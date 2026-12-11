"""Senaryo, simülasyon, TCP bağlantısı ve kaydı birleştiren giriş dosyası.

Workspace içinden: python packages/bvr-sim/simulator/main.py [--name ad] [--altitude m] [--throttle 0..1] [--range NM] [--duration s]
                  [--port n] [--controller uçak=tür ...] [--live [--control-port n]]
Her uçağı bir kontrolcü yönetir (senaryonun controllers alanı ya da --controller; yoksa hepsi tcp):
  tcp                  : TCP'den bağlanan istemci (C++ otopilot: main.exe --aircraft <uçak>), protokol v3
  operator             : görüntüleyiciden uçurulan operatör (--live gerekir)
  stage:<aşama>        : RL aşamasının kırmızı pilotu (ör. stage:6_normal_dusman)
  model:<yol.zip>      : eğitilmiş RL modeli (donmuş PPO; common.yaml action_set ile eğitilmiş olmalı)
  python:<modül:fonksiyon> : başka bir Python kontrolcü fabrikası; fabrika(uçak id, senaryo, **ayarlar) → Controller
--live: gerçek zamanlı, duraklatılmış başlar; operatör emirleri kontrol portundan (dosyanın sonundaki bölüm).
"""
import argparse
import importlib
import math
import sys
import time
from contextlib import ExitStack
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))   # packages/bvr-sim: kurulmadan da çalışsın

from simulator.recorder import Recorder
from simulator.remote import TcpGateway
from simulator.scenario import RECORDINGS_DIRECTORY, load_scenario
from simulator.session import PROTOCOL_VERSION, Session
from simulator.operator_control.live_control import OPERATOR_AIRCRAFT, LiveControl   # operatör kontrolü


def read_arguments():
    parser = argparse.ArgumentParser(description="Simülatörü C++ otopilotla çalıştır.")
    parser.add_argument("--name", help="Kayıt klasörü adı (recordings/<name>); yoksa tarih-saat.")
    parser.add_argument("--altitude", type=float, help="İki uçağın başlangıç irtifası, MSL metre.")
    parser.add_argument("--throttle", type=float, help="İki uçağın başlangıç gazı, 0..1.")
    parser.add_argument("--range", type=float, help="Başlangıç mesafesi, NM; red, blue'nun bu kadar kuzeyine konur.")
    parser.add_argument("--duration", type=float, help="Simülasyon süresi, s; YAML world.duration_s yerine.")
    parser.add_argument("--controller", action="append", default=[], metavar="UÇAK=TÜR",
                        help="Uçağın kontrolcüsü: tcp, operator, stage:<aşama>, model:<yol.zip>, python:<modül:fonksiyon>. Tekrarlanabilir.")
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
    controllers = dict(scenario.get("controllers") or {})
    for assignment in arguments.controller:
        aircraft_id, _, kind = assignment.partition("=")
        controllers[aircraft_id] = controller_setting(kind)
    scenario["controllers"] = {aircraft_id: controllers.get(aircraft_id, dict(type="tcp")) for aircraft_id in scenario["agents"]}


# Komut satırı tür yazımı → senaryodaki controllers biçimi.
def controller_setting(kind):
    setting = dict(type=kind)
    if (kind.startswith("stage:")):
        setting = dict(type="python", factory=STAGE_PILOT_FACTORY, args=dict(stage=kind[len("stage:"):]))
    elif (kind.startswith("model:")):
        setting = dict(type="python", factory=MODEL_FACTORY, args=dict(path=kind[len("model:"):]))
    elif (kind.startswith("python:")):
        setting = dict(type="python", factory=kind[len("python:"):])
    return setting


def main():
    arguments = read_arguments()
    scenario = load_scenario()
    apply_arguments(scenario, arguments)
    network = scenario["connection"]
    settings = scenario["controllers"]
    tcp_aircraft = [aircraft_id for aircraft_id, setting in settings.items() if (setting["type"] == "tcp")]
    operator_aircraft = [aircraft_id for aircraft_id, setting in settings.items() if (setting["type"] == "operator")]
    if (operator_aircraft and not arguments.live):
        raise ValueError("operator kontrolcüsü --live ister.")
    operator_id = operator_aircraft[0] if (operator_aircraft) else OPERATOR_AIRCRAFT   # kayıtta emirlerin uçağı

    with Recorder(RECORDINGS_DIRECTORY, scenario=scenario, name=arguments.name, protocol=PROTOCOL_VERSION,
                  live=operator_live_info(arguments, operator_id)) as recorder, ExitStack() as stack:   # operatör kontrolü: live, stack
        print("Kayıt:", recorder.directory, flush=True)
        live = start_operator_control(arguments, network, stack, recorder.directory)   # operatör kontrolü: --live yoksa None
        controllers = build_controllers(scenario, live)
        if (tcp_aircraft):
            gateway = stack.enter_context(TcpGateway(network["host"], network["port"], tcp_aircraft))
            controllers.update({aircraft_id: gateway for aircraft_id in tcp_aircraft})
        print("Kontrolcüler:", ", ".join(f"{aircraft_id}={setting['type']}" for aircraft_id, setting in settings.items()), flush=True)
        session = Session(scenario, controllers=controllers, recorder=recorder)   # NASA AML uçuş kontrolü (flight_control/TASARIM.md)

        def before_step(running_session):
            add_operator_order(live, recorder, operator_id)        # operatör kontrolü: emir kaydı
            wait_operator_turn(live, running_session.simulation)   # operatör kontrolü: duraklatma ve gerçek zaman
            if scenario["world"]["sleep_s"] > 0 and live is None:  # canlı kipte saati LiveControl bekletir
                time.sleep(scenario["world"]["sleep_s"])

        result = session.run(before_step)
    print(f"Bitti ({result['reason']}). {recorder.snapshots} snapshot, {recorder.event_count} olay.")


STAGE_PILOT_FACTORY = "otopilot_agent.bridge.controllers:stage_pilot_controller"
OPERATOR_FACTORY = "bvr_pilots.controller:operator_controller"
MODEL_FACTORY = "otopilot_agent.bridge.controllers:model_controller"


# Aynı süreçteki kontrolcüler (tcp dışındakiler). Fabrikalar adla içe aktarılır: sim RL koduna doğrudan bağlı değil.
def build_controllers(scenario, live):
    controllers = {}
    for aircraft_id, setting in scenario["controllers"].items():
        if (setting["type"] == "python"):
            controllers[aircraft_id] = load_factory(setting["factory"])(aircraft_id, scenario, **setting.get("args", {}))
        elif (setting["type"] == "operator"):
            order_source = lambda: live.operator_packet()[OPERATOR_AIRCRAFT]   # noqa: E731  son emir
            controllers[aircraft_id] = load_factory(setting.get("factory", OPERATOR_FACTORY))(aircraft_id, scenario, order_source=order_source)
        elif (setting["type"] != "tcp"):
            raise ValueError(f"{aircraft_id}: bilinmeyen kontrolcü türü {setting['type']!r} (tcp, operator, python)")
    return controllers


def load_factory(path):
    module_name, _, function_name = path.partition(":")
    factory = getattr(importlib.import_module(module_name), function_name)
    return factory


# =============================================================================
# OPERATÖR KONTROLÜ (protokol v2.2, canlı kip) — bu kiple yönetmek için burası
# Yukarıda "operatör kontrolü" yorumlu satırlar buradaki fonksiyonları çağırır. --live yokken hepsi etkisizdir.
# =============================================================================

def add_operator_arguments(parser):
    parser.add_argument("--port", type=int, help="C++ bağlantı portu; YAML connection.port yerine.")
    parser.add_argument("--live", action="store_true",
                        help="Canlı kip: gerçek zamanlı, duraklatılmış başlar; operatör emirleri kontrol portundan.")
    parser.add_argument("--control-port", type=int, default=6001, help="Canlı kipte kontrol portu.")


def operator_live_info(arguments, operator_id):
    """manifest.json'daki live alanı; normal koşuda None."""
    info = dict(operator=operator_id, control_port=arguments.control_port) if arguments.live else None
    return info


def start_operator_control(arguments, network, stack, recording_directory):
    live = None
    if arguments.live:
        live = stack.enter_context(LiveControl(network["host"], arguments.control_port, recording_directory))
        print(f"Canlı kip: kontrol portu {network['host']}:{arguments.control_port}, duraklatılmış.", flush=True)
    return live


def wait_operator_turn(live, simulation):
    """Her tick'in kararından önce: duraklatılmışken bekler; beklerken gelen emir hemen bu tick'in kararına girer."""
    if live is not None:
        live.wait_turn(simulation.time_s)                                 # beklerken istekleri cevaplar


def add_operator_order(live, recorder, operator_id):
    """Emirler kayda (events.jsonl) operatörün uçağıyla yazılır; uygulayan operatör kontrolcüsüdür (otopilot_agent/operator_pilot.py)."""
    if live is not None:
        recorder.record_operator(operator_id, live.take_events())


if __name__ == "__main__":
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8")
    try:
        main()
    except KeyboardInterrupt:
        print("Simülasyon durduruldu; kayıtlar kapatıldı.")
    except (ConnectionError, OSError, ValueError) as error:
        sys.exit(f"Simülasyon durdu: {error}")
