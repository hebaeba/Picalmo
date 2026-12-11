"""Bounded project snapshots; no source media or GUI objects are copied."""
from copy import deepcopy

class History:
    def __init__(self, project, limit=100):
        self.limit=limit
        self.reset(project)

    def reset(self, project, selected=0):
        self.past=[]; self.future=[]
        self.current=(deepcopy(project),selected)
        self.saved=deepcopy(project)

    def record(self, project, selected=0):
        if project==self.current[0]:
            self.current=(self.current[0],selected)
            return False
        self.past.append(self.current)
        self.past=self.past[-self.limit:]
        self.current=(deepcopy(project),selected)
        self.future.clear()
        return True

    def undo(self):
        if not self.past:return None
        self.future.append(self.current);self.current=self.past.pop()
        return deepcopy(self.current)

    def redo(self):
        if not self.future:return None
        self.past.append(self.current);self.current=self.future.pop()
        return deepcopy(self.current)

    def mark_saved(self):self.saved=deepcopy(self.current[0])
    @property
    def dirty(self):return self.current[0]!=self.saved
