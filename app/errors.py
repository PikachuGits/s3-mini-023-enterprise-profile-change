from __future__ import annotations

from typing import Any

from fastapi import HTTPException


class ContractError(HTTPException):
    """HTTP error with a stable machine-readable contract code."""

    def __init__(
        self,
        status_code: int,
        error_code: str,
        message: str,
        errors: list[dict[str, Any]] | None = None,
    ) -> None:
        detail: dict[str, Any] = {"error_code": error_code, "message": message}
        if errors:
            detail["errors"] = errors
        super().__init__(status_code=status_code, detail=detail)
