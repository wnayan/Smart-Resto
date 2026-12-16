from fastapi import HTTPException, status


class AppException(HTTPException):
    """Base application exception producing consistent error payloads."""

    def __init__(
        self,
        status_code: int,
        detail: str,
        error_code: str = "APPLICATION_ERROR",
    ) -> None:
        super().__init__(
            status_code=status_code,
            detail={"error_code": error_code, "message": detail},
        )


class NotFoundException(AppException):
    def __init__(self, resource: str, identifier: object = "") -> None:
        msg = f"{resource} not found" if not identifier else f"{resource} ({identifier}) not found"
        super().__init__(status.HTTP_404_NOT_FOUND, msg, "NOT_FOUND")


class ConflictException(AppException):
    def __init__(self, detail: str) -> None:
        super().__init__(status.HTTP_409_CONFLICT, detail, "CONFLICT")


class BadRequestException(AppException):
    def __init__(self, detail: str) -> None:
        super().__init__(status.HTTP_400_BAD_REQUEST, detail, "BAD_REQUEST")


class UnauthorizedException(AppException):
    def __init__(self, detail: str = "Invalid or expired authentication credentials") -> None:
        super().__init__(status.HTTP_401_UNAUTHORIZED, detail, "UNAUTHORIZED")


class ForbiddenException(AppException):
    def __init__(self, detail: str = "You do not have permission to perform this action") -> None:
        super().__init__(status.HTTP_403_FORBIDDEN, detail, "FORBIDDEN")
