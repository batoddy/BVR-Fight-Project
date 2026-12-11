"""Eğitim sırasındaki sınavlar, izleme ve rapor.

Aşama başında, her eval_interval_steps kararda bir ve aşama sonunda (ExamCallback):
  1. Aşama sınavı: aşamanın kendi düşmanına karşı exam_flights uçuş. Başlangıç menzilleri banda eşit dağılı, sabit tohumlu:
     her sınav birebir aynı uçuşlardır. record_exam_flights açıksa ucuslar/<karar>_<sıra>/ altına kaydedilir; kayıtta
     ajanın her kararının olasılıkları, beklentisi, ödül dökümü ve en etkili girdileri de vardır (görüntüleyici "Ajan").
  2. Hedef sınavı: son hedefin (common.yaml → target_stage) düşmanına karşı target_exam_flights uçuş.
  Sınav %100 deterministiktir (zar yok): manevra en olası seçenek, ateş ise tetik açıkken P(at) > %50 ise "at" denir
  (ardışık onay: art arda fire_confirm_steps "at" olunca füze çıkar, common.yaml).
  Aşama sınavının ortalama ödülü öncekilerden iyiyse model modeller/best_model.zip olarak saklanır.
  Aşama sınavında kararların girdilere duyarlılığı toplanır (insight.py).
  3. rapor.txt, rapor.html (grafikli, report_html.py) ve deneyin rapor.html'i baştan yazılır; degerlendirme.csv'ye
     bu sınavın uçuşları eklenir; TensorBoard'a sinav/ ve onem/ eğrileri gider.
Eğitim bölümlerinden (TrainingStatsCallback), her güncellemede TensorBoard'a: odul/ (ödül kalemlerinin bölüm başına
ortalaması), secim/ (manevraların seçilme payı), ates/wez_at_orani (atış mümkünken "at" deme oranı).

Karşılaştırma pilotu (kurallı mavi, env/combat_env.py) hedef sınavını koşunun başında bir kez uçar; rapor başında yazılır.
Görüntüleyicide bir aşamanın uçuşları: klasör seç → recordings/agent/<deney>/<aşama>/ucuslar

Süre (StageTimer, ProgressCallback): her güncelleme turunda terminale tek satır ilerleme (karar, hız, geçen, kalan),
sınav başında ve sonunda birer satır, aşama sonunda süre dökümü (toplama / güncelleme / sınav). TensorBoard'a zaman/ eğrileri."""
import collections
import csv
import json
import math
import time
from pathlib import Path

import numpy as np
from stable_baselines3.common.callbacks import BaseCallback

from otopilot_agent.bridge.episode_sampler import EXAM_SEED, TEST_SEED
from otopilot_agent.env.actions import ACTION_NAMES
from otopilot_agent.env.combat_env import BASELINE_FIRE_FRACTION, ExamFlight
from otopilot_agent.env.observation import (CAN_FIRE_INDEX, ENEMY_ATA_COSINE_INDEX, ENEMY_ATA_SINE_INDEX,
                                            RANGE_TO_MY_MAX_INDEX)
from otopilot_agent.env.reward import REWARD_PARTS
from otopilot_agent.training.insight import HEADS, ImportanceCollector, decision_insights, insight_columns
from otopilot_agent.training.report_html import MANEUVER_GROUPS, write_experiment_html, write_stage_html
from rl_kit.text import (count_text, duration_text, excel_number, mean_or_none, percent_text,   # noqa: F401
                         probability_text, ratio_text, tag)
from rl_kit.timing import ProgressCallback, StageTimer   # noqa: F401  (genel süre/ilerleme rl-kit'te)

