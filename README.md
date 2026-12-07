# PS5 Anlık Türkçe Altyazı

PS5 oyunlarındaki İngilizce altyazıyı ekrandan okuyup Türkçeye çeviren ve TV'de İngilizcenin üstüne yazan Windows uygulaması. Oyuna, PS5'e ya da TV'ye hiçbir şey kurulmaz: görüntü bir capture kart üzerinden laptoptan geçer, laptop altyazıyı çevirip TV'ye gönderir.

![Solda oyundaki İngilizce altyazı, sağda uygulamanın üstüne yazdığı Türkçe çeviri](docs/images/once-sonra.jpg)

```
PS5 ──HDMI──▶ capture kart ──USB 3.0──▶ Windows laptop ──HDMI──▶ TV
```

## Özellikler

- **Oyun paketleri:** Türkçe yaması olan oyunlarda insan çevirisini kullanır. Ekrandaki satır yamada aranır ve Türkçesi anında gelir, API kotası harcanmaz. Pakette olmayan satır yapay zekâya gider.
- **Yapay zekâ ile çeviri:** Groq, Gemini, NVIDIA ve OpenRouter sırayla denenir. Bir anahtarın limiti dolunca sıradakine geçilir. Deyimler kelime kelime değil, Türkçedeki karşılığıyla çevrilir.
- **İnternetsiz yedek:** İnternet yoksa bilgisayarda çalışan OPUS-MT modeli çevirir.
- **Ekran kartı gerekmez:** Yazı okuma (OCR) ve internetsiz çeviri işlemcide çalışır. Hedef donanım i5-8250U'lu bir laptop.
- **Görüntü beklemez:** TV her zaman en yeni kareyi gösterir. Çeviri hazır olunca Türkçe bant üstüne eklenir; oyun hiç takılmaz.
- **Okunacak kadar kalır:** Geç gelen çeviri, İngilizce satır kaybolsa bile en az 1,5 saniye ekranda kalır.
- **Masaüstü arayüzü:** Altyazı bölgesini sürükleyerek seçme, yazı ve bant rengi, sözlük (ör. karakter adları), çeviri geçmişi (SRT olarak indirme), açık/koyu tema, Türkçe/İngilizce arayüz.

![Uygulamanın altyazı bölgesi ekranı, koyu tema](docs/images/uygulama.jpg)

## Ne kadar hızlı

İngilizce satırın ekrana gelmesinden Türkçe bandın gelmesine kadar geçen süre. Altyazılı videolar canlı oyun gibi oynatılarak ölçüldü (`scripts/compare_providers.py`):

| Çeviri | Çoğunlukla | En kötü |
|---|---|---|
| Oyun paketi (RDR2 testi) | 0,19 sn | 0,54 sn |
| Groq | 0,5 sn | 1,3 sn |
| Gemini | 2,2 sn | 7,9 sn |

Bu ölçümler masaüstü bilgisayarda yapıldı. Daha yavaş bir laptopta yazı okuma her satıra biraz süre ekler.

> **Durum:** Uygulama, kart olmadan videolarla test edildi. Gerçek PS5 ve capture kartla deneme henüz yapılmadı; sonuçlar bu bölüme eklenecek.

## Gerekenler

