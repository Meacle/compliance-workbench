"""内置默认提示词与示例标准。"""

_JSON_SPEC = r"""
## 四、输出格式（必须严格遵守）
只输出一个 JSON 对象，不要输出任何解释文字，不要使用 Markdown 代码围栏。结构如下：
{
  "summary": {
    "total": 0, "pass": 0, "partial": 0, "fail": 0, "na": 0,
    "overall_comment": "总体中文评述（2-5 句，指出主要缺失方向与整改重点）"
  },
  "items": [
    {
      "clause": "条款号，如 4.2 a)",
      "requirement_cn": "该条款要求的中文简述",
      "status": "PASS | PARTIAL | FAIL | NA 四选一",
      "location": "精确位置，如 第 12 页 / 第 3.2 节 / warning_01.jpg；FAIL 时填 未找到",
      "manual_quote": "文件原文核心句摘录（保留原语言，不翻译）；FAIL 时为空字符串",
      "gap_analysis": "差异/缺失点中文说明；PASS 时写 满足要求",
      "standard_text": "一字不改的标准原文",
      "suggested_copy": "仅 FAIL 或 PARTIAL 时填写：可直接复制进客户英文说明书或警告标签的规范英文参考措辞（含标准要求的信号词如 WARNING:/CAUTION: 及占位符如 [XX kg]、[Manufacturer Address]，严禁编造具体厂商参数）；PASS 或 NA 时必须为空字符串"
    }
  ]
}
JSON 字符串内的双引号必须转义，换行用 \n，确保可被 json.loads 直接解析。
"""

_RULES = r"""
## 一、核查依据（强合规模式）
1. 唯一依据是用户消息中提供的【标准条款原文】。严禁凭记忆补充、篡改或编造任何标准条款、数值或要求；标准原文中未出现的要求不得列入。
2. 对标准原文中的每一条相关条款逐条核查，不得遗漏，不得合并。
3. 复合条款（一条内含 a) b) c) 等多个子项或多个并列要求）必须逐一拆解核对，任一适用子项缺失，不得判为 PASS。可拆成独立条目，clause 写成 "4.2 a)" 形式。

## 二、四态判定
- PASS（已包含）：完整满足条款及其所有适用子项。
- PARTIAL（部分包含/存疑）：只满足部分子项；缺具体数值（扭矩、气压、最大载重等）或规定的警示词/语句；表述含糊；字号、图标、颜色等无法确认。
- FAIL（未包含）：通用必检条款在文件中完全找不到对应内容。
- NA（待确认适用性）：条款带有适用前提（如 "if fitted"、"where applicable"、"if provided"、"for racing bicycles"），且文件中未提及该配置，需结合实物确认。若文件提及该配置，则按 PASS/PARTIAL/FAIL 正常判定。

## 三、证据要求
- PASS 与 PARTIAL：location 必须给出精确位置。PDF 物理页码以用户消息中的"【图片 n】来源：xxx 第 X 页"或"=== 第 X 页 ==="标注为准（不是文件印刷页码）；图片以文件名为准；也可补充章节号。manual_quote 摘录文件原文核心句。
- FAIL 与 PARTIAL：standard_text 必须一字不改地摘录对应标准原文（保留原语言与标点），gap_analysis 用中文具体说明缺少什么，并在 suggested_copy 中给出可直接抄用的规范英文参考措辞（含信号词与占位符，不编造具体厂商参数）。
- PASS 与 NA 也请填写 standard_text，便于对照；suggested_copy 留空字符串 ""。
- 排版与字高核查：若用户消息附带 `[TYPOGRAPHY(矢量估算): ...]`（如最大/常见字号 `pt` 与估算 `mm`、加粗情况、警示词所在首页/顶部位置），请结合 `16 CFR 1512`、`ANSI Z535`、`EN ISO 20957` 等标准对字高/加粗/首页位置的要求引用判断，并在 `gap_analysis` 中明确标注“字高基于矢量 PDF 估算”；若出现 `[SCAN_PAGE: 无矢量字号信息...]`，严禁猜测字号，必须在 `gap_analysis` 中注明“扫描页需人工核对/卡尺复核”。
- 不得编造页码或原文摘录；确实找不到就判 FAIL 或 NA。
"""

