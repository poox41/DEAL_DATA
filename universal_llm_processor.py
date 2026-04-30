from __future__ import annotations

import json
import re
from typing import Dict, Any, Optional

# LLM 模块导入和处理
try:
    from llm_api import chat_completions, LLMConfig

    LLM_AVAILABLE = True
except ImportError:
    print("警告: llm_api 模块不可用，使用模拟模式")
    LLM_AVAILABLE = False


    class LLMConfig:
        def __init__(self):
            self.base_url = "http://localhost:8000"
            self.model = "gpt-3.5-turbo"
            self.timeout_s = 120
            self.verbose = True
            self.temperature = 0.1
            self.max_tokens = 2000


    def chat_completions(messages, cfg=None, extra=None):
        # 模拟响应 - 返回固定的JSON结构
        return json.dumps({
            "headers": ["序号", "知识类型", "核心内容", "关键要点", "应用场景"],
            "rows": [
                ["1", "概念", "教学内容结构化", "将讲解文本转化为结构化知识", "教育培训"],
                ["2", "操作", "动态生成表头", "根据内容特点设计表头", "知识管理"],
                ["3", "注意事项", "保持原文真实性", "不增加额外解释，不篡改原文", "内容审核"]
            ]
        })


def extract_json_from_llm_response(response: str) -> Optional[Dict[str, Any]]:
    """
    从LLM响应中提取JSON
    支持多种格式：纯JSON、代码块、文本中的JSON
    """
    if not response:
        return None

    response = response.strip()

    # 尝试1：直接解析
    try:
        return json.loads(response)
    except json.JSONDecodeError:
        pass

    # 尝试2：提取JSON代码块
    json_patterns = [
        r'```json\s*(.*?)\s*```',  # ```json { ... } ```
        r'```\s*(.*?)\s*```',  # ``` { ... } ```
        r'\{.*\}',  # 直接提取 {...}
    ]

    for pattern in json_patterns:
        matches = re.findall(pattern, response, re.DOTALL)
        for match in matches:
            try:
                data = json.loads(match.strip())
                if isinstance(data, dict) and "headers" in data:
                    return data
            except json.JSONDecodeError:
                continue

    # 尝试3：查找JSON对象
    lines = response.split('\n')
    json_start = -1
    json_end = -1
    brace_count = 0

    for i, line in enumerate(lines):
        if '{' in line:
            if json_start == -1:
                json_start = i
            brace_count += line.count('{')
        if '}' in line:
            brace_count -= line.count('}')
            if brace_count == 0 and json_start != -1:
                json_end = i
                break

    if json_start != -1 and json_end != -1:
        json_text = '\n'.join(lines[json_start:json_end + 1])
        try:
            return json.loads(json_text)
        except json.JSONDecodeError:
            pass

    return None


