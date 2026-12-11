"""从 HowToCook 抓取并清洗菜谱，生成 seed JSON。

HowToCook 使用 Unlicense（公有领域）：
https://github.com/Anduin2017/HowToCook

脚本只读取上游 Markdown、解析食材/步骤并写出 seed JSON，
不会执行下载内容里的任何代码。
"""

from __future__ import annotations

import json
import os
import re
import subprocess
import sys
import uuid
from collections import Counter
from pathlib import Path
from urllib.parse import quote

ROOT = Path(__file__).resolve().parents[1]
SOURCES = ROOT / "scripts" / "recipe_sources.json"
RAW_DIR = ROOT / "data" / "raw"
SEED_DIR = ROOT / "data" / "seed"
BASE = "https://cdn.jsdelivr.net/gh/Anduin2017/HowToCook@master/"
LOCAL_ROOT = Path(os.environ.get("HOWTOCOOK_DIR", str(ROOT.parent / ".cache" / "HowToCook-gitee")))

# 标准食材名映射：先保持精简，后续在管理后台扩展。
CANON = {
    "西红柿": "番茄",
    "洋柿子": "番茄",
    "番茄": "番茄",
    "马铃薯": "土豆",
    "土豆": "土豆",
    "小葱": "葱",
    "香葱": "葱",
    "大葱": "葱",
    "葱花": "葱",
    "葱": "葱",
    "大蒜": "蒜",
    "蒜瓣": "蒜",
    "蒜末": "蒜",
    "蒜蓉": "蒜",
    "蒜": "蒜",
    "生姜": "姜",
    "姜片": "姜",
    "姜末": "姜",
    "姜": "姜",
    "食用油": "食用油",
    "油": "食用油",
    "生抽": "生抽",
    "酱油": "生抽",
    "老抽": "老抽",
    "白糖": "糖",
    "砂糖": "糖",
    "糖": "糖",
    "淀粉": "淀粉",
    "生粉": "淀粉",
    "鸡蛋": "鸡蛋",
    "鸡子": "鸡蛋",
    "猪瘦肉": "瘦肉",
    "瘦肉": "瘦肉",
    "里脊肉": "里脊肉",
    "里脊": "里脊肉",
    "尖椒": "青椒",
    "青椒": "青椒",
    "菜花": "花菜",
    "花菜": "花菜",
    "绿花菜": "西兰花",
    "西兰花": "西兰花",
    "卷心菜": "包菜",
    "圆白菜": "包菜",
    "包菜": "包菜",
    "黑木耳": "木耳",
    "木耳": "木耳",
    "嫩豆腐": "豆腐",
    "老豆腐": "豆腐",
    "豆腐": "豆腐",
    "松花蛋": "皮蛋",
    "皮蛋": "皮蛋",
    "白米饭": "米饭",
    "剩米饭": "米饭",
    "米饭": "米饭",
    "挂面": "面条",
    "面": "面条",
    "面条": "面条",
    "蒜薹": "蒜苔",
    "蒜苔": "蒜苔",
    "白砂糖": "糖",
    "蒜头": "蒜",
    "内酯豆腐": "豆腐",
    "干木耳": "木耳",
    "湿木耳": "木耳",
    "食用盐": "盐",
    "内脂豆腐": "豆腐",
    "生抽酱油": "生抽",
    "老抽酱油": "老抽",
    "鸡翅中": "鸡翅",
    "青茄子": "茄子",
    "紫茄子": "茄子",
    "长茄子": "茄子",
    "盐量": "盐",
    "肉量": "肉",
    "猪五花肉": "五花肉",
    "生姜片": "姜",
    "干香菇": "香菇",
    "大鸡腿": "鸡腿",
    "手枪腿": "鸡腿",
    "开水": "水",
    "温水": "水",
    "清水": "水",
    "食盐": "盐",
    "味素": "味精",
    "冷饭": "米饭",
    "干面条": "面条",
    "午餐肉罐头": "午餐肉",
    "基围虾": "虾",
    "冷冻去头去皮基围虾": "虾",
    "冷冻去皮基围虾": "虾",
    "全脂牛奶": "牛奶",
    "玉米粒": "玉米",
    "大葱小": "葱",
}

