"""Generate an explicit manual browser plan for operations beyond the Xiumi API.

No cookies, selectors, remote writes, or browser automation dependencies.
Use --open to explicitly open Xiumi's public homepage in your usual browser.
"""
from __future__ import annotations

import argparse
import webbrowser

PLANS = {
    "section": (
        "在已登录的秀米中打开目标稿件，定位插入位置。",
        "选择图文模板 → 布局 / 标题 / 卡片中的适合组件，确认插入位置再添加。",
        "在预览模式核对前后段落、图片及手机布局；确认无误后自行保存。",
    ),
    "image": (
        "在目标稿件中定位需要替换或新增的图片。",
        "先将合适的本地图片上传到我的图库，再使用图片 → 单图/双图插入或替换。",
        "核对图片尺寸、比例、图注和位置；确认无误后自行保存。",
    ),
    "columns": (
        "在目标稿件中定位需要调整的布局组件。",
        "使用布局 → 左右图文或其他合适的布局组件；不要通过接口猜改节点。",
        "检查两栏宽度、对齐和手机预览；确认无误后自行保存。",
    ),
    "cover": (
        "在编辑器首块找到标题、摘要与封面区域。",
        "在首块左侧选择封面图片；建议按 2.35:1 裁剪，1:1 小图在公众号后台单独处理。",
        "检查封面、标题与摘要；确认无误后自行保存。",
    ),
}


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("operation", choices=PLANS)
    ap.add_argument("--open", action="store_true",
                    help="明确请求打开秀米首页；不打开具体稿件，也不自动登录或保存")
    args = ap.parse_args(argv)
    print("秀米浏览器辅助计划（不自动点击或修改稿件）：")
    for i, step in enumerate(PLANS[args.operation], 1):
        print(f"{i}. {step}")
    print("界面可能更新；若名称不一致，请依据当前页面重新定位，不要盲点。")
    if args.open and not webbrowser.open("https://xiumi.us", new=2):
        print("请手动打开 https://xiumi.us")


if __name__ == "__main__":
    main()
