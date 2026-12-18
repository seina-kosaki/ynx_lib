import logging
from collections.abc import Callable
from dataclasses import fields
from typing import Any

from src.client.exceptions import YNXTransportError, YNXValidationError
from src.logging_config import setup_logging


def run(
    client_factory: Callable[[], Any],
    service_name: str,
    api_name: str,
    arguments: Callable[[], dict[str, Any]],
    count: int | None = None,
) -> int:
    """指定したAPIを呼び出し、応答を表示して接続を閉じる。

    Args:
        client_factory (Callable[[], Any]): クライアントを生成する関数。

        service_name (str): クライアント上のサービス属性名。

        api_name (str): サービス上のAPI属性名。

        arguments (Callable[[], dict[str, Any]]): APIのキーワード引数を生成する関数。

        count (int | None): ストリームの表示件数。Noneなら単一応答を表示する。

    Returns:
        int: 成功時は0、処理できなかった場合は1。
    """
    setup_logging()
    logger = logging.getLogger(__name__)
    client = None
    stream = None
    try:
        client = client_factory()
        method = getattr(getattr(client, service_name), api_name)
        kwargs = arguments()
        logger.info("%s を実行します。実機結果は利用者が判定してください。", api_name)
        result = method(**kwargs, timeout=5)

        def display(response: Any) -> None:
            text = f"API: {api_name}\n応答型: {type(response).__name__}"
            for field in fields(response):
                text += f"\n{field.name}: {getattr(response, field.name)!r}"
            print(text)
            logger.info("%s", text)

        if count is None:
            display(result)
        else:
            stream = result
            iterator = iter(stream)
            for _ in range(count):
                try:
                    response = next(iterator)
                except StopIteration:
                    logger.error("指定件数に達する前にストリームが終了しました。")
                    return 1
                display(response)
        return 0
    except KeyboardInterrupt:
        logger.error("操作が中断されました。")
        return 1
    except YNXTransportError as exc:
        logger.error("通信に失敗しました: API=%s status=%s code=%s",
                     exc.api_name, exc.grpc_status_name, exc.grpc_status_code)
        return 1
    except YNXValidationError as exc:
        logger.error("入力が契約に適合しません: %s", exc)
        return 1
    finally:
        try:
            if stream is not None:
                stream.cancel()
        finally:
            if client is not None:
                client.close()