ALIASES = {
    "番茄": ["西红柿", "洋柿子"],
    "土豆": ["马铃薯"],
    "葱": ["小葱", "香葱", "大葱", "葱花"],
    "蒜": ["大蒜", "蒜瓣", "蒜末", "蒜蓉"],
    "姜": ["生姜", "姜片", "姜末"],
    "食用油": ["油"],
    "生抽": ["酱油"],
    "糖": ["白糖", "砂糖"],
    "淀粉": ["生粉"],
    "鸡蛋": ["鸡子"],
    "瘦肉": ["猪瘦肉"],
    "里脊肉": ["里脊"],
    "青椒": ["尖椒"],
    "花菜": ["菜花"],
    "西兰花": ["绿花菜"],
    "包菜": ["卷心菜", "圆白菜"],
    "木耳": ["黑木耳"],
    "豆腐": ["嫩豆腐", "老豆腐"],
    "皮蛋": ["松花蛋"],
    "米饭": ["白米饭", "剩米饭"],
    "面条": ["挂面", "面"],
    "蒜苔": ["蒜薹"],
}

STAPLES = {
    "食用油", "盐", "糖", "生抽", "老抽", "酱油", "醋", "陈醋", "香醋", "白醋",
    "料酒", "黄酒", "淀粉", "生粉", "蚝油", "胡椒粉", "白胡椒粉", "黑胡椒粉",
    "花椒", "花椒粉", "八角", "桂皮", "香叶", "干辣椒", "豆瓣酱", "郫县豆瓣酱",
    "番茄酱", "鸡精", "味精", "香油", "芝麻油", "辣椒油", "孜然", "孜然粉",
    "五香粉", "十三香", "白芝麻", "熟芝麻", "葱", "姜", "蒜", "冰糖",
    "食用油", "橄榄油", "黄油", "白砂糖", "陈醋", "香醋",
    "水", "黄豆酱", "甜面酱", "蒜蓉辣酱", "香辣酱", "油泼辣子",
}

TOOLS = {
    "锅", "炒锅", "平底锅", "汤锅", "蒸锅", "砂锅", "高压锅", "电压力锅",
    "电饭煲", "电炖锅", "微波炉", "烤箱", "空气炸锅", "电饼铛", "面包机",
    "铲", "锅铲", "刀", "菜刀", "碗", "盘", "筷子", "案板", "漏勺", "筛网",
    "打蛋器", "搅拌机", "料理机", "破壁机", "擀面杖", "刮刀", "裱花袋",
    "烤盘", "油纸", "烘焙纸", "锡纸", "保鲜膜", "厨房纸", "牙签", "棉线",
    "温度计", "秤", "量杯", "量勺", "模具", "蒸箱", "烧烤架", "竹签",
}

VEGETABLES = {
    "番茄", "土豆", "青椒", "红椒", "尖椒", "洋葱", "胡萝卜", "白萝卜", "黄瓜",
    "茄子", "西兰花", "花菜", "包菜", "生菜", "油麦菜", "菠菜", "韭菜", "芹菜",
    "蒜苔", "豆角", "四季豆", "荷兰豆", "娃娃菜", "白菜", "冬瓜", "南瓜",
    "丝瓜", "苦瓜", "莴笋", "莲藕", "藕", "山药", "玉米", "金针菇", "香菇",
    "木耳", "口蘑", "杏鲍菇", "茶树菇", "豆腐", "豆干", "香干", "腐竹",
    "毛豆", "豌豆", "西葫芦", "茭白", "芋头", "红薯", "紫菜", "海带",
}

MEATS = {
    "猪肉", "五花肉", "瘦肉", "里脊肉", "排骨", "猪蹄", "猪肝", "牛肉", "牛腩",
    "牛柳", "羊肉", "羊排", "鸡肉", "鸡翅", "鸡腿", "鸡胸肉", "鸡爪", "鸭肉",
    "鸭", "培根", "香肠", "腊肠", "火腿", "肉末", "肉馅",
}

AQUATIC = {
    "鱼", "鲈鱼", "鲤鱼", "草鱼", "鲫鱼", "鳕鱼", "三文鱼", "虾", "龙虾",
    "小龙虾", "蟹", "螃蟹", "生蚝", "蛤", "贝", "鱿鱼", "海参", "鳝丝",
}

