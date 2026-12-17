# Spotify — plan integracji

Integracja zakłada konto **Spotify Premium** (wymagane przez Spotify Web API do sterowania odtwarzaniem) oraz aplikację w **Spotify Developer Dashboard** z zarejestrowanym Redirect URI:

```text
http://127.0.0.1:8765/api/spotify/callback
```

*(Spotify blokuje `http://localhost`; w Development Mode konta testowe — maks. 5 — muszą być na allowliście aplikacji).*

---

## Podział odpowiedzialności

- **`pc_daemon/spotify/`** — jedyny klient Spotify Web API (**`httpx` zamiast `spotipy`**): OAuth 2.0 PKCE, zapis i automatyczne odświeżanie tokenów, historia odsłuchów w SQLite, generowanie rekomendacji, obsługa komend i wybór urządzenia.
- **`pc_daemon/mood.py`** — klasyfikacja nastroju z czujników; wynik trafia do silnika, API i rekomendacji Spotify.
- **`shared/`** — typowane tematy i payloady MQTT (rozszerzenie `protocol.py` i `mqtt_topics.py`).
- **`pi_device/`** — cykliczny odczyt czujników w wątku tła (`EnvironmentSensorBackend`) oraz `SpotifyApp(GizmoApp)` renderujące kompaktowe UI na OLED 96×64 i wysyłające komendy po MQTT. Zero sekretów i zero zapytań HTTP na RPi.
- **`web_ui/`** — zakładka `Spotify`: łączenie/rozłączanie konta, konfiguracja `Client ID`, podgląd telemetrii + wykrytego nastroju, polecane playlisty i urządzenia.

---

## Przepływ end-to-end

### 1. Autoryzacja (OAuth 2.0 + PKCE, jednorazowa)
1. Użytkownik klika **„Połącz ze Spotify”** w `web_ui` lub **Zielony (`Login`)** w aplikacji `SPOTIFY` na RPi.
2. `pc_daemon` generuje PKCE (`code_verifier`/`code_challenge` + `state`, bez `Client Secret`) i otwiera domyślną przeglądarkę systemową na stronie logowania Spotify.
3. Spotify przekierowuje na `http://127.0.0.1:8765/api/spotify/callback` w FastAPI (`pc_daemon`).
4. `pc_daemon` wymienia `code` na `access_token` + `refresh_token`, zapisuje je lokalnie w `%LOCALAPPDATA%/Gizmo/` (lub Windows Credential Manager) i automatycznie odświeża przed wygaśnięciem (nadpisując rotowany `refresh_token`).

### 2. Czujniki → Nastrój (`Environment` → `Mood`)
1. `pi_device` w wątku tła co 30–60 s czyta czujnik **BME280** (I2C `0x76`: temperatura, ciśnienie, wilgotność) i publikuje `PiTopics.ENVIRONMENT` (`gizmo/in/environment`, `retain=True`).
2. `pc_daemon` utrzymuje krótkie okno historii ciśnienia (trend: spada / stabilne / rośnie) i z histerezą klasyfikuje warunki `(temperatura, ciśnienie, trend, wilgotność, data i godzina)` do jednego z 5 nastrojów: **`Cozy` / `Focus` / `Chill` / `Upbeat` / `Night`**.

### 3. Smart dobór playlist (Cold Start + Learning + Domieszka)
Bez ręcznego przypisywania playlist i bez dopasowywania po słowach kluczowych w nazwach playlist użytkownika:
- **Cold start (brak historii):** `GET /v1/search?q=<zapytanie_dla_nastroju>&type=playlist&limit=10` (cache 30–60 min na nastrój) buduje pełną listę polecanych.
- **Uczenie z nawyków (SQLite w `gizmo.db`):** gdy `pc_daemon` wykryje w `GET /v1/me/player` odtwarzanie playlisty (`context.type == "playlist"`) trwające > 30 s — niezależnie czy uruchomionej z RPi, PC czy telefonu — zapisuje wpis `(playlist_uri, playlist_name, temperature_c, pressure_hpa, humidity_pct, hour, played_at)`. Ranking liczy podobieństwo do bieżących `(T, P, H)` i częstotliwość.
- **Domieszka (Mix):** gdy historia już istnieje, lista polecanych (ok. 6 pozycji) łączy top playlisty nauczone z historii użytkownika z **2–3 rotowanymi publicznymi playlistami** z wyszukiwania dla bieżącego nastroju (żeby rekomendacje nie były zawsze identyczne).
- Poniżej sekcji polecanych dostępne są zwykłe playlisty z konta (`GET /v1/me/playlists`).

