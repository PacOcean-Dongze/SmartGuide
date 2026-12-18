"""Build a small example manual using only fictional office procedures."""

from pathlib import Path

from pptx import Presentation


def generate(path):
    slides = Presentation()
    for title, lines in [
        (
            "【办公服务】-【会议室】-【会议室预约】",
            [
                "打开空闲时段列表，选择楼层和日期。",
                "选择会议室和时间，填写会议主题。",
                "核对参会人数，点击提交。",
            ],
        ),
        (
            "【办公服务】-【会议室】-【取消预约】",
            ["进入我的预约。", "选中会议，点击取消并确认。"],
        ),
        (
            "【办公服务】-【设备】-【投影仪借用】",
            ["选择借用日期和设备。", "填写用途并提交借用申请。"],
        ),
    ]:
        page = slides.slides.add_slide(slides.slide_layouts[1])
        page.shapes.title.text = title
        page.placeholders[1].text = "操作说明\n" + "\n".join(
            f"{i}、{s}" for i, s in enumerate(lines, 1)
        )
    slides.save(path)


if __name__ == "__main__":
    target = Path("demo.pptx")
    if target.exists():
        raise SystemExit("demo.pptx already exists")
    generate(target)
    print(target.resolve())
