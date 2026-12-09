import os
import subprocess
import shutil
import sys
import argparse
from pathlib import Path

# ============ 配置区 ============
PROJECT_ROOT = Path(__file__).resolve().parent.parent.as_posix()
SCRIPT_DIR = os.path.dirname(os.path.abspath(__file__))

EN_FONT = os.path.join(PROJECT_ROOT, r".pio\libdeps\jc3248w535\lvgl\scripts\built_in_font\Montserrat-Medium.ttf")
ICON_FONT = os.path.join(PROJECT_ROOT, r".pio\libdeps\jc3248w535\lvgl\scripts\built_in_font\FontAwesome5-Solid+Brands+Regular.woff")
CN_FONT = os.path.join(PROJECT_ROOT, r".pio\libdeps\jc3248w535\lvgl\scripts\built_in_font\SourceHanSansSC-Normal.otf")
#CN_FONT = os.path.join(SCRIPT_DIR, "SourceHanSansSC-Normal.otf")

OUT_DIR = os.path.join(PROJECT_ROOT, r"src\deck_fonts")

SYMBOLS_FILE = os.path.join(SCRIPT_DIR, "symbols.txt")
PUNCTUATION = "。：；，、℃（）【】“”‘’！？"

SIZES = [12, 14, 20, 28]

ICON_RANGE = "61441,61448,61451,61452,61453,61457,61459,61461,61465,61468,61473,61478,61479,61480,61502,61507,61512,61515,61516,61517,61521,61522,61523,61524,61543,61544,61550,61552,61553,61556,61559,61560,61561,61563,61587,61589,61636,61637,61639,61641,61664,61671,61674,61683,61724,61732,61787,61931,62016,62017,62018,62019,62020,62087,62099,62212,62189,62810,63426,63650"
EN_RANGE = "0x20-0x7F,0xA0-0x17F,0x2022,0x20AC"
# ================================


def find_lv_font_conv():
    for name in ("lv_font_conv", "lv_font_conv.cmd"):
        path = shutil.which(name)
        if path:
            return path

    fnm_dir = os.path.join(os.environ.get("LOCALAPPDATA", ""), "fnm_multishells")
    if os.path.isdir(fnm_dir):
        for d in os.listdir(fnm_dir):
            candidate = os.path.join(fnm_dir, d, "lv_font_conv.cmd")
            if os.path.isfile(candidate):
                return candidate

    appdata_npm = os.path.join(os.environ.get("APPDATA", ""), "npm", "lv_font_conv.cmd")
    if os.path.isfile(appdata_npm):
        return appdata_npm

    return None


def load_symbols():
    try:
        with open(SYMBOLS_FILE, "r", encoding="utf-8") as f:
            raw = f.read()
        raw = "".join(raw.split())
        seen = set()
        hanzi = "".join([c for c in raw if not (c in seen or seen.add(c))])
    except FileNotFoundError:
        print(f"❌ 找不到 {SYMBOLS_FILE}")
        sys.exit(1)

    # 把去重后的汉字写回文件
    shutil.copy2(SYMBOLS_FILE, SYMBOLS_FILE + ".bak")
    with open(SYMBOLS_FILE, "w", encoding="utf-8") as f:
        f.write(hanzi)

    all_chars = hanzi + PUNCTUATION
    seen_final = set()
    symbols = "".join([c for c in all_chars if not (c in seen_final or seen_final.add(c))])

    print(f"汉字数量: {len(hanzi)}")
    print(f"标点数量: {len(PUNCTUATION)}")
    print(f"合并去重后总数: {len(symbols)}")
    return symbols


