# Automatischer Test

Läuft bei GitHub vor jeder Veröffentlichung (`.github/workflows/test.yml`) mit **erfundenen Daten** und einem nachgebauten Server.
Es werden nie echte Nutzerdaten geladen, und Supabase und Claude werden nicht angefragt.

- `test_app.py` – bedient die App wie ein Nutzer (iPhone-Ansicht)
- `check_static.py` – Syntax, Versionsnummer in `sw.js`, keine Schlüssel im Code
- `release.sh "Text"` – einziger Weg zur Veröffentlichung: lädt auf den Zweig `pruefung`, wartet auf das Ergebnis und schiebt nur bei Grün nach `main`

Lokal: `pip install playwright && playwright install chromium`, dann `python3 tests/test_app.py`
(`BROWSER=webkit` testet mit der Safari-Technik, `CHROME=/pfad` nutzt ein vorhandenes Chrome).