DAIRY_EGG = {"鸡蛋", "鸭蛋", "鹌鹑蛋", "皮蛋", "牛奶", "奶油", "芝士", "奶酪", "黄油", "酸奶"}

GRAINS = {
    "米饭", "大米", "小米", "面条", "挂面", "面粉", "面包", "吐司", "燕麦",
    "年糕", "粉丝", "粉条", "河粉", "意面", "意大利面", "饺子皮", "馄饨皮",
    "馒头", "花卷", "饼", "手抓饼", "玉米",
}

UNIT_RE = re.compile(
    r"([0-9]+(?:\.[0-9]+)?)(?:\s*[-~至～–—]\s*[0-9]+(?:\.[0-9]+)?)?\s*"
    r"([a-zA-Z%]+|[一-龥]+)"
)
TIME_RE = re.compile(r"(\d+)\s*分钟")
STAR_RE = re.compile(r"预估烹饪难度：\s*([★☆]+)")
CAL_RE = re.compile(r"预估卡路里：\s*(\d+)")


def clean_text(s: str) -> str:
    """去掉 Markdown 符号并压缩空白。"""
    s = s.replace("`", "").replace("**", "")
    s = re.sub(r"\s+", " ", s).strip()
    return s


def canon(name: str) -> str:
    """把食材名归一成标准名，并清掉括号、用量、备注等噪声。"""
    name = clean_text(name)
    name = re.sub(r"[（(].*$", "", name).strip()
    name = name.strip(":：")
    name = name.replace("的数量", "").replace("的用量为", "").replace("用量为", "").strip()
    name = re.sub(r"^的", "", name).strip()
    name = re.sub(r"共$", "", name).strip()
    name = re.sub(r"各$", "", name).strip()
    # 去掉混进食材名末尾的用量，如「挂面 1 把」。
    name = re.sub(
        r"(?:\s+\d+(?:\.\d+)?(?:\s*[-~至～–—]\s*\d+(?:\.\d+)?)?|\s*[一二两三四五六七八九十半])\s*"
        r"(?:个|只|条|根|片|块|瓣|段|颗|粒|把|勺|碗|杯|滴|张|包|袋|瓶|罐|盒|份|斤|两|克|千克|毫升|升|棵|株|朵|枚|串|扎|卷|叶|拇指).*$",
        "",
        name,
    ).strip()
    name = re.sub(r"小$", "", name).strip()
    name = re.sub(r"\.{2,}.*$", "", name).strip()
    name = re.sub(r"\s+\d+(?:\.\d+)?$", "", name).strip()
    return CANON.get(name, name)


def is_staple(name: str) -> bool:
    """判断是否常备调料/基础食材（推荐时默认家里有）。"""
    if name in STAPLES:
        return True
    if name.endswith("油") and name not in {"油麦菜"}:
        return True
    return False


def guess_category(name: str) -> str:
    """根据食材名粗略推断分类（蔬菜/肉禽/水产/蛋奶/主食/调料）。"""
    if is_staple(name):
        return "调料"
    if name in MEATS or any(k in name for k in ("肉", "排骨", "鸡翅", "鸡腿", "鸡爪")):
        return "肉禽"
    if name in AQUATIC or any(k in name for k in ("鱼", "虾", "蟹", "贝", "鱿鱼", "海参", "生蚝")):
        return "水产"
    if name in DAIRY_EGG or any(k in name for k in ("蛋", "奶", "芝士", "奶酪")):
        return "蛋奶"
    if name in GRAINS or any(k in name for k in ("米", "面", "粉", "饭", "饼", "燕麦")):
        return "主食"
    if name in VEGETABLES or any(k in name for k in ("菜", "瓜", "菇", "笋", "藕", "豆", "椒", "苗")):
        return "蔬菜"
    return "其他"


def split_sections(md: str) -> tuple[str, str, dict[str, list[str]]]:
    """解析 Markdown：返回标题、简介和 ``## 二级标题`` 分段内容。"""
    lines = md.splitlines()
    title = "未命名菜谱"
    description: list[str] = []
    sections: dict[str, list[str]] = {}
    current: str | None = None
    saw_title = False
    for line in lines:
        if line.startswith("# ") and not saw_title:
            title = clean_text(line[2:])
            saw_title = True
            continue
        if line.startswith("## "):
            current = clean_text(line[3:])
            sections.setdefault(current, [])
            continue
        if current is None:
            if saw_title and line.strip() and not line.startswith("预估"):
                description.append(line.strip())
        else:
            sections[current].append(line)
    return title, " ".join(description), sections