RANGE_BAND_COUNT = 4                 # raporda başlangıç menzili bandı sayısı
GOOD_SHOT_RANGE_RATIO = BASELINE_FIRE_FRACTION   # iyi atış geometrisi: menzil / Rmax en çok bu (karşılaştırma pilotunun atış oranı)
EARLY_SHOT_RANGE_RATIO = 0.85        # erken/kenar atış geometrisi: menzil / Rmax bunun üstü ya da burun hizasız
FIRE_PROBABILITY_GROUPS = ("wez", "iyi", "erken")  # ateş olasılığının raporlanan grupları (fire_probability_groups)
TOP_MANEUVER_COUNT = 3               # raporda gösterilen en çok seçilen manevra sayısı
CSV_COLUMNS = (["karar", "sınav", "aşama", "başlangıç NM", "kırmızı", "sonuç", "süre s", "ödül", "atış sayısı",
                "atış menzili / Rmax", "pitbull", "vuruş", "en çok seçilen manevralar"]
               + [f"ödül: {part}" for part in REWARD_PARTS])


class ExamCallback(BaseCallback):
    # exam_envs: sınav ortamları (en az sınav uçuşu sayısı kadar). baseline_summary: karşılaştırma pilotunun hedef sınavı.
    # timer: aşamanın StageTimer'ı (sınav süresi buna eklenir).
    def __init__(self, exam_envs, common, stage, stage_directory, baseline_summary, timer, self_play_pool_path=None):
        super().__init__(verbose=0)
        self.timer = timer
        self.exam_envs = exam_envs
        self.common = common
        self.stage = stage
        self.stage_directory = stage_directory
        self.baseline_summary = baseline_summary
        self.self_play_pool_path = self_play_pool_path
        self.exam_rows = []                    # her sınavın özeti: raporlar bundan yazılır
        self.next_exam_timestep = 0
        self.last_exam_timestep = None
        self.best_mean_reward = -math.inf
        self.best_model_timestep = None
        self.passed_exam_count = 0             # arka arkaya early_stop_success'i geçen aşama sınavı (0. karar hariç)

    # Aşama başı sınavı: eğitimden önceki durum (yeni aşamanın düşmanı kayıttan hemen görülür).
    def _on_training_start(self):
        self.run_exams()
        self.next_exam_timestep = self.stage.training.eval_interval_steps

    # False dönerse eğitim durur (erken bitirme): aşama sınavı early_stop_exams kez arka arkaya eşiği geçti.
    def _on_step(self):
        is_continuing = True
        if (self.num_timesteps >= self.next_exam_timestep):
            self.run_exams()
            self.next_exam_timestep += self.stage.training.eval_interval_steps
            if (self.passed_exam_count >= self.stage.training.early_stop_exams):
                print(f"Erken bitirme: {self.stage.name} aşama sınavı {self.passed_exam_count} kez arka arkaya"
                      f" %{self.stage.training.early_stop_success * 100:.0f} ve üstü ({self.num_timesteps}. karar)")
                is_continuing = False
        return is_continuing

    # Aşama sonu sınavı: son model (son sınav tam sonda yapılmadıysa).
    def _on_training_end(self):
        if (self.last_exam_timestep != self.num_timesteps):
            self.run_exams()

    # Aşama sınavı + hedef sınavı → en iyi model, TensorBoard, raporlar.
    def run_exams(self):
        exam_start_time = time.perf_counter()
        is_target_stage = (self.stage.name == self.common.target_stage
                           and self.stage.episode.exam_flights == self.common.target_exam_flights)
        target_text = "" if (is_target_stage) else f" + {self.common.target_exam_flights} hedef"
        print(f"Sınav başlıyor ({count_text(self.num_timesteps)}. karar): {self.stage.episode.exam_flights} aşama"
              f"{target_text} uçuşu", flush=True)
        recording_directory = None
        if (self.stage.training.record_exam_flights):
            recording_directory = self.stage_directory / "ucuslar"
        stage_flights = exam_flights(self.stage.name, self.stage.episode.exam_flights, recording_directory,
                                     f"{self.num_timesteps:07d}")   # tam karar sayısı: aşama sonu sınavı da ayrı klasör alır
        importance = ImportanceCollector()
        stage_results, fire_probabilities = run_exam(self.exam_envs, stage_flights, self.common, self.model, importance)
        # Aşama hedefin kendisiyse iki sınav aynı uçuşlardır (sabit tohum): hedef sınavı ayrıca koşulmaz.
        target_results = stage_results
        if (not is_target_stage):
            target_flights = exam_flights(self.common.target_stage, self.common.target_exam_flights)
            target_results, _ = run_exam(self.exam_envs, target_flights, self.common, self.model)
        stage_summary = exam_summary(stage_results)
        target_summary = exam_summary(target_results)
        is_passed = (stage_summary["success_rate"] >= self.stage.training.early_stop_success)
        self.passed_exam_count = (self.passed_exam_count + 1) if (is_passed and self.num_timesteps > 0) else 0
        if (stage_summary["mean_reward"] >= self.best_mean_reward):
            self.best_mean_reward = stage_summary["mean_reward"]
            self.best_model_timestep = self.num_timesteps
            self.model.save(self.stage_directory / "modeller" / "best_model")
            if (self.self_play_pool_path is not None and self.stage.name == "8_self_play" and self.num_timesteps > 0):
                snapshot_path = self.stage_directory / "modeller" / "havuz" / f"sp_{self.num_timesteps:07d}"
                snapshot_path.parent.mkdir(parents=True, exist_ok=True)
                self.model.save(snapshot_path)
                append_self_play_pool(self.self_play_pool_path, snapshot_path.with_suffix(".zip"))
        importance_summary = importance.summary()
        self.exam_rows.append(dict(timestep=self.num_timesteps, stage=stage_summary, target=target_summary,
                                   band_success_rates=band_success_rates(stage_results, self.stage.episode.start_range_nm),
                                   wez_fire_probability=mean_or_none(fire_probabilities["wez"]),
                                   good_fire_probability=mean_or_none(fire_probabilities["iyi"]),
                                   early_fire_probability=mean_or_none(fire_probabilities["erken"]),
                                   peak_fire_probability=mean_or_none(fire_probabilities["tepe"]),
                                   importance=importance_summary))
        self.log_exam(stage_summary, target_summary, importance_summary)
        write_report_text(self.stage_directory / "rapor.txt", self.stage, self.common, self.exam_rows,
                          self.baseline_summary, self.best_model_timestep)
        append_exam_csv(self.stage_directory / "degerlendirme.csv", self.num_timesteps, "aşama", stage_results)
        latest_flights = [("aşama", result) for result in stage_results]
        if (not is_target_stage):
            append_exam_csv(self.stage_directory / "degerlendirme.csv", self.num_timesteps, "hedef", target_results)
            latest_flights += [("hedef", result) for result in target_results]
        write_stage_html(self.stage_directory / "rapor.html", self.stage, self.common, self.exam_rows,
                         self.baseline_summary, self.best_model_timestep, latest_flights)
        write_experiment_html(self.stage_directory.parent)
        self.last_exam_timestep = self.num_timesteps
        exam_s = time.perf_counter() - exam_start_time
        self.timer.exam_s += exam_s
        self.logger.record("zaman/sinav_s", exam_s)
        print(f"Sınav bitti, {duration_text(exam_s)}: aşama başarısı {percent_text(stage_summary['success_rate'])},"
              f" hedef {percent_text(target_summary['success_rate'])}", flush=True)

    # TensorBoard: sınav sonuçları ve girdi gruplarının payı (onem/<çıktı>/<grup>).
    def log_exam(self, stage_summary, target_summary, importance_summary):
        self.logger.record("sinav/basari", stage_summary["success_rate"])
        self.logger.record("sinav/odul", stage_summary["mean_reward"])
        self.logger.record("sinav/hedef_basari", target_summary["success_rate"])
        for head in HEADS:
            head_summary = importance_summary[head]
            if (head_summary is not None):
                for group, share in head_summary["groups"].items():
                    self.logger.record(f"onem/{tag(head)}/{tag(group)}", share)


