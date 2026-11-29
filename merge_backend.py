"""Line-based three-way merge for normalized render-pass XML."""

from dataclasses import dataclass
from difflib import SequenceMatcher
from io import StringIO


@dataclass(frozen=True)
class _Edit:
    start: int
    end: int
    lines: list[str]


def _edits(base: list[str], version: list[str]) -> list[_Edit]:
    # Repeated XML lines remain eligible as anchors.
    matcher = SequenceMatcher(None, base, version, autojunk=False)
    return [_Edit(start, end, version[first:last])
            for tag, start, end, first, last in matcher.get_opcodes() if tag != "equal"]


def _apply(base: list[str], start: int, end: int, edits: list[_Edit]) -> str:
    parts = []
    for edit in edits:
        parts.extend(base[start:edit.start])
        parts.extend(edit.lines)
        start = edit.end
    parts.extend(base[start:end])
    return "".join(parts)


def _conflict_line_end(text: str) -> str:
    return text + "\n" if text and not text.endswith("\n") else text


def merge_text(current: str, original: str, enhanced: str, *, group_adjacent: bool = False) -> tuple[str, bool]:
    """Merge LF text and flag unresolved changes with diff3 conflict markers."""
    if current == original:
        return enhanced, False
    if enhanced == original or current == enhanced:
        return current, False

    base = StringIO(original).readlines()
    edits = sorted(
        [(edit, "current") for edit in _edits(base, StringIO(current).readlines())]
        + [(edit, "enhanced") for edit in _edits(base, StringIO(enhanced).readlines())],
        key=lambda item: (item[0].start, item[0].end),
    )
    parts = []
    has_conflicts = False
    cursor = index = 0
    while index < len(edits):
        first, side = edits[index]
        start, end = first.start, first.end
        changes: dict[str, list[_Edit]] = {"current": [], "enhanced": []}
        changes[side].append(first)
        index += 1
        while index < len(edits):
            edit, side = edits[index]
            # Line ranges exclude their end. Two insertions at the same gap
            # still compete, even though neither consumes a line.
            if edit.start > end:
                break
            if edit.start == end and not group_adjacent and not (start == end == edit.end):
                break
            changes[side].append(edit)
            end = max(end, edit.end)
            index += 1

        parts.extend(base[cursor:start])
        old = "".join(base[start:end])
        game = _apply(base, start, end, changes["current"])
        mod = _apply(base, start, end, changes["enhanced"])
        if game == old:
            parts.append(mod)
        elif mod == old or game == mod:
            parts.append(game)
        else:
            has_conflicts = True
            parts.extend((
                "<<<<<<< current\n", _conflict_line_end(game),
                "||||||| original\n", _conflict_line_end(old),
                "=======\n", _conflict_line_end(mod),
                ">>>>>>> enhanced\n",
            ))
        cursor = end

    parts.extend(base[cursor:])
    return "".join(parts), has_conflicts
