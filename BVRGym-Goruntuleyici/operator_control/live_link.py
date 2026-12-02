"""Canlı kayıt (protokol v2.2): sim'in kontrol portu ve büyüyen kaydın oturumu bozmadan yayını.

Görüntüleyici kontrol kipindeyken sim'in kontrol portunu yoklar; sim cevap veriyorsa status.recording kaydı canlıdır.
"""
import json
import math
from pathlib import Path
import shutil
import socket
import tempfile

CONTROL_HOST = '127.0.0.1'   # sim yalnız yerel adreste dinler
TIMEOUT_S = 0.5
MAX_REPLY_BYTES = 64 * 1024
REQUEST_TYPES = ('order', 'fire', 'throttle', 'pause', 'resume', 'speed', 'status')
CALCULATIONS = 'calculations.csv'   # recordings.CALCULATIONS; nesne dosyası değildir, ilk satırı tutulmaz
LIVE_POLL_S = 0.1                   # canlı kayıtta sunucunun okuma aralığı (değilse RecordingStore.poll_seconds)


def send_control(port, request):
    """Bir istek, bir cevap. Sim kapalıysa OSError, cevap bozuksa ValueError."""
    if not isinstance(request, dict) or request.get('type') not in REQUEST_TYPES:
        raise ValueError('Geçersiz kontrol isteği')
    with socket.create_connection((CONTROL_HOST, port), timeout=TIMEOUT_S) as client:
        client.sendall((json.dumps(request, ensure_ascii=False) + '\n').encode('utf-8'))
        line = client.makefile('rb').readline(MAX_REPLY_BYTES)
    reply = json.loads(line)
    if not isinstance(reply, dict) or not isinstance(reply.get('status'), dict):
        raise ValueError('Sim kontrol cevabı bozuk')
    return reply


def safe_horizon(samples):
    """Her uçağın yazdığı son zamanın en küçüğü. Bundan önceki satırlar tamdır: aynı tick'in füze satırları
    ve C++ hesabı (calculations.csv) bir sonraki tick'in uçak satırından önce yazılır.
    Sim duraklatılmışken ufuk anı da tamdır: sim, o anın C++ hesabını kaydettikten sonra bekler."""
    last = {}
    for row in samples:
        if row.get('kind') == 'aircraft':
            last[row['id']] = row['sim_time_s']
    horizon = min(last.values()) if last else -math.inf
    return horizon


class LiveTail:
    """Büyüyen kaydı baştan okumadan izler: her CSV'nin yalnız yeni satırları okunur. Gerekenler (başlık, ilk satır,
    son CONTEXT_S saniye) geçici bir ayna klasöre yazılır ve kaydın olağan okuyucusu orada çalışır.
    İlk satır harita orijini ile iz başlangıcı aynı kalsın diye, bağlam hız tahmini (1 s pencere) tam olsun diye tutulur."""
    CONTEXT_S = 2.0
    COPIED = ('manifest.json', 'events.jsonl')   # küçük dosyalar, tam kopyalanır

    def __init__(self, directory):
        self.directory = Path(directory)
        self.mirror = Path(tempfile.mkdtemp(prefix='bvr-live-'))
        self.files = {}                          # ad → offset, başlık, ilk satır, (zaman, satır) listesi

    def read(self, read_recording, since_s):
        """since_s: yayınlanmış son zaman. Ondan CONTEXT_S öncesine kadarki satırlarla okuyucunun (samples, entities) sonucu."""
        for path in sorted(self.directory.glob('*.csv')):
            tail = self.files.setdefault(path.name, dict(offset=0, header=None, first=None, lines=[]))
            self._read_new(path, tail)
            keep_after_s = since_s - self.CONTEXT_S
            tail['lines'] = [(time_s, line) for time_s, line in tail['lines'] if time_s >= keep_after_s]
            is_object = (path.name != CALCULATIONS)
            first = [tail['first']] if (is_object and tail['first'] is not None and not
                                        (tail['lines'] and tail['lines'][0][1] == tail['first'])) else []
            content = (tail['header'] or b'') + b''.join(first + [line for _, line in tail['lines']])
            (self.mirror / path.name).write_bytes(content)
        for name in self.COPIED:
            if (self.directory / name).is_file():
                shutil.copyfile(self.directory / name, self.mirror / name)
        return read_recording(self.mirror)

    def _read_new(self, path, tail):
        with path.open('rb') as handle:
            handle.seek(tail['offset'])
            chunk = handle.read()
        complete = chunk[:chunk.rfind(b'\n') + 1]           # yarım yazılmış son satır sonraki okumaya kalır
        tail['offset'] += len(complete)
        for line in complete.splitlines(keepends=True):
            if tail['header'] is None:
                tail['header'] = line
            elif line.strip():
                time_s = float(line.split(b',', 1)[0])       # her kayıt dosyasının ilk sütunu time_s
                tail['first'] = line if tail['first'] is None else tail['first']
                tail['lines'].append((time_s, line))

    def close(self):
        shutil.rmtree(self.mirror, ignore_errors=True)


def new_rows(samples, published_last_s, horizon_s, is_paused):
    """Yayınlanmış son zamandan sonra, ufuktan önceki satırlar (duraklatılmışken ufuk dahil); zaman sırasında."""
    rows = [row for row in samples
            if published_last_s < row['sim_time_s'] and (row['sim_time_s'] < horizon_s or (is_paused and row['sim_time_s'] == horizon_s))]
    return rows
