import unittest
from unittest.mock import patch

import numpy as np

from utils.face_clustering import extract_faces


class _Face:
    def __init__(self, bbox, det_score, embedding):
        self.bbox = np.array(bbox, dtype=float)
        self.det_score = det_score
        self.embedding = embedding


class _Model:
    def __init__(self, faces):
        self._faces = faces

    def get(self, frame):
        return list(self._faces)


class FaceClusteringTests(unittest.TestCase):
    @patch("utils.face_clustering.ensure_face_dependencies")
    def test_extract_faces_clamps_bounds_skips_empty_crops_and_uses_lower_threshold(self, _mock_deps):
        frame = np.zeros((120, 160, 3), dtype=np.uint8)
        model = _Model(
            [
                _Face(bbox=[-10, -5, 220, 180], det_score=0.35, embedding=[1.0, 2.0]),
                _Face(bbox=[20, 20, 20, 90], det_score=0.95, embedding=[3.0, 4.0]),
                _Face(bbox=[10, 10, 90, 90], det_score=0.29, embedding=[5.0, 6.0]),
            ]
        )

        crops, embeddings, scores = extract_faces([frame], model)

        self.assertEqual(len(crops), 1)
        self.assertEqual(crops[0].shape, frame.shape)
        self.assertEqual(embeddings, [[1.0, 2.0]])
        self.assertEqual(scores, [0.35])

