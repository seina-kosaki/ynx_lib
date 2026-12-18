import time

from .exceptions import YNXTransportError, YNXValidationError
from .services.job_control import JobStartResponse, WaitForJobEndResponse
from .ynx_client import YNXClient, YNXError, _check


class _JobOperations:
    """ジョブ開始・完了待ちの処理を管理します。"""

    def __init__(self, client: YNXClient) -> None:
        self._owner = client
        self._last_job_start: float | None = None

    def start_job(
        self, job_name: str, line_no: int | None
    ) -> JobStartResponse:
        client = self._owner
        if line_no is None:
            line_no = client._job_line_no
        response = client._rpc(
            "ジョブ開始", client.jobs_service.start_job, args=(job_name, line_no)
        )
        self._last_job_start = time.monotonic()
        return JobStartResponse(response.status, response.timestamp)

    def wait_job_end(
        self, task_no: int | None, wait_time: int | None, timeout: float | None
    ) -> WaitForJobEndResponse:
        client = self._owner
        if task_no is None:
            task_no = client._job_task_no
        if wait_time is None:
            wait_time = client._job_wait_time
        if type(task_no) is not int:
            raise YNXValidationError("task_no はint型で指定してください")
        if self._last_job_start is not None:
            deadline = self._last_job_start + 0.3
            while True:
                remaining = deadline - time.monotonic()
                if remaining <= 0:
                    break
                time.sleep(remaining)
        try:
            response = client.jobs_service.wait_for_job_end(
                task_no, wait_time, timeout=timeout
            )
        except YNXTransportError as exc:
            raise YNXError("ジョブ終了待機 の通信に失敗しました") from exc
        if response.status.code != 9:
            _check(response, "ジョブ終了待機")
        return WaitForJobEndResponse(response.status, response.timestamp)
