# PS5 Anlık Türkçe Altyazı

PS5 HDMI görüntüsündeki İngilizce altyazıyı OCR ile okuyup Türkçeye çeviren, TV'ye giden görüntünün üstüne yazan program. Zincir: PS5 → capture kart → Windows laptop (i5-8250U, CPU-only) → HDMI → TV.

- Plan: `docs/yol-haritasi.md`. Araştırma: `docs/arastirma.md`. Durum: `notes/progress.md`.
- Dil: belgeler Türkçe. Kod/commit İngilizce.
- Yığın: Python 3.12 (uv), OpenCV, RapidOCR, OpenAI uyumlu API zinciri (Groq/Gemini/NVIDIA/OpenRouter) + offline CTranslate2 OPUS-MT, pytest, ruff.
- Kod: `src/altyazi/` (cli, capture, pipeline, runner, translate/; uygulama: app, server, session, store, keystore). Testler: `tests/` (sahte nesneler `tests/fakes.py`).
- Arayüz: `web/` (React 19 + HeroUI v3 + Tailwind v4). Build `npm run build` çıktısı `src/altyazi/web_dist` (git dışı). E2E `npm run e2e`. Dev: `uv run altyazi app --dev` + `npm run dev`.
- Paket: `uv run python scripts/build_app.py` (PyInstaller `packaging/altyazi.spec` + Inno Setup `packaging/installer.iss`, çıktı `dist/`).
- Kurulum: `uv sync --all-extras --group build`. Anahtarlar `.env` (örnek `.env.example`), ayarlar `config.toml` (örnek `config.example.toml`).
- Verify komutu: `bash .claude/verify.sh` (ruff check + ruff format --check + pytest, ~15 sn).
- GitHub: https://github.com/EmirhanCalik/ps5-turkce-altyazi (public, MIT). Eski geçmiş: `ps5-turkce-altyazi-private` (private). `notes/` git dışı, kişisel notlar burada kalır.
