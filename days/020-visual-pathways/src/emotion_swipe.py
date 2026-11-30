"""Detect a right-hand palm flip from the order of the knuckles."""
import numpy as np

class EmotionFlip:
    def __init__(self):
        self.samples = []
        self.side = 0
        self.last_seen = -float('inf')
        self.last_turn = -float('inf')

    def update(self, hand, stamp):
        if hand.shape != (21,3) or np.min(hand[[0,5,9,17],2]) < .25:
            return False
        if stamp <= self.last_seen:
            return False
        if stamp-self.last_seen > .55:
            self.side = 0
            self.samples.clear()
        self.last_seen = stamp
        wrist, index, middle, pinky = hand[[0,5,9,17],:2]
        axis = middle-wrist
        length = np.linalg.norm(axis)
        if length < .025:
            return False
        across = pinky-index
        facing = (axis[0]*across[1]-axis[1]*across[0])/(length*length)
        if abs(facing) < .23:
            self.samples.clear()
            return False
        side = 1 if facing > 0 else -1
        if side == self.side:
            self.samples.clear()
            return False
        self.samples.append(side)
        self.samples = self.samples[-2:]
        if self.samples != [side,side]:
            return False
        if self.side and stamp-self.last_turn < .32:
            return False
        changed = bool(self.side)
        self.side = side
        self.samples.clear()
        if changed:
            self.last_turn = stamp
        return changed

    def reset(self):
        self.side = 0
        self.samples.clear()

emotion_flip = EmotionFlip()

def turn_emotion_page(root):
    menu = root.par.Manualemotion
    pages = ['surprise','happiness','sadness','fear','anger','disgust','neutral']
    current = str(menu.eval()).lower() if root.par.Emotionmode.eval() == 'manual' else ''
    menu.val = pages[(pages.index(current)+1)%len(pages)] if current in pages else pages[0]
    root.par.Emotionmode.val = 'manual'
