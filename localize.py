"""Mac-specific supplements for text missing or incorrect in the Windows language data."""

import re

REGIONS = {
    "AFRICA": ("非洲", "保留非洲的几处标志性地貌，其他区域随机生成。"),
    "ANTARCTICA_THAWED": (
        "解冻的南极洲",
        "随机生成的幻想地图。南极洲大部分冰雪已经融化，仅有少数地区仍被冰封。",
    ),
    "EARTH": ("地球", "包含整个地球，陆地轮廓与现实一致，地形和地貌随机生成。"),
    "EAST_ASIA": ("东亚", "东亚的陆地轮廓和喜马拉雅山脉固定，其他地形随机生成。"),
    "WESTERN_EUROPE": ("西欧", "西欧的陆地轮廓和山脉位置固定，其他地形和地貌随机生成。"),
    "OCEANIA": ("大洋洲", "类似群岛地图，破碎的大陆与小岛成群分布，四周是广阔的海洋。"),
    "SMALL_CONT_PLUS": ("小型大陆加强版", "改进了小型大陆的生成方式，并在海上增添了绵延的岛链。"),
    "NORTH_AMERICA": (
        "北美洲",
        "从哥伦比亚到阿拉斯加。陆地轮廓和北部冻土带固定，其他地形和地貌随机生成。",
    ),
    "SOUTH_AMERICA": (
        "南美洲",
        "南美洲的陆地轮廓固定。山脉的位置会变化，其他地形和地貌也随机生成。",
    ),
    "MIDDLE_EAST": ("中东", "从黑海到阿拉伯海。陆地轮廓固定，内部地形随机生成。"),
    "AUSTRALIA": ("澳大利亚", "澳大利亚的地形随机生成，初始位置都在海岸附近。"),
    "CANADA": ("加拿大", "北部为冻土和积雪带，平原、草原与森林成片随机分布。"),
    "SCAN": ("斯堪的纳维亚", "保留斯堪的纳维亚的几处标志性地貌，其他区域随机生成。"),
    "JAPAN": ("日本", "日本的陆地轮廓和主要山脉固定，其他地形随机生成。"),
    "ITALY": ("意大利", "意大利的陆地轮廓和阿尔卑斯山脉固定，其他地形随机生成。"),
    "UK": ("英国", "包括英格兰、苏格兰和北爱尔兰，地形全部随机生成。"),
    "CHINA": ("中国", "由脚本随机生成，陆地轮廓和地形与中国相似。"),
    "RUSSIA": ("俄罗斯", "俄罗斯的陆地轮廓固定，内部地形随机生成。"),
    "TURKEY": ("土耳其", "土耳其的陆地轮廓固定，内陆为随机生成的山地。"),
    "FRANCE": ("法国", "法国的陆地轮廓固定，内部地形随机生成。"),
}
SIZE = {
    "DUEL": "决斗",
    "TINY": "极小",
    "SMALL": "小型",
    "STANDARD": "标准",
    "LARGE": "大型",
    "HUGE": "巨大",
}
EXTRA = {
    "HANDICAP_AI_DEFAULT": "AI",
    "FEATURE_FOUNTAIN_YOUTH": "青春之泉",
    "FEATURE_EL_DORADO": "黄金国",
    "FEATURE_POTOSI": "波托西山",
    "CIV5_FEATURES_FOUNTAIN_YOUTH_HELP": "与之相邻过的单位在此后的整场游戏中，生命值恢复速度翻倍。",
    "CIV5_FEATURES_EL_DORADO_HELP": "首位发现它的玩家获得 500 [ICON_GOLD] 金币。",
    "CIV5_FEATURES_FOUNTAIN_YOUTH_TEXT": "希罗多德很早就记述过这种神奇的泉水。他称其为“生命之水”，据说喝过的人都能长寿。加勒比海和南美洲的原住民也讲述过类似的故事。到了西班牙人远航探险的年代，青春之泉的传说广为流传。相传，1513 年西班牙探险家胡安·庞塞·德莱昂在波多黎各听到泉水的故事，随即扬帆出海，寻找永生的秘密。他抵达了佛罗里达，成为最早踏上那片土地的欧洲人之一，却始终没找到泉水。时至今日，人们仍在电影、书籍、漫画和游戏中讲述这眼神泉，以及人类追求长生的故事。",
    "CIV5_FEATURES_POTOSI_TEXT": "波托西山位于玻利维亚南部。西班牙帝国鼎盛时期开采的白银几乎都来自这座山。人们用美洲驼和骡子将白银驮到海边，再装上运宝船送往欧洲。两百年间，这里共出产近 4.1 万吨纯银，其中 8200 吨直接归西班牙王室所有。1800 年后，主要银矿渐渐枯竭。如今山上仍有人采矿，但以锡矿为主，白银只占一小部分。",
    "CIV5_FEATURES_EL_DORADO_TEXT": "传说中的“失落的黄金城”吸引了大批西班牙征服者前往新大陆，人人都希望找到数不清的财富。近三个世纪里，黄金和宝石的传闻不断把探险家引向南美海岸，沿途的城市也常遭洗劫。直到 1804 年，仍有人组织探险队寻找黄金城。如今人们认为，传说可能源于穆伊斯卡人的一位首领。相传他在就任仪式上将金粉涂满全身，随后纵身跃入瓜塔维塔湖。",
}
for n, name in enumerate(("探险家", "随机大陆", "随机国度"), 1):
    EXTRA[f"MAP_FOLDER_DLC_{n}_TITLE"] = name
    EXTRA[f"MAP_FOLDER_DLC_{n}_DESC"] = name + "地图包"
