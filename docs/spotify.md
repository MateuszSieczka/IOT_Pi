# Spotify

Potrzebne są aplikacja w **Spotify Developer Dashboard** i konto, którym użytkownik loguje się w Gizmo:

- Aplikację zakłada osoba ze **Spotify Premium** i dodaje w User Management najwyżej 5 innych kont. Jej `Client ID` wpisuje się w zakładce `Spotify`; nie jest tajny, a `Client Secret` nie jest używany.
- Adres powrotu w aplikacji (Spotify nie przyjmuje `localhost`):

  ```text
  http://127.0.0.1:8765/api/spotify/callback
  ```
- Sterowanie odtwarzaniem wymaga Premium także na koncie, którym się logujemy. Bez niego Gizmo pokazuje `Needs Premium`.

---

## Podział odpowiedzialności

- **`pc_daemon/spotify/`** — jedyny klient Spotify Web API (**`httpx` zamiast `spotipy`**): OAuth 2.0 PKCE, zapis i automatyczne odświeżanie tokenów, historia odsłuchów w SQLite, generowanie rekomendacji, obsługa komend i wybór urządzenia.
- **`pc_daemon/mood.py`** — klasyfikacja nastroju z czujników; wynik trafia do silnika, API i rekomendacji Spotify.
- **`shared/`** — typowane tematy i payloady MQTT (rozszerzenie `protocol.py` i `mqtt_topics.py`).
- **`pi_device/`** — cykliczny odczyt czujników w wątku tła (`EnvironmentSensorBackend`) oraz `SpotifyApp(GizmoApp)` renderujące kompaktowe UI na OLED 96×64 i wysyłające komendy po MQTT. Zero sekretów i zero zapytań HTTP na RPi.
- **`web_ui/`** — zakładka `Spotify`: `Client ID`, połączenie, rozłączenie i usunięcie konta. Odtwarzacza, playlist i urządzeń celowo nie powtarza, bo do tego jest Gizmo.

---

## Przepływ end-to-end

### 1. Konto (OAuth 2.0 + PKCE)
1. Użytkownik klika **Connect** w `web_ui` lub **Zielony (`Login`)** na RPi. `pc_daemon` otwiera stronę logowania Spotify w przeglądarce systemowej na PC.
2. Spotify wraca na `/api/spotify/callback` z jednorazowym kodem. Daemon sprawdza `state` (link działa raz i 10 minut), wymienia kod na tokeny i pobiera nazwę konta.
3. **Token dostępu** (godzina) jest tylko w pamięci i odnawia się minutę przed końcem. **Token odświeżania** trafia do Menedżera poświadczeń Windows (`Gizmo/Spotify`), razem z nazwą konta i datą logowania.
4. Logowanie jest ważne 180 dni i odnawianie tego nie przedłuża. Gdy Spotify odpowie `invalid_grant`, daemon usuwa tokeny i prosi o ponowne połączenie. Przy chwilowej awarii tokeny zostają.
5. **Disconnect** wylogowuje i zostawia historię uczenia. **Remove account** usuwa także historię tego konta. Zmiana `Client ID` wylogowuje.

Kod: `oauth.py` (PKCE i tokeny), `session.py` (odnawianie), `credentials.py` i `windows_credentials.py` (przechowywanie), `oauth_account.py` (konto), `http_client.py` (Web API), `factory.py` (składanie: konto prawdziwe lub mock). Przenosiny na inny system wymagają podmiany tylko `windows_credentials.py`.

### 2. Czujniki → Nastrój (`Environment` → `Mood`)
1. `pi_device` w wątku tła co 30–60 s czyta czujnik **BME280** (I2C `0x76`: temperatura, ciśnienie, wilgotność) i publikuje `PiTopics.ENVIRONMENT` (`gizmo/in/environment`, `retain=True`).
2. `pc_daemon` utrzymuje krótkie okno historii ciśnienia (trend: spada / stabilne / rośnie) i z histerezą klasyfikuje warunki `(temperatura, ciśnienie, trend, wilgotność, data i godzina)` do jednego z 5 nastrojów: **`Cozy` / `Focus` / `Chill` / `Upbeat` / `Night`**.

### 3. Smart dobór playlist (Cold Start + Learning + Domieszka)
Bez ręcznego przypisywania playlist i bez dopasowywania po słowach kluczowych w nazwach playlist użytkownika:
- **Cold start (brak historii):** `GET /v1/search?q=<zapytanie_dla_nastroju>&type=playlist&limit=10` buduje pełną listę polecanych. Każdy nastrój ma kilka zapytań; kolejne odświeżenia biorą następne i zaczynają od dalszego wyniku.
- **Uczenie z nawyków (SQLite w `gizmo.db`):** gdy `pc_daemon` wykryje w `GET /v1/me/player` odtwarzanie playlisty (`context.type == "playlist"`) trwające > 30 s — niezależnie czy uruchomionej z RPi, PC czy telefonu — zapisuje wpis `(playlist_uri, playlist_name, temperature_c, pressure_hpa, humidity_pct, hour, played_at)`. Ranking liczy podobieństwo do bieżących `(T, P, H)` i częstotliwość.
- **Domieszka (Mix):** gdy historia już istnieje, lista polecanych (ok. 6 pozycji) łączy top playlisty nauczone z historii użytkownika z **2–3 rotowanymi publicznymi playlistami** z wyszukiwania dla bieżącego nastroju (żeby rekomendacje nie były zawsze identyczne).
- **Kiedy lista się zmienia:** tylko w chwili wejścia w playlisty, jeśli ostatnie odświeżenie było ponad 15 minut temu (`PLAYLISTS_MAX_AGE_S`) albo zmienił się nastrój. Szybki powrót pokazuje tę samą listę, żeby playlistę widzianą przed chwilą dało się jeszcze wybrać. Na czas szukania RPi pokazuje `Loading...`; po błędzie wraca poprzednia lista.
- Własne playlisty użytkownika nie mają osobnej listy. Trafiają do polecanych, gdy użytkownik słuchał ich w podobnych warunkach.
- Bez odczytu z czujników lista jest pusta, bo nie ma do czego dobierać.

