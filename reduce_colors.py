"""画像を指定色数のインデックスカラー BMP に減色する。

モード:
  auto   : 色数 -n を指定し、プログラムがパレットを自動計算する
  manual : 使いたい色を自分で指定する (--colors / --palette-file)
  list   : 画像中の頻出色を色見本つきで表示する
  pick   : 頻出色を表示し、使う色を番号で選んで減色する (対話式 / --select で非対話)

例:
  python reduce_colors.py auto   in.png out.bmp -n 16 [--method mediancut]
  python reduce_colors.py auto   in.png -n 16        # 出力省略 -> in.bmp (入力が .bmp なら in_reduced.bmp)
  python reduce_colors.py list   in.png -n 32
  python reduce_colors.py pick   in.png              # 候補色を表示 -> 番号を入力して選ぶ
  python reduce_colors.py pick   in.png --select 0,2,5-7 -n 16   # 非対話 (番号指定)
  python reduce_colors.py manual in.png out.bmp --colors "#000000,#ffffff,#ff0000"
  python reduce_colors.py manual in.png out.bmp --palette-file pal.txt

ディザリングは行わない (常にパレットの最近傍色へ置き換える)。
"""
import argparse
import os
import re
import sys
from pathlib import Path

from PIL import Image

LIBIMAGEQUANT = "libimagequant"
METHODS = {
    LIBIMAGEQUANT: None,  # imagequant パッケージで処理 (Pillow の quantize は使わない)
    "mediancut": Image.Quantize.MEDIANCUT,
    "maxcoverage": Image.Quantize.MAXCOVERAGE,
    "octree": Image.Quantize.FASTOCTREE,
}
HEX_RE = re.compile(r"^#?([0-9a-fA-F]{6})$")


def load_rgb(path: str) -> Image.Image:
    img = Image.open(path)
    if img.mode in ("RGBA", "LA", "P"):
        # BMP は透過を扱えないため白背景に合成する
        img = img.convert("RGBA")
        bg = Image.new("RGBA", img.size, (255, 255, 255, 255))
        img = Image.alpha_composite(bg, img)
    return img.convert("RGB")


def parse_hex(s: str) -> tuple:
    m = HEX_RE.match(s.strip())
    if not m:
        raise ValueError(f"不正な色指定: {s!r} (例: #ff8800)")
    h = m.group(1)
    return tuple(int(h[i:i + 2], 16) for i in (0, 2, 4))


def read_palette_colors(colors: str | None, palette_file: str | None) -> list:
    items = []
    if colors:
        items += [c for c in re.split(r"[,\s]+", colors) if c]
    if palette_file:
        for line in Path(palette_file).read_text(encoding="utf-8").splitlines():
            line = line.split("//")[0].strip()  # 行末コメント可 (# は色記号と衝突するため //)
            if line:
                items.append(line)
    if not items:
        raise ValueError("色が指定されていません (--colors か --palette-file)")
    rgb = [parse_hex(c) for c in items]
    if len(rgb) > 256:
        raise ValueError("パレットは最大 256 色です")
    return rgb


def reduce_auto(img: Image.Image, n: int, method: str) -> Image.Image:
    if method == LIBIMAGEQUANT:
        import imagequant  # 重い/任意依存のため必要時のみ import
        # dithering_level=0.0 でディザなし。load_rgb で透過は合成済みなので alpha は常に 255
        return imagequant.quantize_pil_image(img.convert("RGBA"), dithering_level=0.0, max_colors=n)
    return img.quantize(colors=n, method=METHODS[method], dither=Image.Dither.NONE)


def reduce_manual(img: Image.Image, colors: list) -> Image.Image:
    flat = [v for c in colors for v in c]
    # 余りは先頭色で埋める (未使用エントリが他の色として選ばれないようにする)
    flat += list(colors[0]) * (256 - len(colors))
    pal = Image.new("P", (1, 1))
    pal.putpalette(flat)
    return img.quantize(palette=pal, dither=Image.Dither.NONE)



