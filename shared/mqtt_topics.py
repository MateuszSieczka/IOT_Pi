from dataclasses import dataclass
from typing import Final, Generic, TypeVar, overload

from pydantic import BaseModel, TypeAdapter

from shared.protocol import (
    SPOTIFY_COMMAND_ADAPTER,
    AppStatePayload,
    ButtonInputPayload,
    EncoderInputPayload,
    EnvironmentPayload,
    FeedbackPayload,
    ModePayload,
    RfidPayload,
    SpotifyDevicesPayload,
    SpotifyPlaylistsPayload,
    SpotifyStatePayload,
    StatusPayload,
)


class TopicOwner:
    """Base phantom marker identifying which producer owns (publishes) an MQTT topic."""


class PiOwner(TopicOwner):
    """Owner marker for topics published by Raspberry Pi."""


class PcOwner(TopicOwner):
    """Owner marker for topics published by PC daemon."""


OwnerT = TypeVar("OwnerT", bound=TopicOwner)
PayloadT = TypeVar("PayloadT", bound=BaseModel)


@dataclass(frozen=True, slots=True)
class TopicSpec(Generic[OwnerT, PayloadT]):
    """Owner- and payload-typed MQTT topic descriptor."""

    name: str
    adapter: TypeAdapter[PayloadT]
    qos: int = 0
    retain: bool = False

    def parse(self, raw: str) -> PayloadT:
        return self.adapter.validate_json(raw)


class _TopicFactory(Generic[OwnerT]):
    """Creates TopicSpec descriptors bound to a single TopicOwner."""

    @overload
    def __call__(
        self,
        name: str,
        payload_type: type[PayloadT],
        *,
        qos: int = 0,
        retain: bool = False,
    ) -> TopicSpec[OwnerT, PayloadT]: ...

    @overload
    def __call__(
        self,
        name: str,
        payload_type: TypeAdapter[PayloadT],
        *,
        qos: int = 0,
        retain: bool = False,
    ) -> TopicSpec[OwnerT, PayloadT]: ...

    def __call__(
        self,
        name: str,
        payload_type: type[PayloadT] | TypeAdapter[PayloadT],
        *,
        qos: int = 0,
        retain: bool = False,
    ) -> TopicSpec[OwnerT, PayloadT]:
        adapter = payload_type if isinstance(payload_type, TypeAdapter) else TypeAdapter(payload_type)
        return TopicSpec(name, adapter, qos=qos, retain=retain)


_pi = _TopicFactory[PiOwner]()
_pc = _TopicFactory[PcOwner]()


class PiTopics:
    """MQTT topics published by Raspberry Pi (any peer may subscribe to a subset)."""

    RFID: Final = _pi("gizmo/in/rfid", RfidPayload)
    APP_BUTTON: Final = _pi("gizmo/in/app/button", ButtonInputPayload)
    APP_ENCODER: Final = _pi("gizmo/in/app/encoder", EncoderInputPayload)
    ENVIRONMENT: Final = _pi("gizmo/in/environment", EnvironmentPayload, retain=True)
    SPOTIFY_CMD: Final = _pi("gizmo/in/spotify/cmd", SPOTIFY_COMMAND_ADAPTER)
    MODE: Final = _pi("gizmo/in/mode", ModePayload, retain=True)
    STATUS: Final = _pi("gizmo/status/pi", StatusPayload, qos=1, retain=True)


class PcTopics:
    """MQTT topics published by PC daemon (any peer may subscribe to a subset)."""

    APP_STATE: Final = _pc("gizmo/out/app/state", AppStatePayload, retain=True)
    SPOTIFY_STATE: Final = _pc("gizmo/out/spotify/state", SpotifyStatePayload, retain=True)
    SPOTIFY_PLAYLISTS: Final = _pc(
        "gizmo/out/spotify/playlists", SpotifyPlaylistsPayload, retain=True
    )
    SPOTIFY_DEVICES: Final = _pc("gizmo/out/spotify/devices", SpotifyDevicesPayload, retain=True)
    FEEDBACK: Final = _pc("gizmo/out/feedback", FeedbackPayload)
    STATUS: Final = _pc("gizmo/status/pc", StatusPayload, qos=1, retain=True)
