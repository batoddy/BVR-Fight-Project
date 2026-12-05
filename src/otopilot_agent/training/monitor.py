"""Eğitim sırasındaki sınavlar: SB3 EvalCallback'in türevi.

Her eval_interval_steps kararda bir:
  1. Sınav kurulur: eval_episodes uçuş, atış menzilleri fire_range_band_nm arasına eşit dağılır.
     Her sınav birebir aynıdır: 50 bindeki 18 NM uçuşu ile 300 bindeki 18 NM uçuşu aynı başlangıçtan yapılır.
     exam_recorded_ranges_nm'ye en yakın uçuşlar ucuslar/<karar>k_<menzil>NM/ altına kaydedilir (görüntüleyici).
  2. SB3 uçuşları yaptırır (rastgelelik kapalı: ajan en olası eylemi seçer), en iyi modeli modeller/ altına saklar.
  3. Her uçuşun sonucu toplanır: rapor.txt baştan yazılır, degerlendirme.csv'ye bu sınavın satırları eklenir.

Görüntüleyicide bir deneyin uçuşları: klasör seç → recordings/agent/<deney>/ucuslar"""
import collections
import csv

import numpy as np
from stable_baselines3.common.callbacks import EvalCallback

RANGE_BAND_COUNT = 4                 # raporda menzil bandı sayısı (10-30 NM → 10-15, 15-20, 20-25, 25-30)
TOP_MANEUVER_COUNT = 3               # raporda gösterilen en çok seçilen manevra sayısı
SUCCESS_OUTCOMES = ("kaçtı", "düşürdü")
CSV_COLUMNS = ["karar", "atış menzili NM", "sonuç", "süre s", "mavi atış NM", "mavinin füzesi", "en çok seçilen manevralar"]


