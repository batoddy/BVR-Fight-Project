# BVR uçuş kayıt görüntüleyicisi

Değiştirme ve yapılandırma: [GELISTIRME.md](GELISTIRME.md)

Görüntüleyici, kayıt spesifikasyonu v1'e ([packages/bvr-protocol/KAYIT_SPESIFIKASYONU_V1.md](../packages/bvr-protocol/KAYIT_SPESIFIKASYONU_V1.md)) uyan uçuş kayıtlarını ortak zaman üzerinde 2D/3D oynatır. Neyi göstereceğini kaydın manifest'inden öğrenir; eski kayıtlar açılırken arka planda çevrilir (kaynak dosyalar değişmez). Uçuş simülasyonundan bağımsızdır. Oynatma kayıt verisini okur; kayıt menüsündeki silme işlemi seçilen oturumun dosyalarını diskten kaldırır.

## Başlat

Proje kökünden:

```powershell
.venv\Scripts\python.exe .\BVR-Viewer\viewer.py --recording .\recordings
```

Tarayıcıda `http://127.0.0.1:8765` adresini aç. Görüntüleyici Python standart kütüphanesine ek olarak kayıt sözleşmesi paketini (`bvr_protocol`) kullanır; `packages/bvr-protocol` kurulu olmalıdır (`pip install -e packages/bvr-protocol`). Depo kökündeki [README](../README.md#kurulum-windows-python-311) kurulum adımı bunu zaten yapar. Three.js modülleri lisanslarıyla birlikte yerel `web/vendor` klasöründe bulunur; normal oynatma CDN gerektirmez.

`--recording`, doğrudan bir oturum klasörü veya kütüphane dizini olabilir. Parametre verilmezse proje `recordings/` dizini açılır. Başka port için `--port 8766` kullanılabilir. Ctrl+C görüntüleyiciyi kapatır; ayrı çalışan simülasyona komut göndermez.

## Kayıt kütüphanesi

**Kayıt aç** menüsünde dizindeki kayıtlar listelenir; uçuş içeren alt klasörler klasör satırı olarak görünür, basınca içine girilir, **↑ üst klasör** bir üste çıkar. **Kayıt klasörü değiştir**, Windows'un klasör seçme penceresini açar. Dizin değişikliği açık uçuşu değiştirmez; listeden bir kayıt seçilince yükleme başlar. **Yenile** yeni oturumları listeler. Arama alanı kayıt adlarını filtreler ve listede en son değiştirilmiş kayıtlar üstte görünür.

Her kaydın yanındaki **×**, onay sonrasında o oturumdaki nesne CSV'lerini, `events.jsonl`, `manifest.json`, `objects/` ve `annotations/` dosyalarını siler. Başka dosyalar korunur; alt kayıt klasörü tamamen boş kalırsa kaldırılır. Bu, diskten silmedir ve geri alınamaz.

Seçilen dizinin yolu tarayıcıda hatırlanır; CSV içerikleri tarayıcı deposuna kopyalanmaz. Kayıt açıldığında dosyalar iki saniye sakinleştikten sonra doğrulanarak yüklenir. Kayıt tamamlandıktan sonra açmak en güvenilir kullanımdır; klasör izleme canlı telemetri protokolü değildir.

## Oynatma

| Kontrol | İşlev |
|---|---|
| Baştan / oynat-duraklat / sona | Temel oynatma |
| `‹` `›` düğmeleri, `,` `.` tuşları | Seçili nesnenin bir kayıt örneği geri/ileri; oynatmayı duraklatır |
| Zaman çubuğu | Kaydın herhangi bir anına git |
| Manevra şeridi | Zaman çubuğunun altındaki renkli bant: bakış uçağının otopilot aşamaları; parçaya basmak o aşamanın başına gider |
| Zaman kutusu | Saniye veya `dakika:saniye` gir |
| Boşluk | Oynat/duraklat |
| Sol / sağ ok | 1 saniye geri/ileri; Shift ile 10 saniye |
| Yukarı / aşağı ok | Oynatma hızını bir kademe değiştir |
| Hız seçimi | `0.25×`, `0.5×`, `1×`, `2×`, `5×`, `10×`, `20×`, `50×` |

Kısayolların listesi **Ayarlar** menüsündedir. Kısayollar metin alanı düzenlerken veya menü açıkken ilgili girişe öncelik verir. Hız değişikliği duraklatılmış kaydı kendiliğinden başlatmaz. Oynatma alanının üst kenarı sürüklenerek yüksekliği ayarlanabilir.

## Kamera, nesneler ve ölçek

3D/2D düğmeleri aynı zaman ve nesne verisini farklı görünümlerde çizer. **Görünüm → Bakış** 3D kamerayı serbest veya üstten tutar; 2D'de kullanılmaz. Üstten bakışta kamera eğilirse seçim serbeste döner. Sahnenin sağ altındaki düğmeler seçili nesneye odaklanır, tüm nesneleri sığdırır ve yakınlaştırır. Sol tuş döndürür, sağ tuş taşır, tekerlek yakınlaştırır. Seçili nesne takibi görünüm menüsünden açılır; uçağa, etikete veya envanterdeki füze simgesine çift tıklamak yaklaşır ve takip eder. Takip edilen nesne o an görünmüyorsa kamera bekler, takip kapanmaz.

Sol panelde uçaklar takım ve adla filtrelenir. Göz düğmesi uçağı ve bağlı mühimmatını gizler. Envanterde uçaktaki, havadaki ve kaydı biten mühimmat ayrı görünür; uçuş ölçümü olmayan slot sahnede hayali bir füze oluşturmaz.

Füze etiketleri iki satırda ad, hız ve irtifayı gösterir; uzun adlar kısaltılır. Füze seçilince atıştan beri geçen süre ve gidilen yol da açılır. Yeşil **PB** rozeti, otopilotun kaydettiği pitbull durumunu gösterir. Bu bilgi füze kaydındaki `is_pitbull` sütunundan, o sütun yoksa (eski kayıt) otopilotun `pitbull_missile_slots` kanalından okunur; ikisi de yoksa rozet gösterilmez. Otopilot füzenin hedefine yetişmesine kalan süreyi hesapladıysa etikette **varış** satırı da görünür (`missile_catch_times_s` kanalı); hesap yoksa satır çıkmaz.

**Görünüm → Nesne ölçeği** `1×`, `3×`, `25×`, `50×`, `100×` seçeneklerine sahiptir. `1×` gerçek model boyunu kullanır; diğer ölçeklerde füzeler görünürlük için ek `3.75×` büyütülür. Dünya mesafeleri ve hesaplanan menziller değişmez. Tanınmayan model genel geometriyle gösterilir.

## Kanallar ve Görünüm

Kontrolcünün (C++ otopilot, RL ajanı, Python pilotu, başka bir proje) kayda yazdığı bilgiler **kanal** olarak manifest'te bildirilir; görüntüleyici panelleri kanal türünden kurar:

- **Kanallar** paneli (sağda): başka bir panelin göstermediği bütün kanallar, gruplarıyla; metin, sayı (birimiyle), yüzde, evet/hayır, dağılım, JSON.
- **Ajanın kararı** kartı: `distribution` kanalı varsa açılır (başlığı kanalın etiketi); `olasılık` grubundaki yüzdeler ateş, `ajan` grubundaki ilk sayı beklenti ve grafiği, `ödül` grubu ödül dökümü, `ajan` grubundaki metinler en etkili girdiler. Kayıtta karşılığı olmayan bölüm gizlenir.
- **Haritada**: `ring` kanalı halka (`center: self` uçağın, `target` hedefin çevresinde; bilinen stiller nez, mar, dor, dr, tr, msr, stern_wez kendi renk ve aç/kapa kutusuyla, bilinmeyen stil gri çizgiyle), `cone` kanalı koni (radar).
- **Hedefe göre** paneli ve **Kararlar** günlüğü C++ otopilotun önerilen adlarıyla (`phase`, `state`, `decision`, `range_3d_nm`, `nez_nm` ...) çalışır; bu adlar kayıtta yoksa gizlenir.

**Ayarlar → Görünüm · kanallar**: kayıttaki uçakların kanalları gruplarıyla listelenir; kapatılan kanal panellerde ve haritada görünmez. Seçim anahtar adıyla bu tarayıcıda saklanır.

## Analiz ve bilgi paneli

Seçili uçağın ölçülen irtifa, yönelim, TAS/Mach, yük faktörü ve gaz komutu sağ panelde görünür. Hava hızı ölçümü yoksa konumdan türetilen hız, Mach ölçümü yoksa ISA tahmini ayrı adlandırılır. Gaz, ölçülen motor çıkışı değil kayıttaki hedef komuttur.

C++ kullanılan oturumda (kayıtta C++'ın kanalları varsa) panel aşamayı ve kararı, ardından üç grubu gösterir: **Geometri** (ATA, bearing, yatay/3B mesafe, aspect, closure), **Atış** (radar, WEZ azami/asgari, A-pole, F-pole, TR, MSR) ve **Savunma** (karşılıklı WEZ, MAR, DR, DOR, Stern WEZ, NEZ, tehdit füzesi). A-pole, F-pole ve TR, kendi ana silahıyla şimdi atış için C++ tarafından kaydedilen tahminlerdir; havada füze bulunması gerekmez. Bu üç tahminde C++'ın boş sonuç için yazdığı `0`, **Çözüm yok** olarak gösterilir. Seçilen NM/km birimi bütün bu mesafelere uygulanır. Eski kayıtlarda bulunmayan alanlar **—** kalır. Son snapshot gibi hesabın bulunmadığı anlarda arayüz bu eksikliği belirtir.

**Kararlar** günlüğü sol panelin alt bölümündedir; uçak listesiyle arasındaki sınır sürüklenir, çift tık otomatiğe döndürür. Kendi uçak sekmeleri vardır, seçili nesneden bağımsızdır. Uçağın her karar değişimini zamanı ve nedeniyle verir; tek tick sürenler ve aynı step'teki ardışık geçişler (C++ bunları ` | ` ile birleştirir) ayrı satırdır. Satırın kenar rengi durumdur, geçişte gidilen durum: mavi COMMIT / RECOMMIT / CHASE, mor SUPPORT / SUPPORT_W_THREAT, sarı TRADE, turuncu OUT / COLD_DEFEND, gri REASSESS'ler, kırmızı ABORT, turkuaz operatör; kesikli kenar döngüdür. Zaman çubuğunun altındaki şerit manevrayı gösterir ve kendi renklerini kullanır. Karar değişmeden manevra değişirse ayrı bir **Manevra** satırı eklenir. Satıra basmak o ana gider, **Önceki / Sonraki** karardan karara atlar, **Ctrl + ← / →** bir simülasyon adımı (C++ kararı, 0,083 s) gider. Her satırı 1 saniyeden kısa süren ve en az 3 kez tekrarlanan diziler **Döngü ×N** satırında toplanır; basınca hepsi açılır. **Yalnız geçişler** durum değiştirmeyen kararları ve manevra satırlarını gizler. **Sahnede göster** son 6 kararı sahnenin solunda 8 saniye (gerçek saatle) tutar; sol panel kapalıyken bakış uçağı için kendiliğinden açıktır.

Sahnede çizilecekler değerlerin yanındaki kutularla seçilir; kutunun yanındaki çizgi örneği sahnedeki renk ve stildir. Hedef çizgisi açıkken Geometri kutuları çizgi etiketinde görünecek değerleri seçer. Atış ve Savunma başlıklarındaki **Tümü** kutusu gruptaki bütün çizimleri açar/kapatır. Düşman çevresindeki halkalar (Stern WEZ, NEZ, MAR, DR, DOR, TR, MSR) varsayılan kapalıdır; yakın yarıçaplı halkaların etiketleri üst üste binmeden dizilir. Seçimler iki görünümde de uygulanır ve tarayıcıda saklanır. TR, seçili uçağın kaydedilmiş TR mesafesini hedef merkezli pembe bir halka olarak gösterir; değer eksik, sıfır veya negatifse halka çizilmez. Füze seçiliyse analiz taşıyıcısının, seçim yoksa uygun dost uçağın bakışından yürür. Bu çizimler C++ hesabını gösterir; yeni bir radar veya menzil çözümü yapmaz.

## Görünüm tercihleri

- İz süresi 1 dakika, 5 dakika veya tüm kayıt olarak seçilir.
- Kaydı biten füzeler son konumlarında tutulabilir. Bu, hâlâ uçtukları veya isabet ettikleri anlamına gelmez.
- İrtifa dolgusu, yükseklik çizgileri, hız vektörü okları, yer ızgarası ve etiket alanları ayrı ayarlanır.

**Görünüm → Hız vektörleri · oklar**, uçak ve füzelerin burun yönü yerine gerçek hareket yönünü gösterir. Kayıttaki kuzey/doğu/aşağı hızları varsa önceliklidir; yoksa ardışık konumların zamana göre farkı kullanılır. 3D ok tırmanma/dalış bileşenini de içerir; 2D'de yatay izdüşümü çizilir. Ok uzunluğu hızla doğrusal orantılıdır: 2D'de 100 m/s için 18 piksel, 3D'de aynı oran kamera hedefinin derinliğinde kullanılır. Aynı görünümde bütün nesneler ortak hız ölçeği kullanır; model büyütmesi ok uzunluğunu değiştirmez. Hız yönü bilinmiyorsa, nesne duruyorsa veya ölçümü bitmişse ok gösterilmez.
- Fırlatma ve hedef olayları zaman çubuğunda her zaman işaretlenir; işarete basmak o ana gider. **Füze sonuçları · isabet/kayıp** varsayılan kapalıdır; açıkken isabet/kayıp sonuçları envanterde ve zaman çubuğunda da gösterilir.
- Tema, panel ölçüleri ve görünüm tercihleri tarayıcıda saklanır. Yan paneller kapanabilir ve genişlikleri değiştirilebilir.

## Birimler ve coğrafi referans

Kayıtlar irtifayı ft, hızı kt saklar; kanalların birimi manifest'te bildirilir (ör. NM, km). Okuma sırasında yapılan
birim dönüşümü kaynak dosyaları değiştirmez.

Sağ üstteki üçgen simgesi **Uyarılar** listesini açar: kayıtta olmayan ya da okunamayan veriler (ör. `annotations/`, `events.jsonl`) madde madde yazılır; sayı rozeti uyarı adedini gösterir. Kontrolcü kanalları okunamasa da kayıt açılır, yalnız onlar gösterilmez.

Varsayılan gösterim hız için m/s, irtifa için ft, mesafe için NM'dir. Dişli simgesindeki ayarlarda hız `m/s`, `km/s`, `km/sa`, `kt`, `Mach`; irtifa `ft/m`; mesafe `NM/km` olarak seçilir. Birim seçimi kaynak dosyaları veya dünya koordinatlarını değiştirmez.

İrtifa referansı manifestten okunur. WGS84 elipsoid yüksekliği MSL gibi etiketlenmez; jeoit dönüşümü uygulanmaz. Zemin 0 m çizim referansıdır, arazi modeli değildir. Kayıt sözleşmesi: [kayıt spesifikasyonu v1](../packages/bvr-protocol/KAYIT_SPESIFIKASYONU_V1.md).

## Harita

**Görünüm → Harita · OpenStreetMap**, 2D ve 3D için isteğe bağlı zemin görsellerini açar. Varsayılan kapalıdır ve yer ızgarasından bağımsızdır. Görseller tarayıcı tarafından `tile.openstreetmap.org` adresinden yüklenir. Katman kapalıyken yeni istek başlatılmaz; hata uçuş oynatımını durdurmaz.

Harita uçaklarla aynı yerel koordinat referansına yerleştirilir. Arazi yükseltisi içermez. Web Mercator sınırı dışındaki kutup bölgelerinde harita gösterilmez. Kaynak bilgisi açık katmanın yanında görünür.

## Eksik veya hatalı kayıt

Hatalı CSV/olay verisi hata olarak gösterilir ve önceki geçerli kayıt korunur. Eksik yönelim bilinmiyor olarak belirtilir. Uçağın ölçümleri bittiğinde son konum soluk gösterilir. Füze uçuşu yalnız kayıt aralığında oynatılır; sonuç yalnız olaydan öğrenilir. Aynı takımda birden fazla olası taşıyıcı varsa sahiplik tahmin edilmez.

Kodun veri akışı [GELISTIRME.md → Veri akışı](GELISTIRME.md#veri-akışı), testler [GELISTIRME.md → Doğrulama](GELISTIRME.md#doğrulama) içinde açıklanır.

## Operatör kontrolü (canlı kip)

Bir uçağı sen yönetirsin; operatör sim tarafında bir Python kontrolcüsüdür ([operator.py](../packages/bvr-pilots/bvr_pilots/operator.py)), emri
Python manevralarıyla uçurur. Karşısında C++ otopilot, bir aşamanın kurallı pilotu ya da başka bir kontrolcü olabilir.
Workspace içinden ayrı terminallerde:

```
python BVR-Viewer/viewer.py --mode control                          # önce ya da sonra açılabilir; kontrol portu 6001
python packages/bvr-sim/simulator/main.py --live --controller red=operator              # gerçek zamanlı, duraklatılmış başlar
projects/otopilot-cpp/main.exe --aircraft blue                                      # blue C++ FSM
```

C++ yerine kurallı Python pilotu: `--controller blue=stage:6_normal_dusman` (üçüncü terminal gerekmez).

Görüntüleyicinin iki kipi var; üst çubuktaki **Oynatma / Kontrol** ile de değişir:

- **Oynatma** (varsayılan): kayıtları açıp izlersin; yazılmakta olan kayıt bittikten sonra açılır.
- **Kontrol**: görüntüleyici sim'in kontrol portunu yoklar, çalışan sim'in kaydını kendisi açar ve canlı akıtır. Sim yoksa "sim bekleniyor" der; yeni sim başlayınca ona geçer.

Kontrol kipinde sahnenin sağ üstünde **Operatör** paneli çıkar:

| Kontrol | Etkisi |
|---|---|
| Duraklat / Devam, oynatma çubuğundaki ▶ ve Space | Sim'in kendisini durdurur / sürdürür |
| 0,5× 1× 2× 4× 10× 20× | Sim'in gerçek zamana göre hızı (oynatma çubuğundaki hız canlıda kapalıdır) |
| Hold … Recommit | Manevra emri; yenisi eskisinin yerine geçer. Out ve Recommit bitince Hold'a döner |
| Pursuit, Flank, Offset, Fly heading | Yanındaki mod / açı / yönle emir. Flank: + sağ, − sol |
| Ateş | Red'in düşmanına bir füze. Füze sayısı ve WEZ içi/dışı yanında; WEZ dışında da atar |
| Ateş & Crank | Önce bir füze atar; sim atışı kabul edince hemen Crank'e geçer (Crank tarafını kendisi seçer) |
| Gaz | Rölanti %10, Seyir %45, Askeri %50, AB %100. Manevranın gazının yerine geçer ve manevra değişse de kalır; **Oto** gazı manevraya geri verir |
| Canlıya dön | Zaman çubuğunda geriye bakarken gösterimi sim'in şu anına getirir |

Panelde verilen emir ve operatör kontrolcüsünün kararı (`OPERATÖR · crank`) görünür. Koşu süresi dolmadan biterse (karşı kontrolcü ya da sim kapandı) sahnede uyarı çıkar; nedeni terminal çıktısındadır. Emirler `events.jsonl`'a `operator_order` / `operator_fire` olarak yazılır; sim bitince kayıt kaldığı yerden normal kayıt olarak açık kalır. Canlı kayıtta sunucu klasörün oturmasını beklemez, yeni satırları aynı oturuma ekler.
