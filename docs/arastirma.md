# GitHub Araştırması: Benzer Projeler

Tarih: 2026-12-06. Kaynak: `gh search repos` + web araması. Yıldız (★) ve son güncelleme tarihi araştırma günündeki değerlerdir.

## Özet

Fikir yapılabilir ve başkaları da yapıyor. 2026 Kasım-Aralık arasında Türkiye'den en az 10 benzer proje açılmış. Hepsi aynı zinciri kullanıyor:

```
görüntü al  ->  altyazı bölgesini kırp  ->  OCR (yazıyı oku)  ->  çevir (EN->TR)  ->  ekrana bas
```

Projeler, görüntüyü **nereden aldıkları** ve Türkçeyi **nereye bastıkları** ile ayrılıyor:

| Yaklaşım | Örnek proje | Artı | Eksi |
|---|---|---|---|
| TV'nin içinde (rootlu TV uygulaması) | ismkdc/tizen-subtitle-translator (Samsung), emrah-aydin/TranslateOS (LG) | Ek cihaz yok | TV markasına bağlı, root gerekir, TV işlemcisi yavaş |
| Capture kart + PC, oyun PC ekranında | GokhanGuclu/ps5-altyazi-cevirici, alptuggurler/subwizard (Mod A) | Kolay, güçlü donanım | Oyun TV'de değil PC'de; kart gecikme ekler |
| Capture kart loop-out ile TV'ye, çeviri telefonda | muftrn/LiveSub, subwizard (Mod B) | Oyunda sıfır gecikme | Türkçe TV'de değil, telefonda |
| PS Remote Play + PC ekran okuma | kutsalkiremitci/robz-vision, TeomanB/Remote-Play-TR-Subtitle, yusuf1789/overcap | Donanım gerekmez | Oyun PC'de, Remote Play görüntü kalitesi düşük |
| **Ayrı kutu, HDMI yolunun ortasında, Türkçeyi görüntüye gömer** | (açık, olgun bir proje bulunamadı) | PC yok, TV markası fark etmez, Türkçe TV'de | Gecikme ve donanım riski, bizim projenin konusu |

Son satır boşluk. Bu projenin farkı orası olabilir.

## Doğrudan PS5 + Türkçe projeleri

