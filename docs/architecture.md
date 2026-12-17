# Architektura systemu Gizmo (`IOT_Pi`)

Gizmo to biurkowe urządzenie na **Raspberry Pi 4**, które działa samodzielnie, oraz aplikacja na **Windows**, dzięki której steruje też komputerem. Rozmawiają asynchronicznie przez **MQTT**.

```mermaid
flowchart LR
    RPi["pi_device (RPi 4 / --sim)\nOLED 96x64, GPIO, RFID, Profile, Czujniki, Spotify, SQLite"]
    Broker["Mosquitto MQTT Broker"]
    Daemon["pc_daemon (Windows)\nEngine, Dispatcher, Storage, FastAPI"]
    WebUI["web_ui (React + TS)\nWebView2 / Przeglądarka"]
    OS["Windows API\nWin32, pycaw, SMTC"]
    Spotify["Spotify Web API"]

    RPi <-->|shared: typowane tematy MQTT| Broker
    Broker <-->|shared: typowane tematy MQTT| Daemon
    Daemon <-->|HTTP REST + WebSocket :8765| WebUI
    Daemon <--> OS
    RPi <-->|HTTPS| Spotify
```

---

## Odpowiedzialności warstw

| Warstwa | Za co odpowiada | Czego NIE robi |
|---|---|---|
| **`shared/`** | Wspólny kontrakt komunikacji: modele payloadów (`protocol.py`, `profile_protocol.py`, `spotify_protocol.py`), typowane deskryptory tematów z właścicielem `PiOwner`/`PcOwner` (`mqtt_topics.py`), wrapper `MqttClient` i `MqttRouter` (`mqtt_client.py`), baza SQLite z migracjami (`database.py`) oraz drobne narzędzia obu urządzeń (`threads.py`, `completeness.py`). | Nie zawiera logiki biznesowej ani zależności specyficznych dla RPi/Windows. |
| **`pi_device/`** | Mini-OS urządzenia: jednowątkowa pętla zdarzeń i rendering OLED 96×64 (`device.py`, `ui/`), aplikacje `GizmoApp` (`apps/`), przyciski, enkoder, RFID i czujniki (`hardware/`, `gestures.py`), stan aktywnego profilu i rozpoznawanie kart (`profiles.py`), nastrój (`climate.py`, `mood.py`), całe Spotify (`spotify/`, opis w [spotify.md](spotify.md)), serwisy i własna baza (`services/`, `storage/`, `models.py`) oraz symulator `--sim`. | Nie steruje komputerem: makra, automatyzacje i aktywna aplikacja należą do PC. |
| **`pc_daemon/`** | Centrum logiki i stanu na Windows: `DaemonEngine` (aktywny profil z Gizmo, aktywne okno, tryb RPi), `ActionDispatcher` + `plugins/` (makra: `keyboard`, `audio`; krok `delay` odlicza sam dispatcher), `storage/` (SQLite + Alembic + niemutowalny `ConfigSnapshot`), `api/` (FastAPI `:8765` + WebSocket `WsHub`), powłoka desktopowa (`window.py`, `tray.py`, `window_watcher.py`), `profiles.py` (pośrednik profili żyjących na Gizmo) oraz `spotify/` (logowanie w przeglądarce i pośrednik konta na Gizmo). | Nie przechowuje danych Gizmo: profili, historii, tokenu ani nastroju. Pokazuje je i prosi o zmiany. |
| **`web_ui/`** | Panel konfiguracyjny React + TypeScript (MVVM) z bocznym menu i trzema sekcjami: profile i karty RFID, makra/automatyzacje/aplikacje oraz Spotify, plus podgląd stanu urządzenia i ustawienia brokera. Typy TS generowane są z OpenAPI (`scripts/export_openapi.py`, `web_ui/scripts/gen-types.mjs`). | Nie komunikuje się bezpośrednio z MQTT ani z RPi — rozmawia wyłącznie z lokalnym API/WS `pc_daemon`. |
| **`packaging/` i `scripts/`** | Pakowanie aplikacji Windows (PyInstaller `--onedir`, Inno Setup, CI/Release w `.github/workflows/`) oraz skrypt uruchomieniowy dla RPi 4 (`scripts/run_pi.sh` z `uv` + Mosquitto). | Nie zawiera logiki uruchomieniowej aplikacji. |

---

## Kluczowe zasady architektoniczne

