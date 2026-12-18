import logging
from collections.abc import Iterable
from dataclasses import fields
from typing import Any


def display_response(logger: logging.Logger, api: str, response: Any) -> None:
    """応答のデータクラスフィールドを画面とログに表示する。

    Args:
        logger (logging.Logger): 出力先のロガー。

        api (str): 表示するAPI名。

        response (Any): 表示するデータクラスのインスタンス。
    """
    text = f"API: {api}\n応答型: {type(response).__name__}"
    for field in fields(response):
        text += f"\n{field.name}: {getattr(response, field.name)!r}"
    print(text)
    logger.info("%s", text)


def display_stream(
    logger: logging.Logger, api: str, stream: Iterable[Any], count: int
) -> int:
    """ストリームから指定件数の応答を表示する。終了処理は呼び出し側が行う。

    Args:
        logger (logging.Logger): 出力先のロガー。

        api (str): 表示するAPI名。

        stream (Iterable[Any]): データクラス応答を生成するストリーム。

        count (int): 表示する応答件数。

    Returns:
        int: 指定件数を表示した場合は0、途中で終了した場合は1。
    """
    iterator = iter(stream)
    for _ in range(count):
        try:
            response = next(iterator)
        except StopIteration:
            logger.error("指定件数に達する前にストリームが終了しました。")
            return 1
        display_response(logger, api, response)
    return 0
