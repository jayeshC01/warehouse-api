from dataclasses import dataclass, field

from warehouse.common.request_logging_filter import current_request_id


@dataclass
class ErrorResponse:
    code: str
    message: str
    requestId: str = field(default_factory=current_request_id)
