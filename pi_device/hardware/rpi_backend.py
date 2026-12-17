import logging
import threading
import time
from functools import partial
from typing import Any, Final

from mfrc522 import MFRC522
from RPi import GPIO

from pi_device.config import PinMap
from pi_device.gestures import (
    ButtonDebouncer,
    ButtonStateMachine,
    EncoderAggregator,
    QuadratureDecoder,
)
from pi_device.hardware.base import InputBackend, InputCallback
from pi_device.input_events import InputEvent, RfidEvent
from shared.protocol import ButtonControl
from shared.threads import THREAD_STOP_TIMEOUT_S, run_step

logger = logging.getLogger(__name__)

RFID_POLL_INTERVAL_S: Final[float] = 0.1
RFID_COOLDOWN_S: Final[float] = 1.5
GESTURE_TICK_S: Final[float] = 0.01


class RpiInputBackend(InputBackend):
    """Debounced GPIO buttons, interrupt-driven encoder, and SPI0 MFRC522 RFID reader for RPi 4."""

    def __init__(self, pins: PinMap) -> None:
        self._pins = pins
        self._lock = threading.Lock()
        self._stop_event = threading.Event()
        self._on_event: InputCallback | None = None

        self._buttons: dict[int, tuple[ButtonDebouncer, ButtonStateMachine]] = {
            pins.button_green: (ButtonDebouncer(), ButtonStateMachine(ButtonControl.GREEN)),
            pins.button_red: (ButtonDebouncer(), ButtonStateMachine(ButtonControl.RED)),
        }
        self._encoder_decoder: QuadratureDecoder | None = None
        self._encoder_agg = EncoderAggregator()
        self._last_uid: str | None = None
        self._last_uid_at = 0.0

        self._timer_thread: threading.Thread | None = None
        self._rfid_thread: threading.Thread | None = None

    def start(self, on_event: InputCallback) -> None:
        self._on_event = on_event
        self._stop_event.clear()

        GPIO.setmode(GPIO.BCM)
        GPIO.setwarnings(False)

        for pin in (
            self._pins.button_green,
            self._pins.button_red,
            self._pins.encoder_left,
            self._pins.encoder_right,
        ):
            GPIO.setup(pin, GPIO.IN, pull_up_down=GPIO.PUD_UP)

        # On the RPi hardware, encoder_right leads encoder_left on CW rotation.
        self._encoder_decoder = QuadratureDecoder(
            initial_a=GPIO.input(self._pins.encoder_right),
            initial_b=GPIO.input(self._pins.encoder_left),
        )

        # Encoder uses edge interrupts without bouncetime, so quick Gray-code edges are not lost.
        # Buttons are polled and debounced in _timer_loop to avoid RPi.GPIO edge/bouncetime desync.
        GPIO.add_event_detect(
            self._pins.encoder_left,
            GPIO.BOTH,
            callback=self._on_encoder_edge,
        )
        GPIO.add_event_detect(
            self._pins.encoder_right,
            GPIO.BOTH,
            callback=self._on_encoder_edge,
        )

        self._timer_thread = threading.Thread(
            target=self._timer_loop,
            name="gizmo-input-timer",
            daemon=True,
        )
        self._timer_thread.start()

        self._rfid_thread = threading.Thread(
            target=self._rfid_loop,
            name="gizmo-rfid",
            daemon=True,
        )
        self._rfid_thread.start()

    def stop(self) -> None:
        self._stop_event.set()
        for pin in (
            self._pins.encoder_left,
            self._pins.encoder_right,
        ):
            GPIO.remove_event_detect(pin)

        if self._timer_thread is not None:
            self._timer_thread.join(timeout=THREAD_STOP_TIMEOUT_S)
        if self._rfid_thread is not None:
            self._rfid_thread.join(timeout=THREAD_STOP_TIMEOUT_S)

    def _on_encoder_edge(self, _pin: int) -> None:
        now = time.monotonic()
        a = GPIO.input(self._pins.encoder_right)
        b = GPIO.input(self._pins.encoder_left)
        with self._lock:
            assert self._encoder_decoder is not None
            detent = self._encoder_decoder.update(a, b)
            if detent != 0:
                self._encoder_agg.add(detent, now)

    def _timer_loop(self) -> None:
        while not self._stop_event.wait(timeout=GESTURE_TICK_S):
            run_step(self._read_buttons_and_encoder)

    def _read_buttons_and_encoder(self) -> None:
        now = time.monotonic()
        emitted: list[InputEvent] = []
        with self._lock:
            for pin, (debouncer, sm) in self._buttons.items():
                raw_pressed = GPIO.input(pin) == GPIO.LOW
                if (stable := debouncer.sample(raw_pressed, now)) is not None:
                    emitted.extend(sm.on_edge(stable, now))
                emitted.extend(sm.tick(now))
            if (enc_ev := self._encoder_agg.poll(now)) is not None:
                emitted.append(enc_ev)
        for ev in emitted:
            self._emit(ev)

    def _rfid_loop(self) -> None:
        reader = MFRC522()
        while not self._stop_event.wait(timeout=RFID_POLL_INTERVAL_S):
            run_step(partial(self._read_card, reader))

    def _read_card(self, reader: Any) -> None:
        status, _tag_type = reader.MFRC522_Request(reader.PICC_REQIDL)
        if status != reader.MI_OK:
            return
        status, raw_uid = reader.MFRC522_Anticoll()
        if status != reader.MI_OK:
            return

        uid = "-".join(f"{byte:02X}" for byte in raw_uid)
        now = time.monotonic()
        # Cooldown suppresses repeated reads while a card stays near MFRC522.
        if uid == self._last_uid and (now - self._last_uid_at) < RFID_COOLDOWN_S:
            return

        self._last_uid = uid
        self._last_uid_at = now
        logger.info("RFID card scanned: %s", uid)
        self._emit(RfidEvent(uid=uid))

    def _emit(self, event: InputEvent) -> None:
        if self._on_event is not None:
            self._on_event(event)
