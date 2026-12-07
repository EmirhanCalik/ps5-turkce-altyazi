# Yol Haritası

## Hedef

PS5 → **kutu** → TV. Kutu, HDMI görüntüsündeki İngilizce altyazıyı okur, Türkçeye çevirir, İngilizcenin üstüne siyah bant çekip Türkçeyi yazar ve görüntüyü TV'ye verir. TV markası fark etmez (akıllı olmayan TV de olur), TV'ye uygulama kurulmaz.

**Kutu = kullanılmayan Lenovo IdeaPad 320 laptop** (i5-8250U 4 çekirdek/8 thread, 8 GB RAM, 512 GB SSD, 2x USB 3.0, HDMI çıkış; ekran kartı kullanılmıyor, her şey CPU'da). Ek donanım en fazla ucuz bir USB3 capture kart.

```
Aşama A (0 TL):  PS5 ──Wi-Fi/LAN Remote Play──▶ laptop ──HDMI──▶ TV   (kol laptopa bağlı)
Aşama B (kart):  PS5 ──HDMI──▶ capture kart ──USB3──▶ laptop ──HDMI──▶ TV

laptop: 1. altyazı bölgesini kırp  2. değişti mi?  3. OCR (RapidOCR, CPU)
        4. önbellek / çeviri (OPUS-MT + CTranslate2, CPU)  5. siyah bant + Türkçe çiz, tam ekran
```

Gecikme bütçesi (hedef, ölçülecek):
- Görüntü yolu (capture + çizim + HDMI çıkış): **< 50 ms**. Oyun bu yoldan geçtiği için en kritik sayı.
- Altyazı göründükten Türkçe görünene kadar: **< 1 sn**. Bu yol görüntüyü bekletmez; çeviri hazır olunca bant çizilir.

## Faz 0: Hazırlık (1 hafta)

- [ ] PS5'te HDCP'yi kapat, test et.
- [ ] Laptop: Windows'u güncelle, HDMI ile TV'ye bağla.
- [ ] PS Remote Play'i laptopa kur, PS5'e bağlan (Aşama A, 0 TL).
- [ ] Capture kart (MS2130, USB3) sadece Aşama A yetmezse alınır.
- [ ] Test videosu topla: 5-6 oyundan altyazılı 1 dakikalık kayıtlar (farklı font, renk, arka plan, konuşan adı). Bunlar tüm testlerin girdisi olacak.
- [ ] Teknoloji seçimi: Python 3.12, OpenCV, RapidOCR (ONNX), CTranslate2 + OPUS-MT/NLLB, opsiyonel Gemini/DeepL.

## Faz 1: PC prototipi (2-3 hafta)

Amaç: zinciri PC'de, kayıtlı videolarla çalıştırmak. Donanım riski yok.

- [ ] Girdi soyutlaması: video dosyası / capture kart / ekran bölgesi aynı arayüzden kare versin.
- [ ] Altyazı bölgesi: elle seçim + oyun profili (JSON). Sonra otomatik tespit.
- [ ] Değişim algılama: parlak piksel maskesi, aynı satırı tekrar OCR'lama.
- [ ] OCR: RapidOCR. Tesseract ile karşılaştır (doğruluk + ms).
- [ ] Metin temizleme: satır birleştirme, konuşan adı ("ARTHUR:"), OCR hatası düzeltme.
- [ ] Çeviri arayüzü, 3 motor: offline (OPUS-MT/NLLB + CTranslate2), Gemini, DeepL. Önbellek (SQLite).
- [ ] Çizim: altyazı kutusunu kaplayan siyah bant + Türkçe (Türkçe karakter destekli font).
- [ ] Ölçüm: her aşamanın ms'i loglansın. Test videolarında doğruluk raporu.
- [ ] Testler (pytest) + `verify` komutu.

Çıkış kriteri: 5 test videosunda satırların %90'ı doğru okunup çevriliyor, uçtan uca < 1 sn.

## Faz 2: Canlı PC modu (1-2 hafta)

- [ ] Capture kart canlı girdi, 1080p60.
- [ ] İki mod:
  - **Yol içi:** PS5 → kart → PC → tam ekran pencere (HDMI ile TV'ye). Gecikmeyi ölç.
  - **Loop-out:** PS5 → kart loop-out → TV (sıfır gecikme); çeviri telefona (yerel web sayfası, QR).
- [ ] Gerçek oyunla 30 dakika test, gecikme ve doğruluk raporu.

Bu faz bitince kullanılabilir bir ürün var. Kutu fazı başarısız olsa bile bu kalır.

## Faz 3: Laptop kutu modu (2 hafta)

- [ ] Remote Play görüntüsü yetmezse capture kart al, Aşama B'ye geç; görüntü yolu gecikmesini ölç.
- [ ] Laptop açılınca uygulama otomatik başlasın, tam ekran TV'ye versin, kapak kapalıyken çalışsın.
- [ ] OCR + çeviri ayrı süreçte; görüntü yolunu asla bekletmesin.
- [ ] Ayar arayüzü: telefondan açılan web sayfası (bölge seçimi, font, motor, oyun profili).
- [ ] Opsiyonel: `pi5-llm-runtime` (llama-server, OpenAI uyumlu API) LAN çeviri sunucusu olarak bağlansın; bağlamlı çeviri denemesi.

Çıkış kriteri: PS5 → laptop → TV, 2 saat kesintisiz, altyazı < 1 sn.

Gelecek (bütçe olursa): laptop yerine Pi 5 / Orange Pi 5 Plus / N100 küçük kutu. Kod x86 ve ARM'da çalışacak şekilde yazılır.

## Faz 4: Kalite (sürekli)

- [ ] Bağlamlı LLM çevirisi: önceki 3-5 satırı da gönder, oyuna özel sözlük (karakter adları, terimler).
- [ ] Oyun profilleri: popüler oyunlar için hazır bölge + font ayarı.
- [ ] Hibrit OCR: güven düşükse görüntüyü doğrudan görsel modele ver (gametranslate-local fikri).
- [ ] Ortak çeviri önbelleği (Makine Live fikri): aynı satırı herkes için bir kez çevir.
- [ ] HDR / 4K loop-out uyumluluğu.

## Riskler

| Risk | Etki | Önlem |
|---|---|---|
| Kutu gecikmesi oyunu bozar | Büyük | Faz 2'de ölç. Kötüyse loop-out + telefon modu kalır. |
| 4K/HDR görüntüyü ucuz kart alamaz | Orta | PS5'i 1080p SDR'a ayarla; 4K loop-out kartı seç. |
| OCR oyun fontunda hata yapar | Orta | RapidOCR + oyun profili + LLM düzeltmesi. |
| Ücretsiz çeviri API limitleri | Orta | Offline motor varsayılan, önbellek. |
| NLLB lisansı ticari kullanımı yasaklar (CC-BY-NC) | Düşük (kişisel proje) | Ticari olursa OPUS-MT (CC-BY / Apache) kullan. |
| i5-8250U CPU yetmez | Orta | Sadece altyazı bölgesini işle, değişmeyen kareyi atla, OCR'ı 5 kare/sn ile sınırla. |
| Remote Play gecikmesi / bulanıklık | Orta | Capture karta geç (Aşama B). |

## Açık sorular

- Pi 5 16 GB elde var mı, yoksa `pi5-llm-runtime` sadece hazırlık mı?
- Bulut çeviriye (Gemini/DeepL) izin var mı, yoksa tamamen offline mı?
