"""Karakterizasyon (davranış sabitleme) çıktılarını üretir ve karşılaştırır. Modüler geçişin 0. adımı.

İki koşu sabittir, rastgelesi tohumludur; aynı kod her seferinde birebir aynı çıktıyı verir:
  cpp : sim (src/simulator/main.py) + iki C++ otopilot süreci (main.exe --aircraft blue / red, protokol v3).
        Çıktı: sim kaydı (kayit/).
  rl  : RL ortamı (CombatEnv). Tohumlu rastgele eylemlerle birkaç aşamada bölüm + kayıtlı karşılaştırma pilotu uçuşu.
        Çıktı: her bölümün adım adım gözlem/ödül/bitiş satırları + kayıtlı uçuşların sim kaydı.
Başvuru (altin/) kaydet.py ile bir kez alınır; test_karakterizasyon.py her koşuda yeniden üretip başvuruyla karşılaştırır.
Kayıttaki zamana bağlı alan (manifest created_at) karşılaştırmaya girmez.
"""
import gzip
import json
import math
import shutil
import subprocess
import sys
from pathlib import Path

WORKSPACE = Path(__file__).resolve().parents[2]
SRC_DIRECTORY = WORKSPACE / "src"
PYTHON = Path(sys.executable)
CPP_EXECUTABLE = SRC_DIRECTORY / "otopilot" / "main.exe"
GOLDEN_DIRECTORY = Path(__file__).resolve().parent / "altin"

CPP_RANGE_NM = 30.0                 # başlangıç menzili: 150 s içinde atış, füze uçuşu ve savunma görülsün
CPP_DURATION_S = 150.0
SIM_PORT = 6150                     # sim'in dinlediği port (senaryodaki 6000 açık kalsın: kullanıcı aynı anda koşabilir)
CPP_AIRCRAFT = ("blue", "red")      # her uçağa bir C++ süreci
CPP_RECORDING_NAME = "karakterizasyon_cpp"
RUN_TIMEOUT_S = 300.0

RL_EPISODES = (("1_atis", 11), ("3_savunma", 12), ("6_normal_dusman", 13))   # (aşama, tohum): rastgele eylemli bölümler
RL_MAX_STEPS = 90                   # bölüm başına en çok karar adımı (2 s): 180 s
RL_RECORDED_FLIGHTS = (("6_normal_dusman", 0, True), ("6_normal_dusman", 1, False))   # (aşama, sınav sırası, karşılaştırma pilotu mu)
RL_EXAM_FLIGHT_COUNT = 24

IGNORED_MANIFEST_KEYS = ("created_at",)


# Başvuruyu ya da yeni çıktıyı hedef klasöre üretir. Hedef boş olmalı.
def produce_all(target_directory):
    target_directory = Path(target_directory)
    target_directory.mkdir(parents=True, exist_ok=False)
    produce_cpp_run(target_directory / "cpp")
    produce_rl_runs(target_directory / "rl")
    return target_directory


# =============================================================================
# C++ KOŞUSU
# =============================================================================

# Sim'i ve iki C++ sürecini (protokol v3: bir süreç bir uçak) başlatır; sim'in kaydını saklar.
def produce_cpp_run(target_directory):
    target_directory.mkdir(parents=True)
    sim_recording = WORKSPACE / "recordings" / CPP_RECORDING_NAME
    if (sim_recording.exists()):
        shutil.rmtree(sim_recording)                                        # önceki yarım koşunun artığı
    sim_command = [str(PYTHON), "-u", str(SRC_DIRECTORY / "simulator" / "main.py"), "--name", CPP_RECORDING_NAME,
                   "--range", str(CPP_RANGE_NM), "--duration", str(CPP_DURATION_S), "--port", str(SIM_PORT)]
    sim_process = subprocess.Popen(sim_command, cwd=WORKSPACE, stdout=subprocess.PIPE, stderr=subprocess.STDOUT)
    sim_output = wait_for_line(sim_process, b"Kontrolc")                   # sim dinlemeye başladı
    cpp_processes = [subprocess.Popen([str(CPP_EXECUTABLE), "--aircraft", aircraft_id, "127.0.0.1", str(SIM_PORT)],
                                      cwd=CPP_EXECUTABLE.parent, stdout=subprocess.PIPE, stderr=subprocess.STDOUT)
                     for aircraft_id in CPP_AIRCRAFT]
    cpp_outputs = [process.communicate(timeout=RUN_TIMEOUT_S)[0] for process in cpp_processes]
    sim_output += sim_process.communicate(timeout=RUN_TIMEOUT_S)[0]
    if (sim_process.returncode != 0 or any(process.returncode != 0 for process in cpp_processes)):
        raise RuntimeError(f"Koşu hatalı bitti.\nsim:\n{sim_output.decode(errors='replace')}\n"
                           + "\n".join(f"C++:\n{output.decode(errors='replace')}" for output in cpp_outputs))
    copy_recording(sim_recording, target_directory / "kayit")
    shutil.rmtree(sim_recording)


