"""rl-kit: müfredatlı PPO eğitim çerçevesi. Simülatörü ya da görevi bilmez; görev (curriculum.Task) ortamı, aşamaları ve
kancaları verir. Hiçbir BVR paketine bağlı değildir.

  curriculum  Task arayüzü, run_curriculum (aşamalar sırayla), train_stage, create_model, make_parallel_envs
  policy      MaskedMultiDiscretePolicy: bir eylem seçeneğini gözlemdeki bir girdiye göre maskeleyen PPO politikası
  timing      StageTimer, ProgressCallback: süre dökümü ve ilerleme satırı (TensorBoard zaman/ eğrileri)
  console     ConsoleTee: terminal çıktısının dosyaya kopyası
  text        Türkçe yazı biçimleri (süre, sayı, yüzde)
"""
