"""A small memory for results that several tries on one shape need again.

A key holds everything the result depends on, so a hit equals a new calculation. Nobody
may change a remembered value.
"""


class Recent:
    def __init__(self, keep):
        self.keep, self.items = keep, {}

    def get(self, key, make):
        found = self.items.pop(key, None)
        if found is None:
            found = make()
        # The last entry used is the last one to go.
        self.items[key] = found
        while len(self.items) > self.keep:
            self.items.pop(next(iter(self.items)), None)
        return found
