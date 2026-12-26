import argparse
import csv
import importlib.util
import json
from pathlib import Path
import subprocess
import tempfile
import unittest

import cv2
import numpy as np

HERE = Path(__file__).resolve().parents[1]
spec = importlib.util.spec_from_file_location('replay', HERE/'replay.py')
r = importlib.util.module_from_spec(spec)
spec.loader.exec_module(r)


def row(t, x=10, y=10, state='contact', stroke=''):
    return dict(pts=t,x=x,y=y,state=state,page_x=None,page_y=None,stroke=stroke,confidence=1)


class ReplayTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.temp = tempfile.TemporaryDirectory()
        cls.root = Path(cls.temp.name)
        r.demo(argparse.Namespace(output=cls.root/'demo'))

    @classmethod
    def tearDownClass(cls):
        cls.temp.cleanup()

    def test_color_tracking_accuracy_and_missing(self):
        rows = r.read_track(self.root/'demo/track.csv')
        truth = json.loads((self.root/'demo/truth.json').read_text())
        for i, (actual, expected) in enumerate(zip(rows, truth)):
            self.assertEqual(actual['pts'], expected['pts'])
            if i in (45,46,47):
                self.assertEqual(actual['state'], 'missing')
            else:
                self.assertLess(np.hypot(actual['x']-expected['x'], actual['y']-expected['y']), .1)
        self.assertEqual(rows[35]['state'], 'contact')  # single-frame dot
        self.assertEqual(rows[34]['state'], 'lift')
        self.assertEqual(rows[36]['state'], 'lift')

    def test_template_tracker(self):
        args = argparse.Namespace(video=self.root/'demo/synthetic.mkv', contacts=self.root/'demo/contacts.json',
            output=self.root/'template.csv', color=None, seed=[45,120], template_radius=7,
            search_radius=15, threshold=.98, color_tolerance=25, min_area=8)
        r.track(args)
        rows = r.read_track(args.output)
        truth = json.loads((self.root/'demo/truth.json').read_text())
        for actual, expected in zip(rows[:40], truth[:40]):
            self.assertNotEqual(actual['state'], 'missing')
            self.assertLess(np.hypot(actual['x']-expected['x'], actual['y']-expected['y']), 1.1)
        self.assertEqual(rows[45]['state'], 'missing')

    def test_dot_lift_missing_and_stroke_boundaries(self):
        image = np.full((100,100,3),255,np.uint8)
        mapping = lambda p: tuple(map(int,p))
        prev = r.ink_event(image,None,row(0), (10,10),mapping,3)
        self.assertLess(image[10,10,0],100)
        prev = r.ink_event(image,prev,row(1,state='lift'), (50,10),mapping,3)
        self.assertIsNone(prev)
        prev = r.ink_event(image,prev,row(2), (50,10),mapping,3)
        self.assertTrue(np.all(image[10,30] == 255))
        prev = r.ink_event(image,prev,row(3,state='missing'),None,mapping,3)
        prev = r.ink_event(image,prev,row(4), (50,50),mapping,3)
        self.assertTrue(np.all(image[30,50] == 255))
        r.ink_event(image,prev,row(5,stroke='new'),(80,50),mapping,3)
        self.assertTrue(np.all(image[50,65] == 255))

    def test_bad_inputs(self):
        bad = ['pts,x,y,state\n0,1,2,guess\n', 'pts,x,y,state\n0,nan,2,contact\n',
               'pts,x,y,state\n0,,2,lift\n', 'pts,x,y,state\n0,,,contact\n',
               'pts,x,y,state\n1,1,2,contact\n1,2,3,contact\n',
               'pts,x,y,state,page_x,page_y\n0,1,2,contact,4,\n', 'pts,x,y,state\n']
        for text in bad:
            file = self.root/'bad.csv'
            file.write_text(text)
            with self.assertRaises(ValueError):
                r.read_track(file)
        with self.assertRaises(ValueError):
            r.aligned([row(0)], [1])

    def test_contact_window_validation(self):
        path = self.root/'windows.json'
        path.write_text('[["0.25","0.25"]]')
        windows = r.load_windows(path)
        self.assertTrue(r.contact_at(.25, windows))
        self.assertFalse(r.contact_at(.3, windows))
        for text in ('{}', '[[1,0]]', '[[0]]', '[[0,NaN]]', '[[1,2],[0,0]]', '[[0,1],[1,2]]'):
            path.write_text(text)
            with self.assertRaises(ValueError):
                r.load_windows(path)

    def test_projected_coordinates_and_affine(self):
        sample = row(0,10,20)
        self.assertEqual(r.page_point(sample,[2,0,3,0,-1,100]),(23,80))
        sample.update(page_x=-50,page_y=7)
        self.assertEqual(r.page_point(sample,[2,0,3,0,-1,100]),(-50,7))

    def test_vfr_actual_pts_no_future_ink_and_silent_output(self):
        video = self.root/'vfr.mkv'
        encoder = subprocess.Popen(['ffmpeg','-v','error','-y','-f','rawvideo','-pix_fmt','rgb24',
            '-s','100x100','-r','25','-i','-', '-vf',
            r'setpts=if(eq(N\,0)\,0\,if(eq(N\,1)\,1\,if(eq(N\,2)\,4\,8)))+125',
            '-fps_mode','vfr','-an','-c:v','ffv1',str(video)], stdin=subprocess.PIPE)
        for i in range(4):
            encoder.stdin.write(np.full((100,100,3),40+i*40,np.uint8).tobytes())
        encoder.stdin.close()
        self.assertEqual(encoder.wait(),0)
        pts, _ = r.probe(video)
        np.testing.assert_allclose(pts,[5,5.04,5.16,5.32],atol=1e-6)
        track = self.root/'vfr.csv'
        r.write_track(track,[row(t,20+i*10,20,state='contact' if i>=2 else 'lift') for i,t in enumerate(pts)])
        output = self.root/'vfr-output'
        r.render(argparse.Namespace(video=video,track=track,output=output,fps=10,
            affine=[1,0,0,0,1,0],page_bounds=[0,0,100,100],ink_width=3))
        with open(output/'timeline.csv') as source:
            timeline = list(csv.DictReader(source))
        self.assertEqual([float(item['source_pts']) for item in timeline],[5,5.04,5.16,5.16,5.32])
        self.assertTrue(all(float(item['source_pts']) <= pts[0]+float(item['elapsed'])+1e-9 for item in timeline))
        cap = cv2.VideoCapture(str(output/'replay.mp4'))
        for i in range(3):
            ok, frame = cap.read()
            self.assertTrue(ok)
            right = frame[76:556,640:]
            dark = np.all(right < 100,axis=2).sum()
            self.assertEqual(dark == 0, i < 2)
            self.assertLess(abs(float(frame[300,300].mean())-(40+(0 if i==0 else i)*40)),5)
        cap.release()
        info = json.loads(subprocess.check_output(['ffprobe','-v','error','-show_streams','-of','json',str(output/'replay.mp4')]))
        self.assertEqual([s['codec_type'] for s in info['streams']],['video'])

    def test_input_aliases_and_manual_window_boundaries(self):
        video = self.root/'demo/synthetic.mkv'
        before = video.read_bytes()
        with self.assertRaisesRegex(ValueError, 'aliases'):
            r.track(argparse.Namespace(video=video, contacts=self.root/'demo/contacts.json', output=video))
        self.assertEqual(video.read_bytes(), before)
        with self.assertRaisesRegex(ValueError, 'aliases'):
            r.protect_inputs([video], [video])
        hardlink = self.root/'linked-input.mkv'
        hardlink.hardlink_to(video)
        with self.assertRaisesRegex(ValueError, 'aliases'):
            r.protect_inputs([hardlink], [video])
        with self.assertRaisesRegex(ValueError, 'aliases'):
            r.protect_inputs([self.root/'raw/replay.mp4'], [self.root/'raw/replay.mp4'])
        with self.assertRaisesRegex(ValueError, 'aliases'):
            r.render(argparse.Namespace(video=video, track=self.root/'demo/render/track.csv',
                                       output=self.root/'demo/render'))
        contacts = self.root/'adjacent.json'
        contacts.write_text('[[0,0],[0.05,0.05]]')
        args = argparse.Namespace(video=video, contacts=contacts, output=self.root/'adjacent.csv',
            color=[30,120,245], color_tolerance=25, min_area=8, seed=None,
            template_radius=8, search_radius=35, threshold=.8)
        r.track(args)
        rows = r.read_track(args.output)
        self.assertNotEqual(rows[0]['stroke'],rows[1]['stroke'])
        contacts.write_text('[[0.026,0.026]]')
        with self.assertRaisesRegex(ValueError,'matches no source frame'):
            r.track(args)
        image = np.full((100,100,3),255,np.uint8)
        previous = r.ink_event(image,None,row(0),(10,10),lambda p:p,3)
        snapshot = image.copy()
        self.assertIsNone(r.ink_event(image,previous,row(1),(-10**30,20),lambda p:p,3))
        np.testing.assert_array_equal(image,snapshot)

    def test_native_60fps_rational_vfr_regression(self):
        video = self.root/'native.mp4'
        encoder = subprocess.Popen(['ffmpeg','-v','error','-y','-f','rawvideo','-pix_fmt','rgb24',
            '-s','32x32','-r','60','-i','-', '-vf', r'setpts=if(lt(N\,192)\,N\,192+(N-192)*2)',
            '-fps_mode','vfr','-an','-c:v','libx264','-video_track_timescale','60000',str(video)],
            stdin=subprocess.PIPE)
        for i in range(276):
            encoder.stdin.write(np.full((32,32,3),i%256,np.uint8).tobytes())
        encoder.stdin.close()
        self.assertEqual(encoder.wait(),0)
        pts, _ = r.probe(video)
        self.assertEqual(len(pts),276)
        track = self.root/'native.csv'
        # CSV compatibility deliberately retains ffprobe's six-decimal rounding.
        r.write_track(track,[row(round(t,6),10,10,state='lift') for t in pts])
        output = self.root/'native-render'
        r.render(argparse.Namespace(video=video,track=track,output=output,fps=60,
            affine=[1,0,0,0,1,0],page_bounds=None,ink_width=3))
        with open(output/'timeline.csv') as source:
            timeline = list(csv.DictReader(source))
        displayed = [float(item['source_pts']) for item in timeline]
        self.assertEqual(len(set(displayed)),276)
        self.assertEqual(displayed[:193],pts[:193])
        # This encoder supplies a measured 1/60 last packet, not inferred 1/30.
        self.assertEqual(len(timeline),359)
        metadata = json.loads((output/'metadata.json').read_text())
        self.assertIn(metadata['tail_duration_provenance'],
                      ['measured_frame_duration','inferred_previous_interval'])
        self.assertEqual(metadata['source_time_base'],'1/60000')

    def test_catalog_references(self):
        root = HERE.parents[1]
        catalog = json.loads((root/'catalog.json').read_text())
        self.assertEqual(catalog['schema_version'],1)
        entries = catalog['techniques']
        self.assertEqual(len({entry['id'] for entry in entries}),len(entries))
        for entry in entries:
            for relative in [entry['instructions'],*entry['artifacts'].values()]:
                path = Path(relative)
                self.assertFalse(path.is_absolute())
                self.assertNotIn('..',path.parts)
                self.assertTrue((root/path).is_file(),relative)


if __name__ == '__main__':
    unittest.main()