1. **Jednoznaczna własność tematów MQTT:** każdy temat ma jednego producenta (`PiTopics` publikowane przez RPi, `PcTopics` przez PC) i walidowany schemat Pydantic.
2. **Jednowątkowe maszyny stanu:** `GizmoDevice` (RPi) i `DaemonEngine` (PC) przetwarzają zdarzenia sekwencyjnie z własnej kolejki — brak wyścigów na stanie. Każda pętla wątku wykonuje kroki przez `run_step()` z `shared/threads.py`: nieoczekiwany błąd trafia do logu, a wątek działa dalej.
3. **Brak blokującego I/O w głównych pętlach:** makra z opóźnieniami lecą w `ActionDispatcher` (asyncio + pula wątków), COM/audio w dedykowanym wątku `AudioPlugin`, a na Gizmo czujniki i Spotify mają własne wątki. Wyniki wracają do pętli urządzenia jako zdarzenia.
4. **Każda dana ma jednego właściciela.** Druga strona tylko ją pokazuje i prosi o zmiany.
   - PC: konfiguracja (`gizmo.toml`), aplikacje, makra i automatyzacje powiązane po UUID profilu (`gizmo.db`), logi; w `default_data_dir()` (`%LOCALAPPDATA%/Gizmo/` w buildzie spakowanym, bieżący katalog w devie).
   - Gizmo: profile z kartami RFID, konto Spotify i historia słuchania (`gizmo.db`); w katalogu z `--data-dir`. Profile mają stałe UUID (w seedzie deterministyczne `uuid5` z `shared/profile_seed.py`), a profil domyślny jest oznaczony w bazie flagą `is_default` i ogłaszany jako `default_id` w `ProfilesPayload`. Przy wymianie Gizmo osierocone makra na PC można przywrócić albo usunąć z panelu.
   - Nową migrację tworzy `alembic -c pc_daemon/alembic.ini revision` albo `-c pi_device/alembic.ini`; oba programy stosują migracje same przy starcie.
5. **Enkapsulacja aplikacji na RPi:** każdy tryb (`APP`, `HOME`, `SPOTIFY`, `POMODORO`) to osobna klasa `GizmoApp` rejestrowana w `pi_device/apps/registry.py`, posiadająca własne `routes()`, `on_input()` i `compose()` — bez rozlewania `if mode == ...` po `GizmoDevice`.
   - **Aplikacja opisuje ekran, system go rysuje.** `compose()` zwraca element z `pi_device/ui/layout/` (`Column`, `Text`, `Label`, `StatusLine`, `ListBox`, `Carousel`, `message()`). Pozycje, ucinanie, przewijanie i odświeżanie należą do systemu. `Overflow.SCROLL` oznacza tekst, który ma się przewijać, gdy się nie mieści.
   - **Cały ekran składa się z elementów**, także pasek stanu, podpisy przycisków i dymek (`shell/status_bar.py`, `hint_bar.py`, `toast.py`). `renderer.py` tylko wyznacza im miejsca. Odstęp od krawędzi daje kontener (`Column.margin`, `ListBox`), a nie tekst.
   - **Element to jeden plik:** dane (`Element`) i malarz (`ElementPainter`), który je rysuje, trzyma stan animacji i zwraca czas następnej klatki. `Column` układa dowolne elementy: te z własną wysokością i te, które dzielą się wolnym miejscem. Nowy element nie wymaga zmian w istniejących.
   - **Każda aplikacja musi mieć dwie ikony:** `icon` (kafelek w menu) i `status_icon` (pasek stanu).
   - **Menu aplikacji** pokazuje kafelki z `title`, `icon` i `accent` aplikacji. Nowa ikona to plik PNG 24×24 w odcieniach szarości w `pi_device/assets/icons/` i wpis w `Icon` (`pi_device/ui/icons.py`); kolor nadaje `accent`.
   - **Pasek stanu** pokazuje małą ikonę aplikacji (`status_icon`, PNG 10×10 i wpis w `InlineIcon`) w kolorze połączenia: zielony, a bez niego pomarańczowy (`COLOR_OFFLINE`, ten sam co napisy o braku połączenia). Domyślnie chodzi o PC; aplikacja działająca bez PC sama mówi w `is_connected()`, czego potrzebuje, np. Spotify patrzy na Spotify. Aplikacje z `needs_pc` system zastępuje bez PC napisem `PC offline`. Obok jest `title`, chyba że `get_status_text()` zwraca coś zmiennego, np. nazwę urządzenia.
   - **Aplikacje z wieloma ekranami** dziedziczą po `ViewApp` (`pi_device/apps/views/`). Widok opisuje się dwiema metodami: `compose()` mówi, jak wygląda, a `actions()`, co da się w nim teraz zrobić. Nawigacja to stos z operacjami `Open`, `Back` i `GoHome`.
   - **Akcja to jedna linijka** w tabeli `actions()`: `Action(podpis, skutek, enabled=...)`. Skutek niezależny od enkodera daje `react(komenda, nawigacja)`. Akcja wyłączona nie ma podpisu, znika z menu i nic nie robi. Nazwy akcji i domyślne przyciski są osobno, w tabelach `Controls`; z nich powstają podpisy na dole ekranu. Zapomniana akcja zatrzymuje program przy starcie.
   - **Menu akcji** (przytrzymany zielony) każda aplikacja `ViewApp` dostaje za darmo. Powstaje z `actions()` widoku i jego `Controls`, więc pokazuje zawsze aktualne przyciski. Akcja bez przycisku jest dostępna tylko w menu. W trybie `APP` menu nie ma, bo przytrzymanie to tam makro użytkownika.
   - **Oba menu to też widoki** (`ActionMenu`, `AppSwitcher`), więc przyciski i podpisy działają w nich tak samo jak wszędzie.
   - **Tabela dla całego enuma** (akcje, nastroje, statusy Spotify) kończy się `require_all()` z `shared/completeness.py`. Brak wpisu widać wtedy od razu po uruchomieniu. Osobna klasa rejestru jest potrzebna dopiero, gdy wpisy powstają w trakcie działania.
   - **Kierunek zależności:** `ui/` ← `apps/` ← `shell/` (pasek, podpisy, menu) ← `device.py`. `ui/` nie importuje niczego z `apps/`, `shell/`, `hardware/` ani `shared/`, także pośrednio; pilnuje tego `tests/test_import_order.py`.