class TrainingStatsCallback(BaseCallback):
    """Eğitim bölümlerinden (sınavdan değil), her güncellemede TensorBoard'a:
      odul/<kalem>        : ödül kaleminin bölüm başına ortalaması (ajan ödülü nereden topluyor)
      secim/<manevra>     : manevraların seçilme payı
      ates/wez_at_orani   : atış mümkünken (WEZ, hazır füze, gimbal) "at" deme oranı"""

    def __init__(self):
        super().__init__(verbose=0)
        self.reset_counts()

    def reset_counts(self):
        self.episode_count = 0
        self.reward_totals = collections.Counter()
        self.maneuver_counts = collections.Counter()
        self.wez_ready_steps = 0
        self.wez_fire_requests = 0

    def _on_rollout_start(self):
        self.reset_counts()

    # Biten bölümlerin bilgisi (ortam bölüm sonunda yazar) toplanır.
    def _on_step(self):
        for is_done, info in zip(self.locals["dones"], self.locals["infos"]):
            if (is_done and "reward_parts" in info):
                self.episode_count += 1
                self.reward_totals.update(info["reward_parts"])
                self.maneuver_counts.update(info["maneuver_counts"])
                self.wez_ready_steps += info["wez_ready_steps"]
                self.wez_fire_requests += info["wez_fire_requests"]
        return True

    def _on_rollout_end(self):
        if (self.episode_count > 0):
            for part in REWARD_PARTS:
                self.logger.record(f"odul/{tag(part)}", self.reward_totals[part] / self.episode_count)
            maneuver_total = max(sum(self.maneuver_counts.values()), 1)
            for action_name in ACTION_NAMES:
                self.logger.record(f"secim/{tag(action_name)}", self.maneuver_counts[action_name] / maneuver_total)
        if (self.wez_ready_steps > 0):
            self.logger.record("ates/wez_at_orani", self.wez_fire_requests / self.wez_ready_steps)


