"""Kanal yardımcıları (kayıt spesifikasyonu v1). Bildirilmemiş bir anahtarın kanalı değerinden çıkarılır:
sayı → number (birim ad sonekinden: _nm, _kt, _deg ...), Python bool ya da 0/1 bayrak adı → flag, JSON → json, kalan → text.
Kontrolcüler kanallarını bildirmeli; çıkarım yalnız bildirilmeyen anahtarlar ve eski kayıtlar içindir."""
GROUP_DECISION = "karar"
GROUP_GEOMETRY = "geometri"
GROUP_ENGAGEMENT = "angajman"
GROUP_THREAT = "tehdit"
GROUP_AGENT = "ajan"

UNIT_SUFFIXES = (("_nm", "NM"), ("_kt", "kt"), ("_deg", "deg"), ("_ft", "ft"), ("_mps", "m/s"), ("_m", "m"), ("_s", "s"))


# Bildirilmemiş bir anahtarın kanalı: önce bilinen C++ anahtarları, sonra değerlerden çıkarım.
# values: o anahtarın kayıttaki dolu hücreleri (metin ya da sayı).
def infer_channel(key, values, known_channels=None):
    channel = (known_channels or {}).get(key)
    if (channel is None):
        is_bool = (bool(values) and all(isinstance(value, bool) for value in values))   # Python'dan gelen True/False
        texts = [str(int(value)) if (isinstance(value, bool)) else str(value).strip() for value in values
                 if (str(value).strip() != "")]
        channel_type = "flag" if (is_bool) else infer_type(key, texts)
        channel = dict(key=key, type=channel_type, label=KNOWN_LABELS.get(key, key), group=infer_group(key))
        unit = next((unit for suffix, unit in UNIT_SUFFIXES if (key.endswith(suffix))), None)
        if (channel["type"] == "number" and unit is not None):
            channel["unit"] = unit
    return dict(channel)


def infer_type(key, texts):
    channel_type = "number"
    if (key.endswith("_text") or key.endswith("_id")):
        channel_type = "text"
    elif (texts and all(text.startswith(("[", "{")) for text in texts)):
        channel_type = "json"
    elif (not all(is_number(text) for text in texts)):
        channel_type = "text"
    elif ((key.startswith(("is_", "in_", "has_")) or "_in_" in key or key == "agent_fire_request")
          and all(text in ("0", "1") for text in texts)):
        channel_type = "flag"
    elif (key.startswith("agent_prob_") or key == "agent_fire_prob"):
        channel_type = "percent"
    return channel_type


# Sık görülen anahtarların görünen adları (eski kayıtlar etiket taşımaz).
KNOWN_LABELS = {"agent_fire_prob": "at", "agent_fire_request": "At isteği", "agent_value": "Beklenti",
                "agent_step_reward": "adım ödülü", "agent_return": "toplam ödül",
                "agent_maneuver_inputs_text": "Manevra girdileri", "agent_fire_inputs_text": "Ateş girdileri",
                "state": "Durum", "phase": "Manevra", "decision": "Karar"}
GROUP_PROBABILITY = "olasılık"
GROUP_REWARD = "ödül"


def infer_group(key):
    group = "diğer"
    if (key.startswith("agent_prob") or key == "agent_fire_prob"):
        group = GROUP_PROBABILITY
    elif (key.startswith("agent_reward_") or key in ("agent_step_reward", "agent_return")):
        group = GROUP_REWARD
    elif (key.startswith("agent_")):
        group = GROUP_AGENT
    elif (key in ("state", "phase", "decision")):
        group = GROUP_DECISION
    return group


def is_number(text):
    is_numeric = True
    try:
        float(text)
    except ValueError:
        is_numeric = False
    return is_numeric