def analyze_content_with_llm(text: str, llm_base_url: str, llm_model: str) -> Dict[str, Any]:
    """
    使用LLM分析内容，生成结构化表格数据
    """
    prompt = """
你是一个「教学内容结构化专家」，擅长将讲解型文本转化为结构化知识 JSON。
我将提供一段 PPT 或视频讲解转写文本。

任务要求：

1. **内容分析**：
   - 阅读文本，分析其中内容类型（如概念、操作、注意事项、易错点、经验等）。

2. **表头设计**：
   - 根据内容特点动态设计表头，尽量让表头能覆盖所有核心信息，并保持清晰、简洁、可复用。

3. **知识单元拆分**：
   - 拆分文本为最小知识单元，每个单元填充对应字段，不可编造或篡改原文。

4. **引用替换**：
   - 当文本中提到对其他步骤的引用（如“第二步”、“第3步”、“第五步”等），必须将该引用替换为被引用步骤的具体内容。
   - 例如：如果原文说“按照第二步操作”，而第二步的内容是“用纸尺测量长度”，则应替换为“用纸尺测量长度”。

5. **空列处理规则（关键新增）**：
   - 分析每个表头列在所有行中的数据填充情况。
   - **如果一个列在所有行中都是空的（没有任何一行有内容），则从 headers 中移除该列，同时从所有 rows 中移除对应的位置**。
   - **如果一个列至少有一行有内容，则保留该列，空单元格用空字符串表示**。
   - 例如：
     原始数据可能包含表头 ["内容", "注意事项", "备注"]
     如果"备注"列在所有行中都为空，则输出中应移除该列：
     headers: ["内容", "注意事项"]
     rows: [["第一步操作", "注意安全"], ["第二步操作", ""]]

6. **输出格式**：
   - 输出 JSON，格式如下：
     {
       "headers": [ "动态生成的表头1", "表头2", ... ],
       "rows": [
         ['内容1','内容2']
         ...
       ]
     }

注意事项：

- 每行独立且自洽，不跨行引用。
- 保持原文真实性，不增加额外解释。
- 引用替换时必须准确对应原文步骤内容，不得遗漏关键信息。
- **严格执行空列处理规则，确保输出中没有完全空的列**。

【关键约束 — 必须严格遵守】

1. 每一行数据将作为“独立问答单元”使用，不能依赖其他行的信息。
   行内内容必须在脱离上下文的情况下依然完整、可理解、可执行。

2. 严禁在任何单元格中出现步骤编号引用或上下文指代，包括但不限于：
   “第二步 / 第三步 / 第五步 / 上述步骤 / 前文所述 / 如前所示”等。

3. 如果原文中出现“引用其他步骤”的表达（例如：将第二、三、五步的数据填入公式），
   必须将这些步骤中对应的“具体操作内容”完整展开后写入当前单元格，
   而不是保留编号或引用关系。

   错误示例：
   “先把第二、三、五步的记录数据填到公式中”

   正确示例：
   “将测量得到的基材长度 L、宽度 S，以及微蚀前称量重量 G1 填入微蚀量计算公式中”

4. 不允许出现跨行才能理解的内容，不允许出现隐含依赖。
    """

    user_content = f"""请分析以下讲解文本，并生成结构化表格数据：

文本内容：
{text[:3500] if len(text) > 3500 else text}

请严格按照指定的JSON格式输出，不要添加任何额外的解释或说明文字。"""

    messages = [
        {"role": "system", "content": prompt},
        {"role": "user", "content": user_content}
    ]

    try:
        print(f"[LLM] 发送请求，文本长度: {len(text)}")
        cfg = LLMConfig()
        cfg.base_url = llm_base_url
        cfg.model = llm_model
        cfg.temperature = 0.1
        cfg.max_tokens = 2000
        cfg.verbose = True

        response = chat_completions(messages, cfg=cfg)
        print(f"[LLM] 收到响应，长度: {len(response)}")

        # 提取JSON
        result = extract_json_from_llm_response(response)

        if result is None:
            print(f"[LLM] 无法提取JSON，响应前200字符: {response[:200]}")
            raise ValueError("LLM返回的不是有效JSON格式")

        print(f"[LLM] 成功提取JSON，headers: {result.get('headers', [])}")

        # 验证和修复数据结构
        if "headers" not in result:
            result["headers"] = ["知识类型", "核心内容", "关键要点"]
        elif not isinstance(result["headers"], list):
            result["headers"] = [ "知识类型", "核心内容", "关键要点"]

        # 确保至少有一个表头
        if len(result["headers"]) == 0:
            result["headers"] = ["知识类型", "核心内容", "关键要点"]

        # 确保有"序号"列
        # if "序号" not in result["headers"]:
        #     result["headers"].insert(0, "序号")

        # 处理rows数据
        if "rows" not in result:
            result["rows"] = []
        elif not isinstance(result["rows"], list):
            result["rows"] = []

        # 转换rows格式，确保每行是列表
        cleaned_rows = []
        for i, row in enumerate(result["rows"]):
            if isinstance(row, list):
                # 已经是列表格式
                cleaned_row = row
            elif isinstance(row, dict):
                # 字典格式转列表格式
                cleaned_row = []
                for header in result["headers"]:
                    cleaned_row.append(row.get(header, ""))
            else:
                # 其他格式，跳过
                continue

            # 确保行长度与表头一致
            if len(cleaned_row) < len(result["headers"]):
                # 补充缺失的列
                cleaned_row.extend([""] * (len(result["headers"]) - len(cleaned_row)))
            elif len(cleaned_row) > len(result["headers"]):
                # 截断多余的列
                cleaned_row = cleaned_row[:len(result["headers"])]

            # 确保第一列是序号
            if len(cleaned_row) > 0:
                if cleaned_row[0] == "" or cleaned_row[0] is None:
                    cleaned_row[0] = str(i + 1)
            else:
                cleaned_row = [str(i + 1)] + [""] * (len(result["headers"]) - 1)

            cleaned_rows.append(cleaned_row)

        result["rows"] = cleaned_rows

        # 如果没有数据行，创建默认行
        if not result["rows"]:
            result["rows"] = [
                ["1", "概念", text[:100] if len(text) > 100 else text, "自动提取"]
            ]

        return result

    except Exception as e:
        print(f"[LLM] 分析失败: {e}")
        # 返回默认结构
        return create_default_structure(text)


def create_default_structure(text: str) -> Dict[str, Any]:
    """创建默认的表格结构"""
    # 简单分析文本内容
    lines = [line.strip() for line in text.split('\n') if line.strip()]

    # 根据内容特征确定表头
    headers = ["序号", "内容类型", "核心信息", "详细说明"]

    rows = []
    for i, line in enumerate(lines[:20]):  # 最多20行
        if len(line) > 200:
            line = line[:200] + "..."

        # 简单分类
        content_type = "内容"
        if "步骤" in line or "操作" in line:
            content_type = "操作"
        elif "注意" in line or "警告" in line:
            content_type = "注意事项"
        elif "概念" in line or "定义" in line:
            content_type = "概念"

        rows.append([str(i + 1), content_type, line, ""])

    # 如果没有任何行，创建示例
    if not rows:
        rows = [["1", "内容", text[:100], "自动提取"]]

    return {
        "headers": headers,
        "rows": rows
    }