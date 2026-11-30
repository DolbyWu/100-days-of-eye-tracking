import sys
from pathlib import Path
import unittest
import numpy as np

sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'vision'))
from fields import loss

class VisualFields(unittest.TestCase):
    def test_chiasm_and_tract(self):
        x=np.array([.25,.75])
        y=np.full(2,.25)
        for eye,expected in [('L',[True,False]),('R',[False,True])]:
            np.testing.assert_array_equal(loss('chiasm',eye,x,y),expected)
            np.testing.assert_array_equal(loss('lefttract',eye,x,y),[False,True])

    def test_temporal_and_parietal_quadrants(self):
        x=np.array([.75,.75])
        y=np.array([.25,.75])
        np.testing.assert_array_equal(loss('leftmeyer','L',x,y),[True,False])
        np.testing.assert_array_equal(loss('leftparietal','R',x,y),[False,True])

    def test_central_and_monocular(self):
        x=np.array([.5,.1])
        y=np.array([.5,.5])
        np.testing.assert_array_equal(loss('centralleft','L',x,y),[True,False])
        self.assertFalse(loss('centralleft','R',x,y).any())
        self.assertTrue(loss('rightnerve','R',x,y).all())
        self.assertFalse(loss('rightnerve','L',x,y).any())
