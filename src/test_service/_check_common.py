import logging
from dataclasses import fields

from src.client.exceptions import YNXTransportError, YNXValidationError
from src.logging_config import setup_logging


def run(client_factory, service_name, api_name, arguments, count=None):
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

        def display(response):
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
