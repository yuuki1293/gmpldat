# gmpldat

GNU MathProg（GMPL）の独立したデータセクションを Python で読み書きするライブラリです。
Python 3.9 以降で動作し、実行時の外部依存はありません。

Git と pip が使える環境では、次のコマンドでインストールできます。

```sh
python3 -m pip install git+https://github.com/yuuki1293/gmpldat.git
```

GitHub から ZIP を入手した場合は、展開先で `python3 -m pip install .` を実行してください。
インストールせず、`gmpldat.py` を自分のスクリプトと同じディレクトリに置いても使えます。

## ガイド

- [Getting Started](docs/getting-started.md) — インストール、スカラーの読み取り、ファイルの編集と保存
- [サンプルコード集](examples/) — 実行できる Python スクリプトと GLPK 用のサンプルデータ

## 読み込みと編集

たとえば、次の `network.dat` を読み込みます。

```ampl
data;
set V_d := A B C;
set E_d := (A,B) (B,C);
param l_d := A B 12 B C 15;
end;
```

```python
from gmpldat import dump, load

data = load(
    "network.dat",
    set_dims={"V_d": 1, "E_d": 2},
    param_dims={"l_d": 2},
)

nodes = data.members("V_d")
edges = data.members("E_d")
distances = data.params["l_d"]

distances["A", "B"] = 14
dump(data, "network_updated.dat")
```

`set_dims` は集合の**要素タプル**の次元です。添字付き集合であっても、集合名の後ろの
`[...]` の長さとは別です。`param_dims` はパラメータの**添字タプル**の次元です。
スカラーの次元は 0 です。たとえば `A B C D` は、`.dat` 単体では 4 個の要素にも
2 組のタプルにもなります。次元が一意に決まらない場合は、対応するマッピングを指定します。
表形式で複数パラメータをまとめている場合は、そのうち一つの次元を指定すれば足ります。
明示的なタプルやスライスがあるブロックでは、通常は指定を省略できます。
次元の指定が複数不足している場合は、1 件の `DataError` に対象名がまとめて表示されます。
表形式のブロックは `one of` に続く対象のうち、いずれか 1 つの次元を指定してください。

## Python から新規作成

```python
from gmpldat import Data, dump

data = Data(
    sets={
        ("V", ()): [("A",), ("B",)],
        ("Route", ("A", "B", 1)): [("A", "B")],
    },
    params={
        "k": {(): 3},
        "distance": {("A", "B"): 14},
    },
    defaults={"distance": 0},
)
dump(data, "paths.dat")
```

集合のキーは `(集合名, 集合の添字タプル)` です。値は要素タプルのリストです。
パラメータの値は `{添字タプル: 値}` で、スカラーのキーは空タプルです。
既定値は `defaults` に格納されます。表形式の欠損セル `.` は値の辞書から省略されます。

## API

- `data.scalar("N_t")` は明示的に定義されたスカラー値を返します。
- `data.members("V_d")` は集合の要素を新しいリストで返します。1要素タプルは値に展開し、多次元タプルは保持します。添字付き集合は `data.members("Route", "A", "B", 1)` のように指定します。
- 対象の値や集合が存在しない場合は `KeyError` が発生します。データを編集する場合は `data.params` や `data.sets` を使います。

- `load(file, *, set_dims=None, param_dims=None, encoding="utf-8")` はパスまたはテキストストリームを読みます。
- `loads(source, *, set_dims=None, param_dims=None)` は文字列を読みます。
- `dump(data, file, *, encoding="utf-8")` はパスまたはテキストストリームに書き込みます。
- `dumps(data)` は文字列を返します。
- 構文エラーや次元の曖昧さは `DataError`（`ValueError` の派生クラス）で通知します。

## 対応範囲

集合・添字付き集合、スカラー・添字付きパラメータ、スライス、行列と転置行列、
複数パラメータを列に並べる tabbing 形式、既定値、コメント、引用符付きシンボルを扱います。
出力は明示的なタプルとスライスを使う形式に統一されます。
数値は GLPK と同じ倍精度を前提とします。

元ファイルのコメントや空白、表のレイアウトは再出力時に失われます。
モデル宣言、許容される添字や値の範囲、導出式に依存する検証は GLPK が行います。
`.mod` と一体化したファイルの場合はデータセクション部分を渡してください。

## 検証

`python3 -m unittest -v` で実行します。PATH 上に `glpsol` があれば、
入力例と再出力したファイルを GLPK の `--check` で検証するテストも実行されます。

仕様の参照先は [GNU MathProg Language Reference, §5](https://www.cs.cmu.edu/~15326-s26/gmpl.pdf) です。
