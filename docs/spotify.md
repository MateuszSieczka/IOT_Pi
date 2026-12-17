# Spotify

Spotify działa w całości na Gizmo (`pi_device/`), także przy wyłączonym komputerze. PC służy do logowania w przeglądarce i do zarządzania kontem na stronie.

Użytkownik tylko loguje się na swoje konto. Aplikacja Gizmo w **Spotify Developer Dashboard** jest jedna, a jej `Client ID` to stała `CLIENT_ID` w `pi_device/spotify/oauth.py`. Nie jest tajny, a `Client Secret` nie jest używany.

- Aplikacja należy do osoby ze **Spotify Premium**, która dodaje w User Management najwyżej 5 innych kont. Konto spoza listy Spotify odrzuci przy logowaniu.
- Adres powrotu ustawiony w aplikacji (Spotify nie przyjmuje `localhost`):

  ```text
  http://127.0.0.1:8765/api/spotify/callback
  ```
- Sterowanie odtwarzaniem wymaga Premium także na koncie, którym się logujemy. Bez niego Gizmo pokazuje `Needs Premium`.

---

## Kto za co odpowiada

| Gizmo (`pi_device/`) | PC (`pc_daemon/spotify/`) |
|---|---|
| konto i token | otwarcie strony logowania i odebranie odpowiedzi Spotify |
| odtwarzanie, urządzenia, playlisty | podgląd i zmiana konta przez stronę |
| historia słuchania, rekomendacje, nastrój | uruchomienie aplikacji Spotify na komputerze |

`web_ui/` celowo nie powtarza odtwarzacza, playlist ani urządzeń, bo do tego jest Gizmo.

### Moduły na Gizmo (`pi_device/spotify/`)

| Moduł | Zadanie |
|---|---|
| `system.py` | składa całość (konto prawdziwe lub symulowane) i przekazuje pracę wątkowi Spotify |
| `worker.py` | jeden wątek, na którym dzieje się wszystko poniżej; dlatego reszta nie potrzebuje blokad |
| `player.py` | komendy użytkownika, odpytywanie Spotify, stan dla ekranu |
| `playlist_feed.py` | kiedy wymienić polecane playlisty |
| `recommender.py`, `discovery.py` | wybór z historii i szukanie nowych dla nastroju |
| `listening.py` | zapis tego, czego użytkownik słucha |
| `oauth_account.py`, `oauth.py`, `session.py`, `credentials.py` | konto, logowanie, odnawianie i przechowywanie tokenu |
| `http_client.py` | Spotify Web API (`httpx`) |
| `pc_link.py` | wiadomości do PC |
| `mock_client.py`, `mock_account.py` | symulowane Spotify |

Ekrany są osobno, w `pi_device/apps/spotify/`. Rozmawiają z odtwarzaczem bezpośrednio: komenda idzie przez `SpotifyControl.execute()`, a nowości wracają przez `SpotifyApp.show()`.

---

## Logowanie (OAuth 2.0 + PKCE)

1. Użytkownik klika **Connect** na stronie albo **Login** na Gizmo. Gizmo losuje `state` i sekret (`verifier`).
2. Gizmo wysyła do PC `SPOTIFY_LOGIN_PAGE`: `Client ID`, `state`, skrót sekretu i zakres uprawnień. **Sekret zostaje na Gizmo.**
3. PC sam składa adres strony logowania i otwiera przeglądarkę. Host `accounts.spotify.com` jest wpisany na stałe, więc wiadomość z MQTT nie otworzy innej strony.
4. Spotify wraca na PC z jednorazowym kodem. PC przekazuje go komendą `finish_login`.
5. Gizmo wymienia kod i sekret na tokeny, pobiera nazwę konta i odsyła `SPOTIFY_LOGIN_RESULT`, który widać w przeglądarce. Kod bez sekretu jest bezużyteczny, a **tokeny nigdy nie idą przez MQTT**.

Link działa raz i 10 minut. Logowanie jest ważne 180 dni i odnawianie tego nie przedłuża; gdy Spotify odpowie `invalid_grant`, Gizmo usuwa token i prosi o ponowne połączenie. Przy chwilowej awarii token zostaje.

**Disconnect** wylogowuje i zostawia historię uczenia. **Remove account** usuwa także historię tego konta.

## Dane na Gizmo

Katalog: `$XDG_DATA_HOME/gizmo` lub `~/.local/share/gizmo`, w symulatorze `%LOCALAPPDATA%\Gizmo\simulator`, inny przez `--data-dir`.

| Plik | Zawartość |
|---|---|
| `gizmo.db` | SQLite z tabelą `spotify_plays`; migracje w `pi_device/storage/migrations/` |
| `spotify_login.json` | token odświeżania, nazwa konta, data logowania |

- `spotify_login.json` może odczytać tylko konto systemowe, na którym działa Gizmo, i jest zapisywany w całości albo wcale, bo urządzenie można w każdej chwili odłączyć od prądu.
- Token nie jest szyfrowany: Gizmo startuje bez hasła, więc klucz musiałby leżeć obok niego. Token dostępu (godzina) jest tylko w pamięci.
- **Na wspólnym urządzeniu** warto na koniec kliknąć **Disconnect**, bo każdy z dostępem do tego samego konta systemowego może odczytać token.

## Nastrój

Wątek czujników co 30 s czyta **BME280**. `ClimateMonitor` (`climate.py`) klasyfikuje odczyt do jednego z 5 nastrojów (`mood.py`: temperatura, ciśnienie i jego trend, wilgotność, pora dnia i roku), przekazuje go Spotify i wysyła na PC, gdzie widać go na pasku strony.