CN_NUM = {
    "一": 1, "二": 2, "两": 2, "三": 3, "四": 4, "五": 5,
    "六": 6, "七": 7, "八": 8, "九": 9, "十": 10, "半": 0.5,
}
UNIT_PATTERN = (
    r"(?:g|kg|ml|mL|L|l|克|千克|毫升|升|个|只|条|根|片|块|瓣|段|"
    r"颗|粒|把|勺|碗|杯|滴|张|包|袋|瓶|罐|盒|份|斤|两|棵|株|朵|枚|串|扎|卷|叶|拇指)"
)
LEAD_CN_RE = re.compile(rf"^([一二两三四五六七八九十半]+)\s*({UNIT_PATTERN})\s*(.+)$")
LEAD_NUM_RE = re.compile(
    rf"^([0-9]+(?:\.[0-9]+)?)(?:\s*[-~至～–—]\s*[0-9]+(?:\.[0-9]+)?)?\s*"
    rf"({UNIT_PATTERN})\s*(?:的)?\s*(.+)$"
)
TRAIL_NUM_RE = re.compile(
    rf"^(.+?)\s*(?:约\s*)?([0-9]+(?:\.[0-9]+)?)(?:\s*[-~至～–—]\s*[0-9]+(?:\.[0-9]+)?)?\s*"
    rf"({UNIT_PATTERN})\s*.*$"
)


def parse_amount(text: str) -> tuple[float | None, str | None]:
    """从“1.5 个 / 200g / 适量”这类文本中提取数量和单位。"""
    text = clean_text(text)
    text = text.replace("* 份数", "").replace("×份数", "").replace("*份数", "")
    m = UNIT_RE.search(text)
    if not m:
        return None, None
    try:
        amount = float(m.group(1))
    except ValueError:
        return None, None
    return amount, m.group(2)


def is_tool(name: str) -> bool:
    """判断名称是不是锅碗瓢盆等工具，避免把工具当成食材。"""
    if name in TOOLS:
        return True
    tool_words = (
        "高压锅", "砂锅", "铝锅", "铁锅", "燃气灶", "烤箱", "微波炉",
        "电饭煲", "空气炸锅", "案板", "漏勺", "打蛋器", "烤盘", "锡纸",
        "保鲜膜", "厨房纸", "牙签", "棉线", "温度计", "量杯", "量勺",
        "蒸箱", "烧烤架", "竹签", "模具", "水果刀", "冰箱", "砵",
    )
    if any(w in name for w in tool_words):
        return True
    return name in {"碗", "盘", "刀", "铲", "锅"} or name.endswith(("碗", "盘"))


KNOWN_INGREDIENTS = (
    set(CANON) | set(CANON.values()) | STAPLES | VEGETABLES | MEATS
    | AQUATIC | DAIRY_EGG | GRAINS
    | {
        "水", "虾仁", "豆豉", "花生", "熟花生", "生花生", "花生碎",
        "香辣酱", "蒜蓉辣酱", "油泼辣子", "芝麻", "可乐", "雪碧",
        "啤酒", "黄酒", "芥末", "香菜", "蒜苗", "青红椒", "红椒",
        "小米辣", "朝天椒", "螺丝椒", "辣椒", "咸鸭蛋", "蛋清",
        "面粉", "面包糠", "糯米", "紫菜", "海带", "虾皮",
    }
)


def is_known_ingredient(name: str) -> bool:
    """判断名称是否像已知食材，用于过滤“必备原料”段落里的说明文字。"""
    if name in KNOWN_INGREDIENTS:
        return True
    return name.endswith(("肉", "鱼", "虾", "菜", "菇", "豆腐", "蛋", "面", "米",
                          "粉", "油", "盐", "糖", "醋", "酱", "椒", "葱", "姜", "蒜"))


