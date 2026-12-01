class LocationNotFoundException(Exception):
    pass


class NotAStorageLocationException(Exception):
    pass


class LocationOccupiedException(Exception):
    pass


class LocationEmptyException(Exception):
    pass


class PalletAlreadyInStockException(Exception):
    def __init__(self, field: str):
        super().__init__()
        self.field = field


class ShuttleNotFoundException(Exception):
    pass


class PalletChangedException(Exception):
    pass