### 4. Sterowanie i wybór urządzenia
1. **Polling:** w trybie `SPOTIFY` co 2,5 s, poza nim co 15 s. Lista urządzeń jest czytana najwyżej co 10 s, jeśli gra znane urządzenie. Po `429` daemon milknie na czas z `Retry-After`, bez usypiania wątku.
   Spotify przez chwilę po komendzie podaje stary stan, dlatego daemon pamięta oczekiwany wynik przez 3 s (`expected_playback.py`) i sprawdza stan ponownie po 1 s.
2. **Wykonanie `play` / `play_playlist`:** `pc_daemon` sprawdza `GET /v1/me/player/devices`:
   - **Jest aktywne urządzenie (`is_active=True`)** → od razu `PUT /v1/me/player/play?device_id=...`.
   - **Brak aktywnego, ale są widoczne urządzenia** → `pc_daemon` zapisuje `pending_action` i otwiera na RPi wybór urządzenia; po zatwierdzeniu Zielonym natychmiast uruchamia oczekującą playlistę. Oczekująca akcja przepada po `cancel_pending` albo gdy urządzenie stanie się aktywne w inny sposób.
   - **Lista urządzeń pusta** → RPi pokazuje `No device` + hint `Open PC`; kliknięcie uruchamia aplikację Spotify na Windows, czeka aż pojawi się w `/me/player/devices` i startuje odtwarzanie.

### 5. Kontrakt MQTT i UI na RPi (OLED 96×64)
- **Tematy MQTT:**
  - `PiTopics.ENVIRONMENT` (`gizmo/in/environment`, `retain=True`) — `temperature_c`, `pressure_hpa`, `humidity_pct`.
  - `PiTopics.SPOTIFY_CMD` (`gizmo/in/spotify/cmd`) — unia komend (`play_pause`, `next`, `previous`, `volume_delta`, `play_playlist`, `select_device`, `cancel_pending`, `open_pc_app`, `request_login`, `open_playlists`).
  - `PcTopics.SPOTIFY_STATE` (`gizmo/out/spotify/state`, `retain=True`) — `status` (`unlinked` / `no_devices` / `choose_device` / `idle` / `playing` / `paused`), utwór, artysta, głośność, aktywne urządzenie, nastrój + temperatura.
  - `PcTopics.SPOTIFY_PLAYLISTS` (`gizmo/out/spotify/playlists`, `retain=True`) — nastrój, dwie listy `(uri, name)`: `learned` i `discovered`, oraz `loading` na czas szukania.
  - `PcTopics.SPOTIFY_DEVICES` (`gizmo/out/spotify/devices`, `retain=True`) — lista `(id, name, is_active)`.
- **Widoki `SpotifyApp` (`pi_device/apps/spotify/`)** — każdy w osobnym pliku. Domyślne sterowanie wszystkich widoków jest w `controls.py`:

  | Widok | Enkoder | Zielony `short` | Zielony `double` | Czerwony `short` | Czerwony `double` |
  |---|---|---|---|---|---|
  | *Now Playing* | głośność | Play/Pause | Next | Playlists | Previous |
  | *Playlists* | przewijanie | graj | graj | wstecz | wstecz |
  | *Devices* | przewijanie | wybierz | wybierz | wstecz | wstecz |

  - **Menu akcji (zielony `long`)** jest wspólne dla wszystkich widoków (`apps/views/action_menu.py`). Pokazuje, co da się zrobić w bieżącym widoku i czym: kolor to przycisk, kropka to kliknięcie, dwie kropki to dwa kliknięcia, kapsułka to przytrzymanie, strzałki to enkoder. Zielony od razu wykonuje zaznaczoną akcję. Kolejność: zielony, czerwony, enkoder, akcje bez przycisku (np. *Devices* w *Now Playing*), na końcu menu aplikacji.
  - **Widok główny zależy od statusu:** *Now Playing*, a bez połączonego konta lub bez urządzeń ekran z jednym brakującym krokiem (`Login`, `Open PC`). Sterowania tych dwóch ekranów nie należy udostępniać do zmiany.
  - *Now Playing*: artysta, tytuł, a pod nimi głośność | nastrój. Artysta i tytuł przewijają się, gdy się nie mieszczą.
  - *Playlists*: najpierw wyuczone (`For you`), potem wyszukane dla nastroju (np. `Chill picks`); nagłówek opisuje zaznaczoną pozycję.
  - *Devices*: otwierany z menu akcji *Now Playing*. Przy `choose_device` otwiera się sam i zamyka, gdy PC potwierdzi odtwarzanie; czerwony wysyła wtedy `cancel_pending`; to samo robi wyjście z aplikacji.
  - PC odpowiada stanem na każdą komendę, także nieudaną i taką, która nic nie zmieniła. Głośność jest wyjątkiem: RPi od razu pokazuje podgląd, a odpowiedź przychodzi po serii obrotów.
  - Górny pasek, we wszystkich widokach: logo w kolorze stanu połączenia (zielony, a bez połączenia z PC pomarańczowy), nazwa aktywnego urządzenia i znak `♪` podczas odtwarzania.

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