def is_main_category(name: str) -> bool:
    """判断食材是否属于会进“主料”列表的类别（肉/水产/蛋奶/主食/蔬菜）。"""
    if is_staple(name):
        return False
    return guess_category(name) in {"肉禽", "水产", "蛋奶", "主食", "蔬菜"}


def parse_item_line(raw: str) -> list[tuple[str, float | None, str | None, bool]]:
    """解析一行食材，返回多个 ``(名称, 数量, 单位, 是否可选)``。

    兼容 ``西红柿 = 1 个``、``盐 2 克``、``10g 的干紫菜``、
    ``料酒或啤酒``、``A、B`` 等写法。
    """
    text = clean_text(raw).lstrip("*-").strip()
    optional = any(k in text for k in ("可选", "可加可不加", "个人口味", "按个人"))
    text = re.sub(r"[（(](?:可选|可加可不加)[）)]", "", text).strip()
    # 先去掉括号里的说明，避免「（喜欢就放 2 个）」被拆成食材。
    text = re.sub(r"[（(][^（）()]*[）)]", "", text).strip()
    text = re.sub(r"[（(].*$", "", text).strip()
    text = text.replace("* 份数", "").replace("×份数", "").replace("*份数", "").strip()
    if not text:
        return []
    # 「干木耳: 20g / 湿木耳: 120g」按斜杠拆开分别解析。
    if "://" not in text and "/" in text:
        parts = [p.strip() for p in text.split("/") if p.strip()]
        if len(parts) > 1:
            out: list[tuple[str, float | None, str | None, bool]] = []
            for part in parts:
                out.extend(parse_item_line(part))
            return out
    # 「料酒或啤酒」按“或”拆成两个候选。
    if "或" in text and "或者" not in text:
        parts = [p.strip() for p in text.split("或") if p.strip()]
        if len(parts) > 1 and all(len(p) <= 12 for p in parts):
            out: list[tuple[str, float | None, str | None, bool]] = []
            for part in parts:
                out.extend(parse_item_line(part))
            return out
    # 把「小米辣: 2 个」当成「小米辣 = 2 个」处理。
    if "：" in text or ":" in text:
        text = text.replace("：", ":")
        if "http" not in text:
            text = text.replace(":", "=", 1)
    if "=" in text:
        left, right = text.split("=", 1)
        amount, unit = parse_amount(right)
        return [(left, amount, unit, optional)]
    # 「A、B，C」这类多食材行，先拆分再解析。
    if any(sep in text for sep in ("、", "，", ",")):
        out: list[tuple[str, float | None, str | None, bool]] = []
        for part in re.split(r"[、，,]", text):
            part = part.strip()
            if part:
                out.extend(parse_item_line(part))
        return out
    m = LEAD_CN_RE.match(text)
    if m:
        return [(m.group(3), CN_NUM.get(m.group(1), 1), m.group(2), optional)]
    m = LEAD_NUM_RE.match(text)
    if m:
        name = re.sub(r"^的", "", m.group(3)).strip()
        if name:
            return [(name, float(m.group(1)), m.group(2), optional)]
    m = TRAIL_NUM_RE.match(text)
    if m:
        return [(m.group(1), float(m.group(2)), m.group(3), optional)]
    return [(text, None, None, optional)]


