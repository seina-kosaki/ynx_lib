"""
File: logger_setup.py
Author: Tomoki Noguchi
Adress: Tomoki.Noguchi@yaskawa.co.jp
Date: 2026-04-10
Version: 1.0.0
Description: エラーコードのlogを出力する
"""
import logging
import traceback
from logging import Logger
from pathlib import Path

# 時間が欲しければ %(asctime)s を冒頭に
_LOG_FORMAT = "%(asctime)s [%(levelname)s] %(name)s: %(message)s"


def setup_logging(
    log_file: str = "logs/app.log",
    level: int = logging.INFO,
) -> None:
    """アプリ全体のロギング設定を初期化する。

    root logger に対して、標準出力とファイル出力のハンドラを設定する。
    すでにハンドラが設定済みの場合は、重複登録を避けるため何もしない。

    Args:
        log_file (str): ログファイルの保存先。
        level (int): root logger に設定するログレベル。
    """
    root_logger = logging.getLogger()

    if root_logger.handlers:
        return

    log_path = Path(log_file)
    log_path.parent.mkdir(parents=True, exist_ok=True)

    formatter = logging.Formatter(_LOG_FORMAT)

    file_handler = logging.FileHandler(log_path, encoding="utf-8")
    file_handler.setLevel(logging.INFO)
    file_handler.setFormatter(formatter)

    stream_handler = logging.StreamHandler()
    stream_handler.setLevel(level)
    stream_handler.setFormatter(formatter)

    root_logger.setLevel(logging.INFO)
    root_logger.addHandler(file_handler)
    root_logger.addHandler(stream_handler)


def get_logger(name: str) -> Logger:
    """指定名のロガーを返す。

    Args:
        name (str): ロガー名。

    Returns:
        Logger: 取得したロガー。
    """
    return logging.getLogger(name)


def log_exception(logger: Logger, err: Exception, message: str = "Exception occurred") -> None:
    """例外情報を整形してロガーへ出力する。

    例外メッセージに加えて、各スタックフレームを path:line 形式で出力し、
    最後に完全な traceback も記録する。

    Args:
        logger (Logger): 出力先ロガー。
        err (Exception): 捕捉した例外。
        message (str): 先頭に出力する補足メッセージ。
    """
    logger.error("%s: %s", message, err)

    tb_summary = traceback.extract_tb(err.__traceback__)
    for frame in tb_summary:
        abs_path = Path(frame.filename).resolve()
        logger.error(
            "%s:%s in %s | %s",
            abs_path,
            frame.lineno,
            frame.name,
            frame.line,
        )

    formatted_traceback = "".join(
        traceback.format_exception(type(err), err, err.__traceback__),
    )
    logger.error("Full traceback:\n%s", formatted_traceback)
