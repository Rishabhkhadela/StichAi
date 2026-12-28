"""A small memory for results that several tries on one shape need again.

A key holds everything the result depends on, so a hit equals a new calculation. Nobody
may change a remembered value.
"""

import weakref

_ALL = weakref.WeakSet()


def forget_all():
    """Empty every such memory, for example at the end of a job in a lasting process."""
    for one in _ALL:
        one.items.clear()


class Recent:
    def __init__(self, keep):
        self.keep, self.items = keep, {}
        _ALL.add(self)

    def get(self, key, make):
        found = self.items.pop(key, None)
        if found is None:
            found = make()
        # The last entry used is the last one to go.
        self.items[key] = found
        while len(self.items) > self.keep:
            self.items.pop(next(iter(self.items)), None)
        return found