# Bir sınavın uçuşları. recording_directory verilirse her uçuş <klasör>/<önek>_<sıra>/ altına kaydedilir.
def exam_flights(stage_name, flight_count, recording_directory=None, recording_prefix="", is_baseline=False,
                 seed_base=EXAM_SEED):
    flights = [ExamFlight(stage_name, flight_index, flight_count,
                          (recording_directory / f"{recording_prefix}_{flight_index + 1}") if (recording_directory is not None)
                          else None,
                          is_baseline, seed_base)
               for flight_index in range(flight_count)]
    return flights


# Uçuşları sınav ortamlarına dağıtır; uçuş sayısı ortam sayısından fazlaysa partiler hâlinde koşar.
def run_exam(exam_envs, flights, common, model=None, importance=None):
    env_count = exam_envs.num_envs
    all_results = []
    all_fire_probabilities = {group: [] for group in FIRE_PROBABILITY_GROUPS}
    all_fire_probabilities["tepe"] = []
    for start in range(0, len(flights), env_count):
        batch = flights[start:start + env_count]
        batch_results, batch_probs = _run_exam_batch(exam_envs, batch, common, model, importance)
        all_results += batch_results
        for key, values in batch_probs.items():
            all_fire_probabilities[key] += values
    return all_results, all_fire_probabilities


