# Arayüz (web)

React 19 + HeroUI v3 + Tailwind v4. Masaüstü uygulamasının arayüzü; Python API'ye (`src/altyazi/server.py`) bağlanır.

- Kurulum: `npm install`
- Build: `npm run build` (çıktı `../src/altyazi/web_dist`, uygulama buradan sunar)
- Geliştirme: bir terminalde `uv run altyazi app --dev` (port 8765, token `dev`), diğerinde `npm run dev`
- E2E: `npm run e2e` (geçici ayar klasörüyle kendi sunucusunu açar; Chrome gerekir)
- Lint: `npm run lint`
