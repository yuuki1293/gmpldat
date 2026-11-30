# Getting Started

`gmpldat` は GNU MathProg の `.dat` を Python で扱うライブラリです。Python 3.9 以降が必要です。

## 1. インストール

Git と pip が使える環境では、仮想環境を作成して GitHub からインストールできます。
以下は macOS・Linux の例です。

```sh
python3 -m venv .venv
.venv/bin/python -m pip install git+https://github.com/yuuki1293/gmpldat.git
```

pip がない場合は、[gmpldat.py](../gmpldat.py) をダウンロードし、自分の Python スクリプトと同じフォルダに置きます。その場合は普段使っている `python3` でスクリプトを実行できます。

## 2. スカラーを読む

```python
from gmpldat import loads

data = loads("param N_t := 12;")
print(data.scalar("N_t"))  # 12
```

添字付きパラメータは `data.params["distance"]["A", "B"]` のように取得します。

## 3. ファイルを編集して保存する

[network.dat](../examples/network.dat) をスクリプトと同じフォルダに保存し、そのフォルダで実行してください。

```python
from gmpldat import dump, load

data = load(
    "network.dat",
    set_dims={"V": 1},
    param_dims={"distance": 2},
)

print(data.members("V"))  # ['A', 'B', 'C']
print(data.members("E"))  # [('A', 'B'), ('B', 'C')]
data.params["distance"]["A", "B"] = 14
dump(data, "network_out.dat")
```

`members()` は、ノード集合のような1次元集合では値のリストを返し、辺集合のような多次元集合ではタプルのリストを返します。添字付き集合も `data.members("PathEdges", "A", "C", 1)` のように取得できます。

`set_dims` は集合の**要素タプルの長さ**、`param_dims` は値を除いた**添字の数**です。
`glpsol` は `.mod` の宣言を先に読みます。`gmpldat` で `.dat` を単独で読むときは、`A B C` のように区切り方が一意に決まらない箇所の次元を引数で伝えます。
`(A,B)` や `[A,B] 12` のように区切りが明示されていれば、対応する指定を省略できます。
書き出し時にはデータ表記が統一され、元ファイルのコメントやレイアウトは失われます。

## 4. GLPK で確認する

`glpsol` と [network.mod](../examples/network.mod) があれば、保存したデータでモデルが生成できるか確認できます。

```sh
glpsol --check -m network.mod -d network_out.dat
```

新規作成、表形式、添字付き集合については [サンプルコード集](../examples/) を参照してください。
