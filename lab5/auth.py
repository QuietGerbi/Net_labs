import hashlib
import hmac

MAX_FIELD = 255  


def _field(value, what):
    value = bytes(value)
    if not 1 <= len(value) <= MAX_FIELD:
        raise ValueError(f"{what}: длина должна быть от 1 до {MAX_FIELD} байт")
    return value


def parse_pair(text):
    user, sep, password = text.partition(":")
    if not sep:
        raise ValueError("ожидается формат USER:PASSWORD")
    return _field(user.encode("utf-8"), "имя пользователя"), _field(password.encode("utf-8"), "пароль")


def load_file(path):
    pairs = []
    with open(path, encoding="utf-8") as f:
        for lineno, line in enumerate(f, 1):
            line = line.rstrip("\r\n")
            if not line.strip() or line.lstrip().startswith("#"):
                continue
            try:
                pairs.append(parse_pair(line))
            except ValueError as e:
                raise ValueError(f"{path}:{lineno}: {e}") from None
    return pairs


class Credentials:

    def __init__(self, pairs):
        self._digests = {}
        for user, password in pairs:
            self._digests[_field(user, "имя пользователя")] = hashlib.sha256(_field(password, "пароль")).digest()
        if not self._digests:
            raise ValueError("не задано ни одной пары USER:PASSWORD")
        self._dummy = hashlib.sha256(b"\x00no-such-user\x00").digest()

    def __len__(self):
        return len(self._digests)

    def check(self, user, password):
        expected = self._digests.get(bytes(user))
        given = hashlib.sha256(bytes(password)).digest()
        known = expected is not None
        same = hmac.compare_digest(given, expected if known else self._dummy)
        return same and known
