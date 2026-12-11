"""Protokol v3 uyum testi: gerçek sime (TcpGateway) bir Python istemcisi bağlanır, iki uçağı düz uçurur ve ilk tick'te
atış emri verir. İki yöndeki her mesaj şemaya göre doğrulanır. Başka dilde istemci yazana kısa bir örnek de olur.
Koşma (Workspace-moduler içinden): .venv/Scripts/python.exe -m pytest paketler/bvr-protocol/tests -q
"""
import copy
import json
import socket
import sys
import threading
from pathlib import Path

WORKSPACE = Path(__file__).resolve().parents[3]
sys.path.insert(0, str(WORKSPACE / "src"))

from bvr_protocol import message_errors

PORT = 6170


# İstemci: hello'yu oku → hello_ack → her state'e command → end. Gelen ve giden mesajlar listeye eklenir.
def run_client(messages):
    with socket.create_connection(("127.0.0.1", PORT), timeout=30) as connection:
        reader = connection.makefile("rb")

        def send(kind, tick, data):
            message = dict(kind=kind, tick=tick, data=data)
            messages.append(message)
            connection.sendall((json.dumps(message) + "\n").encode("utf-8"))

        hello = json.loads(reader.readline())
        messages.append(hello)
        aircraft = {item["id"]: item for item in hello["data"]["aircraft"]}
        send("hello_ack", hello["tick"], dict(protocol="3.0", controller=dict(name="test istemcisi", kind="python"),
                                              aircraft=hello["data"]["available"], truth="all",
                                              annotations={aircraft_id: dict(channels=[dict(key="note", type="text", label="Not", group="karar")])
                                                           for aircraft_id in hello["data"]["available"]}))
        message = json.loads(reader.readline())
        while (message["kind"] == "state"):
            messages.append(message)
            items = []
            for aircraft_id, packet in message["data"]["aircraft"].items():
                kinematics = packet["own"]["kinematics"]
                enemy = next(other for other in aircraft if (other != aircraft_id))
                items.append(dict(id=aircraft_id, flight=dict(mode="target", heading_deg=kinematics["yaw_deg"] % 360,
                                                              altitude_m=kinematics["alt_m"], throttle=0.45),
                                  launch=[dict(target_id=enemy)] if (message["tick"] == 1) else [],
                                  annotations=dict(note=f"tick {message['tick']}")))
            send("command", message["tick"], dict(aircraft=items))
            message = json.loads(reader.readline())
        messages.append(message)


def test_sim_ve_istemci_mesajlari_v3_semasina_uyar(tmp_path):
    from simulator.recorder import Recorder
    from simulator.remote import TcpGateway
    from simulator.scenario import load_scenario
    from simulator.session import Session

    scenario = copy.deepcopy(load_scenario())
    scenario["world"]["duration_s"] = 5.0
    messages = []
    client = threading.Thread(target=run_client, args=(messages,))
    with TcpGateway("127.0.0.1", PORT, list(scenario["agents"])) as gateway, \
            Recorder(tmp_path, scenario=scenario, name="kayit", protocol="3.0") as recorder:
        client.start()
        session = Session(scenario, {aircraft_id: gateway for aircraft_id in scenario["agents"]}, recorder=recorder)
        result = session.run()
    client.join(timeout=30)
    kinds = [message["kind"] for message in messages]
    assert kinds[:2] == ["hello", "hello_ack"] and kinds[-1] == "end" and kinds.count("state") == kinds.count("command") > 0
    errors = [(message["kind"], message["tick"], message_errors(message)[:2]) for message in messages if (message_errors(message))]
    assert errors == []
    assert result["reason"] == "time"
    events = (tmp_path / "kayit" / "events.jsonl").read_text(encoding="utf-8")
    assert "launch_accepted" in events
    assert "tick 1" in (tmp_path / "kayit" / "annotations" / "blue.csv").read_text(encoding="utf-8")
