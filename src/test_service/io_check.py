import logging
import sys
from pathlib import Path

if __package__ in (None, ""):
    sys.path.insert(0, str(Path(__file__).resolve().parents[2]))

from src.client.exceptions import YNXTransportError, YNXValidationError
from src.client.rcs_client import RCSClient
from src.client.services.io import IOWrite
from src.logging_config import setup_logging

logger = logging.getLogger(__name__)
TIMEOUT = 5

# F5実行前に設備の値を設定する。全APIを実行し、汎用OUTを書き換える。
# 書込み前に安全と信号を確認する。応答に秘密値を含めないこと。
# ADDRESSES: list[int]。汎用IN 10〜5127または汎用OUT 10010〜15127。
# Getは最大256件、Streamは最大253件。値とアドレスの対応順は保証されない。
ADDRESSES: list[int] = []
# WRITES: list[IOWrite]。汎用OUT 10010〜15127とuint32値0〜4294967295。
# 例値を使わず、対象信号を確認して IOWrite(address=..., value=...) を設定する。
WRITES: list[IOWrite] = []
# RATE: intまたはfloat、Hz、最大250。短いパルスを取りこぼす場合がある。
RATE = 10
# COUNT: 正のint。Streamで表示して終了する応答件数。timeoutは全体で5秒。
COUNT = 3


def main() -> int:
    """IOの取得、ストリーム取得、書込みを順に実行する。

    Returns:
        int: 成功時は0、中断または処理済みの失敗時は1。
    """
    setup_logging()
    client = None
    try:
        client = RCSClient()
        io = client.io

        status, timestamp, values = io.get_io_status(addresses=ADDRESSES, timeout=TIMEOUT)
        logger.info("API: get_io_status / 応答型: GetIOStatusResponse")
        logger.info("status: StatusCode = %r", status)
        logger.info("timestamp: int | None = %r", timestamp)
        logger.info("values: list[int] = %r", values)

        stream = io.get_io_status_stream(addresses=ADDRESSES, rate=RATE, timeout=TIMEOUT)
        try:
            iterator = iter(stream)
            for _ in range(COUNT):
                status, timestamp, values = next(iterator)
                logger.info("API: get_io_status_stream / 応答型: GetIOStatusStreamResponse")
                logger.info("status: StatusCode = %r", status)
                logger.info("timestamp: int | None = %r", timestamp)
                logger.info("values: list[int] = %r", values)
        finally:
            stream.cancel()

        status, timestamp, set_num = io.set_io_status(writes=WRITES, timeout=TIMEOUT)
        logger.info("API: set_io_status / 応答型: SetIOStatusResponse")
        logger.info("status: StatusCode = %r", status)
        logger.info("timestamp: int | None = %r", timestamp)
        logger.info("set_num: int = %r", set_num)
        return 0
    except KeyboardInterrupt:
        logger.error("操作が中断されました。")
        return 1
    except YNXTransportError as exc:
        logger.error("通信に失敗しました: API=%s status=%s code=%s",
                     exc.api_name, exc.grpc_status_name, exc.grpc_status_code)
        return 1
    except YNXValidationError:
        logger.error("入力が契約に適合しません。設定値を確認してください。")
        return 1
    except StopIteration:
        logger.error("指定件数に達する前にストリームが終了しました。")
        return 1
    except Exception as exc:
        logger.error("予期しない失敗のため停止します: %s", type(exc).__name__)
        raise
    finally:
        if client is not None:
            client.close()


if __name__ == "__main__":
    sys.exit(main())
