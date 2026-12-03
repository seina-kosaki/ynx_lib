"""既存サービスの仕様書修正への適合性チェック結果"""

# 修正内容と既存サービスの対応状況

## 1. 公開型名の変更（位置型）
- 仕様書の変更：`CartesianPosition` → `CartesianPos` など
- 既存コードの影響：**なし**
  - 既存サービス（AlarmControl, IO, JobControl, Mode）は位置型を使用していない
  - RealtimeMonitorService のみが位置型を使用し、既に `PulsePos`, `AxesPos`, `CartesianPos` を使用している

## 2. 新規型定義（PosConfig系 enum）
- 仕様書追加：`PosConfigSide`, `PosConfigElbow`, `PosConfigFlip`, `PosConfigAngle180`
- 既存コードの影響：**なし**
  - これらは RealtimeMonitor のみで使用される専用型
  - `src/client/types/position.py` に既に実装済み

## 3. ストリーム型仕様の新規セクション
- 仕様書追加：インターフェース（__iter__, cancel(), __enter__, __exit__）、動作、使用例
- 既存コードの影響：**あり（要注意）**
  - IO API の `IOStatusStream` が実装している:
    - ✓ __iter__ / __next__
    - ✓ cancel()
    - ✗ __enter__ / __exit__ (with コンテキストマネージャー未対応)
  - RealtimeMonitorService の `RealtimeMonitorStream[T]` が実装している:
    - ✓ __iter__
    - ✓ cancel()
    - ✓ __enter__ / __exit__
  
  **結論**: IO API の IOStatusStream を修正すべき

## 4. サービス実装工程（共通規約）ポイント 5 の補足
- 仕様書補足：stream RPC のテスト項目を明確化
- 既存コードの影響：**なし**（指針の補足のため）

## 5. RealtimeMonitor セクションの詳細化
- 仕様書詳細化：RPC の種類、必須/optional 引数の明記
- 既存コードの影響：**なし**
  - RealtimeMonitorService 実装が仕様と完全に整合している

## 修正が必要なサービス

### 優先度: 中 - IO API (`IOStatusStream`)

現状コード（`src/client/services/io.py`、Line 149-175）:
```python
class IOStatusStream(Iterator[GetIOStatusStreamResponse]):
    """反復とcancel()に対応する公開IO状態ストリーム。"""

    def __init__(self, stream: Any):
        self._stream = stream

    def __iter__(self) -> "IOStatusStream":
        return self

    def __next__(self) -> GetIOStatusStreamResponse:
        # ... 実装

    def cancel(self) -> bool:
        """ストリームをキャンセルする。"""
        return self._stream.cancel()
```

**必要な修正**:
1. `__enter__()` と `__exit__()` メソッドを追加
2. `Generic[T]` パターンへの移行（オプション）
3. 仕様との整合を確認

修正案:
```python
class IOStatusStream(Iterator[GetIOStatusStreamResponse]):
    """反復とcancel()に対応する公開IO状態ストリーム。with コンテキストマネージャー対応。"""

    def __init__(self, stream: Any):
        self._stream = stream
        self._cancelled = False

    def __iter__(self) -> "IOStatusStream":
        return self

    def __next__(self) -> GetIOStatusStreamResponse:
        if self._cancelled:
            raise StopIteration
        try:
            response = next(self._stream)
        except grpc.RpcError as exc:
            raise _transport_error("GetIOStatusStream", exc) from exc
        return GetIOStatusStreamResponse(
            values=[item.value for item in response.io_response],
            status=_io_status(
                response.status,
                io_api_pb2.GetIOStatusStreamResponse.Status,
            ),
            timestamp=_io_timestamp(response),
        )

    def cancel(self) -> None:
        """ストリームをキャンセルする。"""
        self._cancelled = True
        if hasattr(self._stream, 'cancel'):
            self._stream.cancel()

    def __enter__(self) -> "IOStatusStream":
        return self

    def __exit__(self, exc_type, exc_val, exc_tb) -> None:
        self.cancel()
```

---

## 結論

✓ **既存実装コードの大部分は修正不要**
  - AlarmControl, JobControl, Mode: 位置型/ストリーム型を使用していないため無関係
  - RealtimeMonitor: 仕様と完全に整合している

⚠️ **修正検討対象**: IO API (`IOStatusStream`)
  - `with` コンテキストマネージャー対応を追加して、仕様との整合性を高めると良い
  - ただし、既存機能への破壊的変更ではない（互換性を保つ）

---

## 推奨アクション

1. **IO API の IOStatusStream に `__enter__()` と `__exit__()` を追加** (優先度: 中)
   - 仕様書で定義されたストリーム型インターフェースと整合させる
   - 既存コードの破壊的変更ではない（メソッド追加のみ）

2. **他のサービスは修正不要**
   - 次回以降の新規サービス実装時は、本仕様書の「ストリーム型仕様」を参照する
