"""Tetik maskeli PPO politikası: genel maskeli politikanın (rl_kit.policy) BVR ayarı. Gözlemdeki CAN_FIRE_INDEX == 0 iken
"at" seçeneği maskelenir. Tetik kilitliyken (WEZ dışı, radar gimbal dışı, füze yok ya da salvo bekleme süresi dolmamış):
  P(at) = 0, log_prob(atma) = 0, entropy(ateş) = 0.
Kilitli adımlarda ateş kafasına sahte gradyan ve entropi akmaz; eğitim ve sınavda aynı maske uygulanır.
Entropi teşviki: manevra kafasının entropisi + fire_entropy_scale × ateş kafasının entropisi (train.yaml, görev atar).
Küçük katsayı ateş olasılığının keskinleşmesine izin verir. Keskinleşmeyi asıl ardışık onay zorlar (common.yaml fire_confirm_steps).
Bu sınıfın yolu (otopilot_agent.training.policy.MaskedActorCriticPolicy) kayıtlı modellere yazılıdır: taşınmamalı."""
from otopilot_agent.env.actions import ACTION_COUNT, FIRE_INDEX
from otopilot_agent.env.observation import CAN_FIRE_INDEX
from rl_kit.policy import MaskedMultiDiscretePolicy

FIRE_LOGIT_INDEX = ACTION_COUNT + FIRE_INDEX   # çıkış sırası: manevra puanları, sonra [atma, at]


class MaskedActorCriticPolicy(MaskedMultiDiscretePolicy):
    masked_logit_index = FIRE_LOGIT_INDEX
    mask_observation_index = CAN_FIRE_INDEX

    @property
    def fire_entropy_scale(self):
        return self.masked_head_entropy_scale

    @fire_entropy_scale.setter
    def fire_entropy_scale(self, value):
        self.masked_head_entropy_scale = value
