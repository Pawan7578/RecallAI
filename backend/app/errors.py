"""Application exceptions mapped to structured JSON errors in main.py."""


class AppError(Exception):
    def __init__(self, status_code: int, code: str, message: str):
        super().__init__(message)
        self.status_code, self.code, self.message = status_code, code, message


class NotFoundError(AppError):
    def __init__(self, what: str = "Resource"):
        super().__init__(404, "not_found", f"{what} not found")


class ConfigError(AppError):
    def __init__(self, message: str):
        super().__init__(503, "not_configured", message)


class LLMError(AppError):
    def __init__(self, message: str):
        super().__init__(502, "upstream_error", message)
