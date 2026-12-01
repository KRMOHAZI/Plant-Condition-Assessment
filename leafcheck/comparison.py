"""Find comparable leaf photos and remember user-confirmed examples locally."""

from concurrent.futures import ThreadPoolExecutor
from contextlib import closing
from dataclasses import dataclass
from functools import lru_cache
from hashlib import sha256
from io import BytesIO
from pathlib import Path
from sqlite3 import connect
from urllib.parse import quote
from urllib.request import urlopen

import numpy as np
from PIL import Image

from leafcheck.devices import DeviceUnavailableError
from leafcheck.diseases import DESKTOP_PLANTS, desktop_label, label_parts
from leafcheck.images import read_image

MANIFEST = Path(__file__).with_name("reference_examples.tsv")
ONLINE_MANIFEST = Path(__file__).with_name("online_training_examples.tsv")
EVALUATION_MANIFEST = Path(__file__).with_name("desktop_evaluation.tsv")
ONLINE_ROUND_SIZE = 48
ONLINE_DOWNLOAD_LIMIT = 480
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
    plant: str | None = None
    plant_score: float | None = None
    states_available: bool = True
    trained_plants: tuple[str, ...] = ()


@dataclass(frozen=True)
class TrainingResult:
    downloaded: int
    examples: int
    complete: bool
    trained: bool
    compared: bool = False
    evaluation: tuple[dict | None, dict] | None = None


@dataclass(frozen=True)
class DownloadStatus:
    saved: int
    total: int
    next_count: int


def photo_key(photo):
    identity = sha256()
    identity.update(f"{photo.width}x{photo.height}:".encode())
    identity.update(photo.tobytes())
    return identity.hexdigest()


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
    return Photo(photo_key(photo), relative.tobytes(), thumbnail)


def manifest(path=None):
    return [line.split("\t") for line in (path or MANIFEST).read_text(encoding="utf-8").splitlines()]


def reference_url(entry):
    label, filename, _ = entry
    return encoded_reference_url(SOURCE, label, filename)


@lru_cache(maxsize=4096)
def encoded_reference_url(source, label, filename):
    return f"{source}/{quote(label, safe='')}/{quote(filename, safe='')}"


def file_stamp(path):
    try:
        stat = path.stat()
    except FileNotFoundError:
        return None
    return stat.st_dev, stat.st_ino, stat.st_size, stat.st_mtime_ns, stat.st_ctime_ns


def pending_downloads(known):
    base = manifest()
    extra = manifest(ONLINE_MANIFEST)
    missing_base = [entry for entry in base if reference_url(entry) not in known]
    missing_extra = [entry for entry in extra if reference_url(entry) not in known]
    total = len(base) + len(extra)
    status = DownloadStatus(total - len(missing_base) - len(missing_extra), total,
                            len(missing_base) + min(len(missing_extra), ONLINE_DOWNLOAD_LIMIT))
    return status, missing_base, missing_extra


def download_status(database):
    known = set()
    if database.is_file():
        with closing(connect(f"{database.resolve().as_uri()}?mode=ro", uri=True, timeout=.25)) as db:
            known = {source for (source,) in db.execute("SELECT source FROM examples")}
    return pending_downloads(known)[0]


def fetch_content(entry):
    _, _, checksum = entry
    url = reference_url(entry)
    with urlopen(url, timeout=6) as response:
        content = response.read(1_000_001)
    if len(content) > 1_000_000 or sha256(content).hexdigest() != checksum:
        raise ValueError("Public photo did not match its source checksum.")
    return content


def fetch(entry):
    content = fetch_content(entry)
    features = describe(read_image(BytesIO(content)))
    return reference_url(entry), entry[0], features.features, features.thumbnail


def try_reference(entry):
    try:
        return fetch(entry)
    except (OSError, ValueError):
        return None


def try_evaluation_photo(entry):
    try:
        return fetch_content(entry)
    except (OSError, ValueError):
        return None


