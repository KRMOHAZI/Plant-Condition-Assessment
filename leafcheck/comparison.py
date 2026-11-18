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

from leafcheck.images import read_image

MANIFEST = Path(__file__).with_name("reference_examples.tsv")
REVISION = "7f7ecc7e1eaca78107e3affe7cb5abd9427e139a"
REPOSITORY = "spMohanty/PlantVillage-Dataset"
SOURCE = f"https://raw.githubusercontent.com/{REPOSITORY}/{REVISION}/raw/color"


def rank_labels(photo, refs, *, example_limit=1024, regularization=.01):
    valid = [row for row in refs if len(row[2]) == len(photo.features)]
    if not valid:
        return []
    vector = np.frombuffer(photo.features, dtype="<f4")
    examples = np.stack([np.frombuffer(row[2], dtype="<f4") for row in valid])
    distances = np.maximum(2 - 2 * (examples @ vector), 0)
    nearest = np.argsort(distances, kind="stable")

    # Fit a regularized classifier from the examples available for this photo.
    # Limit the solve for large personal libraries without limiting storage.
    nearest = nearest[:example_limit]
    examples = examples[nearest]
    distances = distances[nearest]
    selected = [valid[i] for i in nearest]
    example_labels = np.array([row[1] for row in selected])
    labels = np.unique(example_labels)
    kernel = np.exp(-2 * np.maximum(2 - 2 * (examples @ examples.T), 0))
    kernel.flat[::len(examples) + 1] += regularization
    targets = (example_labels[:, None] == labels).astype("<f4")
    weights = np.linalg.solve(kernel, targets)
    scores = np.exp(-2 * distances) @ weights

    matches = []
    for index in np.argsort(-scores, kind="stable")[:3]:
        label = labels[index]
        best = int(np.flatnonzero(example_labels == label)[0])
        source, _, _, thumbnail = selected[best]
        similarity = float(max(0, 1 - np.sqrt(distances[best] / 2)))
        matches.append(Match(str(label), thumbnail, source, similarity))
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
    similarity: float


@dataclass(frozen=True)
class Comparison:
    photo: Photo
    guess: str | None
    matches: list[Match]
    confirmed: str | None
    notice: str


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


def manifest():
    return [line.split("\t") for line in MANIFEST.read_text(encoding="utf-8").splitlines()]


def fetch(entry):
    label, filename, checksum = entry
    url = f"{SOURCE}/{quote(label, safe='')}/{quote(filename, safe='')}"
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

    def fetch_examples(self, progress, cancelled):
        entries = manifest()
        with closing(connect(self.path)) as db:
            known = {row[0] for row in db.execute("SELECT source FROM examples")}
        pending = [
            entry for entry in entries
            if f"{SOURCE}/{quote(entry[0], safe='')}/{quote(entry[1], safe='')}" not in known
        ]
        if not pending:
            return True
        progress(0, len(pending))
        first = try_reference(pending[0])
        if first is None:
            return False
        all_ok = True
        with closing(connect(self.path)) as db, db:
            insert = "INSERT OR IGNORE INTO examples VALUES (?, ?, ?, ?)"
            db.execute(insert, first)
            progress(1, len(pending))
            with ThreadPoolExecutor(max_workers=16) as pool:
                for start in range(1, len(pending), 16):
                    if cancelled():
                        return False
                    batch = pending[start:start + 16]
                    results = list(pool.map(try_reference, batch))
                    if not any(results):
                        return False
                    all_ok = all_ok and all(results)
                    db.executemany(insert, (result for result in results if result))
                    progress(start + len(batch), len(pending))
        return all_ok

    def compare(self, image, use_public, progress, cancelled=lambda: False, *,
                use_feedback=True, example_limit=1024, regularization=.01):
        photo = describe(image)
        notice = ""
        if use_public and not self.fetch_examples(progress, cancelled):
            notice = "공개 사진을 모두 받지 못했습니다. 저장된 자료로 비교할 수 있습니다."
        with closing(connect(self.path)) as db:
            confirmed = db.execute("SELECT label FROM feedback WHERE key=?", (photo.key,)).fetchone()
            refs = db.execute("SELECT source, label, features, thumbnail FROM examples").fetchall() if use_public else []
            if use_feedback:
                refs.extend(db.execute(
                    "SELECT '', label, features, thumbnail FROM feedback WHERE key <> ?", (photo.key,),
                ))
        matches = rank_labels(photo, refs, example_limit=example_limit, regularization=regularization)
        return Comparison(photo, matches[0].label if matches else None, matches,
                          confirmed[0] if confirmed else None, notice)
