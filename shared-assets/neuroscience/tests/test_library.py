import copy
from io import BytesIO
import json
from pathlib import Path
import sys
import tempfile
import unittest
from unittest.mock import patch

LIBRARY = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(LIBRARY / 'scripts'), str(LIBRARY / 'examples')]
from catalog import ROOT, acquire, entry_for, load_catalog, matches, repo_path, validate
from convert_mesh import convert as convert_mesh
from convert_skeleton import convert as convert_skeleton, read_skeleton
from interaction import Interaction
from process_mri import prepare as prepare_volume, read_volume


class CatalogTests(unittest.TestCase):
    def setUp(self):
        self.catalog = json.loads((ROOT / 'catalog.json').read_text())

    def test_repository_fingerprints(self):
        entries = validate(self.catalog, verify_files=True)
        self.assertTrue(any(row['id'] == 'mni152-2009c-t1w' for row in matches(entries, category='mri')))
        self.assertTrue(matches(entries, 'neuron visual-cortex', species='Mus musculus'))
        self.assertEqual(entry_for(entries, 'microns-v661-example-skeleton')['units'], 'µm')

    def test_duplicate_unverified_and_path_escape(self):
        data = copy.deepcopy(self.catalog)
        data['assets'].append(data['assets'][0])
        with self.assertRaisesRegex(ValueError, 'duplicate'):
            validate(data)
        data = copy.deepcopy(self.catalog)
        http = next(item for item in data['assets'] if item['access'] == 'http')
        http['license_status'] = 'unverified'
        with self.assertRaisesRegex(ValueError, 'verified reuse terms'):
            validate(data)
        with self.assertRaisesRegex(ValueError, 'escapes'):
            repo_path('../neuroscience-asset-library/README.md')

    def test_manual_resource_never_fetches(self):
        resource = entry_for(load_catalog(), 'hcp-young-adult-diffusion')
        with patch('catalog.build_opener') as client, self.assertRaisesRegex(ValueError, 'manual'):
            acquire(resource)
        client.assert_not_called()

    def test_download_rejects_corruption_without_installing(self):
        remote = dict(entry_for(load_catalog(), 'microns-v661-example-skeleton'))
        remote['file_size_bytes'] = 3
        with tempfile.TemporaryDirectory() as folder:
            destination = Path(folder) / 'sample.swc'
            with patch('catalog.pinned_path', return_value=destination), patch('catalog.build_opener') as client:
                client.return_value.open.return_value = BytesIO(b'bad')
                with self.assertRaisesRegex(ValueError, 'Checksum'):
                    acquire(remote)
            self.assertEqual(list(destination.parent.iterdir()), [])


class ConverterTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.folder = Path(self.temp.name)
        self.addCleanup(self.temp.cleanup)

    def test_skeleton_formats_and_branches(self):
        source = self.folder / 'tree.swc'
        source.write_text('# example\n0 1 0 0 0 1 -1\n2 3 1 0 0 .4 0\n6 3 2 1 0 .2 2\n9 2 2 -1 0 .3 2\n')
        graph = convert_skeleton(source, self.folder / 'copy.json', units='µm', mesh=True)
        self.assertEqual(graph['branches'], [[0, 2], [2, 6], [2, 9]])
        self.assertEqual(graph['roots'], [0])
        self.assertTrue((self.folder / 'copy.glb').stat().st_size > 100)
        convert_skeleton(self.folder / 'copy.json', self.folder / 'copy.csv')
        self.assertEqual(read_skeleton(self.folder / 'copy.csv')['nodes'], graph['nodes'])
        compare = self.folder / 'again.swc'
        convert_skeleton(self.folder / 'copy.csv', compare)
        self.assertEqual(read_skeleton(compare)['edges'], graph['edges'])

    def test_invalid_skeleton_cycle(self):
        source = self.folder / 'bad.swc'
        source.write_text('1 1 0 0 0 1 2\n2 2 0 0 1 .5 1\n')
        with self.assertRaisesRegex(ValueError, 'cycle'):
            read_skeleton(source)

    def test_mesh_normalization_and_sample_density(self):
        import numpy as np
        import trimesh
        source = self.folder / 'cube.obj'
        original = trimesh.creation.box(extents=[2., 3., 4.])
        original.apply_translation([2., 7., -5.])
        original.export(source)
        result = self.folder / 'reduced.glb'
        meta = convert_mesh(source, result, faces=8, normalize=True, units='mm')
        self.assertLessEqual(meta['mesh_face_count_after_simplification'], 8)
        np.testing.assert_allclose(meta['source_to_output'][0], [.25, 0., 0., -.5])
        points = self.folder / 'points.xyz'
        convert_mesh(source, points, points=75)
        xy = np.loadtxt(points)
        self.assertEqual(xy.shape, (75, 3))
        self.assertTrue(np.all(xy >= original.bounds[0] - 1e-8)
                        and np.all(xy <= original.bounds[1] + 1e-8))

    def test_mri_affine_and_raw(self):
        import nibabel as nib
        import numpy as np
        from PIL import Image

        source = self.folder / 'test.nii.gz'
        data = np.arange(7*9*11, dtype=np.int16).reshape(7, 9, 11)
        affine = np.diag([-2., 3., 4., 1.])
        image = nib.Nifti1Image(data, affine)
        image.header.set_xyzt_units('mm')
        nib.save(image, source)
        directory = self.folder / 'td'
        meta = prepare_volume(
            source, directory, axis='coronal', start=2, stop=7, step=2)
        self.assertEqual(meta['axis_codes'], ['R', 'A', 'S'])
        np.testing.assert_allclose(meta['voxel_to_world'][0], [2., 0., 0., -12.])
        self.assertEqual([row['index'] for row in meta['slices']], [2, 4, 6])
        with Image.open(directory / meta['atlas_pages'][0]) as atlas:
            self.assertLessEqual(max(atlas.size), 1280)
        unity = self.folder / 'unity'
        prepare_volume(source, unity, target='unity', step=2)
        self.assertEqual((unity / 'volume-r16.raw').stat().st_size, data.size*2)

    def test_dicom_spacing(self):
        import numpy as np
        from pydicom.dataset import FileDataset, FileMetaDataset
        from pydicom.uid import ExplicitVRLittleEndian, MRImageStorage, generate_uid

        uid = generate_uid()
        for order, z in enumerate((4, 0, 2)):
            meta = FileMetaDataset()
            meta.TransferSyntaxUID = ExplicitVRLittleEndian
            meta.MediaStorageSOPClassUID = MRImageStorage
            meta.MediaStorageSOPInstanceUID = generate_uid()
            path = self.folder / f'{order}.dcm'
            ds = FileDataset(str(path), {}, file_meta=meta, preamble=b'\0' * 128)
            ds.SeriesInstanceUID = uid
            ds.ImageOrientationPatient = [1, 0, 0, 0, 1, 0]
            ds.ImagePositionPatient = [0, 0, z]
            ds.PixelSpacing = [1.5, 2]
            ds.Rows, ds.Columns = 3, 4
            ds.SamplesPerPixel, ds.BitsAllocated = 1, 16
            ds.BitsStored, ds.HighBit, ds.PixelRepresentation = 16, 15, 0
            ds.PhotometricInterpretation = 'MONOCHROME2'
            ds.PixelData = np.full((3, 4), z, dtype='<u2').tobytes()
            ds.save_as(path, enforce_file_format=True)
        volume, affine, units, source_hashes = read_volume(self.folder, native=True)
        np.testing.assert_allclose(volume[0, 0], [0, 2, 4])
        np.testing.assert_allclose(np.diag(affine), [-2, -1.5, 2, 1])
        self.assertEqual(units, 'mm')
        self.assertEqual(len(source_hashes), 3)

    def test_tiff_stack_does_not_fabricate_an_affine(self):
        import numpy as np
        import tifffile

        path = self.folder / 'stack.tiff'
        tifffile.imwrite(path, np.arange(120, dtype='uint16').reshape(4, 5, 6),
                         photometric='minisblack', metadata={'axes': 'ZYX'})
        volume, affine, units, _ = read_volume(path)
        self.assertEqual(volume.shape, (6, 5, 4))
        self.assertIsNone(affine)
        self.assertEqual(units, 'voxel')


class InteractionTests(unittest.TestCase):
    def test_fixation_blink_gesture_and_rearm(self):
        session = Interaction(7)
        session.update(0., (.7, .4), blink_count=40)
        session.update(.10, (.7, .4), blink_count=40)
        session.update(.20, (.7, .4), blink_count=40)
        steady = session.update(.30, (.7, .4), blink_count=40)
        self.assertTrue(steady['fixation'])
        self.assertEqual(steady['aoi'], 'right')
        lid = session.update(.4, None, blink_count=41, hand={'yaw': 20., 'spread': .6})
        self.assertEqual(lid['slice_index'], 4)
        self.assertEqual(lid['pulse_age'], 0.)
        self.assertEqual(lid['explode'], .6)
        lost = session.update(.5, (.1, .1), blink_count=42, surface_valid=False)
        self.assertIsNone(lost['gaze'])
        self.assertEqual(lost['slice_index'], 4)
        self.assertFalse(session.update(1.5, (.7, .4), blink_count=42)['fixation'])


if __name__ == '__main__':
    unittest.main()
