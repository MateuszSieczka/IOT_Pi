import logging
from abc import ABC, abstractmethod
from collections.abc import Callable, Iterable
from dataclasses import dataclass
from typing import Any, Generic, TypeAlias

import paho.mqtt.client as mqtt
from paho.mqtt.enums import CallbackAPIVersion
from paho.mqtt.properties import Properties
from paho.mqtt.reasoncodes import ReasonCode
from pydantic import ValidationError

from shared.mqtt_topics import OwnerT, PayloadT, TopicSpec
from shared.protocol import DeviceStatus, StatusPayload

logger = logging.getLogger(__name__)

MessageHandler: TypeAlias = Callable[[str, str], None]
ConnectionHandler: TypeAlias = Callable[[bool], None]


class MqttPublisher(ABC, Generic[OwnerT]):
    """Owner- and payload-typed publish contract decoupled from paho-mqtt."""

    @abstractmethod
    def publish(self, topic: TopicSpec[OwnerT, PayloadT], payload: PayloadT) -> None: ...


@dataclass(frozen=True, slots=True)
class MqttRoute(Generic[PayloadT]):
    """Typed binding between an inbound MQTT topic and its payload handler."""

    topic: TopicSpec[Any, PayloadT]
    handler: Callable[[PayloadT], None]

    def dispatch(self, raw_payload: str) -> None:
        self.handler(self.topic.parse(raw_payload))


class MqttRouter:
    """Immutable payload-typed inbound MQTT router supporting subscriptions from any producer."""

    def __init__(self, routes: Iterable[MqttRoute[Any]] = ()) -> None:
        self._routes: dict[str, MqttRoute[Any]] = {}
        for route in routes:
            if route.topic.name in self._routes:
                raise ValueError(f"Duplicate MQTT route for topic: {route.topic.name}")
            self._routes[route.topic.name] = route

    @property
    def topics(self) -> tuple[TopicSpec[Any, Any], ...]:
        return tuple(route.topic for route in self._routes.values())

    def dispatch(self, topic_name: str, raw_payload: str) -> bool:
        """Dispatch an inbound message, logging unknown topics or malformed payloads."""
        route = self._routes.get(topic_name)
        if route is None:
            logger.warning("Unhandled MQTT topic: %s", topic_name)
            return False
        try:
            route.dispatch(raw_payload)
        except ValidationError as exc:
            logger.warning("Ignoring malformed MQTT payload on %s: %s", topic_name, exc)
            return False
        return True


@dataclass(frozen=True, slots=True)
class MqttBrokerConfig(Generic[OwnerT]):
    host: str = "127.0.0.1"
    port: int = 1883
    keepalive: int = 30
    client_id: str = "gizmo-client"
    status_topic: TopicSpec[OwnerT, StatusPayload] | None = None


class MqttClient(MqttPublisher[OwnerT]):
    """Thin paho-mqtt 2.x wrapper with LWT, auto-resubscribe, and typed topics."""

    def __init__(
        self,
        config: MqttBrokerConfig[OwnerT],
        on_message: MessageHandler,
        on_connection_change: ConnectionHandler | None = None,
    ) -> None:
        self._config = config
        self._topics: tuple[TopicSpec[Any, Any], ...] = ()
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
                config.status_topic.name,
                payload=StatusPayload(status=DeviceStatus.OFFLINE).model_dump_json(),
                qos=config.status_topic.qos,
                retain=config.status_topic.retain,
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

    def start(self, topics: Iterable[TopicSpec[Any, Any]] = ()) -> None:
        """Connect asynchronously, subscribe to topics on connect, and start paho's loop."""
        self._topics = tuple(topics)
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
        self.start(self._topics)

    def stop(self) -> None:
        """Publish clean offline status and stop the MQTT network loop."""
        if self._connected and self._config.status_topic is not None:
            self.publish(self._config.status_topic, StatusPayload(status=DeviceStatus.OFFLINE))
        self._client.disconnect()
        self._client.loop_stop()

    def publish(self, topic: TopicSpec[OwnerT, PayloadT], payload: PayloadT) -> None:
        self._client.publish(
            topic.name,
            payload=payload.model_dump_json(),
            qos=topic.qos,
            retain=topic.retain,
        )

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
        for topic in self._topics:
            client.subscribe(topic.name, qos=topic.qos)

        if self._config.status_topic is not None:
            self.publish(self._config.status_topic, StatusPayload(status=DeviceStatus.ONLINE))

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
