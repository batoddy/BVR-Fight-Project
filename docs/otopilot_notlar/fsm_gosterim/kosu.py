"""Sade koşu: kırmızı tek bir kuralla uçar, mavi FSM'dedir. Mavinin durumu okunmaz, yalnız kırmızının kendi hesapları.

Kullanım: kosu.py [kontrol portu=6001] [hız=2] [ilk atış menzili NM=46]
Kural: yaklaş → at → crank ile destekle → füze yaklaşınca out → füze ölünce dön. İlk atış uzaktan; sonrakilerde önce mavinin
atması beklenir. Beam ve notch yok.
"""
import csv
import io
import json
import socket
import sys
import time
from pathlib import Path

PORT = int(sys.argv[1]) if len(sys.argv) > 1 else 6001
SPEED = float(sys.argv[2]) if len(sys.argv) > 2 else 2.0
FIRST_SHOT_NM = float(sys.argv[3]) if len(sys.argv) > 3 else 46.0

DEFEND_NM = 12.0          # gelen füze bu kadar yaklaşınca kaçış başlar
DEAD_MISSILE_MACH = 0.95  # füze bunun altına düşünce kaçış biter
REPLY_NM = 28.0           # mavi attıysa bu menzilin içinde karşılık verilir
OWN_SHOT_NM = 22.0        # mavi hâlâ atmadıysa beklemeden atılan menzil
FIRE_ATA_DEG = 15.0
MISSILE_COUNT = 6


def control(**request):
    reply = None
    tries = 0
    while reply is None and tries < 5:
        tries += 1
        try:
            with socket.create_connection(('127.0.0.1', PORT), timeout=0.5) as client:
                client.sendall((json.dumps(request) + '\n').encode())
                reply = json.loads(client.makefile('rb').readline())
        except (OSError, ValueError):
            time.sleep(0.1)
    if reply is None:
        print('Sim kapandı (koşu bitti) ya da ulaşılamıyor.', flush=True)
        raise SystemExit
    if not reply['ok']:
        raise SystemExit('Sim isteği reddetti: ' + reply['error'])
    return reply['status']


def last_red_row(directory):
    """calculations.csv'deki son tam kırmızı satır; henüz yoksa None."""
    with (directory / 'calculations.csv').open('rb') as file:
        header = file.readline()
        file.seek(0, 2)
        file.seek(max(len(header), file.tell() - 6000))
        text = file.read().decode('utf-8', 'ignore')
    lines = [line for line in text.split('\n')[:-1] if line[:1].isdigit() and ',red,' in line[:40]]
    row = next(csv.DictReader(io.StringIO(header.decode('utf-8-sig') + lines[-1]))) if lines else None
    return row


def read_events(directory):
    lines = (directory / 'events.jsonl').read_text(encoding='utf-8').splitlines()
    return [json.loads(line) for line in lines if line.endswith('}')]


def main():
    directory = Path(control(type='status')['recording'])
    control(type='speed', value=SPEED)
    control(type='resume')
    current_order, shots, is_defending, warnings_at_turn, is_over = None, 0, False, 0, False
    while not is_over:
        is_finished = control(type='status')['finished']
        try:
            row, events = last_red_row(directory), read_events(directory)
        except (OSError, ValueError, StopIteration):
            row, events = None, []
        is_hit = any(event['type'] == 'hit_received' for event in events)
        is_over = (is_finished or is_hit)
        if row is not None and not is_over:
            value = lambda key: float(row[key] or 0)
            time_s, range_nm = value('time_s'), value('range_3d_nm')
            ata_deg, aspect_deg = abs(value('ata_deg')), abs(value('aspect_deg'))
            threat_nm, threat_mach = value('threat_range_nm'), value('threat_mach')
            slots = lambda kind: {event['slot'] for event in events if event['agent'] == 'red' and event['type'] == kind}
            flying = slots('launch_accepted') - slots('missile_lost') - slots('missile_hit')
            is_supporting = bool(flying - slots('missile_pitbull'))
            is_launch_pending = (len(slots('launch_accepted')) < shots)
            warnings = sum(event['agent'] == 'red' and event['type'] == 'missile_launch_warning' for event in events)

            was_defending = is_defending
            is_threat_alive = (threat_nm > 0 and threat_mach > DEAD_MISSILE_MACH)
            is_defending = (is_threat_alive and (was_defending or threat_nm < DEFEND_NM))
            if was_defending and not is_defending:
                warnings_at_turn = warnings                        # yeni tur: mavinin bundan sonraki atışı beklenir

            if is_defending:
                maneuver = dict(maneuver='out')
            elif is_supporting or is_launch_pending:
                maneuver = dict(maneuver='crank')
            else:
                maneuver = dict(maneuver='pursuit', mode='pure')
            if maneuver != current_order:
                control(type='order', **maneuver)
                current_order = maneuver
                print(f"{time_s:6.1f} s  R={range_nm:4.1f} NM  tehdit={threat_nm:4.1f} NM M{threat_mach:.1f}  →  {maneuver['maneuver']}", flush=True)

            is_enemy_cold = (aspect_deg > 110)
            is_first_shot = (shots == 0 and range_nm < FIRST_SHOT_NM)
            is_reply = (shots > 0 and warnings > warnings_at_turn and range_nm < REPLY_NM)
            is_own_shot = (shots > 0 and range_nm < OWN_SHOT_NM)
            is_tail_shot = (is_enemy_cold and range_nm < value('stern_wez_nm') - 1)
            is_free_to_fire = (maneuver['maneuver'] == 'pursuit' and not flying and shots < MISSILE_COUNT and ata_deg < FIRE_ATA_DEG)
            if is_free_to_fire and (is_tail_shot or (not is_enemy_cold and (is_first_shot or is_reply or is_own_shot))):
                control(type='fire')
                shots += 1
                print(f'{time_s:6.1f} s  R={range_nm:4.1f} NM  ATEŞ {shots}', flush=True)
        time.sleep(0.02)
    for event in read_events(directory):
        if event['type'] == 'hit_received':
            print(f"VURULDU: {event['agent']}, {event['sim_time_s']:.1f} s", flush=True)
    print('Koşu bitti.', flush=True)


main()
