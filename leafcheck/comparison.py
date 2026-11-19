"""Find comparable leaf photos and remember user-confirmed examples locally."""

from concurrent.futures import ThreadPoolExecutor
from contextlib import closing
from dataclasses import dataclass
from hashlib import sha256
from io import BytesIO
from pathlib import Path
from sqlite3 import connect
from urllib.parse import quote
from urllib.request import urlopen

import numpy as np
from PIL import Image

from leafcheck.decision import should_abstain
from leafcheck.images import read_image

MANIFEST = Path(__file__).with_name("reference_examples.tsv")
ONLINE_MANIFEST = Path(__file__).with_name("online_training_examples.tsv")
ONLINE_BATCH_SIZE = 152
REVISION = "7f7ecc7e1eaca78107e3affe7cb5abd9427e139a"
REPOSITORY = "spMohanty/PlantVillage-Dataset"
SOURCE = f"https://raw.githubusercontent.com/{REPOSITORY}/{REVISION}/raw/color"


def reference_matches(photo, refs, predictions):
    vector = np.frombuffer(photo.features, dtype="<f4")
    matches = []
    for label, score in predictions:
        candidates = [row for row in refs if row[1] == label]

        def distance(row):
            if len(row[2]) != len(photo.features):
                return float("inf")
            return -float(np.frombuffer(row[2], dtype="<f4") @ vector)

        source, _, _, thumbnail = min(candidates, key=distance)
        matches.append(Match(label, thumbnail, source, score))
    return matches


@dataclass(frozen=True)
class Photo:
    key: str
    features: bytes
    thumbnail: bytes


@dataclass(frozen=True)
class Match:
    label: str
    thumbnail: bytes
    source: str
    score: float


@dataclass(frozen=True)
class Comparison:
    photo: Photo
    guess: str | None
    matches: list[Match]
    confirmed: str | None
    notice: str
    box: tuple[float, float, float, float] | None = None
    abstained: bool = False


@dataclass(frozen=True)
class TrainingResult:
    downloaded: int
    examples: int
    complete: bool
    trained: bool


