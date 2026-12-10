from shared.protocol import (
    AppMode,
    AppStatePayload,
    ControlType,
    FeedbackPayload,
    GestureType,
    InputPayload,
    ModePayload,
    RfidPayload,
)


def test_rfid_payload_roundtrip() -> None:
    payload = RfidPayload(uid="AA-BB-CC-DD")
    assert RfidPayload.model_validate_json(payload.model_dump_json()) == payload


def test_input_payload_roundtrip() -> None:
    payload = InputPayload(control=ControlType.ENCODER, gesture=GestureType.ROTATE, delta=-3)
    assert InputPayload.model_validate_json(payload.model_dump_json()) == payload


def test_mode_payload_roundtrip() -> None:
    payload = ModePayload(mode=AppMode.POMODORO)
    assert ModePayload.model_validate_json(payload.model_dump_json()) == payload


def test_app_state_payload_roundtrip() -> None:
    payload = AppStatePayload(
        profile="Work",
        app_name="VS Code",
        process_name="code.exe",
        green_hint="Save",
        red_hint="Term",
        encoder_hint="Vol",
    )
    assert AppStatePayload.model_validate_json(payload.model_dump_json()) == payload


def test_feedback_payload_roundtrip() -> None:
    payload = FeedbackPayload(text="Vol 70%", ok=True, duration_ms=900)
    assert FeedbackPayload.model_validate_json(payload.model_dump_json()) == payload
