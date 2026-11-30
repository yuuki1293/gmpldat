# サンプルコード集

リポジトリのルートでコマンドを実行してください。Python 3.9 以降が必要です。
ルートには `gmpldat.py` があるので、次の例は pip でのインストールを省略して実行できます。

| コード | 内容 | 実行コマンド |
|---|---|---|
| [read_network.py](read_network.py) | スカラー `N_t`、ノード集合、辺集合、添字付きの距離を取得 | `python3 -m examples.read_network` |
| [write_network.py](write_network.py) | Python の値からデータを組み立て、ファイルに保存して再読み込み | `python3 -m examples.write_network network_out.dat` |
| [table_formats.py](table_formats.py) | 添字付き集合、行列と既定値、次元の指定漏れをまとめたエラー | `python3 -m examples.table_formats` |

[network.dat](network.dat) と書き出した `network_out.dat` は、同梱の [network.mod](network.mod) でチェックできます。

```sh
glpsol --check -m examples/network.mod -d examples/network.dat
glpsol --check -m examples/network.mod -d network_out.dat
```

インストールと基本操作は [Getting Started](../docs/getting-started.md) を参照してください。
