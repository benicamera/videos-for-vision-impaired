"""Static style images that every FLUX edit gets as references, and the prompt for them."""

from dataclasses import dataclass
from pathlib import Path


@dataclass(frozen=True)
class Style:
    """How an enhanced picture looks, in words and in example images of different scenes."""

    traits: str
    images: tuple[Path, ...]

    @classmethod
    def from_folder(cls, folder: Path, traits: str) -> "Style":
        return cls(traits, tuple(sorted(folder.glob("*.jpg"))))

    def prompt_for_clip(self, prompt: str) -> str:
        """Complete `prompt` for a request with the style images and the clip."""
        return self._prompt(prompt, source="video 1", first=1)

    def prompt_for_image(self, prompt: str) -> str:
        """Complete `prompt` for a request with the source image, then the style images."""
        return self._prompt(prompt, source="image 1", first=2)

    def _prompt(self, prompt: str, *, source: str, first: int) -> str:
        last = first + len(self.images) - 1
        return (
            f"Use {source} as the base and edit it. "
            f"Images {first} to {last} are style references only: apply {self.traits} to {source}. "
            "Take every person, pose, object, colour, and piece of text, the place, and the time "
            f"of day from {source}. {prompt}"
        )
