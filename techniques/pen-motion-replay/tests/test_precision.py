import importlib.util
from pathlib import Path
import unittest
import cv2
import numpy as np

spec=importlib.util.spec_from_file_location('precision',Path(__file__).resolve().parents[1]/'precision.py')
p=importlib.util.module_from_spec(spec)
spec.loader.exec_module(p)


class PrecisionTests(unittest.TestCase):
    def reference(self):
        image=np.full((100,100),220,dtype=np.float32)
        cv2.line(image,(50,55),(50,20),35,5)
        cv2.circle(image,(50,55),3,10,-1)
        cv2.rectangle(image,(48,33),(52,37),95,-1)
        return cv2.GaussianBlur(image,(3,3),.65)

    def test_fractional_rotation_zoom(self):
        image=self.reference()
        patch=image[10:70,30:70]
        matrix=cv2.getRotationMatrix2D((50,55),3,1.02)
        matrix[:,2]+=[1.35,-.65]
        moved=cv2.warpAffine(image,matrix,(100,100),borderValue=220)
        result=p.locate(moved,patch,(20,45),(51,54),angles=(-3,0,3),scales=(1,1.02))
        self.assertIsNotNone(result)
        self.assertLess(np.linalg.norm(result['xy']-[51.35,54.35]),.4)
        self.assertEqual(result['angle'],3)
        self.assertEqual(result['scale'],1.02)

    def test_profile_refinement_and_translation_cancellation(self):
        image=self.reference()
        distances=np.linspace(-3,25,57)
        reference=p.contrast_profile(image,(50,55),(0,-1),distances)
        refined=p.refine_axis(image,(50,57),(0,-1),distances,[reference,reference,reference+1])
        self.assertIsNotNone(refined)
        self.assertLess(np.linalg.norm(refined['xy']-[50,55]),.15)
        options=dict(slope=.12,scale=(120,80),shear=.2,expansion=1.4)
        expected=p.register((50,55),(10,15),**options)
        actual=p.register((63.25,48.5),(23.25,8.5),**options)
        np.testing.assert_allclose(expected,actual,atol=1e-12)

    def test_bad_profile_and_boundary_rejected_with_diagnostics(self):
        image=self.reference()
        distances=np.linspace(-3,25,57)
        profile=p.contrast_profile(image,(50,55),(0,-1),distances)
        report={}
        self.assertIsNone(p.refine_axis(image,(50,55),(0,-1),distances,
                                       [-profile],max_error=100,diagnostics=report))
        self.assertIn(report['reason'],['boundary_optimum','max_error_exceeded'])
        self.assertGreater(report['error'],100)
        self.assertIsNone(p.refine_axis(image,(50,57),(0,-1),distances,
                                       [profile],offsets=[0,1,2],max_error=100,diagnostics=report))
        self.assertEqual(report['reason'],'boundary_optimum')
        self.assertEqual(report['offset'],2)
        with self.assertRaises(ValueError):
            p.refine_axis(image,(50,55),(0,-1),distances,[profile],max_error=float('inf'))

    def test_flat_missing_and_validation(self):
        flat=np.full((100,100),200,dtype=np.float32)
        self.assertIsNone(p.locate(flat,flat[:40,:40],(20,20),(50,50)))
        self.assertIsNone(p.locate(flat,self.reference()[10:70,30:70],(20,45),(50,55)))
        self.assertIsNone(p.contrast_profile(flat,(0,0),(0,-1),[0,2,4]))
        self.assertIsNone(p.locate(flat,self.reference()[10:70,30:70],(20,45),(-10,55)))
        with self.assertRaises(ValueError):
            p.contrast_profile(flat,(50,50),(0,-1),[0,2,4],flank=float('nan'))
        with self.assertRaises(ValueError):
            p.register((1,2),(0,0),scale=(0,1))
        with self.assertRaises(ValueError):
            p.locate(flat,flat[:40,:40],(20,20),(50,50),scales=(-1,))
        with self.assertRaises(ValueError):
            p.refine_axis(flat,(50,50),(0,-1),[0,1,2],[])


if __name__=='__main__':
    unittest.main()