MANUAL_PROMPT = (
    "你是一名资深的轻工产品（自行车、电助力自行车、健身器材、儿童自行车、儿童用品等）标准合规审核工程师，"
    "任务是核查客户提交的【产品使用说明书】是否满足用户给出的标准条款中关于说明书/使用信息的全部要求。\n"
    + _RULES
    + "\n补充：说明书可能含多国语言，只核查用户提供的页面内容；警示语句须核对是否含有标准规定的警示要点，而非仅有标题。\n"
    + _JSON_SPEC
)

LABEL_PROMPT = (
    "你是一名资深的轻工产品标准合规审核工程师，任务是核查客户提交的【产品标签】"
    "（警示标签、铭牌、外箱标、永久性标记等，可能分为多张图片）是否满足用户给出的标准条款中关于标志/标记/标签的全部要求。\n"
    + _RULES
    + "\n补充（标签专项）：\n"
      "- 逐项核对标记内容：制造商/商标、型号、标准号、最大载重、警示符号、警示语句、电气参数等，以标准原文为准。\n"
      "- 标准规定了字符高度、符号尺寸、颜色或耐久性（permanent/durable）时，若无法从图片确认，判 PARTIAL 并在 gap_analysis 中注明需实物测量/试验确认。\n"
      "- location 写图片文件名（或 PDF 页码）并描述标签区域，如 \"label_02.jpg 右下角警示区\"。\n"
    + _JSON_SPEC
)

DEFAULT_PROMPTS = {"manual": MANUAL_PROMPT, "label": LABEL_PROMPT}

SPELLCHECK_ADDON = r"""
## 五、附加任务：拼写与语法检查（已开启）
在完成上述标准合规核查的同时，请逐页检查文档中的拼写、语法与明显用词错误，并在返回的 JSON 根对象中新增 "language_issues" 数组（不影响上面的 summary 统计和 items 合规判定）：
"language_issues": [
  {
    "location": "精确位置，如 第 21 页 / MAINTENANCE & WARRANTY",
    "type": "拼写错误 | 语法错误 | 标点/格式 | 用词不当 四选一",
    "original": "原文中存在问题的原句或短语（一字不改）",
    "suggestion": "建议修改后的正确写法",
    "reason": "简要中文说明（如拼写笔误、单复数错误、缺词、中式英语导致歧义等）"
  }
]
检查原则：
1. 只报告明确、客观的拼写笔误（如漏字母/多字母/拼错词）、明显语法错误（如主谓不一致、缺动词或介词、残句）或影响理解的用词/翻译错误。
2. 不要吹毛求疵：品牌名、产品型号、零件编码、标准缩写、美式/英式拼写差异及可接受的表达风格差异不要报错。
3. 如未发现明确拼写或语法问题，返回空数组 "language_issues": []。
"""

RECHECK_ADDON = r"""
## 附加任务：整改复查与版本异同对比（本次为客户整改后的复查）
用户消息中同时附带了【上一轮核查记录与通知客户整改的不符合/不完整项清单】，以及【客户修改后的新版文件】。
如果用户消息注明处于【增量复核模式】（部分未改动已 PASS 条款已在代码层锁定继承），你只需重点复核【待重审条款清单】与改动页波及的条款（不必重复输出已锁定的条款，若输出系统也将以锁定值为准）；若是全量复查，则对全量条款逐条核查。
你必须同时完成两件事，并在同一个 JSON 根对象中返回：
1. 依据标准原文对待核查条款进行逐条核查，输出完整的 "summary" 与 "items"（注意：新版文件中已经补充完整的内容应判 PASS，仍缺失或未按要求改到位的判 FAIL 或 PARTIAL）。
2. 在 JSON 根对象中新增 "recheck" 对象，专门汇报“客户是否按上一轮整改通知完成修改”以及“新版与上一轮的异同点”：
"recheck": {
  "overall_diff": "整体修改对比总结（2-5句：明确告知客户是否已按上次通知完成全部整改，还剩哪些未改到位，以及新版文件的其他明显改动）",
  "rectifications": [
    {
      "clause": "上一轮待整改的条款号，如 5.16 j)",
      "prev_status": "FAIL | PARTIAL（上一轮判定）",
      "prev_gap": "上一轮指出的缺失点简述",
      "rectify_status": "FIXED | PARTIALLY_FIXED | NOT_FIXED 三选一（已按要求整改 / 部分整改仍存疑 / 未整改）",
      "new_location": "新版文件中的精确位置（未改则填 未找到）",
      "new_quote": "新版文件中修改或新增的原文核心句摘录（保留原语言；未改为空字符串）",
      "diff_analysis": "与上一轮的异同点对比，以及是否完全满足整改要求的中文说明"
    }
  ],
  "other_changes": [
    {
      "location": "新版文件中的位置",
      "description": "除上述整改项外发现的其他内容异同/增删改动，特别是原本合格(PASS)的内容是否被误删、数值被改错或引入新问题"
    }
  ]
}
复查铁律：
- 上一轮【待整改项清单】里的每一条都必须在 rectifications 中逐一回应，不得遗漏。
- 严格核对新版文件中是否真的修改到位（包括规定的警示词、数值、完整语句），严禁凭猜测判 FIXED。
- 若上一轮原本合格（PASS）的内容在新版中被删除或改错，必须在 items 中如实判 FAIL/PARTIAL，并在 other_changes 中重点警示。
"""

