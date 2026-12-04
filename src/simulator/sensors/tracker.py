"""Radar iz dosyası: her uçağın gördüğü uçakların son ölçümü (protokol v2.1 contacts).

Görülmeyen uçak son ölçümüyle kalır (tracked = false, age_s büyür); hiç görülmemiş uçak yoktur.
Sim tahmin yürütmez: kinematik son ölçümün aynısıdır.
"""


class Tracker:
    def __init__(self):
        self.tracks = {}                    # hedef anahtarı → {kinematics, time_s, tracked}
        self._realistic = True

    def update(self, own, others, time_s):
        """Radar taramasını uygula; değişimleri olay listesi olarak döndür (radar_contact / radar_contact_lost).
        Sensörler kapalıysa (radar.realistic False) hayatta olan herkes görülür, olay üretilmez."""
        self._realistic = own.radar.realistic
        if not own.is_alive:
            for track in self.tracks.values():
                track["tracked"] = False
            return []
        if not self._realistic:
            self.tracks = {t.key: dict(kinematics=t.model.kinematics(), time_s=time_s, tracked=t.is_alive)
                           for t in others if t.is_alive or t.key in self.tracks}
            return []
        events = []
        for target in others:
            seen = own.radar.sees(own, target)
            track = self.tracks.get(target.key)
            if seen:
                if track is None or not track["tracked"]:
                    events.append(dict(type="radar_contact", target_id=target.key))
                self.tracks[target.key] = dict(kinematics=target.model.kinematics(), time_s=time_s, tracked=True)
            elif track is not None and track["tracked"]:
                track["tracked"] = False
                events.append(dict(type="radar_contact_lost", target_id=target.key))
        return events

    def contacts(self, aircraft, time_s):
        """Protokol v2.1 contacts listesi."""
        source = "radar" if self._realistic else "truth"
        return [dict(id=key, team=aircraft[key].team, tracked=track["tracked"],
                     source=source,
                     age_s=time_s - track["time_s"], kinematics=track["kinematics"])
                for key, track in self.tracks.items()]
