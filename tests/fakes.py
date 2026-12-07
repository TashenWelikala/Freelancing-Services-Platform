class FakeRow:
    def __init__(self, *values, **fields):
        self._values = values
        self._fields = fields
        for name, value in fields.items():
            setattr(self, name, value)

    def __getitem__(self, index):
        if isinstance(index, str):
            return self._fields[index]
        values = self._values or tuple(self._fields.values())
        return values[index]


class FakeCursor:
    def __init__(self, one=None, many=None):
        self.one = list(one or [])
        self.many = list(many or [])
        self.calls = []

    def execute(self, statement, *parameters):
        self.calls.append((statement, parameters))
        return self

    def fetchone(self):
        return self.one.pop(0) if self.one else None

    def fetchall(self):
        return self.many.pop(0) if self.many else []


class FakeConnection:
    def __init__(self, one=None, many=None):
        self.fake_cursor = FakeCursor(one=one, many=many)
        self.commits = 0
        self.rollbacks = 0
        self.closed = 0

    def cursor(self):
        return self.fake_cursor

    def commit(self):
        self.commits += 1

    def rollback(self):
        self.rollbacks += 1

    def close(self):
        self.closed += 1


def row(*values, **fields):
    return FakeRow(*values, **fields)
