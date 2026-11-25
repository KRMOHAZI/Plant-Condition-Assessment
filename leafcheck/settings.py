"""Per-user options for the reference-trained LeafCheck classifier."""

import json
from dataclasses import asdict, dataclass
from pathlib import Path
from tempfile import NamedTemporaryFile

from leafcheck.devices import DEVICE_LABELS

DESKTOP_DEVICE_LABELS = {"cpu": DEVICE_LABELS["cpu"], "directml": "GPU (DirectML)", "cuda": DEVICE_LABELS["cuda"]}
EXAMPLE_LIMITS = (256, 512, 1024, 2304, 3072)
DEFAULT_EXAMPLE_LIMIT = 2304
EPOCHS = (12, 24, 36)
WEIGHT_DECAY = {"balanced": .0005, "conservative": .01}


@dataclass(frozen=True)
class AnalysisSettings:
    use_public: bool = True
    use_feedback: bool = True
    example_limit: int = DEFAULT_EXAMPLE_LIMIT
    preset: str = "balanced"
    epochs: int = 24
    device: str = "cpu"

    @property
    def weight_decay(self):
        return WEIGHT_DECAY[self.preset]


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
    epochs = saved.get("epochs")
    preset = saved.get("preset")
    device = saved.get("device")
    public = public if type(public) is bool else defaults.use_public
    feedback = feedback if type(feedback) is bool else defaults.use_feedback
    if not (public or feedback):
        public, feedback = defaults.use_public, defaults.use_feedback
    return AnalysisSettings(
        use_public=public,
        use_feedback=feedback,
        example_limit=count if type(count) is int and count in EXAMPLE_LIMITS else defaults.example_limit,
        preset=preset if isinstance(preset, str) and preset in WEIGHT_DECAY else defaults.preset,
        epochs=epochs if type(epochs) is int and epochs in EPOCHS else defaults.epochs,
        device=device if isinstance(device, str) and device in DESKTOP_DEVICE_LABELS else defaults.device,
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