class Library:
    def __init__(self, path):
        self.path = Path(path)
        self.wal = self.path.with_name(f"{self.path.name}-wal")
        self.fitted_model = None
        self.directml_session = None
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
                CREATE TABLE IF NOT EXISTS evaluation (
                    digest TEXT PRIMARY KEY, content BLOB NOT NULL
                );
            """)

    def summary(self):
        with closing(connect(self.path)) as db:
            known = {source for (source,) in db.execute("SELECT source FROM examples")}
            public = pending_downloads(known)[0].saved
            count = measured = correct = 0
            for label, guess in db.execute("SELECT label, guess FROM feedback"):
                label = desktop_label(label)
                if label:
                    count += 1
                    guess = desktop_label(guess)
                    if guess:
                        measured += 1
                        correct += label == guess
        return public, count, measured, correct

    def labels(self):
        with closing(connect(self.path)) as db:
            labels = {row[0] for row in db.execute("SELECT DISTINCT label FROM feedback")}
        return sorted({label for item in labels if (label := desktop_label(item))}
                      | {entry[0] for entry in manifest()})

    def remember(self, photo, label, guess):
        label = desktop_label(label)
        if label is None:
            raise ValueError("Only the six supported desktop plants can be saved.")
        with closing(connect(self.path)) as db, db:
            db.execute(
                """INSERT INTO feedback VALUES (?, ?, ?, ?, ?)
                   ON CONFLICT(key) DO UPDATE SET label=excluded.label""",
                (photo.key, label, desktop_label(guess), photo.features, photo.thumbnail),
            )
        self.fitted_model = None

    def fetch_examples(self, progress, cancelled, *, online=False, saving=None):
        with closing(connect(self.path)) as db:
            known = {row[0] for row in db.execute("SELECT source FROM examples")}
        status, pending, extra = pending_downloads(known)
        if online:
            pending.extend(extra[:ONLINE_DOWNLOAD_LIMIT])
        if saving:
            saving(status.saved, status.total, 0)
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
                    saved = db.executemany(insert, results).rowcount
                if saved:
                    self.fitted_model = None
                downloaded += saved
                progress(start + len(batch), len(pending))
                if saving:
                    saving(status.saved + downloaded, status.total, downloaded)
                if not results:
                    break
        return downloaded, all_ok

    @property
    def checkpoint(self):
        return self.path.with_name("image-cnn-v1.pt")

    def restore_model(self, settings):
        from leafcheck.desktop_model import restore_previous

        restored = restore_previous(self.checkpoint, settings)
        if restored:
            self.fitted_model = None
            self.directml_session = None
        return restored

    def evaluation_photos(self, cancelled):
        entries = manifest(EVALUATION_MANIFEST)
        with closing(connect(self.path)) as db:
            cached = {digest: content for digest, content in db.execute("SELECT digest, content FROM evaluation")
                      if sha256(content).hexdigest() == digest}
            confirmed = {key for (key,) in db.execute("SELECT key FROM feedback")}
        missing = [entry for entry in entries if entry[2] not in cached]
        with closing(connect(self.path)) as db, ThreadPoolExecutor(max_workers=12) as pool:
            for start in range(0, len(missing), 12):
                if cancelled():
                    return []
                batch = missing[start:start + 12]
                downloaded = [(entry[2], content) for entry, content
                              in zip(batch, pool.map(try_evaluation_photo, batch)) if content is not None]
                with db:
                    db.executemany("INSERT OR REPLACE INTO evaluation VALUES (?, ?)", downloaded)
                cached.update(downloaded)
        if any(digest not in cached for _, _, digest in entries):
            return []
        photos = [(label, read_image(BytesIO(cached[digest]))) for label, _, digest in entries]
        return [(label, image) for label, image in photos if photo_key(image) not in confirmed]

    def training_examples(self, settings):
        refs = []
        with closing(connect(self.path)) as db:
            if settings.use_feedback:
                refs.extend(db.execute(
                    "SELECT '', label, features, thumbnail FROM feedback ORDER BY key",
                ))
            if settings.use_public:
                refs.extend(db.execute("SELECT source, label, features, thumbnail FROM examples ORDER BY source"))
        if settings.use_public:
            batches = {reference_url(entry): 0 for entry in manifest()}
            batches.update((reference_url(entry), index // ONLINE_ROUND_SIZE + 1)
                           for index, entry in enumerate(manifest(ONLINE_MANIFEST)))
            refs = [row for row in refs if not row[0] or row[0] in batches]
            # Prefer recent public batches within each class after confirmed local examples.
            refs.sort(key=lambda row: batches[row[0]] if row[0] else float("inf"), reverse=True)
        return [(source, label, features, thumbnail) for source, raw, features, thumbnail in refs
                if (label := desktop_label(raw))]

    def fit_revision(self, settings):
        return (settings, file_stamp(self.path), file_stamp(self.wal), file_stamp(self.checkpoint),
                file_stamp(ONLINE_MANIFEST) if settings.use_public else None)

    def fit(self, settings, training, cancelled, *, force=False, review=None):
        if cancelled():
            return None, [], []
        revision = self.fit_revision(settings)
        if not force and self.fitted_model is not None and self.fitted_model[0] == revision:
            return self.fitted_model[1]
        self.fitted_model = None
        refs = self.training_examples(settings)
        if len({row[1] for row in refs}) < 2 or cancelled():
            return None, [], []
        from leafcheck.desktop_model import load_or_train, select_examples

        examples = select_examples(refs, settings.example_limit)
        model, labels = load_or_train(self.checkpoint, examples, settings,
                                     training, cancelled, force=force, review=review)
        result = model, labels, examples
        # Only cache an existing checkpoint read against an unchanged library.
        if not force and model is not None and self.fit_revision(settings) == revision:
            self.fitted_model = revision, result
        return result

    def train_online(self, settings, fetching, training, cancelled, *, evaluating=None, saving=None):
        from leafcheck.desktop_model import validation_counts

        compared, evaluation = False, None

        def review(before, before_labels, after, after_labels):
            nonlocal compared, evaluation
            compared = before is not None
            if evaluating:
                evaluating()
            photos = self.evaluation_photos(cancelled)
            if photos and not cancelled():
                labels = sorted(set(before_labels) | set(after_labels) | {label for label, _ in photos})
                before_counts = (validation_counts(before, before_labels, photos, cancelled, evaluation_labels=labels)
                                 if before is not None else None)
                after_counts = validation_counts(after, after_labels, photos, cancelled, evaluation_labels=labels)
                if not cancelled():
                    evaluation = before_counts, after_counts

        downloaded, complete = self.fetch_examples(fetching, cancelled, online=True, saving=saving)
        model, _, examples = self.fit(settings, training, cancelled, force=True, review=review)
        return TrainingResult(downloaded, len(examples), complete, model is not None, compared, evaluation)

    def compare(self, image, settings, fetching, training, cancelled, *, saving=None, selected_plant=None):
        photo = describe(image)
        notice = ""
        with closing(connect(self.path)) as db:
            confirmed = db.execute("SELECT label FROM feedback WHERE key=?", (photo.key,)).fetchone()
        if confirmed:
            label = desktop_label(confirmed[0])
            if label:
                return Comparison(photo, None, [], label, "저장된 정답을 불러왔습니다.")
            return Comparison(photo, None, [], None, "이 사진에 저장된 식물은 현재 지원 범위에 없습니다.",
                              abstained=True)
        adapter = None
        if settings.device == "directml":
            from leafcheck.windows_directml import DIRECTML_UNAVAILABLE, preferred_adapter

            adapter = preferred_adapter()
            if adapter is None:
                raise DeviceUnavailableError(DIRECTML_UNAVAILABLE)
        if settings.use_public:
            _, complete = self.fetch_examples(fetching, cancelled, saving=saving)
            if not complete:
                notice = "공개 사진을 모두 받지 못했습니다. 받은 자료를 사용합니다."
        model, labels, examples = self.fit(settings, training, cancelled)
        if model is None:
            return Comparison(photo, None, [], None, notice)

        from leafcheck.desktop_model import prediction_with_box

        if adapter is None:
            leaf, box = prediction_with_box(model, labels, image, selected_plant=selected_plant)
        else:
            from leafcheck.windows_directml import DirectMLPredictor

            key = (file_stamp(self.checkpoint), adapter.index)
            if self.directml_session is None or self.directml_session[0] != key:
                self.directml_session = (key, DirectMLPredictor(model, adapter))
            leaf, box = self.directml_session[1].predict(model, labels, image, selected_plant=selected_plant)
        guess = leaf.guess
        matches = reference_matches(photo, examples, leaf.states[:3]) if guess else []
        trained_plants = {label_parts(label)[0] for label in labels}
        return Comparison(photo, guess, matches, None, notice, box, abstained=guess is None,
                          plant=leaf.plant if leaf.plant_identified else None, plant_score=leaf.plant_score,
                          states_available=len(leaf.states) >= 2,
                          trained_plants=tuple(plant for plant in DESKTOP_PLANTS if plant in trained_plants))
