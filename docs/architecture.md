# Architektura systemu Gizmo (`IOT_Pi`)

Gizmo to biurkowy kontroler złożony z cienkiego terminala na **Raspberry Pi 4** oraz aplikacji-daemona na **Windows**, komunikujących się asynchronicznie przez **MQTT**.

```mermaid
flowchart LR
    RPi["pi_device (RPi 4 / --sim)\nOLED 96x64, GPIO, RFID, Czujniki"]
    Broker["Mosquitto MQTT Broker"]
    Daemon["pc_daemon (Windows)\nEngine, Dispatcher, Storage, FastAPI"]
    WebUI["web_ui (React + TS)\nWebView2 / Przeglądarka"]
    OS["Windows API & Serwisy\nWin32, pycaw, SMTC, Spotify API"]

    RPi <-->|shared: typowane tematy MQTT| Broker
    Broker <-->|shared: typowane tematy MQTT| Daemon
    Daemon <-->|HTTP REST + WebSocket :8765| WebUI
    Daemon <--> OS
```

---

## Odpowiedzialności warstw

| Warstwa | Za co odpowiada | Czego NIE robi |
|---|---|---|
| **`shared/`** | Wspólny kontrakt komunikacji: modele payloadów (`protocol.py`), typowane deskryptory tematów z właścicielem `PiOwner`/`PcOwner` (`mqtt_topics.py`), wrapper `MqttClient` i `MqttRouter` (`mqtt_client.py`). | Nie zawiera logiki biznesowej ani zależności specyficznych dla RPi/Windows. |
| **`pi_device/`** | Mini-OS terminala: jednowątkowa pętla zdarzeń i rendering OLED 96×64 (`device.py`, `ui/`), rejestr aplikacji `GizmoApp` (`apps/`), obsługa przycisków/enkodera/RFID/czujników (`hardware/`, `gestures.py`) oraz symulator desktopowy `--sim`. | Nie trzyma bazy danych, tokenów/sekretów ani połączeń do zewnętrznych API HTTP. |
| **`pc_daemon/`** | Centrum logiki i stanu na Windows: `DaemonEngine` (profil RFID, aktywne okno, tryb RPi), `ActionDispatcher` + `plugins/` (makra: `keyboard`, `audio`, `delay`), `storage/` (SQLite + Alembic + niemutowalny `ConfigSnapshot`), `api/` (FastAPI `:8765` + WebSocket `WsHub`), powłoka desktopowa (`window.py`, `tray.py`, `window_watcher.py`) oraz `spotify/` (konto, Web API, uczenie się playlist). | Nie renderuje UI terminala RPi (wysyła tylko zwięzły stan po MQTT). |
| **`web_ui/`** | Panel konfiguracyjny React + TypeScript (MVVM): profile RFID, aplikacje, mapowania/makra, automatyzacje, ustawienia brokera i integracji. Typy TS generowane są z OpenAPI (`scripts/export_openapi.py`, `web_ui/scripts/gen-types.mjs`). | Nie komunikuje się bezpośrednio z MQTT ani z RPi — rozmawia wyłącznie z lokalnym API/WS `pc_daemon`. |
| **`packaging/` i `scripts/`** | Pakowanie aplikacji Windows (PyInstaller `--onedir`, Inno Setup, CI/Release w `.github/workflows/`) oraz skrypt uruchomieniowy dla RPi 4 (`scripts/run_pi.sh` z `uv` + Mosquitto). | Nie zawiera logiki uruchomieniowej aplikacji. |

---

## Kluczowe zasady architektoniczne

