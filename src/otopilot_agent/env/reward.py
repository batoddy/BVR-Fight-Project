"""Ödül: ajanın neyi iyi, neyi kötü saydığını öğrendiği tek sinyal.
Şimdilik yalnız bölüm sonunda. Ara ödüller sonra burada denenecek; gereken koşul env/conditions.py'ye eklenir.
Değerler config/agent.yaml → reward."""
from otopilot_agent.env.conditions import episode_outcome


# Ortam her step()'in sonunda çağırır. Bölüm sonunda sonuca göre ödül; ara adımda ya da kesilen bölümde 0.
#   vuruldu → hit (mavi düştü; kırmızı da düşmüş olabilir)
#   düşürdü → enemy_down
#   kaçtı   → survived
def step_reward(runner, episode_settings, reward_settings):
    outcome = episode_outcome(runner, episode_settings)
    reward = 0.0
    if (outcome == "vuruldu"):
        reward = reward_settings.hit
    elif (outcome == "düşürdü"):
        reward = reward_settings.enemy_down
    elif (outcome == "kaçtı"):
        reward = reward_settings.survived
    return reward
