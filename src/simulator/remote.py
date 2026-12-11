"""TCP kontrolcüleri (protokol v3): dışarıdan bağlanan istemciler (C++ otopilot ya da başka bir dil). Python sunucudur.

Akış, her istemci için:
  sim → istemci  hello      {protocol, physics_dt_s, tick_s, aircraft[], available[]}
  istemci → sim  hello_ack  {protocol, controller{name, kind, version}, aircraft[], decision_every_ticks, truth, annotations}
  [sim → istemci state {time_s, aircraft{id: paket}}  →  istemci → sim command {aircraft[{id, flight, launch, annotations}]}]
  sim → istemci  end        {outcome, reason}
truth "all": istemci bütün uçakların paketini alır (bugünkü C++ düşmanın paketini okur); "own": yalnız yönettiklerininkini.
Senaryoda TCP'ye bırakılan bütün uçaklar sahiplenilene kadar yeni istemci beklenir.
"""
import socket

from simulator.connector import MAX_MESSAGE_BYTES, Message
from simulator.session import PROTOCOL_VERSION, Controller, ControllerInfo, ControllerOutput

TRUTH_MODES = ("all", "own")


class RemoteClient:
    """Bir TCP istemcisi: satır başına bir JSON mesajı."""

    def __init__(self, connection, address):
        self.connection = connection
        self.address = address
        self.reader = connection.makefile("rb")
        self.aircraft_ids = []
        self.info = None
        self.truth = "all"

    def send(self, kind, tick, data):
        line = Message(kind, tick, data).encode()
        if (len(line) > MAX_MESSAGE_BYTES):
            raise ValueError("Gönderilecek mesaj 1 MiB sınırını aşıyor.")
        self.connection.sendall(line)

    def receive(self, expected_kind, expected_tick):
        line = self.reader.readline(MAX_MESSAGE_BYTES + 1)
        if (not line):
            raise ConnectionError(f"İstemci {self.address} bağlantıyı kapattı.")
        if (len(line) > MAX_MESSAGE_BYTES or not line.endswith(b"\n")):
            raise ValueError("Mesaj tamamlanmadı veya 1 MiB sınırını aşıyor.")
        message = Message.decode(line)
        if (message.kind != expected_kind or message.tick != expected_tick):
            raise ValueError(f"İstemciden {expected_kind} (tick {expected_tick}) bekleniyordu, "
                             f"{message.kind} (tick {message.tick}) geldi.")
        return message.data

    def close(self):
        for resource in (self.reader, self.connection):
            resource.close()


class TcpGateway(Controller):
    """Senaryoda TCP'ye bırakılan uçakların kontrolcüsü. Her uçak bir istemciye aittir; bir istemci birden çok uçak alabilir."""
    wants_all_packets = True
    decision_every_ticks = 1        # her tick çağrılır; her istemcinin kendi sıklığına decide içinde bakılır

    def __init__(self, host, port, aircraft_ids):
        self.host, self.port = host, port
        self.aircraft_ids = tuple(aircraft_ids)
        self.clients = []
        self.server = None

    # Bütün uçaklar sahiplenilene kadar istemci kabul eder. Dönüş: {uçak id: ControllerInfo}.
    def start(self, hello, packets):
        self.server = socket.create_server((self.host, self.port))
        print(f"Kontrolcü bağlantısı bekleniyor: {self.host}:{self.port} (uçaklar: {', '.join(self.aircraft_ids)})", flush=True)
        infos = {}
        while (len(infos) < len(self.aircraft_ids)):
            connection, address = self.server.accept()
            connection.setsockopt(socket.IPPROTO_TCP, socket.TCP_NODELAY, 1)
            client = RemoteClient(connection, address)
            available = [aircraft_id for aircraft_id in self.aircraft_ids if (aircraft_id not in infos)]
            client.send("hello", 0, dict(hello, available=available))
            infos.update(self.accept_hello_ack(client, client.receive("hello_ack", 0), available))
            self.clients.append(client)
            print(f"İstemci bağlandı: {address[0]}:{address[1]} → {', '.join(client.aircraft_ids)} ({client.info.name})", flush=True)
        return infos

    def accept_hello_ack(self, client, data, available):
        if (str(data.get("protocol")) != PROTOCOL_VERSION):
            raise ValueError(f"İstemci protokolü {data.get('protocol')!r}; sim {PROTOCOL_VERSION} konuşur.")
        requested = list(data.get("aircraft") or available)               # boşsa kalan bütün uçaklar
        unknown = [aircraft_id for aircraft_id in requested if (aircraft_id not in available)]
        if (unknown):
            raise ValueError(f"İstemci yönetemeyeceği uçak istedi: {unknown} (boşta: {available})")
        truth = data.get("truth", "all")
        if (truth not in TRUTH_MODES):
            raise ValueError(f"truth {TRUTH_MODES} olmalı.")
        controller = data.get("controller") or {}
        client.aircraft_ids = requested
        client.truth = truth
        client.info = ControllerInfo(name=str(controller.get("name", "tcp istemcisi")), kind=str(controller.get("kind", "tcp")),
                                     version=str(controller.get("version", "")),
                                     decision_every_ticks=int(data.get("decision_every_ticks", 1)),
                                     channels={aircraft_id: (data.get("annotations") or {}).get(aircraft_id, {}).get("channels", [])
                                               for aircraft_id in requested})
        if (client.info.decision_every_ticks < 1):
            raise ValueError("decision_every_ticks en az 1 olmalı.")
        infos = {aircraft_id: client.info for aircraft_id in requested}
        return infos

    # Karar zamanı gelen her istemciye state, sonra komutlar. packets: bütün uçakların paketleri (wants_all_packets).
    def decide(self, tick, time_s, packets):
        due = [client for client in self.clients if (tick % client.info.decision_every_ticks == 0)]
        for client in due:
            visible = packets if (client.truth == "all") else {aircraft_id: packets[aircraft_id] for aircraft_id in client.aircraft_ids}
            client.send("state", tick, dict(time_s=time_s, aircraft=visible))
        outputs = {}
        for client in due:
            outputs.update(self.read_command(client, client.receive("command", tick)))
        return outputs

    def read_command(self, client, data):
        items = data.get("aircraft")
        if (not isinstance(items, list)):
            raise ValueError("command.aircraft liste olmalı.")
        outputs = {}
        for item in items:
            aircraft_id = item.get("id") if (isinstance(item, dict)) else None
            if (aircraft_id not in client.aircraft_ids):
                raise ValueError(f"İstemci yönetmediği uçağa komut verdi: {aircraft_id}")
            outputs[aircraft_id] = ControllerOutput(flight=dict(item["flight"]), launch=list(item.get("launch", [])),
                                                    annotations=dict(item.get("annotations") or {}))
        missing = [aircraft_id for aircraft_id in client.aircraft_ids if (aircraft_id not in outputs)]
        if (missing):
            raise ValueError(f"Komutta uçak eksik: {missing}")
        return outputs

    def finish(self, tick, outcome):
        for client in self.clients:
            client.send("end", tick, outcome)

    def close(self):
        for client in self.clients:
            client.close()
        if (self.server is not None):
            self.server.close()
        self.clients, self.server = [], None

    def __enter__(self):
        return self

    def __exit__(self, exc_type, exc_value, traceback):
        self.close()
