import sys
from pathlib import Path
import unittest

sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'slice'))
from capture import CaptureGate
from geometry import intersect
import numpy as np


class SliceTests(unittest.TestCase):
    def test_two_blinks_freeze_first_state(self):
        gate = CaptureGate()
        state = {'emission': {'V1_L': [1, .3, 0]}}
        def step(t,n,session=1):
            packet = dict(gaze_t=t, blink=n, valid=1, gx=.5, gy=.5, session=session)
            result = gate.observe(packet,t,'Neon')
            gate.remember(packet,t,state)
            return result
        self.assertIsNone(step(0,0))
        self.assertIsNone(step(.1,0))
        self.assertIsNone(step(.2,1))
        self.assertIsNone(step(.2,1))
        state['emission']['V1_L'][0]=0
        self.assertIsNone(step(.3,1))
        self.assertEqual(step(.5,2)['emission']['V1_L'][0],1)
        self.assertIsNone(step(.6,0,2))
        self.assertIsNone(step(.7,2,2))

    def test_mesh_section(self):
        tri = np.array([[[0.,0.,-1.],[2.,0.,1.],[0.,2.,1.]]])
        result = intersect(tri,2,0)
        np.testing.assert_allclose(result[0],[[0,1,0],[1,0,0]])
        self.assertFalse(len(intersect(tri,2,2)))