def parse_ingredients(lines: list[str], essential: list[str]) -> list[dict]:
    """解析“计算”段和“必备原料”段，合并去重并标注主料/辅料/调料/可选。"""
    items: list[dict] = []
    seen: set[str] = set()

    def add(raw: str, amount: float | None, unit: str | None, optional: bool) -> None:
        name = canon(raw)
        if not name or is_tool(name):
            return
        # 过滤误识别成食材的单位、数字和说明文字。
        if name in {"个", "只", "条", "根", "片", "块", "瓣", "段", "颗", "粒",
                    "把", "勺", "碗", "杯", "滴", "张", "包", "袋", "瓶", "罐",
                    "盒", "份", "斤", "两", "克", "千克", "毫升", "升", "棵", "株",
                    "人"}:
            return
        if re.fullmatch(r"[\d\s.、，,~+\-]+", name):
            return
        if re.fullmatch(rf"[0-9]+(?:\.[0-9]+)?\s*{UNIT_PATTERN}", name):
            return
        if name.endswith(("）", ")")):
            return
        if len(name) > 12 or any(k in name for k in (
            "必须", "不能", "也可", "之前", "新鲜", "泡发", "个人口味",
            "可以不用", "可选取", "但不能", "太久", "大小", "中等",
            "男人", "女人", "灵魂", "进阶", "配料", "挽成结", "不吃辣",
            "这个", "适量", "少许", "总", "共",
        )):
            return
        if unit in {"cm", "厘米", "mm"}:
            amount, unit = None, None
        key = name
        if key in seen:
            if amount is not None:
                for item in items:
                    if item["name"] == key and item["amount"] is None:
                        item.update(amount=amount, unit=unit)
                        break
            return
        seen.add(key)
        if optional:
            role = "optional"
        elif is_staple(name):
            role = "seasoning"
        elif amount is not None or is_main_category(name):
            role = "main"
        else:
            role = "secondary"
        items.append({
            "name": name,
            "raw_name": clean_text(raw),
            "amount": amount,
            "unit": unit,
            "role": role,
        })

    calc_bullets = [x for x in lines if x.strip().startswith(("*", "-"))]
    essential_bullets = [x for x in essential if x.strip().startswith(("*", "-"))]
    source = calc_bullets or essential_bullets
    for line in source:
        for raw, amount, unit, optional in parse_item_line(line):
            add(raw, amount, unit, optional)

    # 补充只出现在「必备原料」里的食材名（如葱花、香油）。
    # 保持严格：来源里的说明文字不能变成食材。
    if calc_bullets:
        for line in essential_bullets:
            for raw, amount, unit, optional in parse_item_line(line):
                name = canon(raw)
                if amount is None and not is_known_ingredient(name):
                    continue
                add(raw, amount, unit, optional)

    # 固定排序：主料 → 辅料 → 调料 → 可选。
    order = {"main": 0, "secondary": 1, "seasoning": 2, "optional": 3}
    items.sort(key=lambda x: (order.get(x["role"], 9), x["name"]))
    for i, item in enumerate(items):
        item["sort_order"] = i
    return items


def parse_steps(lines: list[str]) -> list[str]:
    """解析“操作”段，把编号步骤和缩进提示合并成步骤列表。"""
    steps: list[str] = []
    current: str | None = None
    for line in lines:
        m = re.match(r"^\s*(\d+)\.\s+(.*)$", line)
        if m:
            if current:
                steps.append(current)
            current = clean_text(m.group(2))
            continue
        m = re.match(r"^\s+[-*]\s+(.*)$", line)
        if m and current:
            note = clean_text(m.group(1))
            if note:
                current += f"（提示：{note}）"
            continue
        if line.strip() and current and not line.lstrip().startswith("#"):
            current += " " + clean_text(line)
    if current:
        steps.append(current)
    return [s for s in steps if s]


def parse_recipe(path: str, category: str, md: str) -> dict:
    """把一篇菜谱 Markdown 转换成 seed JSON 里的一条菜谱。"""
    title, description, sections = split_sections(md)
    title = re.sub(r"的做法$", "", title).strip()
    essential = sections.get("必备原料和工具", [])
    calc = sections.get("计算", [])
    operation = sections.get("操作", [])
    ingredients = parse_ingredients(calc, essential)
    steps = parse_steps(operation)
    stars = STAR_RE.search(md)
    difficulty = min(3, max(1, len(stars.group(1).replace("☆", "")))) if stars else 2
    cal = CAL_RE.search(md)
    calories = int(cal.group(1)) if cal else None
    tm = TIME_RE.search(description)
    total_min = int(tm.group(1)) if tm else 20
    prep_min = 5 if total_min > 10 else 3
    cook_min = max(5, total_min - prep_min)
    tags = [category]
    if total_min <= 20:
        tags.append("快手菜")
    if category in {"荤菜", "素菜"}:
        tags.append("下饭菜")
    if category == "早餐":
        tags.append("早餐")
    if category == "汤羹":
        tags.append("汤羹")
    if difficulty == 1:
        tags.append("新手友好")
    rid = str(uuid.uuid5(uuid.NAMESPACE_URL, f"howtocook:{path}"))
    return {
        "id": rid,
        "title": title,
        "description": description,
        "cover_image": None,
        "category": category,
        "cuisine": "家常菜",
        "difficulty": ["", "简单", "中等", "困难"][difficulty],
        "prep_min": prep_min,
        "cook_min": cook_min,
        "total_min": total_min,
        "servings": 1,
        "calories": calories,
        "source_type": "builtin",
        "source_url": "https://github.com/Anduin2017/HowToCook/blob/master/" + quote(path, safe="/"),
        "source_author": "HowToCook contributors",
        "license": "Unlicense",
        "visibility": "public",
        "status": "published",
        "audit_status": "approved",
        "is_official": True,
        "is_featured": False,
        "featured_weight": 1.0,
        "season_tags": [],
        "tags": tags,
        "ingredients": ingredients,
        "steps": steps,
    }


