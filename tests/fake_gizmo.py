"""Gizmo without hardware: real device, apps and profiles, with a recorded screen."""

from typing import Any

from fake_apps import RecordingSpotify
from fake_mqtt import RecordingPublisher
from PIL import Image

from pi_device.apps import SpotifyApp, create_registry
from pi_device.device import CallbackEvent, GizmoDevice, HardwareInputEvent
from pi_device.hardware import DisplayBackend, InputBackend
from pi_device.hardware.base import InputCallback
from pi_device.input_events import InputEvent
from pi_device.profiles import ProfileManager
from pi_device.services import ProfileService
from pi_device.storage import PiDatabase
from shared.mqtt_client import MqttRoute, MqttRouter
from shared.mqtt_topics import PayloadT, PcOwner, PcTopics, PiOwner, TopicSpec
from shared.protocol import AppMode, DeviceStatus, StatusPayload


class RecordingDisplay(DisplayBackend):
    def __init__(self) -> None:
        self.frames: list[Image.Image] = []

    def show(self, image: Image.Image) -> None:
        self.frames.append(image)

    def close(self) -> None:
        pass


class UnpluggedInputs(InputBackend):
    def start(self, on_event: InputCallback) -> None:
        pass

    def stop(self) -> None:
        pass


class Gizmo:
    """Device without hardware; its thread is not running, so every step is made by the test."""

    def __init__(
        self,
        database: PiDatabase,
        mode: AppMode = AppMode.APP,
        publisher: RecordingPublisher[PiOwner] | None = None,
    ) -> None:
        self.now = 0.0
        self.display = RecordingDisplay()
        self.publisher = publisher or RecordingPublisher[PiOwner]()
        self.player = RecordingSpotify()
        self.spotify = SpotifyApp(self.player)
        self.device = GizmoDevice(
            registry=create_registry(self.spotify),
            display=self.display,
            inputs=UnpluggedInputs(),
            publisher=self.publisher,
            profiles=ProfileManager(ProfileService(database), self.publisher),
            initial_mode=mode,
            clock=lambda: self.now,
        )
        self._router = MqttRouter(self.routes())

    def routes(self) -> tuple[MqttRoute[Any], ...]:
        return self.device.routes()

    def receive(self, topic: TopicSpec[PcOwner, PayloadT], payload: PayloadT) -> None:
        raw = payload.model_dump_json()
        self.device.handle_event(CallbackEvent(lambda: self._router.dispatch(topic.name, raw)))

    def turn_on_pc(self) -> None:
        self.receive(PcTopics.STATUS, StatusPayload(status=DeviceStatus.ONLINE))

    def use(self, *events: InputEvent) -> None:
        for event in events:
            self.device.handle_event(HardwareInputEvent(event))

    def mode(self) -> AppMode:
        return self.device.active_app.mode

    def profile(self) -> str:
        return self.device.context.profile.name

    def tick(self, *, at: float) -> Image.Image:
        """Let the device do what is due and return what is on the screen."""
        self.now = at
        self.device.tick()
        return self.display.frames[-1]

    def screen(self) -> Image.Image:
        self.device.render_now()
        return self.display.frames[-1]