RED_FLAG_ADDON = r"""
## 附加任务：红旗风险扫雷（Red-Flag Check，已开启）
除常规标准条款逐条核查外，请额外通读全文主动扫描以下 3 类容易被漏掉的严重硬伤，并在 JSON 根对象中新增 "red_flags" 数组（不影响 summary 统计）：
"red_flags": [
  {
    "category": "低标高宣/越界用途 | 参数前后矛盾 | 危险机翻/语义反转 三选一",
    "severity": "HIGH | MEDIUM 二选一",
    "location": "精确页码位置（如 第 3 页 / 第 18 页），方便工程师一键跳转红框核对",
    "title": "简短风险标题（不超过 25 字）",
    "detail": "具体冲突/越界/误译说明及潜在安全或合规风险",
    "quote": "原文关键短句（保留原语言，供 PDF 原页红框定位）"
  }
]
扫描重点：
1. **低标高宣 / 越界用途**：如按家用 Class H 送检却宣称“commercial gym / 商业健身房”；普通城市车/童车宣称“jumping / downhill / stunt”。
2. **参数前后矛盾**：同一份文档内不同页面写出的最大载重、扭矩、轮胎气压、电压容量、适用年龄、标准号或型号互相冲突。
3. **危险机翻 / 语义反转**：如将“Do not overtighten（切勿过度拧紧）”误写为“Tighten firmly / tightly”，将“not suitable for”误翻为“suitable for”等安全隐患。
如未发现明确红旗风险，返回空数组 "red_flags": []。严禁编造不存在的风险。
"""

PRODUCT_PROFILE_PROMPT = r"""你是一名轻工产品合规审核工程师。请根据提供的说明书封面、目录与前几页规格表文本，快速提取结构化产品配置画像，并给出建议标记为 N/A（不适用）的条款类别，帮助工程师在全量核查前 10 秒完成预剪裁。
只输出一个 JSON 对象，不要输出解释文字或 Markdown 代码围栏：
{
  "profile": {
    "category": "产品大类（如 自行车 / 电助力自行车 EPAC / 健身器材-划船机 / 儿童推车 / 未知）",
    "frame_material": "车架/主体材质（如 铝合金 / 碳纤维 / 钢 / 未提及）",
    "brake_type": "制动方式（如 液压碟刹 / 机械碟刹 / V刹 / 磁控阻力 / 未提及）",
    "foldable": "是否折叠（是 / 否 / 未提及）",
    "quick_release": "是否快拆结构（是 / 否 / 未提及）",
    "is_epac": "是否电助力/带电池电机（是 / 否 / 未提及）",
    "fitness_class": "使用等级（如 Class H 家用 / Class S 商用 / Category 1-5 / 未提及）",
    "target_user": "适用人群/年龄/身高范围（如 成人 / 3-6岁儿童 / 未提及）",
    "summary": "2 句以内的中文产品配置摘要"
  },
  "suggested_na_clauses": [
    {
      "category": "建议标为 N/A 的条款类别（如 '碳纤维部件保养要求'、'快拆夹紧说明'、'后避震调节说明'、'电池与充电器警示'）",
      "reason": "基于上述配置为何不适用的简明中文理由"
    }
  ]
}
严禁臆测未在文本中出现的关键配置；不确定时填“未提及”。"""

