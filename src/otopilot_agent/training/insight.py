"""Ajanın "düşünce yapısı": ağın bir gözlemde ne istediği ve neye baktığı. Yalnız sınavda hesaplanır, eğitime dokunmaz.

Her karar için:
  olasılıklar : 10 manevranın olasılığı ve P(at) (eylemin iki parçası)
  beklenti    : değer ağının tahmini V(s): "bu durumdan sonra toplam ne kadar ödül alacağım"
  önem        : kararın her girdiye duyarlılığı, gradyan × girdi (|∂çıktı/∂girdi · girdi|), karar başına %100'e oranlanır.
                Üç çıktı için ayrı: manevra (seçilen manevranın log olasılığı), ateş (log P(at) − log P(atma)),
                beklenti (V). Sıfır olan girdinin (ör. boş füze yuvası) önemi 0'dır: kararı o an etkilemiyordur.
İlk katmanın ağırlıklarına bakmak yanıltır (ağ doğrusal değil, girdilerin ölçekleri farklı); bu yüzden gradyan × girdi."""
import collections

import numpy as np
import torch

from otopilot_agent.env.actions import ACTION_NAMES, FIRE_INDEX
from otopilot_agent.env.observation import observation_feature_names

HEADS = ("manevra", "ateş", "beklenti")
TOP_INPUT_COUNT = 3                  # kayıtta karar başına yazılan en etkili girdi sayısı
TOP_FEATURE_COUNT = 10               # raporda gösterilen en etkili girdi sayısı


# Bir grup gözlemin iç bilgileri. Dönüş: dict(maneuver_probabilities (n×10), fire_probability (n): P(at),
# fire_request (n): sınavın deterministik "at" kararı (P(at) > %50 → 1; atış ardışık onayla), value (n), importance {çıktı: (n×girdi) payları}).
def decision_insights(model, observations):
    policy = model.policy
    observation_tensor = policy.obs_to_tensor(observations)[0].detach().clone().requires_grad_(True)
    with torch.enable_grad():
        maneuver_distribution, fire_distribution = policy.get_distribution(observation_tensor).distribution
        maneuver_probabilities = maneuver_distribution.probs
        chosen_maneuvers = maneuver_probabilities.argmax(dim=1)
        outputs = {"manevra": maneuver_distribution.log_prob(chosen_maneuvers),
                   "ateş": fire_distribution.logits[:, FIRE_INDEX] - fire_distribution.logits[:, 0],   # log P(at) − log P(atma)
                   "beklenti": policy.predict_values(observation_tensor).squeeze(-1)}
        gradients = {head: torch.autograd.grad(output.sum(), observation_tensor, retain_graph=True)[0]
                     for head, output in outputs.items()}
    importance = {head: importance_shares(gradient, observation_tensor) for head, gradient in gradients.items()}
    fire_probability = fire_distribution.probs[:, FIRE_INDEX].detach().cpu().numpy()
    insights = dict(maneuver_probabilities=maneuver_probabilities.detach().cpu().numpy(),
                    fire_probability=fire_probability,
                    fire_request=(fire_probability > 0.5).astype(np.int64),
                    value=outputs["beklenti"].detach().cpu().numpy(),
                    importance=importance)
    return insights


# |gradyan × girdi|, her satır kendi toplamına bölünür (karar başına %100).
def importance_shares(gradient, observation_tensor):
    attribution = (gradient * observation_tensor).abs().detach()
    shares = attribution / attribution.sum(dim=1, keepdim=True).clamp_min(1e-12)
    shares_array = shares.cpu().numpy()
    return shares_array


# Kayda gidecek sütunlar ({sütun: değer}), bir gözlem için (row: insights'taki sıra). Adlar combat_env.INSIGHT_COLUMNS.
# is_fire_unlocked False ise tetik kilitlidir: ateş girdisi yerine "tetik kilitli" yazılır.
def insight_columns(insights, row, feature_names, is_fire_unlocked=True):
    columns = {f"agent_prob_{action_name}": round(float(insights["maneuver_probabilities"][row][index]), 4)
               for index, action_name in enumerate(ACTION_NAMES)}
    columns["agent_fire_prob"] = round(float(insights["fire_probability"][row]), 4)
    columns["agent_value"] = round(float(insights["value"][row]), 4)
    columns["agent_maneuver_inputs_text"] = top_inputs_text(insights["importance"]["manevra"][row], feature_names)
    columns["agent_fire_inputs_text"] = (top_inputs_text(insights["importance"]["ateş"][row], feature_names)
                                         if (is_fire_unlocked) else "tetik kilitli")
    return columns


# "düşman: menzil / Rmax'ım %31, ben: geçen süre %12, ...": bir kararın en etkili girdileri.
def top_inputs_text(shares, feature_names):
    top_indexes = np.argsort(shares)[::-1][:TOP_INPUT_COUNT]
    text = ", ".join(f"{feature_names[index][1]} %{shares[index] * 100:.0f}" for index in top_indexes)
    return text


class ImportanceCollector:
    """Bir sınavın kararlarından önem toplar: her çıktı için karar başına payların ortalaması.
    Ateş çıktısı yalnız atış mümkünken (rafta füze var, düşman görünüyor) toplanır; başka anda ateş kararının etkisi yok."""

    def __init__(self, missile_slots):
        self.feature_names = observation_feature_names(missile_slots, ACTION_NAMES)
        self.sums = {head: np.zeros(len(self.feature_names)) for head in HEADS}
        self.counts = {head: 0 for head in HEADS}

    # rows_mask: sayılacak satırlar (sınavda hâlâ uçan ortamlar). can_fire_mask: atış mümkün olan satırlar.
    def add(self, insights, rows_mask, can_fire_mask):
        for head in HEADS:
            head_mask = (rows_mask & can_fire_mask) if (head == "ateş") else rows_mask
            shares = insights["importance"][head][head_mask]
            self.sums[head] += shares.sum(axis=0)
            self.counts[head] += len(shares)

    # Özet: {çıktı: dict(groups={grup: pay}, top=[(girdi, pay)], decisions=karar sayısı)}; kararı olmayan çıktı None.
    def summary(self):
        result = {}
        for head in HEADS:
            head_summary = None
            if (self.counts[head] > 0):
                shares = self.sums[head] / self.counts[head]
                groups = collections.OrderedDict()
                for (group, _), share in zip(self.feature_names, shares):
                    groups[group] = groups.get(group, 0.0) + float(share)
                top_indexes = np.argsort(shares)[::-1][:TOP_FEATURE_COUNT]
                head_summary = dict(groups=dict(groups),
                                    top=[(self.feature_names[index][1], float(shares[index])) for index in top_indexes],
                                    decisions=self.counts[head])
            result[head] = head_summary
        return result