## Polecane playlisty

- **Wyuczone (`For you`), do 4:** playlista grająca ponad 30 s, skądkolwiek włączona, trafia do historii razem z temperaturą, ciśnieniem, wilgotnością i porą. Ranking liczy podobieństwo do bieżących warunków i jak dawno to było.
- **Nowe (np. `Chill picks`), dopełniają do 6, co najmniej 2:** wyszukiwanie w Spotify dla nastroju. Każdy nastrój ma kilka zapytań; kolejne odświeżenia biorą następne i zaczynają od dalszego wyniku.
- **Kiedy lista się zmienia:** tylko w chwili wejścia w playlisty, jeśli ostatnie odświeżenie było ponad 15 minut temu (`PLAYLISTS_MAX_AGE_S`) albo zmienił się nastrój. Szybki powrót pokazuje tę samą listę, żeby playlistę widzianą przed chwilą dało się jeszcze wybrać. *Refresh* w menu akcji wymienia listę od razu i liczy 15 minut od nowa. Na czas szukania widać `Loading...`; po błędzie wraca poprzednia lista.
- Własne playlisty użytkownika nie mają osobnej listy. Trafiają do polecanych, gdy słuchał ich w podobnych warunkach.

## Odtwarzanie

- **Odpytywanie:** co 2,5 s przy otwartej aplikacji, w tle co 15 s. Lista urządzeń najwyżej co 10 s, jeśli gra znane urządzenie. Po `429` Gizmo milknie na czas z `Retry-After`.
- Spotify przez chwilę po komendzie podaje stary stan, dlatego Gizmo od razu pokazuje oczekiwany wynik (`expected_playback.py`) i co sekundę pyta, czy Spotify już go podaje. Po trzecim sprawdzeniu wierzy Spotify, bo komenda mogła nie zadziałać.
- **Brak aktywnego urządzenia:** odtwarzanie czeka, a Gizmo otwiera listę urządzeń. Czekanie kończy wybór, anulowanie, wyjście z aplikacji albo muzyka włączona gdzie indziej.
- **Brak urządzeń:** `Open PC` prosi komputer o uruchomienie Spotify i przez 6 s wypatruje nowego urządzenia.
- **Brak internetu:** po dwóch nieudanych próbach z rzędu Gizmo pokazuje `No internet` i próbuje dalej samo.

## Ekrany (OLED 96×64)

Domyślne sterowanie wszystkich widoków jest w `apps/spotify/controls.py`:

| Widok | Enkoder | Zielony `short` | Zielony `double` | Czerwony `short` | Czerwony `double` |
|---|---|---|---|---|---|
| *Now Playing* | głośność | Play/Pause | Next | Playlists | Previous |
| *Playlists* | przewijanie | graj | graj | wstecz | wstecz |
| *Devices* | przewijanie | wybierz | wybierz | wstecz | wstecz |

- **Menu akcji (zielony `long`)** pokazuje, co da się zrobić w bieżącym widoku i czym: kolor to przycisk, kropka to kliknięcie, dwie kropki to dwa kliknięcia, kapsułka to przytrzymanie, strzałki to enkoder. Tylko stąd otwiera się *Devices* i odświeża playlisty (*Refresh*).
- **Widok główny zależy od statusu:** *Now Playing*, a gdy muzyka nie może grać, ekran z powodem: `Connecting...`, `No internet`, `Not linked` (`Login`), `No device` (`Open PC`). Sterowania tych ekranów nie należy udostępniać do zmiany.
- Głośność widać od razu po obrocie enkodera, zanim Spotify ją potwierdzi.
- Górny pasek: logo w kolorze połączenia **ze Spotify** (nie z PC), nazwa aktywnego urządzenia i znak `♪` podczas odtwarzania.

## Tematy MQTT

| Temat | Kierunek | Treść |
|---|---|---|
| `gizmo/in/spotify/account` (retain) | Gizmo → PC | stan konta, nazwa, ważność logowania |
| `gizmo/in/spotify/login_page` | Gizmo → PC | publiczna część logowania |
| `gizmo/in/spotify/login_result` | Gizmo → PC | wynik logowania dla danego `state` |
| `gizmo/in/spotify/launch` | Gizmo → PC | prośba o uruchomienie Spotify |
| `gizmo/out/spotify/account_cmd` | PC → Gizmo | `connect`, `finish_login`, `disconnect`, `remove` |

Modele są w `shared/spotify_protocol.py`.

## Praca bez konta Premium (mock)

`gizmo-sim --spotify-mock [SCENARIUSZ]` (tak samo `gizmo-pi`) podstawia Spotify w pamięci. Do samej muzyki nie trzeba ani brokera, ani `gizmo-pc`, ale `Login` i `Open PC` wymagają włączonego `gizmo-pc`, tak jak naprawdę. Symulowane logowanie pomija tylko stronę w przeglądarce.

| Scenariusz | Sytuacja startowa |
|---|---|
| `ready` (domyślny) | połączone konto, aktywny PC |
| `idle-devices` | urządzenia są, żadne nie jest aktywne |
| `no-devices` | brak urządzeń; `Open PC` dodaje PC (wymaga `gizmo-pc`) |
| `unlinked` | konto niepołączone; `Login` je łączy (wymaga `gizmo-pc`) |
| `no-internet` | Spotify nieosiągalne |

---

## Poza bieżącym etapem

- Historia słuchania na stronie: lista playlist, usuwanie, „Nie polecaj”.
- Kroki Spotify w makrach i automatyzacjach, np. playlista z karty RFID.
