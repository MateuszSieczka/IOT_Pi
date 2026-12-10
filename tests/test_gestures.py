from pi_device.gestures import ButtonStateMachine, EncoderAggregator, QuadratureDecoder
from pi_device.input_events import ButtonEvent, EncoderEvent
from shared.protocol import ButtonControl, ButtonGesture


def test_button_short_press() -> None:
    sm = ButtonStateMachine(ButtonControl.GREEN, long_press_s=0.6, double_click_s=0.25)
    assert sm.on_edge(True, 1.0) == []
    assert sm.on_edge(False, 1.1) == []
    assert sm.tick(1.30) == []
    assert sm.tick(1.36) == [ButtonEvent(ButtonControl.GREEN, ButtonGesture.SHORT)]


def test_button_double_press() -> None:
    sm = ButtonStateMachine(ButtonControl.GREEN, long_press_s=0.6, double_click_s=0.25)
    assert sm.on_edge(True, 1.0) == []
    assert sm.on_edge(False, 1.05) == []
    assert sm.on_edge(True, 1.15) == []
    assert sm.on_edge(False, 1.20) == [ButtonEvent(ButtonControl.GREEN, ButtonGesture.DOUBLE)]
    assert sm.tick(2.0) == []


def test_button_long_press_fires_while_held() -> None:
    sm = ButtonStateMachine(ButtonControl.RED, long_press_s=0.6, double_click_s=0.25)
    assert sm.on_edge(True, 1.0) == []
    assert sm.tick(1.5) == []
    assert sm.tick(1.65) == [ButtonEvent(ButtonControl.RED, ButtonGesture.LONG)]
    assert sm.on_edge(False, 1.8) == []
    assert sm.tick(2.5) == []


def test_quadrature_decoder_cw_and_ccw() -> None:
    dec = QuadratureDecoder(initial_a=0, initial_b=0, steps_per_detent=4)
    # Full CW Gray sequence: 00 -> 10 -> 11 -> 01 -> 00
    cw_seq = [(1, 0), (1, 1), (0, 1), (0, 0)]
    results = [dec.update(a, b) for a, b in cw_seq]
    assert results == [0, 0, 0, 1]

    # Full CCW Gray sequence: 00 -> 01 -> 11 -> 10 -> 00
    ccw_seq = [(0, 1), (1, 1), (1, 0), (0, 0)]
    results = [dec.update(a, b) for a, b in ccw_seq]
    assert results == [0, 0, 0, -1]


def test_encoder_aggregator_batches_pulses() -> None:
    agg = EncoderAggregator(window_s=0.05)
    agg.add(1, 1.00)
    agg.add(1, 1.02)
    agg.add(1, 1.04)
    assert agg.poll(1.04) is None
    assert agg.poll(1.06) == EncoderEvent(delta=3)
    assert agg.poll(1.20) is None
