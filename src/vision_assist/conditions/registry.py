"""The conditions that the CLI offers, by name."""

from collections.abc import Mapping

from vision_assist.conditions.base import Condition
from vision_assist.conditions.cataract import Cataract

_ALL: tuple[Condition, ...] = (Cataract(),)

CONDITIONS: Mapping[str, Condition] = {condition.name: condition for condition in _ALL}