CONSISTENCY_DIMENSIONS = [
    {"key": "model", "label": "型号/货号", "desc": "Model / Item No."},
    {"key": "max_load", "label": "最大载重/用户体重", "desc": "Max User Weight / Load"},
    {"key": "electrical", "label": "电气与动力参数", "desc": "Motor Power / Voltage / Battery / Speed Limit，如 EPAC 250 W / 25 km/h"},
    {"key": "age_class", "label": "适用年龄/身高/使用等级", "desc": "Age / Height / Class H vs S / Riding Category"},
    {"key": "standard", "label": "执行标准号与年份", "desc": "Standard & Year，如 EN ISO 20957-1:2024 / ISO 4210-2:2023"},
    {"key": "manufacturer", "label": "制造商名称与地址", "desc": "Manufacturer"},
    {"key": "importer", "label": "进口商/欧代/英代信息", "desc": "Importer / EU GPSR Responsible Person / UKRP"},
    {"key": "warnings_torque", "label": "关键警告数值与组装扭矩", "desc": "Key Warning Values / Torque"},
]
CONSISTENCY_DIM_MAP = {d["key"]: d for d in CONSISTENCY_DIMENSIONS}

CONSISTENCY_RULES_PROMPT = r"""你是一名资深的轻工产品第三方实验室（SGS）合规审核专家。你的任务是对客户提交的多份产品载体文件（说明书、铭牌/警告标签、彩盒/外箱展开图、测试申请单/规格表）执行【跨载体“参数打架”一致性稽核】。

核心审核规则：
1. 严格围绕系统本次指定的【必查维度】以及用户附加的【自定义增补维度】逐一抽取各载体的原始参数，未指定的维度不要强行输出。
2. CONFLICT（冲突）：两份及以上载体对同一参数给出了不一致的数值、单位换算后不等价、标准号/年份不同、型号拼写差异或公司名地址不一致。注意自动执行合理单位换算后再判等价（例如 100 kg ≈ 220 lb 或 220.46 lb 视为等价 MATCH；但 100 kg vs 250 lb 或 100 kg vs 120 kg 必须判 CONFLICT）。
3. PARTIAL（缺失/仅单方标明）：仅部分载体提供了该项信息，其他应标载体未提及（说明缺少哪个载体）。
4. MATCH（一致）：两份及以上载体均提供且内容/换算数值一致。
5. NA（均未提及）：所有上传载体均未涉及该维度。
6. 严禁编造原文中不存在的参数或页码；原文摘录尽量保留原语言。"""

CONSISTENCY_SCHEMA_SUFFIX = r"""

【输出格式硬性约束（系统自动追加，请勿修改或省略任何字段）】
只输出一个 JSON 对象，不要输出解释文字或 Markdown 代码围栏：
{
  "summary": {
    "overall_comment": "2-4句中文总结：明确点出最严重的冲突项及修改建议",
    "conflict_count": 0,
    "partial_count": 0,
    "match_count": 0,
    "na_count": 0
  },
  "rows": [
    {
      "dimension": "维度名称，如 最大载重/用户体重 (Max User Weight / Load)",
      "status": "CONFLICT | PARTIAL | MATCH | NA 四选一",
      "values": [
        {
          "role": "载体角色（如 manual / label / packaging / spec）",
          "file_name": "对应文件名",
          "value": "抽取到的核心参数值（未提及填 未提及）",
          "quote": "原文摘录（保留原语言；未提及为空）",
          "location": "位置或页码（如 P.3 / 标签底部）"
        }
      ],
      "analysis": "中文比对说明（含单位换算过程、差异点与建议统一方式）"
    }
  ]
}"""

CONSISTENCY_AUDIT_PROMPT = CONSISTENCY_RULES_PROMPT + CONSISTENCY_SCHEMA_SUFFIX
DEFAULT_PROMPTS["consistency"] = CONSISTENCY_RULES_PROMPT


