from pydantic import BaseModel, Field

from shared.mqtt_topics import PiOwner, TopicSpec


class CardTemperature(BaseModel):
    uid: str = Field(min_length=1)
    temperature_c: float = Field(ge=-55, le=125, allow_inf_nan=False)


SENSORS: TopicSpec[PiOwner, CardTemperature] = TopicSpec(
    name="gizmo/in/sensors",
    payload_type=CardTemperature,
)