1. **Jednoznaczna własność tematów MQTT:** każdy temat ma jednego producenta (`PiTopics` publikowane przez RPi, `PcTopics` przez PC) i walidowany schemat Pydantic.
2. **Jednowątkowe maszyny stanu:** `GizmoDevice` (RPi) i `DaemonEngine` (PC) przetwarzają zdarzenia sekwencyjnie z własnej kolejki — brak wyścigów na stanie.
3. **Brak blokującego I/O w głównych pętlach:** makra z opóźnieniami lecą w `ActionDispatcher` (asyncio + pula wątków), COM/audio w dedykowanym wątku `AudioPlugin`, a czujniki (np. I2C BME280) w osobnych wątkach tła.
4. **Jedno źródło prawdy i danych na PC:** konfiguracja (`gizmo.toml`), baza (`gizmo.db`), logi i tokeny OAuth żyją w `default_data_dir()` (`%LOCALAPPDATA%/Gizmo/` w buildzie spakowanym, bieżący katalog w devie).
5. **Enkapsulacja aplikacji na RPi:** każdy tryb (`APP`, `HOME`, `SPOTIFY`, `POMODORO`) to osobna klasa `GizmoApp` rejestrowana w `pi_device/apps/registry.py`, posiadająca własne `routes()`, `on_input()` i `compose()` — bez rozlewania `if mode == ...` po `GizmoDevice`.
   - **Aplikacja opisuje ekran, system go rysuje.** `compose()` zwraca element z `pi_device/ui/layout/` (`Column`, `Text`, `StatusLine`, `ListBox`, `Carousel`, `message()`). Pozycje, ucinanie, przewijanie i odświeżanie należą do systemu. `Overflow.SCROLL` oznacza tekst, który ma się przewijać, gdy się nie mieści.
   - **Element to jeden plik:** dane (`Element`) i malarz (`ElementPainter`), który je rysuje, trzyma stan animacji i zwraca czas następnej klatki. `Column` układa dowolne elementy: te z własną wysokością i te, które dzielą się wolnym miejscem. Nowy element nie wymaga zmian w istniejących.
   - **Każda aplikacja musi mieć dwie ikony:** `icon` (kafelek w menu) i `status_icon` (pasek stanu).
   - **Menu aplikacji** pokazuje kafelki z `title`, `icon` i `accent` aplikacji. Nowa ikona to plik PNG 24×24 w odcieniach szarości w `pi_device/assets/icons/` i wpis w `Icon` (`pi_device/ui/icons.py`); kolor nadaje `accent`.
   - **Pasek stanu** pokazuje małą ikonę aplikacji (`status_icon`, PNG 10×10 i wpis w `InlineIcon`) w kolorze połączenia: zielony, a bez PC lub brokera pomarańczowy (`COLOR_OFFLINE`, ten sam co napis `PC offline`). Czego brakuje, mówi tekst pod tym napisem. Obok jest `title`, chyba że `get_status_text()` zwraca coś zmiennego, np. nazwę urządzenia.
   - **Aplikacje z wieloma ekranami** dziedziczą po `ViewApp` (`pi_device/apps/views/`). Widok zna nazwane akcje, a nie przyciski: wiąże je tabela slot → akcja (`Controls`), z której powstają też podpisy na ekranie. Nawigacja to stos z operacjami `Open`, `Back` i `GoHome`.
   - **Menu akcji** (przytrzymany zielony) każda aplikacja `ViewApp` dostaje za darmo. Powstaje z akcji widoku i jego `Controls`, więc pokazuje zawsze aktualne przyciski. Akcja bez przycisku jest dostępna tylko w menu, a akcja z pustym `label()` znika. W trybie `APP` menu nie ma, bo przytrzymanie to tam makro użytkownika.
   - **Kierunek zależności:** `ui/` ← `apps/` ← `shell/` (pasek, podpisy, menu) ← `device.py`. `ui/` nie importuje niczego z `apps/`, `shell/`, `hardware/` ani `shared/`, także pośrednio; pilnuje tego `tests/test_import_order.py`.
6. **Jeden font dla całego UI OLED:** krój wybiera stała `ACTIVE_FONT` w `pi_device/ui/fonts.py`; pliki `.ttf` i licencje leżą w `pi_device/assets/fonts/`.
7. **Warstwy na PC: route → serwis → repozytorium → ORM.** Zależności idą tylko w tę stronę.
   - `api/` zna wyłącznie HTTP: zamienia DTO na dane domenowe i woła serwis. Serwisy zgłaszają rodzaje odmowy z `pc_daemon/errors.py` (`NotFoundError`, `ConflictError`, `RuleError`), a na kody HTTP zamienia je tylko `api/errors.py`. Nowy błąd dziedziczy po rodzaju i nie wymaga tam zmian.
   - Serwisy (`services/`, po jednym na encję, oraz `spotify/service.py`) pilnują reguł i wyznaczają transakcję. Zapis konfiguracji idzie zawsze przez `ConfigStore.write()`, które po commicie przeładowuje silnik. Dostają `Database`, nigdy gotową `Session`, bo wołają je różne wątki.
   - `storage/repositories/` (po jednym module na encję) to zapytania zwracające dataclassy z `models.py`. Działają w sesji wołającego i nigdy nie robią commita.
