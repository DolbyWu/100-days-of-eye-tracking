from pathlib import Path
from math import degrees
from runpy import run_path
import unittest

import numpy as np

from folio.interaction import Pose
from folio.render import Artwork
from skull_cycle.gestures import ROTATION_GAP_MAX, ROTATION_GAP_MIN, PalmReset, SkullCycle, SkullHand, skull_hand


DAY20_CONTROLLER = run_path(str(Path(__file__).resolve().parents[2]/
                                '020-visual-pathways/src/placement_controls.py'))


class SkullCycleTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        asset = Path(__file__).resolve().parents[1]/'assets/folio.npz'
        cls.artwork = Artwork(asset,include_mri=False)

    def setUp(self):
        self.state = SkullCycle(DAY20_CONTROLLER['PlacementControl'],DAY20_CONTROLLER['PINCH_CLOSED'],
                                DAY20_CONTROLLER['PINCH_OPEN'])
        self.face = Pose(455,315,185)

    @staticmethod
    def hand(x=530,y=354,gap=.98,fist=False,palm=False,openness=None):
        return SkullHand(np.array((x,y),dtype=float),gap,fist,palm,openness=openness)

    def test_closed_open_closed_and_no_skull_on_start(self):
        skull = self.state
        self.assertEqual(skull.phase,'bare')
        fist = [self.hand(fist=True)]
        palm = [self.hand(palm=True)]
        skull.update(1,fist,self.face)
        skull.update(1.12,fist,self.face)
        self.assertEqual(skull.phase,'forming')
        skull.update(1.92,[],self.face)
        self.assertEqual(skull.phase,'attached')
        skull.update(2,palm,self.face)
        skull.update(2.13,palm,self.face)
        self.assertEqual(skull.phase,'dissolving')
        skull.update(2.35,fist,self.face)
        skull.update(2.5,fist,self.face)
        self.assertEqual(skull.phase,'forming')
        skull.update(3.35,[],self.face)
        self.assertEqual(skull.phase,'attached')

    def test_single_hand_pick_move_release_and_lock(self):
        skull = self.state
        skull.force_form(0,self.face)
        skull.tick(.68)
        hit = self.artwork.skull_hit_area(self.face)
        self.assertTrue(hit((381,315)))
        self.assertFalse(hit((700,315)))
        far_pinch = [self.hand(700,315,.12)]
        for t in (.7,.8):
            skull.update(t,far_pinch,self.face,hit)
        self.assertEqual(skull.phase,'attached')
        pinch = [self.hand(381,315,.36)]
        skull.update(.9,pinch,self.face,hit)
        skull.update(.98,pinch,self.face,hit)
        self.assertEqual(skull.phase,'carried')
        self.assertEqual(skull.object,self.face)
        for n in range(1,16):
            hand=self.hand(381+n*20,315+n*3,.22)
            skull.update(.98+n*.033,[hand],self.face)
        skull.update(1.50,[],None)
        self.assertEqual(skull.phase,'carried')
        released = [self.hand(694,362,.74,palm=True)]
        skull.update(1.54,released,None)
        skull.update(1.61,released,None)
        self.assertEqual(skull.phase,'parked')
        parked = skull.object
        self.assertEqual(parked.x,755)
        self.assertEqual(parked.y,360)
        skull.update(2.,[],self.face._replace(x=241))
        self.assertEqual(skull.object,parked)
        other_hand = [self.hand(785,355,.24)]
        hit = self.artwork.skull_hit_area(parked)
        skull.update(2.2,other_hand,self.face,hit)
        skull.update(2.28,other_hand,self.face,hit)
        skull.force_form(2.4,self.face._replace(x=225))
        self.assertEqual(skull.phase,'parked')
        self.assertEqual(skull.object,parked)

    def test_lost_grip_parks_only_after_grace_period(self):
        skull = self.state
        skull.force_form(0,self.face)
        skull.tick(.68)
        hit = self.artwork.skull_hit_area(self.face)
        pinch = [self.hand(443,318,.12)]
        skull.update(.7,pinch,self.face,hit)
        skull.update(.8,pinch,self.face,hit)
        self.assertEqual(skull.phase,'carried')
        for t in (.87,.93,1.04):
            skull.update(t,[self.hand(443,318,None)],None)
            self.assertEqual(skull.phase,'carried')
        skull.update(1.13,[],None)
        self.assertEqual(skull.phase,'parked')
        self.assertEqual(skull.object,self.face)

    def test_parked_hand_opens_glass_without_moving_or_dissolving_skull(self):
        skull = self.state
        skull.grip_target = self.face
        skull.park(1.)
        palm = self.hand(palm=True,openness=1.)
        for frame in range(1,6):
            skull.update(1.+frame*.03,[palm],self.face)
        self.assertEqual(skull.parked_openness,0.)
        for frame in range(6,34):
            skull.update(1.+frame*.03,[palm],self.face)
        self.assertEqual(skull.parked_openness,1.)
        half_open = self.hand(openness=.5)
        for frame in range(1,23):
            skull.update(2.2+frame*.03,[half_open],None)
        self.assertAlmostEqual(skull.parked_openness,.5)
        for frame in range(1,23):
            skull.update(2.9+frame*.03,[palm],self.face)
        self.assertAlmostEqual(skull.parked_openness,1.)
        skull.update(3.6,[],self.face._replace(x=320))
        self.assertEqual(skull.parked_openness,1.)
        fist = self.hand(fist=True,openness=0.)
        for frame in range(1,23):
            skull.update(3.6+frame*.03,[fist],self.face._replace(x=320))
        self.assertAlmostEqual(skull.parked_openness,0.)
        self.assertEqual(skull.phase,'parked')
        self.assertEqual(skull.object,self.face)

    def test_conflicting_gestures_do_not_switch_the_mask(self):
        fists = [self.hand(fist=True)]
        for t in (.7,.85):
            self.state.update(t,[*fists,self.hand(palm=True)],self.face)
        self.assertEqual(self.state.phase,'bare')

    def test_parked_yaw_spans_a_full_turn(self):
        skull = self.state
        skull.grip_target = self.face
        skull.park(1.)
        start = ROTATION_GAP_MIN+(ROTATION_GAP_MAX-ROTATION_GAP_MIN)*(DAY20_CONTROLLER['PINCH_OPEN']+.00001)
        right = self.hand(gap=start)._replace(side='right')
        skull.update_parked_yaw(1.2,1.2,right,False)
        for i in range(1,25):
            time = 1.2+i*.05
            skull.update_parked_yaw(time,time,right._replace(pinch=ROTATION_GAP_MAX),False)
        turned = skull.object
        self.assertAlmostEqual(degrees(turned.yaw-self.face.yaw),360.,places=1)
        self.assertEqual(turned._replace(yaw=self.face.yaw),self.face)

    def test_quick_pinch_toggles_yaw_and_mri_pause_keeps_the_lock(self):
        skull = self.state
        skull.grip_target = self.face
        skull.park(1.)
        right = self.hand(gap=.52)._replace(side='right')
        closed = right._replace(pinch=.12)
        wider = right._replace(pinch=.91)
        skull.update_parked_yaw(1.2,1.2,right,False)
        skull.update_parked_yaw(1.25,1.25,closed,False)
        skull.update_parked_yaw(1.31,1.31,right,False)
        self.assertTrue(skull.rotation.locked)
        locked = skull.object
        skull.update_parked_yaw(1.4,1.4,wider,False)
        skull.update_parked_yaw(1.5,1.5,closed,True)
        skull.update_parked_yaw(1.6,1.6,closed,False)
        skull.update_parked_yaw(1.7,1.7,wider,False)
        self.assertTrue(skull.rotation.locked)
        self.assertEqual(skull.object,locked)
        skull.update_parked_yaw(1.75,1.75,closed,False)
        skull.update_parked_yaw(1.81,1.81,right,False)
        self.assertFalse(skull.rotation.locked)
        self.assertEqual(skull.object,locked)
        skull.update_parked_yaw(1.86,1.86,wider._replace(side='left'),False)
        self.assertEqual(skull.object,locked)
        skull.update_parked_yaw(1.91,1.91,right,False)
        skull.update_parked_yaw(1.96,1.96,wider,False)
        self.assertGreater(skull.object.yaw,locked.yaw+.80)

    def test_palms_together_resets_once_and_rearms_after_lowering(self):
        from skull_cycle.fixture import marks

        width,height = 1280,720
        reset = PalmReset()

        def palm(x,side):
            points = marks(x,480,'palm')
            if side=='right':
                points[:,0] = 2*x/width-points[:,0]
            return skull_hand(points,width,height,side),points

        together = [palm(619,'left'),palm(632,'right')]
        apart = [palm(490,'left'),palm(760,'right')]
        self.assertFalse(reset.update(1.,1.,apart,width,height))
        self.assertFalse(reset.paused)
        self.assertFalse(reset.update(1.1,1.1,together,width,height))
        self.assertTrue(reset.paused)
        self.assertFalse(reset.update(1.4,1.1,together,width,height))
        self.assertTrue(reset.update(1.44,1.42,together,width,height))
        self.assertFalse(reset.update(2.,2.,together,width,height))
        self.assertFalse(reset.update(2.1,2.1,apart,width,height))
        self.assertTrue(reset.paused)
        reset.update(2.2,None,[],width,height)
        reset.update(2.5,None,[],width,height)
        self.assertFalse(reset.paused)
        self.assertFalse(reset.update(2.6,2.6,together,width,height))
        self.assertTrue(reset.update(2.85,2.85,together,width,height))

    def test_hand_recognizer_distinguishes_fist_palm_and_pinch(self):
        from skull_cycle.fixture import marks
        for expected in ('fist','palm','pinch'):
            got=skull_hand(marks(480,300,expected),1280,720)
            self.assertIsNotNone(got)
            self.assertEqual(got.fist,expected=='fist')
            self.assertEqual(got.palm,expected=='palm')
            if expected=='pinch':
                self.assertLess(got.pinch,.29)
        closed = marks(480,300,'fist')
        open_palm = marks(480,300,'palm')
        halfway = skull_hand(.6*closed+.4*open_palm,1280,720)
        # Straight fingers can look shorter at a more oblique camera angle.
        foreshortened = open_palm.copy()
        foreshortened[5:,1] = open_palm[0,1]+.55*(foreshortened[5:,1]-open_palm[0,1])
        foreshortened[4,0] -= .012
        self.assertEqual(skull_hand(closed,1280,720).openness,0.)
        self.assertEqual(skull_hand(open_palm,1280,720).openness,1.)
        self.assertEqual(skull_hand(foreshortened,1280,720).openness,1.)
        self.assertGreater(halfway.openness,.2)
        self.assertLess(halfway.openness,.8)


if __name__ == '__main__':
    unittest.main()