# ---- パス指定の公開 API (CLI / MCP 共通) ----

def reduce_file_auto(input_path: str, output_path: str | None, n: int,
                     method: str = LIBIMAGEQUANT) -> dict:
    if not 2 <= n <= 256:
        raise ValueError("色数は 2〜256 で指定してください")
    if method not in METHODS:
        raise ValueError(f"method は {list(METHODS)} のいずれか")
    return _save(reduce_auto(load_rgb(input_path), n, method), output_path, input_path)


def reduce_file_manual(input_path: str, output_path: str | None, colors: list | None = None,
                       palette_file: str | None = None) -> dict:
    palette = read_palette_colors(",".join(colors) if colors else None, palette_file)
    return _save(reduce_manual(load_rgb(input_path), palette), output_path, input_path)


def dominant_colors(input_path: str, n: int = 16) -> list:
    """画像の代表色を頻度順に返す: [{"index", "color", "ratio"}, ...]"""
    img = load_rgb(input_path)
    q = img.quantize(colors=n, method=Image.Quantize.MEDIANCUT, dither=Image.Dither.NONE)
    pal = q.getpalette()
    total = img.width * img.height
    result = []
    for i, (cnt, idx) in enumerate(sorted(q.getcolors(), reverse=True)):
        r, g, b = pal[idx * 3: idx * 3 + 3]
        result.append({"index": i, "color": f"#{r:02x}{g:02x}{b:02x}", "ratio": round(cnt / total, 4)})
    return result


def default_output_path(input_path: str) -> str:
    """出力先省略時: 入力と同じフォルダ・同じ名前で拡張子を .bmp にする。
    入力が既に .bmp だと元画像を上書きしてしまうため、その場合のみ _reduced を付ける。"""
    src = Path(input_path)
    out = src.with_suffix(".bmp")
    if out == src:
        out = src.with_name(src.stem + "_reduced.bmp")
    return str(out)


def _save(out: Image.Image, output_path: str | None, input_path: str) -> dict:
    output_path = output_path or default_output_path(input_path)
    if Path(output_path).suffix.lower() != ".bmp":
        raise ValueError("出力ファイルの拡張子は .bmp にしてください")
    out.save(output_path, format="BMP")
    return {"output": str(output_path), "width": out.width, "height": out.height,
            "colors_used": len(out.getcolors())}


def color_enabled() -> bool:
    """端末が ANSI 色に対応していそうなら True (リダイレクト時や NO_COLOR 指定時は False)。"""
    if os.environ.get("NO_COLOR") or not sys.stdout.isatty():
        return False
    if sys.platform == "win32":
        os.system("")  # Windows コンソールの ANSI(VT) 処理を有効化する
    return True


def swatch(hex_color: str, enabled: bool) -> str:
    if not enabled:
        return ""
    r, g, b = parse_hex(hex_color)
    return f"\x1b[48;2;{r};{g};{b}m    \x1b[0m "


def print_candidates(cands: list) -> None:
    use = color_enabled()
    print(f"{'#':>3}  {'色見本':<4} {'color':<8} {'ratio':>6}")
    for c in cands:
        print(f"{c['index']:>3}  {swatch(c['color'], use) or '     '}{c['color']}  {c['ratio']:6.1%}")


def parse_selection(text: str, count: int) -> list:
    """'0,2,5-7' / 'all' を番号リストにする。範囲外や不正な入力は ValueError。"""
    text = text.strip().lower()
    if text == "all":
        return list(range(count))
    picked = []
    for tok in re.split(r"[,\s]+", text):
        if not tok:
            continue
        m = re.fullmatch(r"(\d+)-(\d+)", tok)
        nums = range(int(m.group(1)), int(m.group(2)) + 1) if m else ([int(tok)] if tok.isdigit() else None)
        if nums is None:
            raise ValueError(f"番号として解釈できません: {tok!r}")
        for i in nums:
            if not 0 <= i < count:
                raise ValueError(f"番号 {i} は範囲外です (0〜{count - 1})")
            if i not in picked:
                picked.append(i)
    if not picked:
        raise ValueError("色が1つも選ばれていません")
    return picked


