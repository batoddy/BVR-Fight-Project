"""Canlı kip (protokol v2.2): operatör kontrol portu ve gerçek zamana bağlı saat.

Görüntüleyici sunucusu bağlanır, bir satır istek gönderir, bir satır cevap alır. Emirler red içindir.
"""
import json
import math
import socket
import time

OPERATOR_AIRCRAFT = "red"
SPEED_LIMITS = (0.5, 20.0)
WAIT_STEP_S = 0.01          # beklerken istekler bu aralıkla yoklanır
MAX_LAG_S = 0.5             # sim gerçek zamanın bu kadar gerisine düşerse yetişmeye çalışmaz, saati yeniden kurar
REQUEST_TIMEOUT_S = 0.5     # bağlanan istemcinin isteğini göndermesi için süre
MAX_REQUEST_BYTES = 64 * 1024

MANEUVER_NAMES = ("hold", "commit", "out", "crank", "beam", "notch", "drag", "recommit",
                  "pursuit", "flank", "offset", "fly_heading")
PURSUIT_MODES = ("pure", "lag", "lead", "collision")
OFFSET_SIDES = ("left", "right")


class LiveControl:
    def __init__(self, host, port, recording_directory):
        self.server = socket.create_server((host, port))
        self.server.setblocking(False)
        self.recording = str(recording_directory)   # görüntüleyici kontrol kipinde bu kaydı kendisi açar
        self.is_paused = True                 # canlı kip duraklatılmış başlar
        self.speed = 1.0
        self.time_s = 0.0
        self.is_finished = False
        self.order = dict(seq=0, maneuver="hold")
        self.fire_seq = 0
        self.throttle_norm = None             # None: gazı manevra belirler; manevra değişince de kalır
        self.new_events = []                  # (tür, alanlar): bir sonraki state'le kayda girer
        self.anchor_wall_s = self.anchor_sim_s = None   # devam ve hız değişiminde yeniden kurulur

    def __enter__(self):
        return self

    def __exit__(self, exc_type, exc_value, traceback):
        self.close()

    def close(self):
        self.is_finished = True
        self.server.close()

    # =========================================================================
    # SAAT — sim zamanı, gerçek zaman × hız'ı geçmez
    # =========================================================================

    def wait_turn(self, time_s):
        """Duraklatıldıysa devam edilene kadar, değilse adımın gerçek zamanı gelene kadar bekler; bu sırada istekleri cevaplar."""
        self.time_s = time_s
        self.answer_requests()
        is_waiting = True
        while is_waiting:
            if not self.is_paused:
                due_wall_s = self.anchor_wall_s + (time_s - self.anchor_sim_s) / self.speed
                if time.monotonic() - due_wall_s > MAX_LAG_S:
                    self._anchor()
                    due_wall_s = self.anchor_wall_s
            is_waiting = (self.is_paused or time.monotonic() < due_wall_s)
            if is_waiting:
                time.sleep(WAIT_STEP_S)
                self.answer_requests()

    def _anchor(self):
        self.anchor_wall_s, self.anchor_sim_s = time.monotonic(), self.time_s

    # =========================================================================
    # STATE VE KAYIT
    # =========================================================================

    def operator_packet(self):
        operator = dict(self.order, fire_seq=self.fire_seq)
        if self.throttle_norm is not None:
            operator["throttle_norm"] = self.throttle_norm
        packet = {OPERATOR_AIRCRAFT: operator}
        return packet

    def take_events(self):
        events, self.new_events = self.new_events, []
        return events

    def status(self):
        status = dict(paused=self.is_paused, speed=self.speed, time_s=self.time_s, finished=self.is_finished,
                      order=self.order, fire_seq=self.fire_seq, throttle_norm=self.throttle_norm, recording=self.recording)
        return status

    # =========================================================================
    # KONTROL PORTU — bağlantı başına bir istek, bir cevap
    # =========================================================================

    def answer_requests(self):
        has_pending = True
        while has_pending:
            try:
                client, _ = self.server.accept()
            except OSError:                            # bekleyen yok (BlockingIOError) ya da istemci bağlanırken koptu
                client = None
            has_pending = (client is not None)
            if has_pending:
                with client:
                    client.settimeout(REQUEST_TIMEOUT_S)
                    reply = self._reply(client)
                    try:
                        client.sendall((json.dumps(reply, ensure_ascii=False) + "\n").encode("utf-8"))
                    except OSError:
                        pass                          # istemci cevabı beklemeden gitti

    def _reply(self, client):
        try:
            line = client.makefile("rb").readline(MAX_REQUEST_BYTES)
            self._handle(json.loads(line))
            reply = dict(ok=True, status=self.status())
        except Exception as error:                     # bozuk istek sim'i hiçbir durumda düşürmez; hata cevapta döner
            reply = dict(ok=False, error=str(error), status=self.status())
        return reply

    def _handle(self, request):
        kind = request.get("type") if isinstance(request, dict) else None
        if kind == "order":
            self.order = self._validated_order(request)
            event = {("order_seq" if key == "seq" else key): value for key, value in self.order.items()}   # kayıttaki seq olay sırasıdır
            self.new_events.append(("operator_order", event))
        elif kind == "fire":
            self.fire_seq += 1
            self.new_events.append(("operator_fire", dict(fire_seq=self.fire_seq)))
        elif kind == "throttle":
            is_automatic = (request.get("value") is None)
            self.throttle_norm = None if is_automatic else self._number(request, "value", 0.0, 1.0)
            self.new_events.append(("operator_throttle", dict(throttle_norm=self.throttle_norm)))
        elif kind == "pause":
            self.is_paused = True
        elif kind == "resume":
            self.is_paused = False
            self._anchor()
        elif kind == "speed":
            self.speed = self._number(request, "value", *SPEED_LIMITS)
            self._anchor()
        elif kind != "status":
            raise ValueError(f"Bilinmeyen istek: {kind}")

    def _validated_order(self, request):
        maneuver = request.get("maneuver")
        if maneuver not in MANEUVER_NAMES:
            raise ValueError(f"Bilinmeyen manevra: {maneuver}")
        order = dict(seq=self.order["seq"] + 1, maneuver=maneuver)
        if maneuver == "pursuit":
            order["mode"] = self._choice(request, "mode", PURSUIT_MODES)
        elif maneuver == "flank":
            order["angle_deg"] = self._number(request, "angle_deg", -180.0, 180.0)
        elif maneuver == "offset":
            order["angle_deg"] = self._number(request, "angle_deg", 0.0, 180.0)
            order["side"] = self._choice(request, "side", OFFSET_SIDES)
        elif maneuver == "fly_heading":
            order["heading_deg"] = self._number(request, "heading_deg", 0.0, 360.0)
        return order

    @staticmethod
    def _number(request, key, low, high):
        value = request.get(key)
        is_valid = (type(value) in (int, float) and math.isfinite(value) and low <= value <= high)
        if not is_valid:
            raise ValueError(f"{key} {low}..{high} aralığında sayı olmalı.")
        return float(value)

    @staticmethod
    def _choice(request, key, choices):
        value = request.get(key)
        if value not in choices:
            raise ValueError(f"{key} şunlardan biri olmalı: {', '.join(choices)}")
        return value
