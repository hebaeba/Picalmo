"""A horizontal size control paired with an editable numeric field."""
import math
import tkinter as tk
from tkinter import ttk


class SizeSlider(ttk.Scale):
    def __init__(self, parent, value, maximum, minimum=1, decimals=0):
        self.position = tk.DoubleVar(parent, minimum)
        self.upper = maximum
        self.minimum = minimum
        self.value = value
        self.decimals = decimals
        super().__init__(parent, orient='horizontal', length=170, from_=minimum,
                         to=maximum, variable=self.position, command=self.slide)
        self.trace = value.trace_add('write', self.sync)
        self.bind('<Destroy>', self.detach)
        self.sync()

    def detach(self, event):
        if event.widget is self:
            self.value.trace_remove('write', self.trace)

    def sync(self, *_):
        try:
            number = float(self.value.get())
        except ValueError:
            return
        if math.isfinite(number) and number >= self.minimum:
            self.configure(to=max(self.upper, number))
            self.position.set(number)

    def slide(self, position):
        self.value.set(f'{float(position):.{self.decimals}f}')
