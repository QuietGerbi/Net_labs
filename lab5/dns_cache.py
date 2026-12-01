import time
from collections import OrderedDict

_A = 1
_CNAME = 5
_OTHER = {_A: _CNAME, _CNAME: _A}
MAX_CHAIN = 16


class DnsCache:

    def __init__(self, max_entries, max_ttl, clock=time.monotonic):
        self.max_entries = max_entries
        self.max_ttl = max_ttl
        self._clock = clock
        self._items = OrderedDict()  

    def __len__(self):
        return len(self._items)

    def _store(self, rtype, name, value, ttl, now):
        key = (rtype, name)


        self._items.pop((_OTHER[rtype], name), None)
        ttl = min(ttl, self.max_ttl)
        if ttl <= 0:
            self._items.pop(key, None)  
            return
        self._items[key] = (value, now + ttl)
        self._items.move_to_end(key)
        while len(self._items) > self.max_entries:
            self._items.popitem(last=False)

    def _live(self, key, now):
        item = self._items.get(key)
        if item is None:
            return None
        value, expires = item
        if expires <= now:
            del self._items[key]
            return None
        return value

    def put(self, answer):
        if self.max_entries <= 0 or not answer.addresses:
            return
        now = self._clock()
        for owner, target, ttl in answer.cnames:
            self._store(_CNAME, owner, target, ttl, now)
        self._store(_A, answer.a_name, tuple(answer.addresses), answer.a_ttl, now)

    def get(self, name):
        now = self._clock()
        keys = []
        seen = set()
        current = name
        for _ in range(MAX_CHAIN + 1):
            if current in seen:
                return None
            seen.add(current)
            target = self._live((_CNAME, current), now)
            if target is not None:
                keys.append((_CNAME, current))
                current = target
                continue
            addrs = self._live((_A, current), now)
            if addrs is None:
                return None
            keys.append((_A, current))
            for key in keys:
                self._items.move_to_end(key)
            return list(addrs)
        return None
