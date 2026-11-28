import sys
import unittest
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'src'))
from saccade_task import SaccadeTask, TARGET


class Trials(unittest.TestCase):
    def live(self,mode):
        task=SaccadeTask()
        now=0.
        for step in range(280):
            now=step*.02
            side=task.side if task.phase=='calibration' else 0
            task.update(mode,now,dict(valid=1,gaze_t=now,gx=.52+side*.20,gy=.51))
            if task.phase=='target':
                return task,now
        self.fail('Calibration or baseline failed')

    @staticmethod
    def feed(task, now, x, duration=.20, valid=1):
        for step in range(round(duration/.02)):
            now+=.02
            task.update(task.mode,now,dict(gaze_t=now,valid=valid,gx=.52+x*.20/TARGET,gy=.51))
        return now

    def test_pro_anti_scoring_same_movement(self):
        for mode,result in [('Pro','correct'),('Anti','error')]:
            t,now=self.live(mode)
            now=self.feed(t,now,0.)
            self.feed(t,now,t.side*TARGET)
            self.assertEqual(t.result,result)
        t,now=self.live('Anti')
        now=self.feed(t,now,0.)
        self.feed(t,now,-t.side*TARGET)
        self.assertEqual(t.result,'correct')

    def test_early_and_missing(self):
        t,now=self.live('Pro')
        self.feed(t,now,TARGET,.08)
        self.assertEqual(t.result,'invalid')
        t,now=self.live('Pro')
        self.feed(t,now,0.,1.4,valid=0)
        self.assertEqual(t.result,'invalid')

    def test_no_response_and_stale(self):
        t,now=self.live('Pro')
        self.feed(t,now,0.,1.4)
        self.assertEqual(t.result,'no response')
        t,now=self.live('Pro')
        for i in range(80):
            t.update('Pro',now+(i+1)*.02,dict(gaze_t=now,valid=1,gx=.52,gy=.51))
        self.assertEqual(t.result,'invalid')

    def test_demo_alternates(self):
        task=SaccadeTask()
        seen=set()
        for step in range(600):
            packet=task.update('Demo',step*.02,{})
            self.assertEqual(packet['valid'],1)
            if task.result:
                seen.add((task.condition,task.result))
        self.assertEqual(seen,{('Pro','correct'),('Anti','correct')})
        original={'valid':0}
        self.assertIs(task.update('Off',20.,original),original)
        self.assertEqual(task.activation(20.),{})


if __name__=='__main__':
    unittest.main()