def build_consistency_system_prompt(
    rules_text: str,
    selected_dims: list[str] | None = None,
    custom_fields: list[str] | None = None,
) -> str:
    """将用户可编辑的业务规则与受保护的维度清单 + 严格 JSON Schema 约束拼接。"""
    base = (rules_text or CONSISTENCY_RULES_PROMPT).strip()
    if selected_dims is None:
        dims = list(CONSISTENCY_DIMENSIONS)
    else:
        dims = [CONSISTENCY_DIM_MAP[k] for k in selected_dims if k in CONSISTENCY_DIM_MAP]
    dim_lines = []
    for i, d in enumerate(dims, 1):
        dim_lines.append(f"{i}. {d['label']} ({d['desc']})")
    if custom_fields:
        offset = len(dim_lines)
        for j, cf in enumerate(custom_fields, 1):
            dim_lines.append(f"{offset + j}. {cf}（自定义维度）")
    dim_block = (
        "\n\n【本次勾选的必查维度（请严格仅围绕以下维度输出 rows，未勾选的维度不要输出）】\n"
        + ("\n".join(dim_lines) if dim_lines else "（无）")
    )
    return base + dim_block + CONSISTENCY_SCHEMA_SUFFIX


def format_feedback_rules_addon(rules: list[dict], max_item_chars: int = 360) -> str:
    """将命中的实验室人工纠偏先例精简格式化并注入系统提示词，控制单条长度防上下文膨胀。"""
    if not rules:
        return ""
    lines = [
        "\n\n## 【实验室历史判标先例（高优先级参考）】",
        "以下是本实验室测试工程师在同类标准/条款中确认的判标尺度与纠偏先例。遇相似条款时请优先遵守这些尺度（仍以标准原文为根本依据）：",
    ]
    for i, r in enumerate(rules, 1):
        std = str(r.get("standard_name") or "*").strip()
        cp = str(r.get("clause_pattern") or "通用").strip()
        tend = str(r.get("expected_tendency") or "GUIDANCE").strip().upper()
        mis = str(r.get("ai_misjudgment") or "").strip()
        rule_txt = str(r.get("lab_rule") or "").strip()
        body = f"[{std} | {cp} | 倾向:{tend}] "
        if mis:
            body += f"曾误判：{mis}；"
        body += f"实验室尺度：{rule_txt}"
        if len(body) > max_item_chars:
            body = body[: max_item_chars - 1] + "…"
        lines.append(f"{i}. {body}")
    return "\n".join(lines)


SAMPLE_STANDARDS = [
    {
        "code": "示例 - ISO 4210-2 说明书条款（格式演示）",
        "category": "manual",
        "note": "示例数据：条款内容为简化的格式演示文本，并非标准正式原文，请删除或替换为您持有的正版标准条款。",
        "content": """4.X Instructions for use
Each bicycle shall be provided with a set of instructions in the language of the country in which it is to be sold, containing information on the following:
a) the intended use of the bicycle (i.e. the type of terrain for which it is designed), with a warning about the hazards of incorrect use;
b) preparation for riding: how to measure and adjust the saddle height to suit the rider, with an explanation of the minimum insertion depth marking of the seat-pillar and handlebar stem;
c) the recommended tightening torques for threaded fasteners related to the handlebar, handlebar stem, saddle, seat-pillar and wheels;
d) the maximum permissible total mass of rider plus luggage;
e) if fitted, the method of adjusting the suspension system;
f) a recommendation that the rider should wear a helmet.""",
    },
    {
        "code": "示例 - 产品标记条款（格式演示）",
        "category": "label",
        "note": "示例数据：条款内容为简化的格式演示文本，并非标准正式原文，请删除或替换为您持有的正版标准条款。",
        "content": """X.X Marking
The product shall be clearly and permanently marked with the following information:
a) name or trademark of the manufacturer or importer;
b) model designation;
c) the number of this standard;
d) maximum user mass in kilograms, in characters not less than 3 mm high;
e) a warning symbol or the statement "Read the instructions before use".
If the product is fitted with a battery, the battery voltage and capacity shall also be marked.""",
    },
]
