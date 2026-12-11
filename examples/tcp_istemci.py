"""Örnek: simülatöre TCP'den bağlanan bir kontrolcü (protokol v3). Yalnız Python standart kütüphanesi; satır başına JSON
okuyup yazabilen her dil (C++, C#, Rust ...) aynısını yapar. Rehber: docs/rehberler/01_kendi_kontrolcun.md

    Terminal 1: .venv\\Scripts\\python.exe packages\\bvr-sim\\simulator\\main.py --name ornek_tcp --range 30 --duration 120
    Terminal 2: python examples\\tcp_istemci.py                 (boştaki bütün uçakları alır: blue ve red)
                python examples\\tcp_istemci.py blue            (yalnız blue; red'i başka bir istemci ya da C++ alır)
                python examples\\tcp_istemci.py --port 6001     (sim --port ile başka portta açıldıysa)

Akış: sim → hello · istemci → hello_ack · [sim → state · istemci → command] × N · sim → end
"""
import json
import math
import socket
import sys

HOST, PORT = "127.0.0.1", 6000
EARTH_RADIUS_M = 6371000.0


def send(stream, kind, tick, data):
    stream.write((json.dumps(dict(kind=kind, tick=tick, data=data)) + "\n").encode("utf-8"))
    stream.flush()


def bearing_deg(own, other):
    north = math.radians(other["lat_deg"] - own["lat_deg"])
    east = math.radians(other["lon_deg"] - own["lon_deg"]) * math.cos(math.radians(own["lat_deg"]))
    return math.degrees(math.atan2(east, north)) % 360.0


def main():
    arguments = sys.argv[1:]
    port = int(arguments[arguments.index("--port") + 1]) if ("--port" in arguments) else PORT
    requested = [argument for argument in arguments if (not argument.startswith("--") and argument != str(port))]   # boş: hepsi
    with socket.create_connection((HOST, port)) as connection:
        stream = connection.makefile("rwb")
        hello = json.loads(stream.readline())                                   # uçaklar, silahlar, boştaki uçaklar
        aircraft = requested or hello["data"]["available"]
        channels = [dict(key="note", type="text", label="Not", group="karar")]
        send(stream, "hello_ack", hello["tick"], dict(
            protocol="3.0", controller=dict(name="tcp_istemci örneği", kind="python"), aircraft=aircraft,
            decision_every_ticks=1, truth="all", annotations={aircraft_id: dict(channels=channels) for aircraft_id in aircraft}))
        print("Bağlandı, yönetilen uçaklar:", aircraft)
        message = json.loads(stream.readline())
        while (message["kind"] == "state"):
            packets = message["data"]["aircraft"]
            items = []
            for aircraft_id in aircraft:
                own = packets[aircraft_id]["own"]["kinematics"]
                contacts = packets[aircraft_id]["contacts"]
                heading = bearing_deg(own, contacts[0]["kinematics"]) if (contacts) else own["yaw_deg"] % 360.0
                items.append(dict(id=aircraft_id,
                                  flight=dict(mode="target", heading_deg=heading, altitude_m=own["alt_m"], throttle=0.45),
                                  launch=[], annotations=dict(note="düşmana yönel")))
            send(stream, "command", message["tick"], dict(aircraft=items))
            message = json.loads(stream.readline())
        print("Bitti:", message["data"])                                       # end: {outcome, reason}


if __name__ == "__main__":
    main()