### 4. Sterowanie i wybór urządzenia
1. **Polling:** gdy `pi_mode == AppMode.SPOTIFY`, `pc_daemon` co 2–3 s pyta `GET /v1/me/player` i publikuje zmiany na `PcTopics.SPOTIFY_STATE`. Poza trybem `SPOTIFY` polling jest spowolniony lub ograniczony do wykrywania kontekstu uczenia.
2. **Wykonanie `play` / `play_playlist`:** `pc_daemon` sprawdza `GET /v1/me/player/devices`:
   - **Jest aktywne urządzenie (`is_active=True`)** → od razu `PUT /v1/me/player/play?device_id=...`.
   - **Brak aktywnego, ale są widoczne urządzenia** → `pc_daemon` zapisuje `pending_action` i otwiera na RPi wybór urządzenia; po zatwierdzeniu Zielonym natychmiast uruchamia oczekującą playlistę. Oczekująca akcja przepada po `cancel_pending` albo gdy urządzenie stanie się aktywne w inny sposób.
   - **Lista urządzeń pusta** → RPi pokazuje `No device` + hint `Open PC`; kliknięcie uruchamia aplikację Spotify na Windows, czeka aż pojawi się w `/me/player/devices` i startuje odtwarzanie.

### 5. Kontrakt MQTT i UI na RPi (OLED 96×64)
- **Tematy MQTT:**
  - `PiTopics.ENVIRONMENT` (`gizmo/in/environment`, `retain=True`) — `temperature_c`, `pressure_hpa`, `humidity_pct`.
  - `PiTopics.SPOTIFY_CMD` (`gizmo/in/spotify/cmd`) — unia komend (`play_pause`, `next`, `previous`, `volume_delta`, `play_playlist`, `select_device`, `cancel_pending`, `open_pc_app`, `request_login`, `refresh`).
  - `PcTopics.SPOTIFY_STATE` (`gizmo/out/spotify/state`, `retain=True`) — `status` (`unlinked` / `no_devices` / `choose_device` / `idle` / `playing` / `paused`), utwór, artysta, głośność, aktywne urządzenie, nastrój + temperatura.
  - `PcTopics.SPOTIFY_PLAYLISTS` (`gizmo/out/spotify/playlists`, `retain=True`) — krótka lista polecanych + własnych `(uri, name, source)`.
  - `PcTopics.SPOTIFY_DEVICES` (`gizmo/out/spotify/devices`, `retain=True`) — lista `(id, name, is_active)`.
- **Widoki `SpotifyApp` (`pi_device/apps/spotify/`)** — każdy w osobnym pliku. Domyślne sterowanie wszystkich widoków jest w `controls.py`:

  | Widok | Enkoder | Zielony `short` | Zielony `double` | Czerwony `short` | Czerwony `double` |
  |---|---|---|---|---|---|
  | *Now Playing* | głośność | Play/Pause | Next | Playlists | Previous |
  | *Playlists* | przewijanie | graj | graj | wstecz | Devices |
  | *Devices* | przewijanie | wybierz | wybierz | wstecz | wstecz |

  - **Widok główny zależy od statusu:** *Now Playing*, a bez połączonego konta lub bez urządzeń ekran z jednym brakującym krokiem (`Login`, `Open PC`). Sterowania tych dwóch ekranów nie należy udostępniać do zmiany.
  - *Now Playing*: artysta, tytuł, głośność, nastrój, urządzenie. Artysta i tytuł przewijają się, gdy się nie mieszczą.
  - *Playlists*: wyuczone (`For you`), wyszukane dla nastroju (np. `Chill picks`) i własne (`My playlists`); nagłówek opisuje zaznaczoną pozycję. Zielony `long` odświeża propozycje.
  - *Devices*: otwiera się sam przy `choose_device` i zamyka, gdy PC potwierdzi odtwarzanie. Czerwony wysyła wtedy `cancel_pending`; to samo robi wyjście z aplikacji.
  - PC odpowiada stanem na każdą komendę, także nieudaną i taką, która nic nie zmieniła. Głośność jest wyjątkiem: RPi od razu pokazuje podgląd, a odpowiedź przychodzi po serii obrotów.
  - Górny pasek: znak `♪` podczas odtwarzania.

### 6. Praca bez konta Premium (mock)

`gizmo-pc --spotify-mock [SCENARIUSZ]` podstawia konto w pamięci; z `gizmo-sim` pozwala przejść cały interfejs RPi:

| Scenariusz | Sytuacja startowa |
|---|---|
| `ready` (domyślny) | połączone konto, aktywny PC |
| `idle-devices` | urządzenia są, żadne nie jest aktywne |
| `no-devices` | brak urządzeń; `Open PC` dodaje PC |
| `unlinked` | konto niepołączone; `Login` je łączy |

---

## Poza bieżącym etapem

- Krok `SpotifyPlugin` w `ActionDispatcher` / Automations (np. odpalanie playlisty z karty RFID) — odłożony na kolejny etap.
