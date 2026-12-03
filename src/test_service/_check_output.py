from dataclasses import fields


def display_response(logger, api, response):
    text = f"API: {api}\n応答型: {type(response).__name__}"
    for field in fields(response):
        text += f"\n{field.name}: {getattr(response, field.name)!r}"
    print(text)
    logger.info("%s", text)


def display_stream(logger, api, stream, count):
    iterator = iter(stream)
    for _ in range(count):
        try:
            response = next(iterator)
        except StopIteration:
            logger.error("指定件数に達する前にストリームが終了しました。")
            return 1
        display_response(logger, api, response)
    return 0
