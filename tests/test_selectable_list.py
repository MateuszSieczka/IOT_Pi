from pi_device.ui.selectable_list import SelectableList


def _list(*items: str) -> SelectableList[str]:
    selectable: SelectableList[str] = SelectableList(key=lambda item: item)
    selectable.replace_items(items)
    return selectable


def test_move_stops_at_both_ends() -> None:
    items = _list("a", "b", "c")
    items.move(-1)
    assert items.selected == "a"
    items.move(10)
    assert (items.selected, items.selected_index) == ("c", 2)


def test_empty_list_has_no_selection() -> None:
    items = _list()
    items.move(1)
    assert (items.is_empty, items.selected_index, items.items) == (True, 0, ())

    items.replace_items(("a",))
    assert (items.is_empty, items.selected) == (False, "a")


def test_selection_follows_item_or_stays_in_range() -> None:
    items = _list("a", "b", "c")
    items.move(2)
    items.replace_items(("c", "a", "b"))
    assert items.selected == "c"

    items.move(2)
    items.replace_items(("x", "y"))
    assert items.selected == "y"
