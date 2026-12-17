from dataclasses import dataclass
from typing import Final, Generic, TypeVar

from pydantic import BaseModel, TypeAdapter

from shared.profile_protocol import PROFILE_COMMAND_ADAPTER, ProfilesPayload
from shared.protocol import (
    AppStatePayload,
    ButtonInputPayload,
    EncoderInputPayload,
    EnvironmentPayload,
    FeedbackPayload,
    ModePayload,
    MoodPayload,
    RfidPayload,
    StatusPayload,
)
from shared.spotify_protocol import (
    SPOTIFY_ACCOUNT_COMMAND_ADAPTER,
    SpotifyAccountPayload,
    SpotifyLaunchPayload,
    SpotifyLoginPagePayload,
    SpotifyLoginResultPayload,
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

    def __call__(
        self,
        name: str,
        payload_type: type[PayloadT],
        *,
        qos: int = 0,
        retain: bool = False,
    ) -> TopicSpec[OwnerT, PayloadT]:
        return TopicSpec(name, TypeAdapter(payload_type), qos=qos, retain=retain)

    def from_adapter(
        self,
        name: str,
        adapter: TypeAdapter[PayloadT],
        *,
        qos: int = 0,
        retain: bool = False,
    ) -> TopicSpec[OwnerT, PayloadT]:
        return TopicSpec(name, adapter, qos=qos, retain=retain)


_pi = _TopicFactory[PiOwner]()
_pc = _TopicFactory[PcOwner]()


class PiTopics:
    """MQTT topics published by Raspberry Pi (any peer may subscribe to a subset)."""

    RFID: Final = _pi("gizmo/in/rfid", RfidPayload)
    PROFILES: Final = _pi("gizmo/in/profiles", ProfilesPayload, qos=1, retain=True)
    APP_BUTTON: Final = _pi("gizmo/in/app/button", ButtonInputPayload)
    APP_ENCODER: Final = _pi("gizmo/in/app/encoder", EncoderInputPayload)
    ENVIRONMENT: Final = _pi("gizmo/in/environment", EnvironmentPayload, retain=True)
    MOOD: Final = _pi("gizmo/in/mood", MoodPayload, retain=True)
    SPOTIFY_ACCOUNT: Final = _pi(
        "gizmo/in/spotify/account", SpotifyAccountPayload, qos=1, retain=True
    )
    SPOTIFY_LOGIN_PAGE: Final = _pi("gizmo/in/spotify/login_page", SpotifyLoginPagePayload, qos=1)
    SPOTIFY_LOGIN_RESULT: Final = _pi(
        "gizmo/in/spotify/login_result", SpotifyLoginResultPayload, qos=1
    )
    SPOTIFY_LAUNCH: Final = _pi("gizmo/in/spotify/launch", SpotifyLaunchPayload, qos=1)
    MODE: Final = _pi("gizmo/in/mode", ModePayload, retain=True)
    STATUS: Final = _pi("gizmo/status/pi", StatusPayload, qos=1, retain=True)


class PcTopics:
    """MQTT topics published by PC daemon (any peer may subscribe to a subset)."""

    APP_STATE: Final = _pc("gizmo/out/app/state", AppStatePayload, retain=True)
    PROFILE_CMD: Final = _pc.from_adapter(
        "gizmo/out/profile_cmd", PROFILE_COMMAND_ADAPTER, qos=1
    )
    SPOTIFY_ACCOUNT_CMD: Final = _pc.from_adapter(
        "gizmo/out/spotify/account_cmd", SPOTIFY_ACCOUNT_COMMAND_ADAPTER, qos=1
    )
    FEEDBACK: Final = _pc("gizmo/out/feedback", FeedbackPayload)
    STATUS: Final = _pc("gizmo/status/pc", StatusPayload, qos=1, retain=True)
