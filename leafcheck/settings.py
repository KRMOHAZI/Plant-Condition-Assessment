"""Per-user options for the reference-trained LeafCheck classifier."""

import json
from dataclasses import asdict, dataclass
from pathlib import Path
from tempfile import NamedTemporaryFile

EXAMPLE_LIMITS = (256, 512, 1024)
REGULARIZATION = {"balanced": .01, "conservative": .10}


@dataclass(frozen=True)
class AnalysisSettings:
    use_public: bool = True
    use_feedback: bool = True
    example_limit: int = 1024
    preset: str = "balanced"

    @property
    def regularization(self):
        return REGULARIZATION[self.preset]


def load_settings(path):
    defaults = AnalysisSettings()
    try:
        saved = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return defaults
    if not isinstance(saved, dict):
        return defaults
    public = saved.get("use_public")
    feedback = saved.get("use_feedback")
    count = saved.get("example_limit")
    preset = saved.get("preset")
    public = public if type(public) is bool else defaults.use_public
    feedback = feedback if type(feedback) is bool else defaults.use_feedback
    if not (public or feedback):
        public, feedback = defaults.use_public, defaults.use_feedback
    return AnalysisSettings(
        use_public=public,
        use_feedback=feedback,
        example_limit=count if type(count) is int and count in EXAMPLE_LIMITS else defaults.example_limit,
        preset=preset if isinstance(preset, str) and preset in REGULARIZATION else defaults.preset,
    )


def save_settings(path, settings):
    path.parent.mkdir(parents=True, exist_ok=True)
    temporary = None
    try:
        with NamedTemporaryFile("w", encoding="utf-8", dir=path.parent, suffix=".tmp", delete=False) as handle:
            temporary = Path(handle.name)
            json.dump(asdict(settings), handle, indent=2)
            handle.write("\n")
        temporary.replace(path)
    finally:
        if temporary is not None:
            temporary.unlink(missing_ok=True)
