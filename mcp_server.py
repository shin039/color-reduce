"""減色ツールの MCP サーバー (stdio)。

起動: .venv/Scripts/python mcp_server.py
"""
from mcp.server.mcpserver import MCPServer
from mcp.server.mcpserver.exceptions import ToolError

import reduce_colors as rc

mcp = MCPServer("color-reduce", log_level="WARNING")


def _run(fn, *args):
    """想定内の入力・ファイルエラーを ToolError にして、理由をクライアントへ返す。"""
    try:
        return fn(*args)
    except (ValueError, OSError) as e:
        raise ToolError(str(e)) from e


@mcp.tool()
def reduce_colors_auto(input_path: str, colors: int, output_path: str | None = None,
                       method: str = rc.LIBIMAGEQUANT) -> dict:
    """画像を指定色数に減色し、パレットを自動計算してインデックスカラーの BMP に保存する。

    colors: 色数 (2-256)。method: libimagequant(既定・高品質) / mediancut / maxcoverage / octree。
    output_path は .bmp。省略すると入力と同じフォルダに <入力名>.bmp で保存する
    (入力が .bmp の場合は <入力名>_reduced.bmp)。ディザリングは行わない。
    """
    return _run(rc.reduce_file_auto, input_path, output_path, colors, method)


@mcp.tool()
def reduce_colors_manual(input_path: str, output_path: str | None = None, colors: list[str] | None = None,
                         palette_file: str | None = None) -> dict:
    """指定した色だけを使って画像を減色し、インデックスカラーの BMP に保存する。

    colors: 16進色のリスト (例: ["#000000", "#ff0000"])。palette_file: 1行1色の16進色ファイル。
    どちらか一方または両方を指定する (最大256色)。
    """
    return _run(rc.reduce_file_manual, input_path, output_path, colors, palette_file)


@mcp.tool()
def list_dominant_colors(input_path: str, count: int = 16) -> list[dict]:
    """画像の代表色を頻度順に返す。reduce_colors_manual で使う色を選ぶ参考にする。"""
    if not 2 <= count <= 256:
        raise ToolError("count は 2〜256 で指定してください")
    return _run(rc.dominant_colors, input_path, count)


if __name__ == "__main__":
    mcp.run()