def choose_interactively(cands: list) -> list:
    if not sys.stdin.isatty():
        raise ValueError("対話入力できません。--select で番号を指定してください (例: --select 0,2,5)")
    while True:
        try:
            text = input("使う色の番号を入力 (例: 0,2,5-7 / all / q で中止): ")
        except EOFError:  # NUL 等は Windows だと isatty() が True になるため、ここでも受ける
            raise ValueError("入力が得られませんでした。--select で番号を指定してください") from None
        if text.strip().lower() in ("q", "quit"):
            raise ValueError("中止しました")
        try:
            return parse_selection(text, len(cands))
        except ValueError as e:
            print(f"  入力エラー: {e}")


def main(argv: list | None = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = ap.add_subparsers(dest="mode", required=True)

    a = sub.add_parser("auto", help="色数を指定して自動でパレット生成")
    a.add_argument("input")
    a.add_argument("output", nargs="?", help="省略時は入力と同じ場所に <入力名>.bmp")
    a.add_argument("-n", "--colors", type=int, required=True, help="色数 (2-256)")
    a.add_argument("--method", choices=METHODS, default=LIBIMAGEQUANT,
                   help="既定は libimagequant (高品質)。mediancut/maxcoverage/octree は Pillow 内蔵")

    m = sub.add_parser("manual", help="使う色を自分で指定")
    m.add_argument("input")
    m.add_argument("output", nargs="?", help="省略時は入力と同じ場所に <入力名>.bmp")
    m.add_argument("--colors", help='カンマ区切りの16進色 例: "#000000,#ffffff"')
    m.add_argument("--palette-file", help="1行1色の16進色ファイル (// 以降はコメント)")

    l = sub.add_parser("list", help="画像中の頻出色を表示")
    l.add_argument("input")
    l.add_argument("-n", "--colors", type=int, default=16)

    k = sub.add_parser("pick", help="頻出色から使う色を選んで減色")
    k.add_argument("input")
    k.add_argument("output", nargs="?", help="省略時は入力と同じ場所に <入力名>.bmp")
    k.add_argument("-n", "--candidates", type=int, default=16, help="候補として出す主要色の数 (既定 16)")
    k.add_argument("--select", help="使う番号 (例: 0,2,5-7 / all)。省略すると対話式で入力")

    args = ap.parse_args(argv)
    try:
        if args.mode == "list":
            print_candidates(dominant_colors(args.input, args.colors))
            return 0
        if args.mode == "pick":
            if not 2 <= args.candidates <= 256:
                raise ValueError("候補数は 2〜256 で指定してください")
            cands = dominant_colors(args.input, args.candidates)
            if args.select is None:
                print_candidates(cands)
                idxs = choose_interactively(cands)
            else:
                idxs = parse_selection(args.select, len(cands))
            chosen = [cands[i]["color"] for i in idxs]
            print("選択した色:", " ".join(chosen))
            r = reduce_file_manual(args.input, args.output, chosen)
            print(f"saved: {r['output']} (実際に使用された色数: {r['colors_used']})")
            return 0
        if args.mode == "auto":
            r = reduce_file_auto(args.input, args.output, args.colors, args.method)
        else:
            colors = [c for c in re.split(r"[,\s]+", args.colors) if c] if args.colors else None
            r = reduce_file_manual(args.input, args.output, colors, args.palette_file)
        print(f"saved: {r['output']} (実際に使用された色数: {r['colors_used']})")
        return 0
    except (ValueError, OSError) as e:
        print(f"error: {e}", file=sys.stderr)
        return 1


if __name__ == "__main__":
    sys.exit(main())