def _run_exam_batch(exam_envs, flights, common, model=None, importance=None):
    env_count = exam_envs.num_envs
    for env_index in range(env_count):
        flight = flights[env_index] if (env_index < len(flights)) else None
        exam_envs.env_method("set_exam_flight", flight, indices=[env_index])
    observations = exam_envs.reset()
    is_flying = np.array([env_index < len(flights) for env_index in range(env_count)])
    is_recorded = np.array([env_index < len(flights) and flights[env_index].recording_path is not None
                            for env_index in range(env_count)])
    feature_names = ImportanceCollector().feature_names
    total_rewards = np.zeros(env_count)
    results = [None] * len(flights)
    fire_probabilities = {group: [] for group in FIRE_PROBABILITY_GROUPS}
    peak_fire_probabilities = np.full(env_count, -1.0)   # uçuş başına tetik açıkken en yüksek P(at); -1: tetik hiç açılmadı
    while is_flying.any():
        actions = np.zeros((env_count, 2), dtype=np.int64)
        if (model is not None):
            insights = decision_insights(model, observations)
            can_fire_mask = fire_possible_rows(observations)
            fire_requests = insights["fire_request"]
            actions = np.stack([insights["maneuver_probabilities"].argmax(axis=1), fire_requests], axis=1)
            groups = fire_probability_groups(observations, insights["fire_probability"], is_flying, common)
            for group, values in groups.items():
                fire_probabilities[group] += values
            is_trigger_open = (is_flying & can_fire_mask)
            peak_fire_probabilities[is_trigger_open] = np.maximum(peak_fire_probabilities[is_trigger_open],
                                                                  insights["fire_probability"][is_trigger_open])
            if (importance is not None):
                importance.add(insights, is_flying, can_fire_mask)
            for env_index in np.flatnonzero(is_flying & is_recorded):
                columns = insight_columns(insights, env_index, feature_names, bool(can_fire_mask[env_index]))
                columns["agent_fire_request"] = int(fire_requests[env_index])
                exam_envs.env_method("set_decision_insight", columns, indices=[int(env_index)])
        observations, step_rewards, dones, infos = exam_envs.step(actions)
        total_rewards += step_rewards * is_flying
        for env_index in np.flatnonzero(is_flying & dones):
            results[env_index] = dict(infos[env_index], reward=float(total_rewards[env_index]))
            is_flying[env_index] = False
    fire_probabilities["tepe"] = [float(peak) for peak in peak_fire_probabilities[:len(flights)] if (peak >= 0.0)]
    return results, fire_probabilities


# Self-play havuzuna yeni model yolu ekler (en fazla max_pool son model tutulur).
def append_self_play_pool(pool_path, model_zip_path, max_pool=6):
    pool_path = Path(pool_path)
    paths = []
    if (pool_path.exists()):
        try:
            paths = json.loads(pool_path.read_text(encoding="utf-8"))
        except (OSError, ValueError):
            paths = []
    model_str = str(Path(model_zip_path).resolve())
    if (model_str not in paths):
        paths.append(model_str)
    paths = paths[-max_pool:]
    pool_path.write_text(json.dumps(paths, indent=2), encoding="utf-8")


# Aşama sonu bağımsız nihai test (farklı tohum TEST_SEED, best_model seçimine girmez).
def run_independent_test(exam_envs, common, stage, stage_directory, model, best_timestep):
    if (common.test_exam_flights <= 0):
        return None
    test_flights = exam_flights(stage.name, common.test_exam_flights, seed_base=TEST_SEED)
    test_results, _ = run_exam(exam_envs, test_flights, common, model)
    summary = exam_summary(test_results)
    append_exam_csv(stage_directory / "degerlendirme.csv", best_timestep, "test", test_results)
    report_path = stage_directory / "rapor.txt"
    if (report_path.exists()):
        line = (f"\nBağımsız nihai test ({common.test_exam_flights} uçuş, tohum {TEST_SEED}, en iyi model {best_timestep}. karar): "
                f"başarı {percent_text(summary['success_rate'])}, ödül {summary['mean_reward']:.2f}, "
                f"kaçtı {summary['escaped']}, düşürdü {summary['shot_down']}, vuruldu {summary['hit']}, "
                f"atış_yok {summary['no_fire']}, atış {summary['launch_count']} "
                f"(Rmax oranı {ratio_text(summary['mean_launch_ratio'])}, pitbull {percent_text(summary['pitbull_rate'])}, "
                f"vuruş {percent_text(summary['hit_rate'])})\n")
        with report_path.open("a", encoding="utf-8") as file:
            file.write(line)
    print(f"Bağımsız test {stage.name} ({common.test_exam_flights} uçuş, tohum {TEST_SEED}): "
          f"başarı {percent_text(summary['success_rate'])}, ödül {summary['mean_reward']:.2f}")
    return summary


# Tetik açık olan satırlar: hazır füze + WEZ + radar gimbal + 10 s bekleme dolmuş (gözlemdeki CAN_FIRE_INDEX).
def fire_possible_rows(observations):
    mask = (observations[:, CAN_FIRE_INDEX] > 0.5)
    return mask


