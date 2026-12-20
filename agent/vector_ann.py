# SPDX-License-Identifier: GPL-2.0-only
"""Optional HNSW ANN adapter for normalized float32 cosine vectors.

The module has no mandatory third-party dependency. Small collections use the
existing exact SQLite path; larger collections require hnswlib and fall back to
the lexical retriever when the optional ANN backend is unavailable.
"""
from __future__ import annotations

import os
import stat
import tempfile
from pathlib import Path
from typing import Iterable, Sequence

ANN_MIN_ELEMENTS = 64
ANN_MAX_EXACT_FALLBACK_ELEMENTS = 1024
ANN_DEFAULT_M = 16
ANN_EF_CONSTRUCTION = 160


class VectorAnnError(ValueError):
    """Stable ANN adapter error."""


def available() -> bool:
    try:
        import hnswlib  # noqa: F401
        import numpy  # noqa: F401
        return True
    except ImportError:
        return False


def build_index(
    path: str | Path,
    entries: Iterable[tuple[int, Sequence[float]]],
    *,
    dimensions: int,
    count: int,
    batch_size: int = 256,
) -> None:
    """Build and atomically publish a cosine HNSW index from a bounded iterator."""
    target = Path(path)
    if (isinstance(dimensions, bool) or not isinstance(dimensions, int)
            or dimensions < 1 or isinstance(count, bool)
            or not isinstance(count, int) or count < ANN_MIN_ELEMENTS
            or isinstance(batch_size, bool) or not isinstance(batch_size, int)
            or not 1 <= batch_size <= 2048):
        raise VectorAnnError("ann_invalid_build_parameters")
    try:
        import hnswlib
        import numpy as np
    except ImportError:
        raise VectorAnnError("ann_backend_unavailable") from None

    target.parent.mkdir(parents=True, exist_ok=True, mode=0o700)
    if target.is_symlink():
        raise VectorAnnError("ann_index_path_unsafe")
    index = hnswlib.Index(space="cosine", dim=dimensions)
    index.init_index(
        max_elements=count,
        ef_construction=ANN_EF_CONSTRUCTION,
        M=ANN_DEFAULT_M,
        random_seed=100,
    )
    index.set_num_threads(1)
    ids: list[int] = []
    vectors: list[list[float]] = []
    inserted = 0

    def flush() -> None:
        nonlocal inserted, ids, vectors
        if not ids:
            return
        matrix = np.asarray(vectors, dtype=np.float32)
        labels = np.asarray(ids, dtype=np.int64)
        if matrix.shape != (len(ids), dimensions):
            raise VectorAnnError("ann_vector_dimensions_invalid")
        index.add_items(matrix, labels)
        inserted += len(ids)
        ids = []
        vectors = []

    try:
        for identifier, vector in entries:
            if isinstance(identifier, bool) or not isinstance(identifier, int) or identifier < 0:
                raise VectorAnnError("ann_invalid_label")
            if not isinstance(vector, (list, tuple)) or len(vector) != dimensions:
                raise VectorAnnError("ann_vector_dimensions_invalid")
            ids.append(identifier)
            vectors.append([float(value) for value in vector])
            if len(ids) >= batch_size:
                flush()
        flush()
        if inserted != count:
            raise VectorAnnError("ann_entry_count_mismatch")
        index.set_ef(max(64, min(512, count)))
        descriptor, temporary_name = tempfile.mkstemp(
            prefix=".vector-ann-", suffix=".tmp", dir=str(target.parent)
        )
        os.close(descriptor)
        os.unlink(temporary_name)
        try:
            index.save_index(temporary_name)
            os.chmod(temporary_name, 0o600)
            os.replace(temporary_name, target)
        finally:
            try:
                os.unlink(temporary_name)
            except FileNotFoundError:
                pass
    except VectorAnnError:
        raise
    except Exception:
        raise VectorAnnError("ann_index_build_failed") from None


def query_index(
    path: str | Path,
    vector: Sequence[float],
    *,
    count: int,
    limit: int,
) -> list[tuple[int, float]]:
    """Return approximate candidates as (label, cosine similarity)."""
    target = Path(path)
    try:
        info = target.lstat()
        if not stat.S_ISREG(info.st_mode) or stat.S_ISLNK(info.st_mode):
            raise VectorAnnError("ann_index_path_unsafe")
        import hnswlib
        import numpy as np
    except VectorAnnError:
        raise
    except ImportError:
        raise VectorAnnError("ann_backend_unavailable") from None
    except OSError:
        raise VectorAnnError("ann_index_unavailable") from None

    if (isinstance(count, bool) or not isinstance(count, int) or count < ANN_MIN_ELEMENTS
            or isinstance(limit, bool) or not isinstance(limit, int) or limit < 1
            or not isinstance(vector, (list, tuple)) or not vector):
        raise VectorAnnError("ann_invalid_query")
    k = min(count, max(limit * 8, 64))
    try:
        index = hnswlib.Index(space="cosine", dim=len(vector))
        index.load_index(str(target), max_elements=count)
        index.set_num_threads(1)
        index.set_ef(max(64, min(512, k * 2)))
        labels, distances = index.knn_query(
            np.asarray([vector], dtype=np.float32), k=k
        )
        return [
            (int(label), 1.0 - float(distance))
            for label, distance in zip(labels[0], distances[0])
            if int(label) >= 0
        ]
    except VectorAnnError:
        raise
    except Exception:
        raise VectorAnnError("ann_index_query_failed") from None
