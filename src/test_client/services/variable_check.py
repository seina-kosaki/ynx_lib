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

# 全APIに使用する変数番号（int32）。読み書きする設備上の番号を設定する。
NO: int = 0
# BYTE値（uint32相当のint、0〜4294967295）。
B_VALUE: int = 1
# INTEGER値（int32）。
I_VALUE: int = 10
# DOUBLE値（int32。浮動小数点数ではない）。
D_VALUE: int = 10
# REAL値（float。bool不可。契約に従い非有限値もAPIへ渡す）。
R_VALUE: float = 1
# STRING値（str、UTF-8化後48バイト以下）。
S_VALUE: str = "test"
# 全変数ストリームのrate（intまたはfloat、Hz、最大250）。
# Noneの場合はYAML設定を使用する。
RATE: int | float | None = None


def main() -> int:
    setup_logging()
    logger.warning("変数を書き込みます。設備と周囲の安全を確認してください。")
    client: YNXClient | None = None
    result = 1
    failed = False

    def log_stream_response(
        response: tuple[StatusCode, int | None, int | float | str],
        stream_logger: logging.Logger,
    ) -> None:
        nonlocal failed
        status, timestamp, value = response
        response_type = type(response).__name__
        stream_logger.info("応答型: %s", response_type)
        log_response(
            stream_logger,
            response_type,
            status,
            timestamp,
            value=value,
        )
        failed |= status.code != 1

    try:
        client = YNXClient(CONFIG_PATH)

        status, timestamp, byte_value = client.read_b_value(NO)
        log_response(logger, "read_b_value", status, timestamp, value=byte_value)
        failed |= status.code != 1
        started_at = time.monotonic()
        byte_stream = client.read_b_value_stream(NO, rate=RATE, timeout=5)
        if not run_stream(
            byte_stream, logger, started_at=started_at, log_response=log_stream_response
        ):
            raise RuntimeError("BYTEストリーム応答が0件です")
        status, timestamp = client.write_b_value(NO, B_VALUE)
        log_response(logger, "write_b_value", status, timestamp)
        failed |= status.code != 1

        status, timestamp, integer_value = client.read_i_value(NO)
        log_response(logger, "read_i_value", status, timestamp, value=integer_value)
        failed |= status.code != 1
        started_at = time.monotonic()
        integer_stream = client.read_i_value_stream(NO, rate=RATE, timeout=5)
        if not run_stream(
            integer_stream,
            logger,
            started_at=started_at,
            log_response=log_stream_response,
        ):
            raise RuntimeError("INTEGERストリーム応答が0件です")
        status, timestamp = client.write_i_value(NO, I_VALUE)
        log_response(logger, "write_i_value", status, timestamp)
        failed |= status.code != 1

        status, timestamp, double_value = client.read_d_value(NO)
        log_response(logger, "read_d_value", status, timestamp, value=double_value)
        failed |= status.code != 1
        started_at = time.monotonic()
        double_stream = client.read_d_value_stream(NO, rate=RATE, timeout=5)
        if not run_stream(
            double_stream,
            logger,
            started_at=started_at,
            log_response=log_stream_response,
        ):
            raise RuntimeError("DOUBLEストリーム応答が0件です")
        status, timestamp = client.write_d_value(NO, D_VALUE)
        log_response(logger, "write_d_value", status, timestamp)
        failed |= status.code != 1

        status, timestamp, real_value = client.read_r_value(NO)
        log_response(logger, "read_r_value", status, timestamp, value=real_value)
        failed |= status.code != 1
        started_at = time.monotonic()
        real_stream = client.read_r_value_stream(NO, rate=RATE, timeout=5)
        if not run_stream(
            real_stream, logger, started_at=started_at, log_response=log_stream_response
        ):
            raise RuntimeError("REALストリーム応答が0件です")
        status, timestamp = client.write_r_value(NO, R_VALUE)
        log_response(logger, "write_r_value", status, timestamp)
        failed |= status.code != 1

        status, timestamp, string_value = client.read_s_value(NO)
        log_response(logger, "read_s_value", status, timestamp, value=string_value)
        failed |= status.code != 1
        started_at = time.monotonic()
        string_stream = client.read_s_value_stream(NO, rate=RATE, timeout=5)
        if not run_stream(
            string_stream,
            logger,
            started_at=started_at,
            log_response=log_stream_response,
        ):
            raise RuntimeError("STRINGストリーム応答が0件です")
        status, timestamp = client.write_s_value(NO, S_VALUE)
        log_response(logger, "write_s_value", status, timestamp)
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
    except NameError as exc:
        logger.error(
            "設備入力 %s が未設定です。スクリプト内で設定してください。",
            exc.name,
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
