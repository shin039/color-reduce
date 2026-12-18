# color-reduce

画像を指定した色数(カラーインデックス数)に減色し、**インデックスカラーの BMP** として出力するツールです。
コマンドライン(CLI)と MCP サーバーの両方から使えます。

- パレットを**自動計算**する(色数を指定)
- 使う色を**自分で指定**する(16進色 / ファイル / 画像の主要色から選択)
- **ディザリングは行わない**(常にパレット内の最近傍色へ置き換える)

## セットアップ

Python 3.10 以上が必要です。

```powershell
cd color-reduce
python -m venv .venv
.venv\Scripts\python -m pip install -r requirements.txt
```

依存パッケージ:

| パッケージ | 用途 |
|---|---|
| `pillow` | 画像の読み書き、減色(mediancut / maxcoverage / octree)、BMP 出力 |
| `imagequant` | libimagequant による高品質な減色(`auto` の既定) |
| `mcp>=2,<3` | MCP サーバー(`mcp_server.py` を使う場合) |

以降の例では `.venv\Scripts\python` を使います。`.venv\Scripts\Activate.ps1` で venv を有効にすれば、`python` だけで実行できます。

## CLI の使い方

```
python reduce_colors.py <モード> 入力画像 [出力.bmp] [オプション]
```

出力先を省略すると、**入力と同じフォルダに、同じ名前で拡張子を `.bmp` にして**保存します
(入力が `.bmp` の場合は元画像を上書きしないよう `<名前>_reduced.bmp` になります)。

### `auto` — 色数を指定して自動減色

```powershell
.venv\Scripts\python reduce_colors.py auto photo.png -n 16
.venv\Scripts\python reduce_colors.py auto photo.png out.bmp -n 8 --method mediancut
```

| オプション | 説明 |
|---|---|
| `-n`, `--colors` | 色数(2〜256、必須) |
| `--method` | `libimagequant`(既定・高品質) / `mediancut` / `maxcoverage` / `octree` |

### `manual` — 使う色を自分で指定

16進色を直接渡す:

```powershell
.venv\Scripts\python reduce_colors.py manual photo.png --colors "#000000,#ffffff,#ff0000"
```

ファイルで渡す(1行1色、`//` 以降はコメント。最大256色):

```
#000000   // 黒
#ffffff   // 白
#ff0000   // 赤
```

```powershell
.venv\Scripts\python reduce_colors.py manual photo.png --palette-file pal.txt
```

### `list` — 画像の主要色を表示

```powershell
.venv\Scripts\python reduce_colors.py list photo.png -n 16
```

色見本・色コード・画像に占める割合を、頻度順に表示します。

### `pick` — 主要色から選んで減色

主要色を一覧表示し、使う色を番号で選びます。

```powershell
.venv\Scripts\python reduce_colors.py pick photo.png
```

```
  #  色見本  color     ratio
  0  ████   #bc3c43   21.8%
  1  ████   #3c3cc3   20.4%
  ...
使う色の番号を入力 (例: 0,2,5-7 / all / q で中止):
```

| 入力 | 意味 |
|---|---|
| `0,2,5` | 番号をカンマ区切りで指定 |
| `5-7` | 範囲指定 |
| `all` | すべて |
| `q` | 中止 |

| オプション | 説明 |
|---|---|
| `-n`, `--candidates` | 候補として出す主要色の数(既定 16) |
| `--select` | 番号を直接指定して非対話で実行(例: `--select 0,2,5-7`) |

> 候補色は median cut で求めた代表色なので、画像中にそのまま存在する色とは限りません。
> 色見本は ANSI エスケープで表示します(Windows Terminal / PowerShell 7 などで表示可)。
> パイプやリダイレクト時、`NO_COLOR` 環境変数を設定したときは色見本なしで表示します。

## MCP サーバー

`mcp_server.py` は stdio で動く MCP サーバーです。

### 登録

MCP クライアントの設定に追加します(パスは絶対パス)。

```json
{
  "mcpServers": {
    "color-reduce": {
      "command": "C:\\path\\to\\color-reduce\\.venv\\Scripts\\python.exe",
      "args": ["C:\\path\\to\\color-reduce\\mcp_server.py"]
    }
  }
}
```

Claude Code の場合:

```powershell
claude mcp add color-reduce -- C:\path\to\color-reduce\.venv\Scripts\python.exe C:\path\to\color-reduce\mcp_server.py
```

### ツール

| ツール | 引数 | 説明 |
|---|---|---|
| `reduce_colors_auto` | `input_path`, `colors`, `output_path?`, `method?` | 色数を指定して自動減色 |
| `reduce_colors_manual` | `input_path`, `output_path?`, `colors?`, `palette_file?` | 指定した色だけで減色(`colors` は16進色のリスト) |
| `list_dominant_colors` | `input_path`, `count?` | 主要色を頻度順に返す |

`output_path` を省略したときの保存先は CLI と同じです。
`pick` は対話入力が必要なため MCP にはありません。`list_dominant_colors` で候補を取得し、選んだ色を `reduce_colors_manual` の `colors` に渡してください。

## 仕様と注意点

- **出力は `.bmp` のみ**です。それ以外の拡張子を指定するとエラーになります。
- **インデックスカラー(8bit パレット)の BMP** で保存します。色数が16色以下でも 8bit BMP です(4bit / 1bit には対応していません)。
- **ディザリングなし**で固定です(オプションもありません)。
- **透過(アルファ)** は白背景に合成してから減色します。
- 出力先に同名のファイルがあると、**確認なしで上書き**します。
- 入力は Pillow が読める形式(PNG / JPEG / GIF / BMP など)です。
- `manual` / `pick` では、Pillow の最近傍判定が近似のため、距離がほぼ等しい色の間でわずかに結果がずれることがあります。
- libimagequant は独自の重み付き距離で割り当て、最後にパレットを微調整します。単純な RGB 距離での最近傍とは一致しませんが、同じ入力色は必ず同じ出力色になります(ディザなし)。

## ファイル構成

| ファイル | 内容 |
|---|---|
| `reduce_colors.py` | コア処理と CLI |
| `mcp_server.py` | MCP サーバー(コア処理を呼び出す) |
| `requirements.txt` | 依存パッケージ |
