import logging
import threading
import time

from pi_device.config import PinMap
from pi_device.gestures import ButtonStateMachine, EncoderAggregator, QuadratureDecoder
from pi_device.hardware.base import InputBackend, InputCallback
from pi_device.input_events import InputEvent, RfidEvent
from shared.protocol import ControlType

logger = logging.getLogger(__name__)

RFID_POLL_INTERVAL_S = 0.1
RFID_COOLDOWN_S = 1.5
GESTURE_TICK_S = 0.02


class RpiInputBackend(InputBackend):
    """Interrupt-driven GPIO buttons/encoder and SPI0 MFRC522 RFID reader for RPi 4."""

    def __init__(self, pins: PinMap, encoder_steps_per_detent: int = 4) -> None:
        from RPi import GPIO

        self._gpio = GPIO
        self._pins = pins
        self._lock = threading.Lock()
        self._stop_event = threading.Event()
        self._on_event: InputCallback | None = None

        self._buttons = {
            pins.button_green: ButtonStateMachine(ControlType.GREEN),
            pins.button_red: ButtonStateMachine(ControlType.RED),
        }
        self._encoder_steps = encoder_steps_per_detent
        self._encoder_decoder: QuadratureDecoder | None = None
        self._encoder_agg = EncoderAggregator(window_s=0.05)

        self._timer_thread: threading.Thread | None = None
        self._rfid_thread: threading.Thread | None = None

    def start(self, on_event: InputCallback) -> None:
        self._on_event = on_event
        self._stop_event.clear()

        gpio = self._gpio
        gpio.setmode(gpio.BCM)
        gpio.setwarnings(False)

        for pin in (
            self._pins.button_green,
            self._pins.button_red,
            self._pins.encoder_left,
            self._pins.encoder_right,
        ):
            gpio.setup(pin, gpio.IN, pull_up_down=gpio.PUD_UP)

        self._encoder_decoder = QuadratureDecoder(
            initial_a=gpio.input(self._pins.encoder_left),
            initial_b=gpio.input(self._pins.encoder_right),
            steps_per_detent=self._encoder_steps,
        )

        gpio.add_event_detect(
            self._pins.button_green,
            gpio.BOTH,
            callback=self._on_button_edge,
            bouncetime=20,
        )
        gpio.add_event_detect(
            self._pins.button_red,
            gpio.BOTH,
            callback=self._on_button_edge,
            bouncetime=20,
        )
        # Encoder omits bouncetime so rapid Gray-code edges are never dropped.
        gpio.add_event_detect(
            self._pins.encoder_left,
            gpio.BOTH,
            callback=self._on_encoder_edge,
        )
        gpio.add_event_detect(
            self._pins.encoder_right,
            gpio.BOTH,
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
            self._pins.button_green,
            self._pins.button_red,
            self._pins.encoder_left,
            self._pins.encoder_right,
        ):
            self._gpio.remove_event_detect(pin)

        if self._timer_thread is not None:
            self._timer_thread.join(timeout=2.0)
        if self._rfid_thread is not None:
            self._rfid_thread.join(timeout=2.0)

    def _on_button_edge(self, pin: int) -> None:
        now = time.monotonic()
        pressed = self._gpio.input(pin) == self._gpio.LOW
        with self._lock:
            events = self._buttons[pin].on_edge(pressed, now)
        for ev in events:
            self._emit(ev)

    def _on_encoder_edge(self, _pin: int) -> None:
        now = time.monotonic()
        a = self._gpio.input(self._pins.encoder_left)
        b = self._gpio.input(self._pins.encoder_right)
        with self._lock:
            assert self._encoder_decoder is not None
            detent = self._encoder_decoder.update(a, b)
            if detent != 0:
                self._encoder_agg.add(detent, now)

    def _timer_loop(self) -> None:
        while not self._stop_event.wait(timeout=GESTURE_TICK_S):
            now = time.monotonic()
            emitted: list[InputEvent] = []
            with self._lock:
                for sm in self._buttons.values():
                    emitted.extend(sm.tick(now))
                if (enc_ev := self._encoder_agg.poll(now)) is not None:
                    emitted.append(enc_ev)
            for ev in emitted:
                self._emit(ev)

    def _rfid_loop(self) -> None:
        from mfrc522 import MFRC522

        reader = MFRC522()
        last_uid: str | None = None
        last_seen_at = 0.0

        while not self._stop_event.wait(timeout=RFID_POLL_INTERVAL_S):
            status, _tag_type = reader.MFRC522_Request(reader.PICC_REQIDL)
            if status != reader.MI_OK:
                continue
            status, raw_uid = reader.MFRC522_Anticoll()
            if status != reader.MI_OK:
                continue

            uid = "-".join(f"{byte:02X}" for byte in raw_uid)
            now = time.monotonic()
            # Cooldown suppresses repeated reads while a card stays near MFRC522.
            if uid == last_uid and (now - last_seen_at) < RFID_COOLDOWN_S:
                continue

            last_uid = uid
            last_seen_at = now
            logger.info("RFID card scanned: %s", uid)
            self._emit(RfidEvent(uid=uid))

    def _emit(self, event: InputEvent) -> None:
        if self._on_event is not None:
            self._on_event(event)
