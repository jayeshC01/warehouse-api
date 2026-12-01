class InvalidCredentialsException(Exception):
    pass


class AccountBlockedException(Exception):
    pass


class SessionExpiredException(Exception):
    pass


class LoginLockedException(Exception):
    def __init__(self, retry_after: int):
        super().__init__()
        self.retry_after = retry_after
