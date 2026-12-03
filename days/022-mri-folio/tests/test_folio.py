import unittest

import numpy as np

from folio.interaction import Folio, Hand, Pose, blend_pose


class FolioInteractionTests(unittest.TestCase):
    def setUp(self):
        self.pose = Pose(460,280,150)
        self.slot = np.float32([(410,220),(460,220),(510,220)])
        self.homes = {5:self.slot, 6:self.slot+(0,24)}
        self.state = Folio()

    def step(self,t,point,gap,opened=False):
        self.state.track(t,[Hand(np.asarray(point),gap,opened)],self.pose,self.homes)

    def test_palm_dissolve_is_debounced_and_keeps_launch_pose(self):
        self.step(0,(720,250),1,True)
        self.step(.05,(720,250),1,True)
        self.assertIsNone(self.state.started)
        self.step(.11,(720,250),1,True)
        self.assertEqual(self.state.launch,self.pose)
        self.step(1.50,(720,250),1,True)
        self.assertEqual(self.state.started,.11)

    def test_pinching_in_air_cannot_grab_by_dragging_into_the_stack(self):
        self.state.trigger(0,self.pose)
        self.step(2.08,(720,250),.14)
        self.step(2.1,(460,220),.14)
        self.assertIsNone(self.state.slot)

    def test_extract_release_and_return_one_page(self):
        self.state.trigger(0,self.pose)
        self.step(2.08,(460,220),.14)
        self.assertEqual(self.state.slot,5)
        self.step(2.3,(638,220),.14)
        self.step(2.5,(640,220),.79)
        self.assertFalse(self.state.holding)
        self.assertEqual(self.state.slot,5)
        self.step(3,(638,220),.11)
        self.step(3.4,(463,220),.11)
        self.step(3.6,(463,220),.91)
        self.assertIsNone(self.state.slot)

    def test_pose_moves_toward_eye_landmarks(self):
        face = dict(eyeX=.62,eyeY=.43,eyeSpan=.08,boxWidth=.2,yaw=.22,pitch=.05,roll=.04)
        pose = blend_pose(self.pose, face, 1280, 720, 1., (0,0), .05)
        self.assertGreater(pose.x,self.pose.x)
        self.assertAlmostEqual(pose.roll,-.04*(1-np.exp(-1.05)))


if __name__ == '__main__':
    unittest.main()