def generate_fonts(lv_font_conv, mode):
    """
    mode:
      'en'   -> 只包含英文+图标，输出 deck_font_xx.c
      'zh'   -> 只包含中文，输出 zh_font_xx.c
      'full' -> 英文+图标+中文，输出 deck_font_xx.c（默认）
    """
    if not os.path.isdir(OUT_DIR):
        os.makedirs(OUT_DIR)

    if mode == 'zh':
        symbols = load_symbols()
        prefix = "zh_font"
    elif mode == 'full':
        symbols = load_symbols()
        prefix = "deck_font"
    else:  # 'en'
        symbols = None
        prefix = "deck_font"

    for size in SIZES:
        out_file = os.path.join(OUT_DIR, f"{prefix}_{size}.c")
        font_name = f"{prefix}_{size}"

        print(f"正在生成 {font_name} ...")

        cmd = [
            lv_font_conv,
            "--no-compress", "--no-prefilter", "--bpp", "4", "--size", str(size),
        ]

        if mode == 'zh':
            cmd += [
                "--font", CN_FONT, "--symbols", symbols,
            ]
        elif mode == 'full':
            cmd += [
                "--font", EN_FONT, "-r", EN_RANGE,
                "--font", ICON_FONT, "-r", ICON_RANGE,
                "--font", CN_FONT, "--symbols", symbols,
            ]
        else:  # 'en'
            cmd += [
                "--font", EN_FONT, "-r", EN_RANGE,
                "--font", ICON_FONT, "-r", ICON_RANGE,
            ]

        cmd += [
            "--format", "lvgl",
            "-o", out_file,
            "--force-fast-kern-format",
            "--lv-font-name", font_name,
        ]

        result = subprocess.run(cmd, capture_output=True, text=True, encoding="utf-8", errors="replace")
        if result.returncode == 0:
            print(f"  ✅ {font_name} 生成成功: {out_file}")
            
            # 👇 后处理：插入声明、替换函数指针、加注释
            try:
                with open(out_file, "r", encoding="utf-8") as f:
                    content = f.read()

                # 1. 在最前面插入 deck_glyph_dsc 的声明
                decl = "bool deck_glyph_dsc(const lv_font_t* font, lv_font_glyph_dsc_t* dsc, uint32_t letter, uint32_t next);\n\n"
                if "bool deck_glyph_dsc" not in content:
                    include_end = content.find('\n', content.find('#include'))
                    if include_end != -1:
                        content = content[:include_end+1] + decl + content[include_end+1:]
                    else:
                        content = decl + content

                # 2. 替换 get_glyph_dsc
                if "lv_font_get_glyph_dsc_fmt_txt" in content:
                    content = content.replace(
                        ".get_glyph_dsc = lv_font_get_glyph_dsc_fmt_txt,",
                        ".get_glyph_dsc = deck_glyph_dsc,"
                    )
                
                # 3. 加注释
                content = content.replace(
                    ".get_glyph_dsc = deck_glyph_dsc,",
                    ".get_glyph_dsc = deck_glyph_dsc,    /*deck_glyph.c (keep when regenerating)*/"
                )

                with open(out_file, "w", encoding="utf-8") as f:
                    f.write(content)
                print(f"  🔧 已自动替换为 deck_glyph_dsc 并插入声明")
            except Exception as e:
                print(f"  ⚠️ 后处理失败: {e}")
                
        else:
            print(f"  ❌ {font_name} 生成失败")
            print("错误:", result.stderr)


def main():
    parser = argparse.ArgumentParser(description="生成 TouchDeck 字体")
    parser.add_argument("-zh", action="store_true", help="仅生成中文备用字体（zh_font_xx.c）")
    parser.add_argument("-en", action="store_true", help="仅生成英文+图标字体（deck_font_xx.c）")
    args = parser.parse_args()

    if args.zh and args.en:
        print("❌ -zh 和 -en 不能同时使用")
        sys.exit(1)

    lv_font_conv = find_lv_font_conv()
    if not lv_font_conv:
        print("❌ 找不到 lv_font_conv，请确认已安装：npm i lv_font_conv -g")
        return

    print(f"✅ 找到 lv_font_conv: {lv_font_conv}")

    if args.zh:
        generate_fonts(lv_font_conv, 'zh')
    elif args.en:
        generate_fonts(lv_font_conv, 'en')
    else:
        generate_fonts(lv_font_conv, 'full')


if __name__ == "__main__":
    main()