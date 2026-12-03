import math

from ..exceptions import YNXValidationError


_FLOAT32_MAX = float.fromhex("0x1.fffffep+127")


def validate_rate(rate):
    if isinstance(rate, bool) or not isinstance(rate, (int, float)):
        raise YNXValidationError("rate は数値で指定してください")
    if rate < -_FLOAT32_MAX or rate > _FLOAT32_MAX:
        raise YNXValidationError("rate は float32 の範囲内で指定してください")
    if not math.isfinite(rate):
        raise YNXValidationError("rate は有限値で指定してください")
    if rate > 250:
        raise YNXValidationError("rate は最大 250Hz です")
