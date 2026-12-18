# YNX Pythonライブラリ

YNXコントローラーのgRPCサービスをPythonから利用するライブラリです。低レイヤの`RCSClient`と、設定・複数操作をまとめる`YNXClient`を提供します。

## 公開APIのインポート

配布パッケージでは`ynx_lib`をimportルートとして公開します。以下はパッケージをインストールした環境での例です。

```python
from ynx_lib import RCSClient, YNXClient, YNXError
```

## ソースツリーからの利用

Python 3.10〜3.12と実行時依存の`grpcio`、`protobuf`、`PyYAML`を用意し、リポジトリルートで次を実行すると、接続せずにimportを確認できます。

```console
python -c "from src import RCSClient, YNXClient, YNXError; print(RCSClient, YNXClient, YNXError)"
```

この例のimport名はソースツリーの`src`です。wheel用のビルド設定はありますが、ここでは未検証の公開配布・インストール手順は案内しません。

## 安全と接続

クライアントの生成時に固定アドレス`192.168.1.253:50300`へ暗号化なしで接続します。実機に接続する前に設備と周辺の安全、ネットワーク環境、設定値を確認してください。読み取り以外の操作には装置状態を変えるものがあります。事前確認は安全インターロックではありません。

- [低レイヤAPIガイド](docs/low-level-api.md)
- [中レイヤAPIガイド](docs/mid-level-api.md)
- [Python API詳細契約](docs/contracts/ynx-lib-api.md)
- [低レイヤ応答仕様](docs/low-level-response-interface-spec.md)

中レイヤ拡張と破壊的なAPI名変更は[中レイヤAPIガイド](docs/mid-level-api.md)に定める後続実装の対象です。この仕様更新は実装・自動テストの完了や実機操作の承認を意味しません。