def fetch(path: str) -> str:
    """读取菜谱 Markdown：优先本地镜像，缺失时走 jsDelivr 并重试。"""
    local = LOCAL_ROOT / path
    if local.exists():
        text = local.read_text(encoding="utf-8")
    else:
        url = BASE + quote(path, safe="/")
        last_err = ""
        for _ in range(3):
            proc = subprocess.run(
                ["curl", "-sL", "--fail", "--max-time", "90", url],
                capture_output=True,
            )
            if proc.returncode == 0:
                text = proc.stdout.decode("utf-8")
                break
            last_err = proc.stderr.decode("utf-8", "ignore")[:200]
        else:
            raise RuntimeError(f"curl failed after retries: {last_err}")
    if not text.strip().startswith("#"):
        raise RuntimeError(f"unexpected response: {text[:120]!r}")
    return text


def main() -> None:
    """脚本入口：抓取 50 道菜，生成 recipes.json 和 ingredients.json。"""
    sys.stdout.reconfigure(encoding="utf-8")
    RAW_DIR.mkdir(parents=True, exist_ok=True)
    SEED_DIR.mkdir(parents=True, exist_ok=True)
    sources = json.loads(SOURCES.read_text(encoding="utf-8"))
    recipes: list[dict] = []
    failures: list[tuple[str, str]] = []
    ingredient_index: dict[str, dict] = {}
    unit_counts: dict[str, Counter] = {}

    for i, item in enumerate(sources, 1):
        path, category = item["path"], item["category"]
        try:
            md = fetch(path)
            slug = re.sub(r"[^0-9A-Za-z_.-]+", "_", path)[-80:]
            (RAW_DIR / f"{i:02d}_{slug}.md").write_text(md, encoding="utf-8")
            recipe = parse_recipe(path, category, md)
            recipes.append(recipe)
            for ing in recipe["ingredients"]:
                name = ing["name"]
                if name not in ingredient_index:
                    ingredient_index[name] = {
                        "id": str(uuid.uuid5(uuid.NAMESPACE_URL, f"ingredient:{name}")),
                        "name": name,
                        "category": guess_category(name),
                        "aliases": ALIASES.get(name, []),
                        "default_unit": ing["unit"],
                        "is_staple": is_staple(name),
                    }
                if ing["unit"]:
                    unit_counts.setdefault(name, Counter())[ing["unit"]] += 1
            print(f"[{i:02d}/{len(sources)}] {recipe['title']} ({len(recipe['ingredients'])} ingredients, {len(recipe['steps'])} steps)")
        except Exception as exc:  # noqa: BLE001
            failures.append((path, str(exc)))
            print(f"[{i:02d}/{len(sources)}] FAILED {path}: {exc}")

    for name, counter in unit_counts.items():
        if name in ingredient_index and counter:
            ingredient_index[name]["default_unit"] = counter.most_common(1)[0][0]

    ingredients = sorted(ingredient_index.values(), key=lambda x: (x["category"], x["name"]))
    (SEED_DIR / "recipes.json").write_text(
        json.dumps(recipes, ensure_ascii=False, indent=2), encoding="utf-8"
    )
    (SEED_DIR / "ingredients.json").write_text(
        json.dumps(ingredients, ensure_ascii=False, indent=2), encoding="utf-8"
    )
    print(f"\nOK: {len(recipes)} recipes, {len(ingredients)} ingredients, {len(failures)} failures")
    if failures:
        for path, err in failures:
            print(f"  - {path}: {err}")
        raise SystemExit(1)


if __name__ == "__main__":
    main()
