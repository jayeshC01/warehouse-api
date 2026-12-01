from django.contrib.auth.hashers import check_password, make_password

# Compared against when the username doesn't exist so the response time is the same
_DUMMY_HASH = make_password("dummy-password-for-timing")


MIN_LENGTH = 12
MAX_LENGTH = 128


def policy_violations(raw_password: str) -> list[str]:
    violations = []
    if len(raw_password) < MIN_LENGTH:
        violations.append(f"Must be at least {MIN_LENGTH} characters long (it has {len(raw_password)}).")
    if len(raw_password) > MAX_LENGTH:
        violations.append(f"Must be at most {MAX_LENGTH} characters long (it has {len(raw_password)}).")
    if any(ch.isspace() for ch in raw_password):
        violations.append("Must not contain spaces.")
    return violations


def encode(raw_password: str) -> str:
    return make_password(raw_password)


def matches(raw_password: str, password_hash: str | None) -> bool:
    if password_hash is None:
        check_password(raw_password, _DUMMY_HASH)
        return False
    return check_password(raw_password, password_hash)