# Ateş olasılıklarının durumlara göre grupları ({grup: [olasılık]}), tetik açık ve sınavda hâlâ uçan satırlardan:
#   wez   : tetik açık tüm adımlar (WEZ + gimbal + hazır füze + cooldown dolmuş)
#   iyi   : tetik açık, |ATA| ≤ aligned_launch_ata_deg (15°) ve menzil / Rmax ≤ GOOD_SHOT_RANGE_RATIO (0.7)
#   erken : tetik açık ama menzil / Rmax > EARLY_SHOT_RANGE_RATIO (0.85) ya da |ATA| > 15° (kenar / hizasız)
# Öğrenen ajanda "iyi" %50 üstüne çıkar, "erken" %50 altında kalır.
def fire_probability_groups(observations, fire_probability, rows_mask, common):
    is_fire_possible = (rows_mask & fire_possible_rows(observations))
    ata_deg = np.degrees(np.abs(np.arctan2(observations[:, ENEMY_ATA_SINE_INDEX], observations[:, ENEMY_ATA_COSINE_INDEX])))
    range_ratio = observations[:, RANGE_TO_MY_MAX_INDEX]
    is_aligned = (ata_deg <= common.reward.aligned_launch_ata_deg)
    is_good = (is_aligned & (range_ratio <= GOOD_SHOT_RANGE_RATIO))
    is_early = ((range_ratio > EARLY_SHOT_RANGE_RATIO) | ~is_aligned)
    masks = {"wez": is_fire_possible,
             "iyi": is_fire_possible & is_good,
             "erken": is_fire_possible & is_early}
    groups = {group: fire_probability[mask].tolist() for group, mask in masks.items()}
    return groups


# Bir sınavın özeti: sonuç sayıları, başarı, ortalama ödül ve süre, atış istatistikleri, manevra payları,
# ödül kalemlerinin uçuş başına ortalaması.
def exam_summary(results):
    outcomes = collections.Counter(result["outcome"] for result in results)
    flight_count = max(len(results), 1)
    launch_ratios = [ratio for result in results for ratio in result["launch_range_ratios"]]
    launch_count = len(launch_ratios)
    all_maneuvers = collections.Counter()
    for result in results:
        all_maneuvers.update(result["maneuver_counts"])
    maneuver_total = max(sum(all_maneuvers.values()), 1)
    summary = dict(escaped=outcomes["kaçtı"], shot_down=outcomes["düşürdü"], hit=outcomes["vuruldu"],
                   no_fire=outcomes["atış yok"],
                   success_rate=sum(result["is_success"] for result in results) / flight_count,
                   mean_reward=sum(result["reward"] for result in results) / flight_count,
                   mean_duration_s=sum(result["time_s"] for result in results) / flight_count,
                   launch_count=launch_count,
                   mean_launch_ratio=mean_or_none(launch_ratios),
                   pitbull_rate=(sum(result["pitbull_count"] for result in results) / launch_count) if (launch_count > 0) else None,
                   hit_rate=(sum(result["hit_count"] for result in results) / launch_count) if (launch_count > 0) else None,
                   top_maneuvers=maneuver_share_text(all_maneuvers),
                   maneuver_shares={group: sum(all_maneuvers[name] for name in names) / maneuver_total
                                    for group, names in MANEUVER_GROUPS.items()},
                   reward_parts={part: sum(result["reward_parts"][part] for result in results) / flight_count
                                 for part in REWARD_PARTS})
    return summary


# Başlangıç menzili bantlarına göre başarı: bandı RANGE_BAND_COUNT eşit parçaya böler. Bant sabitse (ör. [80, 80]) boş liste.
def band_success_rates(results, start_range_band_nm):
    low_nm, high_nm = start_range_band_nm
    edges_nm = np.linspace(low_nm, high_nm, RANGE_BAND_COUNT + 1)
    rates = []
    if (high_nm > low_nm):
        for band_index in range(RANGE_BAND_COUNT):
            is_last_band = (band_index == RANGE_BAND_COUNT - 1)
            band_results = [result for result in results
                            if (edges_nm[band_index] <= result["start_range_nm"] < edges_nm[band_index + 1])
                            or (is_last_band and result["start_range_nm"] == edges_nm[-1])]
            rate = None
            if (band_results):
                rate = sum(result["is_success"] for result in band_results) / len(band_results)
            rates.append(rate)
    return rates