for key, (label, desc) in REGIONS.items():
    for postfix, scale in [("", "")] + [("_" + k, v) for k, v in SIZE.items()]:
        tag = "CW_MAP_PACK_" + key + postfix
        EXTRA[tag] = label + ("（" + scale + "）" if scale else "")
        EXTRA[tag + "_DESC"] = (scale + "地图。" if scale else "") + desc

FIX = {
    "WONDER_SCENARIO_UNDER_CONSTRUCTION_BY": "{@1_CivName}正在{@2_CityName}建造",
    "OPTIONS": "选项",
    "OTHER": "其他",
    "LOAD_MENU_DLC": "追加内容（DLC）",
    "MODS": "模组",
    "MODDING_SINGLE_PLAYER": "单人游戏",
    "SINGLE_PLAYER": "单人游戏",
    "MULTIPLAYER": "多人游戏",
    "MENU_EXIT_TO_WINDOWS": "退出到桌面",
    "EXIT_TT": "退出游戏，返回桌面。",
    "EXIT_BUTTON": "退出游戏",
    "PLAY_NOW": "快速开始",
    "SETUP_GAME": "设置游戏",
    "START_GAME": "开始游戏",
    "NEXT_TURN": "下一回合",
    "CITY_OF": "{1_CivAdjective:textkey}的城市{2_CityName}",
    "CITY_PUPPET": "这座城市是[ICON_PUPPET]傀儡城市，您暂时无法直接管理它。",
    "CHOOSE_INTERNATIONAL_TRADE_ROUTE_ITEM_TT_BUILDING": "{1_CityName}的建筑提供的金币加成为 {2_Num}",
    "NOTIFICATION_LEAGUE_VOTING_RESULT_MEMBER_VOTE": "[ICON_BULLET]{@3_CivName}向{2_ResolutionChoiceText}投了{1_NumVotes}票",
    "MISC_TRAINED_UNIT_IN_LIMITED": "您已在{@2_CityName}训练了{@1_UnitName}。",
    "EUPANEL_EMPIRE_VERY_UNHAPPY_PENALTY": "帝国[ICON_HAPPINESS_4]非常不满",
    "EO_CITY_UNHAPPINESS_COLLAPSE": "[ICON_MINUS]各城市明细",
    "TP_CULTURE_FROM_HAPPINESS": "[ICON_BULLET]来自多余[ICON_HAPPINESS_1]幸福度的文化值为[COLOR_POSITIVE_TEXT]+{1_Num}[ENDCOLOR]。",
    "TRADE_ROUTE_INCOME_INFO": "每条商路基础收益为{1_Num}[ICON_GOLD]金币[NEWLINE]每位[ICON_CITIZEN]市民提供{2_Num}[ICON_GOLD]金币",
}
PAT = re.compile(r"(\[[A-Za-z_][^\[\]]*\]|\{[^{}]*\})")


def translate(tag, en, zh, converter):
    key = tag.removeprefix("TXT_KEY_")
    if key == "CREDIT_MILES":
        return en.replace(
            "Uses Miles Sound System. Copyright", "采用 Miles 音效系统。版权所有"
        ).replace(" by RAD", " RAD")
    if key in FIX:
        return FIX[key]
    if key == "POPUP_GOLD_AND_CULTURE_CITY_CAPTURE" and "ICON_GREAT_WORK" in en:
        return "攻占{@4_CityName}后，您掠夺了{1_Num}[ICON_GOLD]金币、{2_Num}[ICON_CULTURE]文化值和{3_Num}[ICON_GREAT_WORK]巨作！"
    if key == "TECH_THEOLOGY_HELP" and "ICON_CULTURE" in en:
        return "可以建造多种专业建筑和奇观，提高[ICON_CULTURE]文化值产出，加快[ICON_GREAT_PEOPLE]伟人的诞生。"
    if zh is None:
        return EXTRA[key]
    zh = zh.replace("[ICON_CULURE]", "[ICON_CULTURE]").replace("[ICON_ULTURE]", "[ICON_CULTURE]")
    if key in ("PRODMOD_BUILDING_POLICY_PLAYER", "PRODMOD_UNIT_COBMAT_CLASS_PLAYER"):
        zh = zh.replace("[ICON_BULLET", "[ICON_BULLET]", 1)
    # Control codes stay intact. Convert any human-readable plural alternatives inside braces too.
    zh = (
        zh.replace("[[its]", "自己的")
        .replace("[[NEWLINE]", "[NEWLINE]")
        .replace("[NEWLINE—", "[NEWLINE]—")
        .replace("[TAB--", "[TAB]——")
        .replace("！ENDCOLOR]", "！[ENDCOLOR]")
        .replace("COLO蹟", "COLOR")
        .replace("ADVISO蹟", "ADVISOR")
        .replace("[/ENDCOLOR]", "[ENDCOLOR]")
    )
    parts = PAT.split(zh)
    for i, part in enumerate(parts):
        if i % 2 == 0 or re.search("[\u3400-\u9fff]", part):
            parts[i] = converter.convert(part)
    return "".join(parts)
