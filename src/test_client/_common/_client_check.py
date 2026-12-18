import logging

from src.client.types.common import StatusCode


def is_success(status: object) -> bool:
    """公開statusが整数値1か判定する。"""
    code = getattr(status, "code", None)
    return type(code) is int and code == 1


def log_response(
    logger: logging.Logger,
    operation: str,
    status: StatusCode,
    timestamp: int | None,
    **fields: object,
) -> None:
    """公開応答を共通形式でログ出力する。"""
    logger.info("%s: status: %r", operation, status)
    logger.info("%s: timestamp: %r", operation, timestamp)
    for name, value in fields.items():
        logger.info("%s: %s: %r", operation, name, value)
