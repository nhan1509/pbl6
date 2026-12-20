class OffsetFilter:
    def __init__(self, alpha):
        self.alpha = alpha
        self.value = None

    def reset(self):
        self.value = None

    def update(self, offset):
        if self.value is None:
            self.value = offset
        else:
            self.value += self.alpha * (offset - self.value)
        return self.value
