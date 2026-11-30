"""Bounded private diagnostic stream for automatic Cobra sessions only."""


class BoundedTrace:
    """Keep the newest two complete-line segments, at most 4 MiB each."""
    def __init__(self, path, limit=4 * 1024 * 1024):
        self.path = path
        self.previous = path.with_name(path.name + '.1')
        self.limit = limit
        self.size = 0
        self.file = None

    def __enter__(self):
        self.file = self.path.open('xb')
        return self

    def __exit__(self, *_):
        self.file.close()

    def write(self, line):
        data = line.encode('utf-8')
        if len(data) > self.limit:
            raise ValueError('Cobra diagnostic record exceeds segment limit')
        if self.size + len(data) > self.limit:
            self.file.close()
            self.path.replace(self.previous)
            self.file = self.path.open('xb')
            self.size = 0
        self.file.write(data)
        self.size += len(data)

    def flush(self):
        self.file.flush()
