import logging
from abc import ABC, abstractmethod
from collections.abc import Callable, Sequence
from dataclasses import dataclass
from enum import StrEnum
from typing import Any, Generic, TypeAlias, TypeVar

import paho.mqtt.client as mqtt
from paho.mqtt.enums import CallbackAPIVersion
from paho.mqtt.properties import Properties
from paho.mqtt.reasoncodes import ReasonCode

from shared.protocol import DeviceStatus

logger = logging.getLogger(__name__)

PubTopicT = TypeVar("PubTopicT", bound=StrEnum)
SubTopicT = TypeVar("SubTopicT", bound=StrEnum)

MessageHandler: TypeAlias = Callable[[str, str], None]
ConnectionHandler: TypeAlias = Callable[[bool], None]


class MqttPublisher(ABC, Generic[PubTopicT]):
    """Direction-typed publish contract decoupled from paho-mqtt for testability."""

    @abstractmethod
    def publish(
        self, topic: PubTopicT, payload: str, qos: int = 0, retain: bool = False
    ) -> None: ...


@dataclass(frozen=True, slots=True)
class MqttBrokerConfig(Generic[PubTopicT]):
    host: str = "127.0.0.1"
    port: int = 1883
    keepalive: int = 30
    client_id: str = "gizmo-client"
    status_topic: PubTopicT | None = None


class MqttClient(MqttPublisher[PubTopicT], Generic[PubTopicT, SubTopicT]):
    """Thin paho-mqtt 2.x wrapper with LWT, auto-resubscribe, and direction-typed topics."""

    def __init__(
        self,
        config: MqttBrokerConfig[PubTopicT],
        subscriptions: Sequence[SubTopicT],
        on_message: MessageHandler,
        on_connection_change: ConnectionHandler | None = None,
    ) -> None:
        self._config = config
        self._subscriptions = tuple(subscriptions)
        self._on_message_cb = on_message
        self._on_connection_change = on_connection_change
        self._connected = False

        self._client = mqtt.Client(
            callback_api_version=CallbackAPIVersion.VERSION2,
            client_id=config.client_id,
        )
        self._client.reconnect_delay_set(min_delay=1, max_delay=15)

        # LWT notifies peers automatically if this process drops off the network.
        if config.status_topic is not None:
            self._client.will_set(
                config.status_topic.value,
                payload=DeviceStatus.OFFLINE.value,
                qos=1,
                retain=True,
            )

        self._client.on_connect = self._handle_connect
        self._client.on_disconnect = self._handle_disconnect
        self._client.on_message = self._handle_message

    @property
    def connected(self) -> bool:
        return self._connected

    @property
    def host(self) -> str:
        return self._config.host

    @property
    def port(self) -> int:
        return self._config.port

    def start(self) -> None:
        """Connect asynchronously and start paho's background network thread."""
        self._client.connect_async(
            self._config.host,
            self._config.port,
            self._config.keepalive,
        )
        self._client.loop_start()

    def reconnect_broker(self, host: str, port: int) -> None:
        """Switch broker endpoint at runtime without restarting the daemon."""
        self._config = MqttBrokerConfig(
            host=host,
            port=port,
            keepalive=self._config.keepalive,
            client_id=self._config.client_id,
            status_topic=self._config.status_topic,
        )
        self._client.disconnect()
        self._client.loop_stop()
        self._connected = False
        if self._on_connection_change is not None:
            self._on_connection_change(False)
        self.start()

    def stop(self) -> None:
        """Publish clean offline status and stop the MQTT network loop."""
        if self._connected and self._config.status_topic is not None:
            self.publish(self._config.status_topic, DeviceStatus.OFFLINE.value, qos=1, retain=True)
        self._client.disconnect()
        self._client.loop_stop()

    def publish(self, topic: PubTopicT, payload: str, qos: int = 0, retain: bool = False) -> None:
        self._client.publish(topic.value, payload=payload, qos=qos, retain=retain)

    def _handle_connect(
        self,
        client: mqtt.Client,
        userdata: Any,
        flags: mqtt.ConnectFlags,
        reason_code: ReasonCode,
        properties: Properties | None,
    ) -> None:
        if reason_code.is_failure:
            logger.error("MQTT connect failed: %s", reason_code)
            return

        self._connected = True
        for topic in self._subscriptions:
            client.subscribe(topic.value, qos=0)

        if self._config.status_topic is not None:
            client.publish(
                self._config.status_topic.value,
                payload=DeviceStatus.ONLINE.value,
                qos=1,
                retain=True,
            )

        logger.info("MQTT connected to %s:%d", self._config.host, self._config.port)
        if self._on_connection_change is not None:
            self._on_connection_change(True)

    def _handle_disconnect(
        self,
        client: mqtt.Client,
        userdata: Any,
        disconnect_flags: mqtt.DisconnectFlags,
        reason_code: ReasonCode,
        properties: Properties | None,
    ) -> None:
        was_connected = self._connected
        self._connected = False
        if was_connected:
            logger.warning("MQTT disconnected: %s", reason_code)
            if self._on_connection_change is not None:
                self._on_connection_change(False)

    def _handle_message(
        self,
        client: mqtt.Client,
        userdata: Any,
        message: mqtt.MQTTMessage,
    ) -> None:
        payload = message.payload.decode("utf-8", errors="replace")
        self._on_message_cb(message.topic, payload)
