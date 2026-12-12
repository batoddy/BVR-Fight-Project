"""Eylem maskeli PPO politikası (MultiDiscrete eylem uzayı). Bir eylem seçeneği, gözlemdeki bir girdi 0.5'in altındayken
kapatılır (puanı çok düşük yapılır): o seçeneğin olasılığı 0, kapalı adımlarda o başlığa sahte gradyan ve entropi akmaz.
Eğitimde ve değerlendirmede aynı maske uygulanır.

Görev bir alt sınıfla maskeyi tanımlar:
  masked_logit_index      : maskelenen seçeneğin çıkış sırasındaki yeri (başlıkların seçenekleri art arda dizilir)
  mask_observation_index  : seçeneği açan gözlem girdisi (>= 0.5 açık)
  masked_head_entropy_scale : maskeli seçeneğin bulunduğu başlığın entropi çarpanı (diğer başlıklar 1); çalışma anında da atanır
masked_logit_index None ise maske yoktur ve politika SB3'ün ActorCriticPolicy'si gibi davranır.
SB3 modeli kaydederken politika sınıfının modül yolunu yazar: görev alt sınıfını taşımamalı (eski modeller açılmaz)."""
import torch
from stable_baselines3.common.policies import ActorCriticPolicy

MASK_LOGIT_VALUE = -1e8


class MaskedMultiDiscretePolicy(ActorCriticPolicy):
    masked_logit_index = None
    mask_observation_index = None
    masked_head_entropy_scale = 1.0

    def masked_head(self):
        """Maskeli seçeneğin bulunduğu başlığın sırası (çıkış sırasından)."""
        head_index = 0
        offset = 0
        for index, choice_count in enumerate(self.action_space.nvec):
            if (offset <= self.masked_logit_index < offset + int(choice_count)):
                head_index = index
            offset += int(choice_count)
        return head_index

    def _masked_distribution(self, obs, latent_pi):
        logits = self.action_net(latent_pi)
        if (self.masked_logit_index is not None):
            index = self.masked_logit_index
            is_locked = (obs[:, self.mask_observation_index] < 0.5)
            masked_logit = torch.where(is_locked, logits.new_full((logits.shape[0],), MASK_LOGIT_VALUE), logits[:, index])
            logits = torch.cat([logits[:, :index], masked_logit.unsqueeze(1), logits[:, index + 1:]], dim=1)
        return self.action_dist.proba_distribution(action_logits=logits)

    def _latents(self, obs):
        features = self.extract_features(obs)
        if (self.share_features_extractor):
            latent_pi, latent_vf = self.mlp_extractor(features)
        else:
            pi_features, vf_features = features
            latent_pi = self.mlp_extractor.forward_actor(pi_features)
            latent_vf = self.mlp_extractor.forward_critic(vf_features)
        return latent_pi, latent_vf

    def forward(self, obs, deterministic=False):
        latent_pi, latent_vf = self._latents(obs)
        values = self.value_net(latent_vf)
        distribution = self._masked_distribution(obs, latent_pi)
        actions = distribution.get_actions(deterministic=deterministic)
        log_prob = distribution.log_prob(actions)
        actions = actions.reshape((-1, *self.action_space.shape))
        return actions, values, log_prob

    # Entropi: başlıkların entropileri toplamı; maskeli başlık masked_head_entropy_scale ile çarpılır.
    def evaluate_actions(self, obs, actions):
        latent_pi, latent_vf = self._latents(obs)
        distribution = self._masked_distribution(obs, latent_pi)
        log_prob = distribution.log_prob(actions)
        values = self.value_net(latent_vf)
        head_entropies = [head.entropy() for head in distribution.distribution]
        scaled_head = self.masked_head() if (self.masked_logit_index is not None) else None
        entropy = sum(entropy * (self.masked_head_entropy_scale if (index == scaled_head) else 1.0)
                      for index, entropy in enumerate(head_entropies))
        return values, log_prob, entropy

    def get_distribution(self, obs):
        features = super().extract_features(obs, self.pi_features_extractor)
        latent_pi = self.mlp_extractor.forward_actor(features)
        return self._masked_distribution(obs, latent_pi)