# Sürecin çıktısında işaret görülene kadar okur; okunanı döner.
def wait_for_line(process, marker):
    output = b""
    is_seen = False
    while (not is_seen):
        line = process.stdout.readline()
        if (line == b""):
            raise RuntimeError(f"Süreç '{marker.decode()}' yazmadan bitti:\n{output.decode(errors='replace')}")
        output += line
        is_seen = (marker in line)
    return output


# Kayıt klasörünü sıkıştırarak kopyalar (alt klasörler ve dosya adları korunur, sonuna .gz eklenir).
def copy_recording(source_directory, target_directory):
    target_directory.mkdir(parents=True)
    for source_file in sorted(path for path in source_directory.rglob("*") if (path.is_file())):
        target_file = target_directory / (source_file.relative_to(source_directory).as_posix() + ".gz")
        target_file.parent.mkdir(parents=True, exist_ok=True)
        with source_file.open("rb") as source, gzip.open(target_file, "wb") as target:
            shutil.copyfileobj(source, target)


# =============================================================================
# RL BÖLÜMLERİ
# =============================================================================

# Rastgele eylemli bölümler ve kayıtlı sınav uçuşları. Torch kullanılmaz: eylemler tohumlu numpy üretecinden.
def produce_rl_runs(target_directory):
    sys.path.insert(0, str(SRC_DIRECTORY))
    import numpy as np
    from otopilot_agent.env.actions import ACTION_COUNT, FIRE_CHOICE_COUNT
    from otopilot_agent.env.combat_env import CombatEnv, ExamFlight
    from otopilot_agent.settings import load_common

    target_directory.mkdir(parents=True)
    common = load_common()
    for stage_name, seed in RL_EPISODES:
        environment = CombatEnv(common, stage_name)
        action_generator = np.random.default_rng(seed)
        step_rows = run_episode(environment, seed, lambda: [int(action_generator.integers(ACTION_COUNT)),
                                                            int(action_generator.integers(FIRE_CHOICE_COUNT))])
        environment.close()
        write_json_lines(target_directory / f"bolum_{stage_name}_{seed}.jsonl.gz", step_rows)
    for stage_name, flight_index, is_baseline in RL_RECORDED_FLIGHTS:
        environment = CombatEnv(common, stage_name)
        flight_name = f"sinav_{stage_name}_{flight_index}_{'karsilastirma' if (is_baseline) else 'rastgele'}"
        recording_path = target_directory / "gecici" / flight_name
        environment.set_exam_flight(ExamFlight(stage_name, flight_index, RL_EXAM_FLIGHT_COUNT,
                                               recording_path=recording_path, is_baseline=is_baseline))
        action_generator = np.random.default_rng(100 + flight_index)
        step_rows = run_episode(environment, None, lambda: [int(action_generator.integers(ACTION_COUNT)),
                                                            int(action_generator.integers(FIRE_CHOICE_COUNT))])
        environment.close()
        write_json_lines(target_directory / f"{flight_name}.jsonl.gz", step_rows)
        copy_recording(recording_path, target_directory / f"{flight_name}_kayit")
    shutil.rmtree(target_directory / "gecici")


# Bir bölüm: reset, sonra bitene ya da RL_MAX_STEPS'e kadar adım. Her satır: gözlem, ödül, bitiş, bilgi, ödül dökümü.
def run_episode(environment, seed, choose_action):
    observation, info = environment.reset(seed=seed)
    step_rows = [dict(step=0, observation=observation.tolist(), info=info)]
    is_done = False
    step_index = 0
    while (not is_done and step_index < RL_MAX_STEPS):
        step_index += 1
        action = choose_action()
        observation, reward, is_terminated, is_truncated, info = environment.step(action)
        step_rows.append(dict(step=step_index, action=action, observation=observation.tolist(), reward=float(reward),
                              terminated=bool(is_terminated), truncated=bool(is_truncated), info=info,
                              reward_parts=dict(environment.last_reward_parts)))
        is_done = (is_terminated or is_truncated)
    return step_rows


def write_json_lines(path, rows):
    with gzip.open(path, "wt", encoding="utf-8", newline="\n") as file:
        for row in rows:
            file.write(json.dumps(row, ensure_ascii=False, default=str) + "\n")


# =============================================================================
# KARŞILAŞTIRMA
# =============================================================================