| Repo | ★ | Son güncelleme | Dil | Ne yapıyor |
|---|---|---|---|---|
| [ismkdc/tizen-subtitle-translator](https://github.com/ismkdc/tizen-subtitle-translator) | 12 | 2026-11-05 | C# | Rootlu Samsung Tizen TV'de HDMI yakala, Tesseract/MNN OCR, DeepL/NLLB/Argos çeviri, EFL overlay. Mimari ve gecikme ölçüm API'si iyi referans. |
| [emrah-aydin/TranslateOS](https://github.com/emrah-aydin/TranslateOS) | 3 | 2026-12-01 | JS | LG webOS TV içinde. Gemini tek istekte okuyup çeviriyor. GTA V testinde 47/47 altyazı, ortanca 1,3 sn. |
| [GokhanGuclu/ps5-altyazi-cevirici](https://github.com/GokhanGuclu/ps5-altyazi-cevirici) | 0 | 2026-11-01 | Python | Capture kart, OBS sanal kamera, Tesseract + NLLB-200 (yerel, GPU), OBS tarayıcı kaynağı ile overlay. |
| [alptuggurler/subwizard](https://github.com/alptuggurler/subwizard) | 1 | 2026-12-02 | Python | Capture kart + PC. Mod A: oyun PC'de, overlay. Mod B: loop-out ile TV'ye, çeviri telefonda. Gemini. Kurulum sihirbazı iyi. |
| [muftrn/LiveSub](https://github.com/muftrn/LiveSub) | 1 | 2026-11-29 | Python | Çeviriyi telefona/tablete gönderir. RapidOCR + OPUS-MT, tamamen offline, i7-8550U'da ~1 sn. |
| [MakineCeviri/Makine-LauncherPlugin-Live](https://github.com/MakineCeviri/Makine-LauncherPlugin-Live) | 2 | 2026-11-29 | C++ | DXGI + RapidOCR, **ortak çeviri havuzu** (aynı satırı bir kez çevir, herkes kullansın), konsol/TV modu. AGPL + Commons Clause. |
| [kutsalkiremitci/robz-vision](https://github.com/kutsalkiremitci/robz-vision) | 5 | 2026-11-27 | Python | PS Remote Play ekranını okur, yerel çeviri, OBS/Kick yayın desteği. |
| [berkay-digital/yayin-altyazi](https://github.com/berkay-digital/yayin-altyazi) | 1 | 2026-11-28 | TS | Konsol yayınları için OBS overlay. |
| [TeomanB/Remote-Play-TR-Subtitle](https://github.com/TeomanB/Remote-Play-TR-Subtitle) | 0 | 2026-11-18 | C# | PS Remote Play + OCR + Türkçe. |
| [Huseyin-S/cilek-altyazi-ceviri](https://github.com/Huseyin-S/cilek-altyazi-ceviri) | 0 | 2026-11-21 | Python | Offline, OCR + OBS. |
| [yusuf1789/overcap](https://github.com/yusuf1789/overcap) | 1 | 2026-11-21 | Rust | Windows.Media.Ocr + Groq/Gemini, ölçülmüş ~160-300 ms uçtan uca. Değişim algılama ve tekrar eleme fikirleri iyi. |

## Genel oyun çevirmenleri (olgun, büyük)

| Repo | ★ | Not |
|---|---|---|
| [HIllya51/LunaTranslator](https://github.com/HIllya51/LunaTranslator) | 14463 | Visual novel odaklı, OCR modu var. |
| [ramjke/Translumo](https://github.com/ramjke/Translumo) | 5967 | Gerçek zamanlı ekran çevirmeni, oyun altyazısı. Tesseract/WindowsOCR/EasyOCR. |
| [kmonkeyhead/MORT](https://github.com/kmonkeyhead/MORT) | 1853 | OCR ile oyun çevirmeni. |
| [OneMoreGres/ScreenTranslator](https://github.com/OneMoreGres/ScreenTranslator) | 1319 | Ekran yakala, OCR, çevir. |
| [bquenin/interpreter](https://github.com/bquenin/interpreter) | 840 | Banner (altyazı gibi) ve yerinde overlay modları. |
| [thanhkeke97/RSTGameTranslation](https://github.com/thanhkeke97/RSTGameTranslation) | 810 | EasyOCR/RapidOCR/PaddleOCR/OneOCR + AI çeviri. |
| [gameblabla/gametranslate-local](https://github.com/gameblabla/gametranslate-local) | 0 | **HDMI capture kart** + Tesseract, güven düşükse görüntüyü Qwen3-VL'e verir. Hibrit fikir değerli. |

## Yapı taşları (kütüphaneler)

| Repo | ★ | Ne için |
|---|---|---|
| [PaddlePaddle/PaddleOCR](https://github.com/PaddlePaddle/PaddleOCR) | 93865 | OCR, oyun yazısında Tesseract'tan iyi. |
| [RapidAI/RapidOCR](https://github.com/RapidAI/RapidOCR) | 8721 | PaddleOCR modelleri, ONNX Runtime ile hafif. ARM'da (Raspberry Pi) da çalışır. |
| [argosopentech/argos-translate](https://github.com/argosopentech/argos-translate) | 6716 | Offline çeviri (OPUS-MT tabanlı). |
| [OpenNMT/CTranslate2](https://github.com/OpenNMT/CTranslate2) | 4782 | NLLB/OPUS-MT modellerini CPU'da hızlı çalıştırır. |
| [chiaki-ng/chiaki-ng](https://github.com/chiaki-ng/chiaki-ng) | 3478 | Açık kaynak PS Remote Play istemcisi (Linux/Windows/Mac). Donanımsız prototip için. |

## Donanım notları

- **PS5 HDCP:** Capture kart görüntü alabilsin diye PS5'te *Ayarlar > Sistem > HDMI > HDCP'yi etkinleştir* kapatılmalı. Kapalıyken Netflix gibi uygulamalar çalışmaz; izlerken geri açılır. ([Elgato](https://help.elgato.com/hc/en-us/articles/360040482032), [PowerPyx](https://www.powerpyx.com/ps5-how-to-disable-hdcp/))
- HDCP'yi donanımla sıyıran splitter'lar var ama hukuken gri alan. Önermiyoruz; PS5'in kendi ayarı yeterli.
- **ESP32:** Video işleyemez (bellek ve bant genişliği yok). Elendi.
- **Raspberry Pi 5:** USB3 capture kart (MS2130 çipli ucuz kartlar) ile 1080p alabilir, RapidOCR ARM'da çalışır. Asıl risk: 1080p60 görüntüyü alıp üstüne yazı çizip tekrar HDMI'dan basarken gecikme ve kare düşmesi. Ölçmeden karar verilmemeli.
- **Orange Pi 5 Plus (RK3588):** Kartın üstünde **HDMI giriş** var (capture kart gerekmez), 2 HDMI çıkış, 6 TOPS NPU (OCR hızlandırma). Linux HDMI RX sürücüsü (`snps_hdmirx`) ana çekirdeğe giriyor, ffmpeg/GStreamer ile çalıştığı bildiriliyor; ölçülmüş gecikme yok, kullanıcılar GStreamer'da gecikme ve ara sıra sıfırlanma bildirmiş. ([Ubuntu-Rockchip #252](https://github.com/Joshua-Riek/ubuntu-rockchip/issues/252), [DTS yaması](https://lists.infradead.org/pipermail/linux-rockchip/2025-August/061552.html), [Armbian](https://forum.armbian.com/topic/46280-hdmi-in-ok-what-about-hdmi-audio-input/))
- **Intel N100 mini PC:** Pi 5'ten güçlü, x86 olduğu için tüm kütüphaneler hazır, donanım video çözücüsü var. Kutu için daha güvenli aday.
