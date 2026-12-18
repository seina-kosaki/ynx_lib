import logging
import sys
import time
from pathlib import Path

if __package__ in (None, ""):
    sys.path.insert(0, str(Path(__file__).resolve().parents[3]))

from src.client.exceptions import (
    YNXClientError,
    YNXTransportError,
    YNXValidationError,
)
from src.client.types.common import StatusCode
from src.client.ynx_client import YNXClient, YNXError
from src.logging_config import setup_logging
from src.test_client._common._client_check import log_response
from src.test_client._common._stream_check import run_stream

logger = logging.getLogger(__name__)
CONFIG_PATH = Path(__file__).resolve().parents[3] / "configs" / "ynx.yaml"
STREAM_TIMEOUT = 5

# 読み取り対象の汎用I/Oアドレス（intまたはlist[int]）。対象設備に合わせて設定する。
# 取得可能な範囲・件数はIO契約に従い、確認コード側では検証しない。
ADDRESSES: int | list[int] = [10010, 10011, 10012]
# 書き込み先の汎用出力アドレス（int）。IO契約のSet可能範囲を確認して設定する。
# 入力信号、外部・専用信号は指定しない。
ADDRESS: int = 10010
# 書き込むuint32値（int）。対象信号の仕様と0〜4294967295の範囲に合わせる。
VALUE: int = 1
# ストリームrate（intまたはfloat、Hz、最大250）。Noneの場合はYAML設定をAPIが解決する。
RATE: int | float | None = None


def main() -> int:
    setup_logging()
    logger.warning("汎用出力を書き込みます。設備と周囲の安全を確認してください。")
    client: YNXClient | None = None
    result = 1
    failed = False

    def log_stream_response(
        response: tuple[StatusCode, int | None, list[int]],
        stream_logger: logging.Logger,
    ) -> None:
        nonlocal failed
        status, timestamp, values = response
        stream_logger.info("応答型: %s", type(response).__name__)
        log_response(
            stream_logger,
            "read_io_value_stream",
            status,
            timestamp,
            values=values,
        )
        failed |= status.code != 1

    try:
        client = YNXClient(CONFIG_PATH)

        status, timestamp, values = client.read_io_value(ADDRESSES)
        log_response(logger, "read_io_value", status, timestamp, values=values)
        failed |= status.code != 1

        started_at = time.monotonic()
        stream = client.read_io_value_stream(
            ADDRESSES,
            rate=RATE,
            timeout=STREAM_TIMEOUT,
        )
        if not run_stream(
            stream,
            logger,
            started_at=started_at,
            log_response=log_stream_response,
        ):
            raise RuntimeError("IOストリーム応答が0件です")

        status, timestamp, set_num = client.write_io_value(ADDRESS, VALUE)
        log_response(logger, "write_io_value", status, timestamp, set_num=set_num)
        failed |= status.code != 1
        result = int(failed)
    except YNXValidationError as exc:
        logger.error("初期化の入力または設定の検証に失敗しました: %s", exc)
    except YNXError as exc:
        logger.error(
            "%sに失敗しました: %s status=%r timestamp=%r",
            "初期化" if client is None else "YNXClient処理",
            exc,
            exc.status,
            exc.timestamp,
        )
    except YNXTransportError as exc:
        logger.error(
            "通信に失敗しました: API=%s status=%s code=%s",
            exc.api_name,
            exc.grpc_status_name,
            exc.grpc_status_code,
        )
    except YNXClientError as exc:
        logger.error(
            "%sに失敗しました: %s",
            "初期化" if client is None else "YNXClient処理",
            type(exc).__name__,
        )
    except OSError as exc:
        logger.error(
            "%sに失敗しました: %s",
            "初期化" if client is None else "ファイル操作",
            type(exc).__name__,
        )
    except KeyboardInterrupt:
        logger.error(
            "%sが中断されました。設備の状態を確認してください。",
            "初期化" if client is None else "実機確認",
        )
    except Exception as exc:  # noqa: BLE001
        logger.error(
            "%sに失敗しました: %s",
            "初期化" if client is None else "YNXClient処理",
            type(exc).__name__,
        )
    finally:
        if client is not None:
            try:
                client.close()
            except YNXError as exc:
                logger.error(
                    "接続終了に失敗しました: %s status=%r timestamp=%r",
                    exc,
                    exc.status,
                    exc.timestamp,
                )
                result = 1
            except (YNXClientError, OSError) as exc:
                logger.error("接続終了に失敗しました: %s", type(exc).__name__)
                result = 1
            except KeyboardInterrupt:
                logger.error("接続終了が中断されました。")
                result = 1
            except Exception as exc:  # noqa: BLE001
                logger.error("接続終了に失敗しました: %s", type(exc).__name__)
                result = 1
    return result


if __name__ == "__main__":
    sys.exit(main())
