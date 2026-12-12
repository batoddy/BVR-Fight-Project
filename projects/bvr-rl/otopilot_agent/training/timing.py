"""Aşama süresi dökümü ve ilerleme satırı. Toplama: ortamlar uçuyor (sınav hariç). Güncelleme: PPO ağı eğitiyor.
Sınav: görevin değerlendirme süreleri (görev timer.exam_s'e ekler). Diğer: ortam kurma, model yükleme/kaydetme."""
import time

from stable_baselines3.common.callbacks import BaseCallback

from rl_kit.text import count_text, duration_text


class StageTimer:
    """Bir aşamanın süre dökümü, saniye. Toplama: ortamlar uçuyor (sınav hariç). Güncelleme: PPO ağı eğitiyor.
    Sınav: aşama ve hedef sınavları ile bağımsız test. Diğer: ortam kurma, model yükleme/kaydetme."""

    def __init__(self):
        self.start_time = time.perf_counter()
        self.collect_s = 0.0
        self.update_s = 0.0
        self.exam_s = 0.0

    def elapsed_s(self):
        elapsed = time.perf_counter() - self.start_time
        return elapsed

    # "18 dk 3 s (toplama 12 dk, güncelleme 2 dk, sınav 4 dk, diğer 9 s)"
    def summary_text(self):
        elapsed = self.elapsed_s()
        other_s = max(elapsed - self.collect_s - self.update_s - self.exam_s, 0.0)
        text = (f"{duration_text(elapsed)} (toplama {duration_text(self.collect_s)}, güncelleme {duration_text(self.update_s)},"
                f" sınav {duration_text(self.exam_s)}, diğer {duration_text(other_s)})")
        return text


class ProgressCallback(BaseCallback):
    """Her güncelleme turunun sonunda terminale tek satır ilerleme ve TensorBoard'a zaman/ eğrileri:
      zaman/karar_hizi    : bu turun toplama hızı (karar/s; sınav ve güncelleme hariç: saf simülasyon + ağın eylem seçmesi)
      zaman/toplama_s     : bu turun toplama süresi
      zaman/guncelleme_s  : bir önceki güncellemenin süresi (PPO.train)
    Sınav toplama sırasında koşar (ExamCallback._on_step); süresi toplamadan düşülür.
    Kalan süre, aşama başından beri geçen toplam süreyle hesaplanır (sınav ve güncelleme dahil): gerçekçi tahmin.
    Callback listesinde ExamCallback'ten önce olmalı: aşama sonu sınavı son güncellemenin süresine karışmasın."""

    def __init__(self, timer, stage_name, total_timesteps):
        super().__init__(verbose=0)
        self.timer = timer
        self.stage_name = stage_name
        self.total_timesteps = total_timesteps
        self.rollout_start_time = None
        self.rollout_start_timesteps = 0
        self.rollout_start_exam_s = 0.0
        self.rollout_end_time = None             # son turun bittiği an: güncelleme bundan sonra başlar
        self.is_collecting = False

    def _on_rollout_start(self):
        now = time.perf_counter()
        if (self.rollout_end_time is not None):
            update_s = now - self.rollout_end_time
            self.timer.update_s += update_s
            self.logger.record("zaman/guncelleme_s", update_s)
        self.rollout_start_time = now
        self.rollout_start_timesteps = self.num_timesteps
        self.rollout_start_exam_s = self.timer.exam_s
        self.is_collecting = True

    def _on_step(self):
        return True

    def _on_rollout_end(self):
        now = time.perf_counter()
        collect_s = self.add_collect_time(now)
        self.rollout_end_time = now
        self.is_collecting = False
        rollout_decisions = self.num_timesteps - self.rollout_start_timesteps
        self.logger.record("zaman/toplama_s", collect_s)
        self.logger.record("zaman/karar_hizi", rollout_decisions / max(collect_s, 1e-9))
        self.print_progress()

    # Son tur ya erken bitirmeyle yarıda kaldı (toplama) ya da son güncellemeyle bitti.
    def _on_training_end(self):
        now = time.perf_counter()
        if (self.is_collecting):
            self.add_collect_time(now)
        elif (self.rollout_end_time is not None):
            self.timer.update_s += now - self.rollout_end_time

    # Turun başından şimdiye kadar geçen süre, bu arada koşan sınavlar hariç. Dönüş: eklenen toplama süresi.
    def add_collect_time(self, now):
        exam_during_rollout_s = self.timer.exam_s - self.rollout_start_exam_s
        collect_s = max(now - self.rollout_start_time - exam_during_rollout_s, 0.0)
        self.timer.collect_s += collect_s
        return collect_s

    # [3_savunma] 45.056/150.000 karar (%30) | 290 karar/s | geçen 2 dk 35 s | aşamanın kalanı ~6 dk
    def print_progress(self):
        elapsed = self.timer.elapsed_s()
        decisions_per_second = self.num_timesteps / max(elapsed, 1e-9)
        remaining_s = max(self.total_timesteps - self.num_timesteps, 0) / max(decisions_per_second, 1e-9)
        print(f"[{self.stage_name}] {count_text(self.num_timesteps)}/{count_text(self.total_timesteps)} karar"
              f" (%{self.num_timesteps / self.total_timesteps * 100:.0f}) | {decisions_per_second:.0f} karar/s"
              f" | geçen {duration_text(elapsed)} | aşamanın kalanı ~{duration_text(remaining_s)}", flush=True)
