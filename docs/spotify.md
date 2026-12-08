# Spotify — zakres integracji (post-MVP)

Wymaga konta **Spotify Premium** (sterowanie odtwarzaniem przez Spotify Web API).

## Podział odpowiedzialności
- **`pc_daemon`** — jedyne miejsce z OAuth i tokenami (RPi resetuje się po restarcie i nigdy nie trzyma sekretów).
- **`pi_device`** — wyświetla stan na OLED i wysyła komendy/odczyty czujników po MQTT.

## Co należy zaimplementować

1. **Autoryzacja (`pc_daemon`)**
   - OAuth 2.0 **PKCE** przez `spotipy`, z callbackiem na istniejącym serwerze FastAPI (np. `/api/spotify/callback`) i przyciskiem „Połącz Spotify” w `web_ui`.
   - Odświeżanie tokenów w tle oraz wysyłanie statusu autoryzacji (`connected` / `reauth_required`) do RPi.

2. **Sterowanie i podgląd (`pc_daemon` + `pi_device`)**
   - Sterowanie przez Spotify Web API: Play/Pause, Next/Prev, głośność, uruchomienie wybranej playlisty (działa w tle bez fokusu).
   - Odczyt aktualnego utworu oraz kolejki (`sp.queue()`) publikowany jako `gizmo/out/spotify_state` (retain).
   - Na RPi: zastąpienie `PlaceholderApp` dla `AppMode.SPOTIFY` właściwym widokiem (utwór + podgląd kolejki) oraz live badge `♪` na górnym pasku statusu, gdy muzyka gra w tle.

3. **Sugestie playlist na podstawie czujników**
   - Odczyty z `BME280` (temperatura, wilgotność, ciśnienie) i `DS18B20` wysyłane z RPi (`gizmo/in/sensors`) + pora dnia → dobór/propozycja pasującej playlisty z konta użytkownika.

4. **Integracja z `ActionDispatcher`**
   - Rejestracja wtyczki `spotify` w `PluginRegistry`, żeby makra i automatyzacje (np. `profile:enter`, `pomodoro:work_start`) mogły bezpośrednio odpalać playlisty lub pauzować muzykę.
