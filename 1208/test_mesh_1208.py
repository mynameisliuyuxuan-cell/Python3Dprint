import sys
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest
import numpy as np
import trimesh
sys.path.insert(0, str(Path(__file__).resolve().parent))
import mesh_tools_1208 as core


class GeometryTests(unittest.TestCase):
    def setUp(self):
        self.a = trimesh.creation.box(extents=(30, 30, 30))
        self.b = self.a.copy()
        self.b.apply_translation((15, 0, 0))

    def test_known_volumes(self):
        for name, volume in [('union', 40500), ('difference', 13500), ('intersection', 13500)]:
            result = core.boolean(self.a, self.b, name)
            self.assertTrue(result.is_volume)
            self.assertAlmostEqual(result.volume, volume, places=3)

    def test_disjoint_and_empty(self):
        self.b.apply_translation((80, 0, 0))
        self.assertEqual(len(core.boolean(self.a, self.b, 'intersection').faces), 0)
        self.assertAlmostEqual(core.boolean(self.a, self.b, 'difference').volume, 27000)
        self.assertAlmostEqual(core.boolean(self.a, self.b, 'union').volume, 54000)
        self.assertEqual(len(core.boolean(self.a, self.a, 'difference').faces), 0)

    def test_containment_and_cavity(self):
        inner = trimesh.creation.box(extents=(10, 10, 10))
        hollow = core.boolean(self.a, inner, 'difference')
        self.assertAlmostEqual(hollow.volume, 26000)
        self.assertAlmostEqual(core.boolean(hollow, inner, 'union').volume, 27000)

    def test_touching(self):
        self.b.apply_translation((15, 0, 0))
        self.assertAlmostEqual(core.boolean(self.a, self.b, 'union').volume, 54000)

    def test_transform(self):
        result = core.transformed(self.a, (2, 1, .5), (0, 0, 90), (10, 20, 30))
        np.testing.assert_allclose(result.extents, (30, 60, 15))
        np.testing.assert_allclose(result.bounds.mean(axis=0), (10, 20, 30))
        self.assertAlmostEqual(result.volume, self.a.volume)
        np.testing.assert_allclose(self.a.extents, (30, 30, 30))

    def test_grid(self):
        result = core.array_mesh(self.a, counts=(2, 2, 1), spacing=(40, 40, 0))
        self.assertAlmostEqual(result.volume, 108000)
        self.assertTrue(result.is_volume)
        overlap = core.array_mesh(self.a, counts=(2, 1, 1), spacing=(15, 0, 0))
        self.assertAlmostEqual(overlap.volume, 40500)
        negative = core.array_mesh(self.a, spacing=(-40, 0, 0))
        np.testing.assert_allclose(negative.bounds[:, 0], (-55, 15))

    def test_circle(self):
        result = core.array_mesh(self.a, kind='circle', number=4, radius=60)
        self.assertAlmostEqual(result.volume, 108000, places=2)
        self.assertEqual(len(result.split()), 4)

    def test_reject_bad_inputs(self):
        open_mesh = trimesh.Trimesh(self.a.vertices, self.a.faces[:-1], process=False)
        with self.assertRaises(ValueError):
            core.boolean(open_mesh, self.b, 'union')
        with self.assertRaises(ValueError):
            core.array_mesh(self.a, counts=(100, 100, 100))
        with self.assertRaises(ValueError):
            core.transformed(self.a, (-1, 1, 1))

    def test_unicode_export_roundtrip(self):
        with TemporaryDirectory() as folder:
            path = Path(folder) / '中文结果.stl'
            expected = core.boolean(self.a, self.b, 'difference')
            core.export_stl(expected, path)
            loaded = core.read_mesh(path)
            self.assertTrue(loaded.is_volume)
            self.assertAlmostEqual(loaded.volume, 13500)


if __name__ == '__main__':
    unittest.main(verbosity=2)