def describe(photo):
    picture = photo.resize((96, 96), Image.Resampling.BILINEAR)
    hsv = np.asarray(picture.convert("HSV"))
    mask = hsv[:, :, 1] >= 45
    if mask.sum() < 350:
        mask[:] = True

    def histogram(values, bins, weights=None):
        counts = np.bincount(values.flatten(), weights=None if weights is None else weights.flatten(), minlength=bins)
        return np.sqrt(counts / max(counts.sum(), 1))

    pixels = hsv[mask]
    color = np.concatenate([
        histogram(pixels[:, 0] // 16, 16),
        histogram(pixels[:, 1] // 32, 8),
        histogram(pixels[:, 2] // 32, 8),
    ])
    gray = np.asarray(picture.convert("L"), dtype=np.float32)
    dy, dx = np.gradient(gray)
    magnitude = np.hypot(dy, dx) * mask
    direction = np.minimum(((np.arctan2(dy, dx) + np.pi) % np.pi * (8 / np.pi)).astype(int), 7)
    patches, texture = [], []
    shape = mask.reshape(8, 12, 8, 12).mean(axis=(1, 3)).flatten()
    for row in range(0, 96, 24):
        for column in range(0, 96, 24):
            area = np.s_[row:row + 24, column:column + 24]
            texture.append(histogram(direction[area], 8, magnitude[area]))
            patch = hsv[area][mask[area]]
            patches.append(histogram(patch[:, 0] // 32, 8))
    relative = np.concatenate((
        color * .90, np.concatenate(patches) * .35,
        np.concatenate(texture) * .26, shape * .4,
    )).astype("<f4")
    relative /= max(np.linalg.norm(relative), 1e-6)
    preview = photo.copy()
    preview.thumbnail((190, 140), Image.Resampling.LANCZOS)
    with BytesIO() as stream:
        preview.save(stream, format="JPEG", quality=83)
        thumbnail = stream.getvalue()
    identity = sha256()
    identity.update(f"{photo.width}x{photo.height}:".encode())
    identity.update(photo.tobytes())
    return Photo(identity.hexdigest(), relative.tobytes(), thumbnail)


def manifest(path=None):
    return [line.split("\t") for line in (path or MANIFEST).read_text(encoding="utf-8").splitlines()]


def reference_url(entry):
    label, filename, _ = entry
    return f"{SOURCE}/{quote(label, safe='')}/{quote(filename, safe='')}"


def fetch(entry):
    label, _, checksum = entry
    url = reference_url(entry)
    with urlopen(url, timeout=6) as response:
        content = response.read(1_000_001)
    if len(content) > 1_000_000 or sha256(content).hexdigest() != checksum:
        raise ValueError("Public photo did not match its source checksum.")
    features = describe(read_image(BytesIO(content)))
    return url, label, features.features, features.thumbnail


def try_reference(entry):
    try:
        return fetch(entry)
    except (OSError, ValueError):
        return None


class Library:
    def __init__(self, path):
        self.path = Path(path)
        self.path.parent.mkdir(parents=True, exist_ok=True)
        with closing(connect(self.path)) as db:
            db.executescript("""
                CREATE TABLE IF NOT EXISTS examples (
                    source TEXT PRIMARY KEY, label TEXT NOT NULL,
                    features BLOB NOT NULL, thumbnail BLOB NOT NULL
                );
                CREATE TABLE IF NOT EXISTS feedback (
                    key TEXT PRIMARY KEY, label TEXT NOT NULL, guess TEXT,
                    features BLOB NOT NULL, thumbnail BLOB NOT NULL
                );
            """)

    def summary(self):
        with closing(connect(self.path)) as db:
            count, measured, correct = db.execute(
                "SELECT COUNT(*), COUNT(guess), COALESCE(SUM(guess = label), 0) FROM feedback"
            ).fetchone()
            public = db.execute("SELECT COUNT(*) FROM examples").fetchone()[0]
        return public, count, measured, correct

    def labels(self):
        with closing(connect(self.path)) as db:
            labels = {row[0] for row in db.execute("SELECT DISTINCT label FROM feedback")}
        return sorted(labels | {entry[0] for entry in manifest()})

    def remember(self, photo, label, guess):
        with closing(connect(self.path)) as db, db:
            db.execute(
                """INSERT INTO feedback VALUES (?, ?, ?, ?, ?)
                   ON CONFLICT(key) DO UPDATE SET label=excluded.label""",
                (photo.key, label, guess, photo.features, photo.thumbnail),
            )

    def fetch_examples(self, progress, cancelled, *, online=False):
        with closing(connect(self.path)) as db:
            known = {row[0] for row in db.execute("SELECT source FROM examples")}
        pending = [entry for entry in manifest() if reference_url(entry) not in known]
        if online:
            extra = manifest(ONLINE_MANIFEST)
            for start in range(0, len(extra), ONLINE_BATCH_SIZE):
                batch = [entry for entry in extra[start:start + ONLINE_BATCH_SIZE] if reference_url(entry) not in known]
                if batch:
                    pending.extend(batch)
                    break
        if not pending:
            return 0, True
        progress(0, len(pending))
        all_ok = True
        downloaded = 0
        with closing(connect(self.path)) as db, ThreadPoolExecutor(max_workers=16) as pool:
            insert = "INSERT OR IGNORE INTO examples VALUES (?, ?, ?, ?)"
            for start in range(0, len(pending), 16):
                if cancelled():
                    return downloaded, False
                batch = pending[start:start + 16]
                results = [result for result in pool.map(try_reference, batch) if result]
                all_ok = all_ok and len(results) == len(batch)
                with db:
                    downloaded += db.executemany(insert, results).rowcount
                progress(start + len(batch), len(pending))
                if not results:
                    break
        return downloaded, all_ok

    def fit(self, settings, training, cancelled, *, force=False):
        refs = []
        with closing(connect(self.path)) as db:
            if settings.use_feedback:
                refs.extend(db.execute(
                    "SELECT '', label, features, thumbnail FROM feedback ORDER BY key",
                ))
            if settings.use_public:
                refs.extend(db.execute("SELECT source, label, features, thumbnail FROM examples ORDER BY source"))
        if len({row[1] for row in refs}) < 2 or cancelled():
            return None, [], []

        if settings.use_public:
            batches = {reference_url(entry): index // ONLINE_BATCH_SIZE + 1
                       for index, entry in enumerate(manifest(ONLINE_MANIFEST))}
            # Prefer recent public batches within each class after confirmed local examples.
            refs.sort(key=lambda row: batches.get(row[0], 0) if row[0] else float("inf"), reverse=True)

        from leafcheck.desktop_model import load_or_train, select_examples

        examples = select_examples(refs, settings.example_limit)
        model, labels = load_or_train(self.path.with_name("image-cnn-v1.pt"), examples, settings,
                                     training, cancelled, force=force)
        return model, labels, examples

    def train_online(self, settings, fetching, training, cancelled):
        downloaded, complete = self.fetch_examples(fetching, cancelled, online=True)
        model, _, examples = self.fit(settings, training, cancelled, force=True)
        return TrainingResult(downloaded, len(examples), complete, model is not None)

    def compare(self, image, settings, fetching, training, cancelled):
        photo = describe(image)
        notice = ""
        with closing(connect(self.path)) as db:
            confirmed = db.execute("SELECT label FROM feedback WHERE key=?", (photo.key,)).fetchone()
        if confirmed:
            return Comparison(photo, None, [], confirmed[0], "저장된 정답을 불러왔습니다.")
        if settings.use_public:
            _, complete = self.fetch_examples(fetching, cancelled)
            if not complete:
                notice = "공개 사진을 모두 받지 못했습니다. 받은 자료를 사용합니다."
        model, labels, examples = self.fit(settings, training, cancelled)
        if model is None:
            return Comparison(photo, None, [], None, notice)

        from leafcheck.desktop_model import prediction_with_box

        predictions, box = prediction_with_box(model, labels, image)
        if should_abstain(predictions[0][1]):
            return Comparison(photo, None, [], None, notice, abstained=True)
        matches = reference_matches(photo, examples, predictions)
        return Comparison(photo, matches[0].label, matches, None, notice, box)
