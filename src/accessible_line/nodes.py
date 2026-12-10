"""A tiny UI-tree abstraction so LINE logic is testable without LINE.

`UiaNode` wraps a live uiautomation Control (worker thread only).
`DictNode` is built from plain dicts (synthetic test fixtures, JSON dumps).
"""

from __future__ import annotations

from collections.abc import Iterator
from dataclasses import dataclass, field
from typing import Any, Protocol

from .errors import LineError


class Node(Protocol):
    @property
    def control_type(self) -> str: ...  # e.g. "Button", "List", "Text", "Edit", "Window"

    @property
    def class_name(self) -> str: ...

    @property
    def name(self) -> str: ...

    def children(self) -> list[Node]: ...

    def invoke(self) -> bool: ...

    def value(self) -> str: ...  # ValuePattern.Value; raises ui_not_recognized without it

    def rect(self) -> tuple[int, int, int, int]: ...  # screen (left, top, right, bottom)


class UiaNode:
    """Lazy wrapper around uiautomation.Control. Reads only what is asked for."""

    def __init__(self, control: Any) -> None:
        self._c = control

    @property
    def control_type(self) -> str:
        return self._c.ControlTypeName.removesuffix("Control")

    @property
    def class_name(self) -> str:
        return self._c.ClassName or ""

    @property
    def name(self) -> str:
        return self._c.Name or ""

    def children(self) -> list[Node]:
        return [UiaNode(c) for c in self._c.GetChildren()]

    def invoke(self) -> bool:
        pattern = self._c.GetInvokePattern()
        return bool(pattern and pattern.Invoke(waitTime=0))

    def value(self) -> str:
        pattern = self._c.GetValuePattern()
        if not pattern:
            raise LineError("ui_not_recognized")
        return pattern.Value or ""

    def rect(self) -> tuple[int, int, int, int]:
        r = self._c.BoundingRectangle
        return (r.left, r.top, r.right, r.bottom)

    def patterns(self) -> list[str]:
        import uiautomation as auto

        names = []
        for pid, pname in auto.PatternIdNames.items():
            try:
                if self._c.GetPattern(pid):
                    names.append(pname.removesuffix("Pattern"))
            except Exception:  # noqa: BLE001,S112 - unsupported pattern probe
                continue
        return names


@dataclass
class DictNode:
    control_type: str
    class_name: str = ""
    name: str = ""
    kids: list[DictNode] = field(default_factory=list)
    invoked: int = 0
    on_invoke: Any = None  # optional callback for tests (e.g. switch the open chat)
    text: str | None = None  # ValuePattern value; None = no ValuePattern
    bounds: tuple[int, int, int, int] = (0, 0, 0, 0)

    def children(self) -> list[Node]:
        return list(self.kids)

    def value(self) -> str:
        if self.text is None:
            raise LineError("ui_not_recognized")
        return self.text

    def rect(self) -> tuple[int, int, int, int]:
        return self.bounds

    def invoke(self) -> bool:
        self.invoked += 1
        if self.on_invoke:
            self.on_invoke()
        return True


def walk(node: Node, max_depth: int = 30, depth: int = 0) -> Iterator[tuple[Node, int]]:
    """Pre-order walk yielding (node, depth)."""
    yield node, depth
    if depth >= max_depth:
        return
    for child in node.children():
        yield from walk(child, max_depth, depth + 1)


def find_first(
    node: Node,
    *,
    class_name: str | None = None,
    control_type: str | None = None,
    max_depth: int = 30,
) -> Node | None:
    for n, d in walk(node, max_depth):
        if d == 0:
            continue
        if class_name is not None and n.class_name != class_name:
            continue
        if control_type is not None and n.control_type != control_type:
            continue
        return n
    return None