- Windows 10 veya 11 bilgisayar (WebView2 gerekir; Windows 11'de hazır gelir).
- **USB 3.0 capture kart:** 1080p60 çıkış veren bir UVC kart (ör. MS2130 yongalı kartlar). USB 2.0 kartlar 1080p'de yavaş kalır.
- İki HDMI kablosu: PS5'ten karta, laptoptan TV'ye.
- En az bir ücretsiz API anahtarı (önerilen: [Groq](https://console.groq.com/keys)). Anahtar olmadan da internetsiz model çevirir, ama daha yavaş ve daha düz çevirir.

## Kurulum

### Hazır kurulum

1. [Releases](https://github.com/EmirhanCalik/ps5-turkce-altyazi/releases) sayfasından `PS5AltyaziSetup-<sürüm>.exe` dosyasını indirip çalıştırın. Yönetici izni gerekmez.
2. **Tam kurulum** internetsiz çeviri modelini de kurar (~230 MB). **Hafif kurulum** yalnızca API ile çevirir.

### PS5 ayarları

- *Ayarlar > Sistem > HDMI > HDCP'yi etkinleştir*: **kapalı**. Açıkken kart görüntü alamaz. Netflix gibi uygulamalar için geri açın.
- *Ayarlar > Ekran ve Video > Video çıkışı*: çözünürlük **1080p**, HDR **kapalı**.
- Oyunda altyazıları açın. Altyazı boyutunu büyütmek okumayı kolaylaştırır.

### İlk açılış

1. **API anahtarları:** Anahtarınızı yapıştırıp "Dene" ile kontrol edin. Birden fazla anahtar ekleyebilirsiniz; sırası oklarla değişir.
2. **Görüntü kaynağı:** Kartı seçin, "Kartı test et" ile gerçek fps'i ölçün, TV'nin ekranını seçin.
3. **Altyazı bölgesi:** "Kare al" ile oyundan bir kare alın, sarı kutuyu altyazının üstüne oturtun. Kutu ne kadar dar olursa okuma o kadar hızlı ve sağlam olur.
4. **Canlı:** "Çeviriyi başlat". Türkçe görüntü TV'de tam ekran açılır.

## Oyun paketleri

Türkçe yaması olan bir oyunda yamanın metnini uygulamaya yükleyebilirsiniz. Paket İngilizce satırı Türkçesiyle eşleştirir, ekranda okunan satırı pakette arar. Okuma hataları sorun olmaz: "Wou1d you mind givinghim a hand?" bile doğru satırı bulur.

**Oyun paketleri** sayfasında iki biçim desteklenir:

- **İki XML dosyası:** Oyunun İngilizce metni ve Türkçe yama, aynı satır numaralarıyla (Rockstar oyunlarındaki `<String id="0x...">` biçimi).
- **TSV dosyası:** Her satırda `İngilizce<TAB>Türkçe`.

Örnek, Red Dead Redemption 2:

- Türkçe: Türkçe yama paketindeki `rdr2-translator.xml`.
- İngilizce: Nexus Mods'taki [Universal RDR2 String Translator](https://www.nexusmods.com/reddeadredemption2/mods/10249) sayfasından *English* dil dosyası (`English Translation.xml`).

İkisi yüklenince yaklaşık 197 bin satırlık paket oluşur. Konuşma altyazılarının neredeyse hepsi paketten gelir.

Paketler uygulamayla birlikte dağıtılmaz. Çeviriler yama ekiplerinin, oyun metni oyunun yapımcısının emeğidir; her kullanıcı dosyaları kendisi indirip yükler.

## Gizlilik

- API anahtarları yalnızca sizin bilgisayarınızda, Windows'un kendi şifrelemesiyle (DPAPI) saklanır. Bu repoda hiçbir anahtar yoktur.
- Çevrilecek İngilizce satırlar seçtiğiniz API sağlayıcısına gönderilir. Oyun paketi ve internetsiz modelle çeviri bilgisayardan çıkmaz.
- Görüntü kaydedilmez, hiçbir yere gönderilmez.

## Sorun giderme

| Sorun | Çözüm |
|---|---|
| Kart siyah görüntü veriyor | PS5'te HDCP'yi kapatın. Kartı USB 3.0 (mavi) girişe takın. |
| Altyazı okunmuyor | Altyazı bölgesini kontrol edin. Gri veya sarı altyazıda "Yazı parlaklığı eşiği"ni düşürün. |
| Menü yazıları da çevriliyor | Sarı kutuyu yalnızca altyazıyı kapsayacak kadar daraltın. |
| Karışık sahnelerde satır kaçıyor | *Altyazı bölgesi > Okuma modeli*: **Hassas** (daha yavaş, daha sağlam). |
| Çeviri geç geliyor | Groq'u ilk sıraya alın, oyun paketi varsa yükleyin. |

## Kaynaktan çalıştırma

[uv](https://docs.astral.sh/uv/) ve [Node.js](https://nodejs.org/) gerekir.

```bash
git clone https://github.com/EmirhanCalik/ps5-turkce-altyazi.git
cd ps5-turkce-altyazi
uv sync --all-extras
cd web && npm install && npm run build && cd ..
uv run altyazi app
```

Komut satırı için anahtarlar `.env` dosyasından okunur (`.env.example` dosyasını kopyalayın). Birden fazla anahtar virgülle ayrılır: `GROQ_API_KEYS=anahtar1,anahtar2`.

İnternetsiz çeviri modeli (bir kez, ~2 GB geçici indirme, sonuç ~250 MB):

```bash
uv run --with transformers --with torch --with sentencepiece python scripts/convert_opus_mt.py
```

Komut satırı araçları:

```bash
uv run altyazi probe                       # kart gerçekte ne veriyor (biçim ve fps)
uv run altyazi snapshot                    # tek kare kaydet, altyazı bölgesini göster
uv run altyazi translate "Stay close."     # API anahtarlarını dene
uv run altyazi run                         # canlı çeviri, TV'de tam ekran (q: çık, boşluk: bandı aç/kapat)
uv run altyazi demo-video                  # kart olmadan denemek için altyazılı video üret
uv run altyazi run --video captures/demo.mp4 --windowed
```

## Nasıl çalışır

1. **Yakalama:** Kart 1080p60 görüntü verir. Önce sıkıştırmasız YUY2 denenir, kart yetişemezse MJPG.
2. **Değişim kontrolü:** Altyazı bölgesindeki parlak pikseller izlenir. Bölge değişmediyse yazı okunmaz, işlemci boşa çalışmaz.
3. **Okuma:** [RapidOCR](https://github.com/RapidAI/RapidOCR) (PP-OCRv6 tiny modelleri, ONNX Runtime). Bir satır ~90 ms.
4. **Çeviri:** Sırasıyla oyun paketi, önbellek, API zinciri, internetsiz model. Her satır bir kez çevrilir ve SQLite önbellekte tutulur.
5. **Gösterim:** Türkçe metin İngilizcenin üstüne bantla yazılır. Ekran çeviriyi beklemez, her zaman en yeni kareyi gösterir.

Yığın: Python 3.12, FastAPI, pywebview, OpenCV, RapidOCR, CTranslate2. Arayüz: React 19, HeroUI v3, Tailwind CSS v4. Paketleme: PyInstaller ve Inno Setup.

## Geliştirme

```bash
uv sync --all-extras --group build
bash .claude/verify.sh                     # ruff + pytest
uv run altyazi app --dev                   # API sabit portta (8765), pencere açılmaz
cd web && npm run dev                      # arayüz, anlık yenilemeli (ayrı terminal)
cd web && npm run e2e                      # Playwright uçtan uca testleri
uv run python scripts/build_app.py         # exe klasörü ve kurulum dosyası (dist/)
```

Testler donanım ve internet istemez: capture kart, OCR ve çeviri servisleri sahte nesnelerle test edilir.

`scripts/compare_providers.py klip.mp4 --srt klip.srt [--pack paket.pack.json.gz]` altyazılı bir videoyu canlıymış gibi oynatır. Gerçek OCR ve API çağrıları yapılır; Türkçe bant videoda ölçülen gecikme kadar geç belirir. Her sağlayıcı için bir video ve satır satır `report.json` üretir.

Kurulum dosyası için [Inno Setup 6](https://jrsoftware.org/isinfo.php) gerekir. Yoksa betik yalnızca `dist/PS5Altyazi/` klasörünü üretir.

Daha fazlası: [yol haritası](docs/yol-haritasi.md), [benzer projeler araştırması](docs/arastirma.md).

## Teşekkürler

- [RapidOCR](https://github.com/RapidAI/RapidOCR) ve PaddleOCR modelleri (Apache 2.0)
- [OPUS-MT en-tr](https://huggingface.co/Helsinki-NLP/opus-mt-tc-big-en-tr), Helsinki-NLP (CC BY 4.0)
- Görseldeki film karesi: [Tears of Steel](https://mango.blender.org/), Blender Foundation (CC BY 3.0)

## Lisans

[MIT](LICENSE). Kurulum dosyasındaki internetsiz çeviri modeli CC BY 4.0 lisanslıdır (Helsinki-NLP).