class ExamCallback(EvalCallback):
    # Sınav ortamları, ayarlar ve deney klasörü. SB3 aralığı ortam başına saydığı için toplam aralık n_envs'e bölünür.
    def __init__(self, exam_envs, settings, experiment_directory):
        training = settings.training
        super().__init__(exam_envs,
                         n_eval_episodes=training.eval_episodes,
                         eval_freq=max(training.eval_interval_steps // training.n_envs, 1),
                         best_model_save_path=str(experiment_directory / "modeller"),
                         log_path=str(experiment_directory / "modeller"),
                         deterministic=True)
        self.settings = settings
        self.experiment_directory = experiment_directory
        self.exam_ranges_nm = exam_fire_ranges_nm(settings)
        self.recorded_flight_indexes = nearest_flight_indexes(self.exam_ranges_nm, training.exam_recorded_ranges_nm)
        self.exam_results = []            # bu sınavın uçuşları
        self.exam_summaries = []          # bütün sınavların özeti: rapor.txt bundan yazılır
        self.best_model_timestep = None

    # SB3 her eğitim adımında çağırır. Sınav zamanıysa: önce sınavı kur, SB3 uçursun, sonra raporu yaz.
    def _on_step(self):
        is_exam_time = (self.eval_freq > 0 and self.n_calls % self.eval_freq == 0)
        if (is_exam_time):
            self.prepare_exam()
        best_reward_before = self.best_mean_reward
        continue_training = super()._on_step()
        if (is_exam_time):
            if (self.best_mean_reward > best_reward_before):
                self.best_model_timestep = self.num_timesteps
            self.write_reports()
        return continue_training

    # Sınav uçuşlarını ortamlara dağıtır: ortam i, i., i + n_envs., i + 2·n_envs. ... uçuşları yapar.
    # SB3 her ortamdan eşit sayıda uçuş ister (eval_episodes / n_envs); dağıtım buna uyar.
    def prepare_exam(self):
        self.exam_results = []
        env_count = self.eval_env.num_envs
        for env_index in range(env_count):
            flights = [self.exam_flight(flight_index)
                       for flight_index in range(env_index, len(self.exam_ranges_nm), env_count)]
            self.eval_env.env_method("set_exam_flights", flights, indices=[env_index])

    # Bir sınav uçuşu: (atış menzili, kayıt klasörü ya da None). Kayıt adı karar sayısı ve menzilden: 0050k_18NM.
    def exam_flight(self, flight_index):
        fire_range_nm = self.exam_ranges_nm[flight_index]
        recording_path = None
        if (flight_index in self.recorded_flight_indexes):
            recording_name = f"{self.num_timesteps // 1000:04d}k_{fire_range_nm:.0f}NM"
            recording_path = self.experiment_directory / "ucuslar" / recording_name
        return (fire_range_nm, recording_path)

    # SB3 sınav sırasında her adımda çağırır; biten uçuşun sonucunu toplar (bilgiyi ortam bölüm sonunda yazar).
    def _log_success_callback(self, locals_, globals_):
        super()._log_success_callback(locals_, globals_)
        if (locals_["done"]):
            info = locals_["info"]
            self.exam_results.append(dict(fire_range_nm=info["fire_range_nm"],
                                          outcome=info["outcome"],
                                          duration_s=info["time_s"],
                                          agent_fire_range_nm=info["agent_fire_range_nm"],
                                          agent_missile=info["agent_missile"],
                                          maneuver_counts=info["maneuver_counts"]))

    # Bu sınavın özetini listeye ekler; rapor.txt'yi baştan yazar, degerlendirme.csv'ye uçuşları ekler.
    def write_reports(self):
        self.exam_summaries.append(exam_summary(self.num_timesteps, self.exam_results, self.settings))
        write_report_text(self.experiment_directory / "rapor.txt", self.experiment_directory.name, self.settings,
                          self.exam_summaries, self.best_model_timestep)
        append_exam_csv(self.experiment_directory / "degerlendirme.csv", self.num_timesteps, self.exam_results)


# Sınavın atış menzilleri: bandın iki ucu dahil, eşit aralıklı eval_episodes değer (10.0, 10.4, ..., 30.0).
def exam_fire_ranges_nm(settings):
    low_nm, high_nm = settings.episode.fire_range_band_nm
    ranges_nm = [float(value) for value in np.linspace(low_nm, high_nm, settings.training.eval_episodes)]
    return ranges_nm


# Kaydedilecek uçuşlar: istenen her menzile en yakın sınav uçuşunun sırası.
def nearest_flight_indexes(exam_ranges_nm, wanted_ranges_nm):
    indexes = {int(np.argmin([abs(exam_range - wanted) for exam_range in exam_ranges_nm])) for wanted in wanted_ranges_nm}
    return indexes


# Bir sınavın özeti: sonuç sayıları, başarı oranı, menzil bantlarına göre başarı, en çok seçilen manevralar.
def exam_summary(timestep, exam_results, settings):
    outcomes = collections.Counter(result["outcome"] for result in exam_results)
    flight_count = max(len(exam_results), 1)
    all_maneuvers = collections.Counter()
    for result in exam_results:
        all_maneuvers.update(result["maneuver_counts"])
    summary = dict(timestep=timestep,
                   escaped=outcomes["kaçtı"], shot_down=outcomes["düşürdü"], hit=outcomes["vuruldu"],
                   no_fire=outcomes["atış yok"],
                   success_rate=(outcomes["kaçtı"] + outcomes["düşürdü"]) / flight_count,
                   band_success_rates=band_success_rates(exam_results, settings),
                   mean_duration_s=sum(result["duration_s"] for result in exam_results) / flight_count,
                   top_maneuvers=maneuver_share_text(all_maneuvers))
    return summary


# Menzil bantlarına göre başarı oranı: bandı RANGE_BAND_COUNT eşit parçaya böler; bandında uçuş yoksa None.
def band_success_rates(exam_results, settings):
    low_nm, high_nm = settings.episode.fire_range_band_nm
    edges_nm = np.linspace(low_nm, high_nm, RANGE_BAND_COUNT + 1)
    rates = []
    for band_index in range(RANGE_BAND_COUNT):
        is_last_band = (band_index == RANGE_BAND_COUNT - 1)
        band_results = [result for result in exam_results
                        if edges_nm[band_index] <= result["fire_range_nm"] < edges_nm[band_index + 1]
                        or (is_last_band and result["fire_range_nm"] == edges_nm[-1])]
        rate = None
        if (band_results):
            rate = sum(result["outcome"] in SUCCESS_OUTCOMES for result in band_results) / len(band_results)
        rates.append(rate)
    return rates


# "drag %31, out %18, notch sağ %9": en çok seçilen manevralar ve tüm seçimler içindeki payları.
def maneuver_share_text(maneuver_counts):
    total = max(sum(maneuver_counts.values()), 1)
    parts = [f"{name} %{count * 100 / total:.0f}" for name, count in maneuver_counts.most_common(TOP_MANEUVER_COUNT)]
    text = ", ".join(parts)
    return text


# rapor.txt: her sınav bir satır. Not Defteri'nde düz okunur; her sınavdan sonra baştan yazılır.
def write_report_text(path, experiment_name, settings, exam_summaries, best_model_timestep):
    training = settings.training
    low_nm, high_nm = settings.episode.fire_range_band_nm
    band_edges = np.linspace(low_nm, high_nm, RANGE_BAND_COUNT + 1)
    band_titles = " ".join(f"{band_edges[index]:.0f}-{band_edges[index + 1]:.0f}".rjust(6) for index in range(RANGE_BAND_COUNT))
    lines = [f"Deney: {experiment_name}    {training.total_timesteps} karar, {training.n_envs} paralel ortam",
             f"Sınav: {training.eval_episodes} uçuş, atış menzili {low_nm:.0f}-{high_nm:.0f} NM'ye eşit dağılı, rastgelelik kapalı",
             "",
             f"   karar  kaçtı düşürdü vuruldu atış_yok  başarı | {band_titles} NM | ort. süre | en çok seçilen",
             "-" * 118]
    for summary in exam_summaries:
        band_texts = " ".join(percent_text(rate).rjust(6) for rate in summary["band_success_rates"])
        lines.append(f"{summary['timestep']:8d}  {summary['escaped']:5d} {summary['shot_down']:7d} {summary['hit']:7d}"
                     f" {summary['no_fire']:8d}"
                     f"  {percent_text(summary['success_rate']):>6} | {band_texts}    | {summary['mean_duration_s']:7.0f} s"
                     f" | {summary['top_maneuvers']}")
    best_text = "henüz yok" if (best_model_timestep is None) else f"{best_model_timestep}. karar (modeller/best_model.zip)"
    lines += ["",
              f"En iyi model: {best_text}",
              "",
              "Sütunlar:",
              "  kaçtı       = kırmızının füzesi boşa gitti, ikisi de sağ",
              "  düşürdü     = mavinin füzesi kırmızıyı vurdu, mavi sağ",
              "  başarı      = (kaçtı + düşürdü) / tüm sınav uçuşları",
              "  menzil bantları = kırmızının o aralıkta attığı uçuşlarda başarı (yakından atış zor, uzaktan kolay)",
              "  atış_yok    = kırmızı süre içinde atmadı (ajan baştan kaçtı); bölüm süre sınırında kesildi",
              "  mavinin atışları: degerlendirme.csv → mavi atış NM, mavinin füzesi",
              "  en çok seçilen = sınavın tüm kararları içinde manevraların payı",
              "Ayrıntılı eğriler: .venv\\Scripts\\tensorboard.exe --logdir recordings\\agent"]
    path.write_text("\n".join(lines) + "\n", encoding="utf-8")


# degerlendirme.csv: her sınav uçuşu bir satır. Excel (Türkçe) için ayraç ";" ve ondalık virgül.
def append_exam_csv(path, timestep, exam_results):
    is_new_file = (not path.exists())
    with path.open("a", encoding="utf-8-sig", newline="") as file:
        writer = csv.writer(file, delimiter=";")
        if (is_new_file):
            writer.writerow(CSV_COLUMNS)
        for result in sorted(exam_results, key=lambda result: result["fire_range_nm"]):
            writer.writerow([timestep,
                             excel_number(result["fire_range_nm"]),
                             result["outcome"],
                             excel_number(result["duration_s"]),
                             optional_excel_number(result["agent_fire_range_nm"]),
                             result["agent_missile"],
                             maneuver_share_text(collections.Counter(result["maneuver_counts"]))])


def percent_text(rate):
    text = "-" if (rate is None) else f"%{rate * 100:.0f}"
    return text


def excel_number(value):
    text = f"{value:.1f}".replace(".", ",")
    return text


# Değer yoksa (ör. mavi atmadı) boş hücre.
def optional_excel_number(value):
    text = "" if (value is None) else excel_number(value)
    return text
