class ApiError(Exception):
    """Application error that can be returned as a JSON API response."""

    def __init__(self, status_code: int, code: str, message: str):
        super().__init__(message)
        self.status_code = status_code
        self.code = code
        self.message = message


class BadRequest(ApiError):
    def __init__(self, code: str, message: str):
        super().__init__(400, code, message)


class NotFound(ApiError):
    def __init__(self, code: str, message: str):
        super().__init__(404, code, message)


class Conflict(ApiError):
    def __init__(self, code: str, message: str):
        super().__init__(409, code, message)

