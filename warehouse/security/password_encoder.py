from django.contrib.auth.hashers import check_password, make_password

# Compared against when the username doesn't exist so the response time is the same
_DUMMY_HASH = make_password("dummy-password-for-timing")


def encode(raw_password: str) -> str:
    return make_password(raw_password)


def matches(raw_password: str, password_hash: str | None) -> bool:
    if password_hash is None:
        check_password(raw_password, _DUMMY_HASH)
        return False
    return check_password(raw_password, password_hash)
