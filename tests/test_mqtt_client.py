from unittest.mock import MagicMock

import paho.mqtt.client as mqtt
import pytest

from shared.mqtt_client import MqttBrokerConfig, MqttClient
from shared.mqtt_topics import PcTopics


def test_device_changing_the_broker_goes_offline_on_the_old_one(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    connections: list[MagicMock] = []

    def connect(**_options: object) -> MagicMock:
        connections.append(MagicMock())
        return connections[-1]

    def statuses(connection: MagicMock) -> list[str]:
        return [call.kwargs["payload"] for call in connection.publish.call_args_list]

    monkeypatch.setattr(mqtt, "Client", connect)
    changes: list[bool] = []
    client = MqttClient(
        MqttBrokerConfig("old", 1883, client_id="pc", status_topic=PcTopics.STATUS),
        on_message=lambda _topic, _payload: None,
        on_connection_change=changes.append,
    )
    client.start()
    (old,) = connections
    old.on_connect(old, None, None, MagicMock(is_failure=False), None)
    old.disconnect.side_effect = lambda: old.on_disconnect(
        old, None, MagicMock(), MagicMock(), None
    )

    client.reconnect_broker("new", 1884)
    assert changes == [True, False]
    assert statuses(old) == ['{"status":"online"}', '{"status":"offline"}']
    old.publish.return_value.wait_for_publish.assert_called_once()
    # The new one has a connection of its own, so nothing meant for the old one reaches it
    new = connections[-1]
    assert new is not old
    assert new.connect_async.call_args.args[:2] == ("new", 1884)
    assert statuses(new) == []