# "drag %31, out %18, notch sağ %9": en çok seçilen manevralar ve tüm seçimler içindeki payları.
def maneuver_share_text(maneuver_counts):
    total = max(sum(maneuver_counts.values()), 1)
    parts = [f"{name} %{count * 100 / total:.0f}" for name, count in maneuver_counts.most_common(TOP_MANEUVER_COUNT)]
    text = ", ".join(parts)
    return text


# rapor.txt: her sınav bir satır, altında son sınavın ödül kalemleri ve en etkili girdileri.
# Not Defteri'nde düz okunur; her sınavdan sonra baştan yazılır. Grafikli hâli: rapor.html.
def write_report_text(path, stage, common, exam_rows, baseline_summary, best_model_timestep):
    training = stage.training
    episode = stage.episode
    low_nm, high_nm = episode.start_range_nm
    band_edges = np.linspace(low_nm, high_nm, RANGE_BAND_COUNT + 1)
    band_titles = "bant yok"
    if (high_nm > low_nm):
        band_titles = " ".join(f"{band_edges[index]:.0f}-{band_edges[index + 1]:.0f}".rjust(6)
                               for index in range(RANGE_BAND_COUNT)) + " NM"
    lines = [f"Aşama: {stage.name}    {training.total_timesteps} karar, {training.n_envs} paralel ortam",
             f"Aşama sınavı: {episode.exam_flights} uçuş, başlangıç {low_nm:.0f}-{high_nm:.0f} NM'ye eşit dağılı, rastgelelik kapalı",
             f"Hedef sınavı: {common.target_exam_flights} uçuş, {common.target_stage} düşmanına karşı",
             f"Karşılaştırma pilotu hedef sınavında: başarı {percent_text(baseline_summary['success_rate'])}"
             f" (kaçtı {baseline_summary['escaped']}, düşürdü {baseline_summary['shot_down']},"
             f" vuruldu {baseline_summary['hit']}, atış yok {baseline_summary['no_fire']})",
             "Grafikli hâli: rapor.html",
             "",
             f"   karar  kaçtı düşürdü vuruldu atış_yok  başarı   ödül | {band_titles} |"
             f" atış Rmax_oranı pitbull vuruş | P(at) WEZ   iyi erken  tepe | ort. süre | hedef | en çok seçilen",
             "-" * 160]
    for row in exam_rows:
        summary = row["stage"]
        band_texts = " ".join(percent_text(rate).rjust(6) for rate in row["band_success_rates"]) or "-".rjust(8)
        lines.append(f"{row['timestep']:8d}  {summary['escaped']:5d} {summary['shot_down']:7d} {summary['hit']:7d}"
                     f" {summary['no_fire']:8d}  {percent_text(summary['success_rate']):>6} {summary['mean_reward']:6.2f}"
                     f" | {band_texts}    | {summary['launch_count']:4d} {ratio_text(summary['mean_launch_ratio']):>10}"
                     f" {percent_text(summary['pitbull_rate']):>7} {percent_text(summary['hit_rate']):>5}"
                     f" | {probability_text(row['wez_fire_probability']):>9} {probability_text(row['good_fire_probability']):>5}"
                     f" {probability_text(row['early_fire_probability']):>5} {probability_text(row['peak_fire_probability']):>5}"
                     f" | {summary['mean_duration_s']:7.0f} s"
                     f" | {percent_text(row['target']['success_rate']):>5} | {summary['top_maneuvers']}")
    last_row = exam_rows[-1]
    best_text = "henüz yok" if (best_model_timestep is None) else f"{best_model_timestep}. karar (modeller/best_model.zip)"
    lines += ["",
              f"En iyi model (aşama sınavının ortalama ödülüne göre): {best_text}",
              "",
              f"Son sınavın ödül kalemleri (uçuş başına ortalama, {last_row['timestep']}. karar):",
              "  " + ", ".join(f"{part} {last_row['stage']['reward_parts'][part]:+.3f}" for part in REWARD_PARTS),
              "",
              f"Son sınavda kararın en çok baktığı girdiler (gradyan × girdi, {last_row['timestep']}. karar):"]
    for head in HEADS:
        head_summary = last_row["importance"][head]
        text = "karar yok"
        if (head_summary is not None):
            groups = ", ".join(f"{group} %{share * 100:.0f}" for group, share in head_summary["groups"].items())
            top = ", ".join(f"{name} %{share * 100:.0f}" for name, share in head_summary["top"][:5])
            text = f"gruplar: {groups} | en etkili: {top}"
        lines.append(f"  {head:9s}: {text}")
    lines += ["",
              "Sütunlar (aşama sınavı):",
              "  kaçtı      = kırmızının füzesi boşa gitti, ikisi de sağ",
              "  düşürdü    = kırmızı düştü, mavi sağ",
              "  vuruldu    = mavi düştü (kırmızı da düşmüş olabilir)",
              "  atış_yok   = kırmızı atmadı (füzesi yok ya da süre doldu)",
              "  başarı     = episode.yaml success_outcomes'taki sonuçlar / uçuş;  ödül = uçuş başına ortalama toplam ödül",
              "  menzil bantları = o başlangıç menzilinden yapılan uçuşlarda başarı",
              "  atış       = mavinin attığı füze sayısı;  Rmax_oranı = atış anında menzil / Rmax ortalaması (1 WEZ kenarı)",
              "  pitbull, vuruş = atılan füzelerin pitbull'a giren ve vuran oranı",
              "  P(at)      = ajanın tetik açıkken adım başı ateş olasılığı (WEZ + gimbal + hazır füze + 10 s bekleme dolmuş).",
              "               WEZ: tetik açık tüm adımlar;  iyi: |ATA| ≤ 15° ve menzil/Rmax ≤ 0.7;",
              "               erken: menzil/Rmax > 0.85 ya da |ATA| > 15°. Sınav deterministiktir: P(at) > %50 ise 'at' der, art arda onaylanınca atar.",
              "               tepe: uçuştaki en yüksek P(at), uçuşların ortalaması = kararın keskinliği.",
              "               %90 üstü: model ne zaman atacağına karar vermiş; %50 civarı: kararsız; %50 altı: sınavda hiç atmaz.",
              "  hedef      = hedef sınavında başarı (son hedefin düşmanına karşı); karşılaştırma pilotu çıtadır",
              "  en çok seçilen = sınavın tüm kararları içinde manevraların payı",
              "Uçuş uçuş: degerlendirme.csv. Eğriler: .venv\\Scripts\\tensorboard.exe --logdir recordings\\agent"]
    path.write_text("\n".join(lines) + "\n", encoding="utf-8")


# degerlendirme.csv: her sınav uçuşu bir satır. Excel (Türkçe) için ayraç ";" ve ondalık virgül.
def append_exam_csv(path, timestep, exam_name, results):
    is_new_file = (not path.exists())
    with path.open("a", encoding="utf-8-sig", newline="") as file:
        writer = csv.writer(file, delimiter=";")
        if (is_new_file):
            writer.writerow(CSV_COLUMNS)
        for result in results:
            writer.writerow([timestep, exam_name, result["stage"],
                             excel_number(result["start_range_nm"]),
                             result["enemy"],
                             result["outcome"],
                             excel_number(result["time_s"]),
                             excel_number(result["reward"], 3),
                             len(result["launch_range_ratios"]),
                             " ".join(f"{ratio:.2f}".replace(".", ",") for ratio in result["launch_range_ratios"]),
                             result["pitbull_count"],
                             result["hit_count"],
                             maneuver_share_text(collections.Counter(result["maneuver_counts"]))]
                            + [excel_number(result["reward_parts"][part], 3) for part in REWARD_PARTS])


# TensorBoard etiketi: boşluk yerine alt çizgi.
