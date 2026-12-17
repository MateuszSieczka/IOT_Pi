"""Contract between elements, which only describe the screen, and painters, which draw them."""

from abc import ABC, abstractmethod
from collections.abc import Iterable
from typing import Any, Final, Generic, Self, TypeAlias, TypeVar

from PIL.ImageDraw import ImageDraw

Rect: TypeAlias = tuple[int, int, int, int]

# Free space that containers leave between their content and the edges of the screen.
MARGIN_X: Final[int] = 3

ElementT_contra = TypeVar("ElementT_contra", contravariant=True)


class ElementPainter(ABC, Generic[ElementT_contra]):
    """Draws one kind of element and keeps its animation state between frames."""

    @abstractmethod
    def paint(
        self, draw: ImageDraw, box: Rect, element: ElementT_contra, now: float
    ) -> float | None:
        """Draw the element; return when the next frame is due, or None if it stays still."""


class Element(ABC):
    """Description of a part of the screen: plain data without positions or animation state."""

    __slots__ = ()

    @property
    def height(self) -> int | None:
        """Return the height the element needs, or None if it takes the free space."""
        return None

    @abstractmethod
    def create_painter(self) -> ElementPainter[Self]:
        """Return a new painter for elements of this kind."""


class ScreenArea:
    """Place on the screen that shows one element at a time.

    It keeps the painter, and so the animation, for as long as the kind of element stays the same.
    """

    def __init__(self) -> None:
        self._kind: type[Element] | None = None
        self._painter: ElementPainter[Any] | None = None

    def paint(self, draw: ImageDraw, box: Rect, element: Element, now: float) -> float | None:
        if self._painter is None or type(element) is not self._kind:
            self._kind = type(element)
            self._painter = element.create_painter()
        return self._painter.paint(draw, box, element, now)


def earliest(frames: Iterable[float | None]) -> float | None:
    """Return the time of the first frame that is due, or None if nothing moves."""
    return min((due for due in frames if due is not None), default=None)
