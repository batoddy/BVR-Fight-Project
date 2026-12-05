"""Ödül. Şimdilik yalnız bölüm sonunda: vuruldu / kaçırdı. Ara ödüller sonra burada denenecek."""
SURVIVED_REWARD = 1.0    # füze bitti, ajan sağ
HIT_REWARD = -1.0        # vuruldu (ya da yere çarptı)


def step_reward(is_terminated, is_agent_down):
    """Ara adımlar ve kesilen bölüm (atış olmadı) 0."""
    reward = 0.0
    if (is_terminated and is_agent_down):
        reward = HIT_REWARD
    elif (is_terminated):
        reward = SURVIVED_REWARD
    return reward
