from collections import deque
class FullTurn:
    def __init__(self,start):
        self.value=self.base=float(start)
        self.locked=self.engaged=False
        self.degrees=0.
        self.press=None
        self.recent=deque()
    def hold(self):
        self.press=None
        self.recent.clear()
        if not self.locked:self.engaged=False
    def update(self,ratio,full,now):
        u=min(1.,max(0.,(ratio-.16)/(full-.16)))
        if self.press is None and ratio<=.20:
            self.press=now
            self.fresh_start=not self.engaged and not self.locked
            if self.engaged and not self.locked and self.recent:
                # Restore the angle just before the closing motion.
                for t,angle in reversed(self.recent):
                    if now-t>.20:break
                    self.value=angle
                    if now-t>=.115:break
                self.degrees=self.value-self.base
            self.recent.clear()
        if self.press is not None:
            long=now-self.press>=.38
            if ratio<.32:
                if long:
                    self.locked=False
                    self.engaged=True
                    self.value=self.base
                    self.degrees=0.
                return self.value
            self.press=None
            if long or self.fresh_start:
                self.locked=False
                self.engaged=True
                self.value=self.base
                self.degrees=0.
            else:
                self.locked=not self.locked
                if not self.locked:
                    self.engaged=True
                    self.base=self.value-360.*u
                    self.degrees=360.*u
                return self.value
        if self.engaged and not self.locked:
            self.degrees=360.*u
            self.value=self.base+self.degrees
            self.recent.append((now,self.value))
            while self.recent and now-self.recent[0][0]>.22:self.recent.popleft()
        return self.value