6. **Jeden font dla całego UI OLED:** krój wybiera stała `ACTIVE_FONT` w `pi_device/ui/fonts.py`; pliki `.ttf` i licencje leżą w `pi_device/assets/fonts/`.
7. **Warstwy danych na obu urządzeniach: (route / runtime) → serwis → repozytorium → ORM.** Zależności idą tylko w tę stronę; pilnuje tego `tests/test_import_order.py`.
   - Warstwa wyższa nie dotyka bazy bezpośrednio: na PC `api/` zamienia DTO na dane domenowe i woła serwis (błędy domenowe z `pc_daemon/errors.py` na kody HTTP tłumaczy wyłącznie `api/errors.py`), a na Gizmo runtime (`device.py`, `profiles.py`, `spotify/`) trzyma stan w pamięci, obsługuje MQTT/RFID/wątki i korzysta wyłącznie z `pi_device/services/`.
   - Serwisy (`services/`, po jednym na encję) pilnują reguł danych i wyznaczają transakcję. Dostają `Database` / `PiDatabase`, nigdy gotową `Session`, bo wołają je różne wątki. Na PC zapis konfiguracji idzie przez `ConfigStore.write()`, które po commicie przeładowuje silnik.
   - `storage/repositories/` (po jednym module na encję) to czyste zapytania zwracające odłączone obiekty domenowe (`models.py` lub `shared/`). Działają w sesji wołającego, robią `flush()` i nigdy nie robią commita.
8. **Jedna kopia programu na PC:** `main()` od razu zajmuje port API. Jeśli jest zajęty przez Gizmo, pokazuje okno działającej kopii; jeśli przez inny program, kończy z wpisem w logu.
9. **Z API korzystają tylko strony z tego komputera.** `api/local_only.py` odrzuca żądania i WebSockety z obcych stron (nagłówek `Origin`) oraz pod obcą nazwą hosta. Nowy endpoint nie wymaga niczego dodatkowego.
10. **Automatyzacje startują w kolejności zdarzeń, ale na siebie nie czekają.** Przy zmianie profilu najpierw rusza wyjście, potem wejście. Opóźnienie w automatyzacji wyjścia nie wstrzymuje więc przełączenia profilu, ale jej dalsze kroki mogą wykonać się po automatyzacji wejścia.
11. **Testy sprawdzają zachowanie, każde raz, na najniższym poziomie, który je pokazuje.**
   - Nie testują bibliotek (np. serializacji Pydantic), prywatnych pól ani wyglądu kodu. To, co sprawdza `mypy` albo `require_all()` przy starcie, nie potrzebuje testu.
   - Przejście przez kilka warstw ma po jednym teście: `test_spotify_flow.py` (ekran i odtwarzacz), `test_spotify_over_mqtt.py` oraz `test_profiles_over_mqtt.py` (Gizmo i PC).
   - Atrapy są wspólne: `fake_mqtt.py`, `fake_gizmo.py` (całe Gizmo bez sprzętu), `fake_pc.py` (cały program PC bez Windows), `fake_apps.py`, `fake_screen.py`, `fake_spotify.py`, a bazy i PC daje `conftest.py`.