# İki çıktı klasörünü dosya dosya karşılaştırır. Dönüş: farkların listesi (boş = aynı).
# tolerance 0: birebir. Sayısal küçük farkı kabul etmek için (ör. işlem sırası değişti) göreli tolerans verilir.
def compare_directories(expected_directory, actual_directory, tolerance=0.0):
    expected_files = {path.relative_to(expected_directory).as_posix() for path in expected_directory.rglob("*.gz")}
    actual_files = {path.relative_to(actual_directory).as_posix() for path in actual_directory.rglob("*.gz")}
    differences = [f"eksik dosya: {name}" for name in sorted(expected_files - actual_files)]
    differences += [f"fazla dosya: {name}" for name in sorted(actual_files - expected_files)]
    for name in sorted(expected_files & actual_files):
        difference = compare_file(expected_directory / name, actual_directory / name, tolerance)
        if (difference is not None):
            differences.append(f"{name}: {difference}")
    return differences


# Bir dosyanın ilk farkını metin olarak döner; aynıysa None.
def compare_file(expected_path, actual_path, tolerance):
    expected_lines = read_lines(expected_path)
    actual_lines = read_lines(actual_path)
    difference = None
    if (expected_path.name.startswith("manifest.json")):
        difference = compare_values(drop_ignored(json.loads("".join(expected_lines))),
                                    drop_ignored(json.loads("".join(actual_lines))), tolerance, "manifest")
    elif (len(expected_lines) != len(actual_lines)):
        difference = f"satır sayısı {len(expected_lines)} → {len(actual_lines)}"
    else:
        line_index = 0
        while (difference is None and line_index < len(expected_lines)):
            if (expected_lines[line_index] != actual_lines[line_index]):
                difference = compare_line(expected_lines[line_index], actual_lines[line_index], tolerance,
                                          f"satır {line_index + 1}")
            line_index += 1
    return difference


def read_lines(path):
    with gzip.open(path, "rt", encoding="utf-8", newline="") as file:
        lines = file.read().splitlines()
    return lines


def drop_ignored(manifest):
    kept = {key: value for key, value in manifest.items() if (key not in IGNORED_MANIFEST_KEYS)}
    return kept


# Satır JSON ise alan alan, CSV ise hücre hücre karşılaştırılır.
def compare_line(expected_line, actual_line, tolerance, location):
    difference = None
    if (expected_line.startswith("{")):
        difference = compare_values(json.loads(expected_line), json.loads(actual_line), tolerance, location)
    else:
        expected_cells = expected_line.split(",")
        actual_cells = actual_line.split(",")
        if (len(expected_cells) != len(actual_cells)):
            difference = f"{location}: hücre sayısı farklı"
        else:
            cell_index = 0
            while (difference is None and cell_index < len(expected_cells)):
                difference = compare_values(parse_cell(expected_cells[cell_index]), parse_cell(actual_cells[cell_index]),
                                            tolerance, f"{location} sütun {cell_index + 1}")
                cell_index += 1
    return difference


def parse_cell(cell):
    value = cell
    try:
        value = float(cell)
    except ValueError:
        value = cell
    return value


# İç içe değerleri karşılaştırır; ilk farkın yerini ve değerlerini döner.
def compare_values(expected, actual, tolerance, location):
    difference = None
    if (isinstance(expected, bool) or isinstance(actual, bool)):
        difference = None if (expected == actual) else f"{location}: {expected!r} → {actual!r}"
    elif (isinstance(expected, (int, float)) and isinstance(actual, (int, float))):
        is_close = (expected == actual or math.isclose(expected, actual, rel_tol=tolerance, abs_tol=tolerance))
        difference = None if (is_close) else f"{location}: {expected!r} → {actual!r}"
    elif (isinstance(expected, dict) and isinstance(actual, dict)):
        if (set(expected) != set(actual)):
            difference = f"{location}: anahtarlar farklı ({sorted(set(expected) ^ set(actual))})"
        else:
            keys = sorted(expected)
            key_index = 0
            while (difference is None and key_index < len(keys)):
                key = keys[key_index]
                difference = compare_values(expected[key], actual[key], tolerance, f"{location}.{key}")
                key_index += 1
    elif (isinstance(expected, list) and isinstance(actual, list)):
        if (len(expected) != len(actual)):
            difference = f"{location}: uzunluk {len(expected)} → {len(actual)}"
        else:
            item_index = 0
            while (difference is None and item_index < len(expected)):
                difference = compare_values(expected[item_index], actual[item_index], tolerance,
                                            f"{location}[{item_index}]")
                item_index += 1
    elif (expected != actual):
        difference = f"{location}: {expected!r} → {actual!r}"
    return difference
