from agno.agent import Agent
from agno.models.dashscope import DashScope
from agno.run.agent import RunOutput

from models.schemas import TextRefineResponse, ASRSegment, RefinedSegment
from tools.glossary_tool import GlossaryManager
from core.config import settings
from core.logging import get_logger
from typing import List
import json

logger = get_logger(__name__)


class RefineAgentService:
    def __init__(self, glossary_mgr: GlossaryManager):
        self.glossary_mgr = glossary_mgr
        self.agent = None
        self._initialize_agent()

    def _initialize_agent(self):
        """初始化智能体"""
        try:
            logger.info(f"正在初始化文本矫正智能体，模型: {settings.LLM_MODEL}")
            glossary_terms = self.glossary_mgr.get_glossary_terms()
            terms_str = ",".join(glossary_terms)
            
            self.agent = Agent(
                model=DashScope(
                    id=settings.LLM_MODEL,
                    api_key=settings.LLM_API_KEY,
                    base_url=settings.LLM_BASE_URL,
                    temperature=0
                ),
                tools=[self.glossary_mgr.get_glossary_terms, self.glossary_mgr.add_new_terms],
                description="ASR文本矫正专家",
                instructions=[
                    f"1. 首先调用get_glossary_terms获取专业词汇列表（当前已有词汇: {terms_str}）。",
                    "2. 仔细检查文本中的专业术语，特别是同音字，如'私创'应矫正为'思创'。",
                    "3. 修正ASR文本中的病句、错别字，尤其是同音字错误。",
                    "4. 如果发现库里没有的专业名词，调用add_new_terms自动入库。",
                    "5. 保持原始segment ID不变。",
                    "6. 输出格式必须是严格的JSON，包含original_segments、refined_segments、new_terms_added、status、message字段。",
                    "7. refined_segments中的每个元素必须包含id、start、end、original_text、refined_text字段，changes字段可选。",
                ],
            )
            
            logger.info("文本矫正智能体初始化成功")
        except Exception as e:
            logger.error(f"文本矫正智能体初始化失败: {e}", exc_info=True)
            raise

    def _parse_agent_response(self, response: RunOutput, original_segments: List[ASRSegment]) -> TextRefineResponse:
        """解析智能体响应为TextRefineResponse格式"""
        try:
            # 确保响应是字符串
            response_str = response.content
            
            # 尝试解析JSON
            response_data = json.loads(response_str)
            
            # 解析refined_segments
            refined_segments = []
            for seg_data in response_data.get("refined_segments", []):
                refined_seg = RefinedSegment(
                    id=seg_data.get("id", ""),
                    start=seg_data.get("start", 0.0),
                    end=seg_data.get("end", 0.0),
                    original_text=seg_data.get("original_text", ""),
                    refined_text=seg_data.get("refined_text", ""),
                    changes=seg_data.get("changes", None)
                )
                refined_segments.append(refined_seg)
            
            # 构建完整响应
            return TextRefineResponse(
                original_segments=original_segments,
                refined_segments=refined_segments,
                new_terms_added=response_data.get("new_terms_added", 0),
                status=response_data.get("status", "success"),
                message=response_data.get("message", "处理成功")
            )
        except Exception as e:
            logger.error(f"解析智能体响应失败: {e}", exc_info=True)
            
            # 构建默认响应
            return TextRefineResponse(
                original_segments=original_segments,
                refined_segments=[],
                new_terms_added=0,
                status="error",
                message=f"响应解析失败: {str(e)}"
            )

    def process(self, asr_segments: List[ASRSegment]) -> TextRefineResponse:
        """处理ASR文本矫正"""
        try:
            logger.info(f"开始处理ASR文本，共 {len(asr_segments)} 个片段")
            
            # 确保智能体已初始化
            if not self.agent:
                self._initialize_agent()
            
            # 准备输入内容
            content = f"待处理数据: {[seg.model_dump() for seg in asr_segments]}"
            logger.info(f"智能体输入: {content[:200]}...")
            
            # 调用智能体处理
            text_refine_response = self.agent.run(content, output_schema=TextRefineResponse)
            logger.info(f"智能体输出: {str(text_refine_response.content)[:200]}...")
            
            # 解析响应
            # result = self._parse_agent_response(response, asr_segments)
            
            logger.info("ASR文本矫正处理完成")
            return text_refine_response.content
            
        except Exception as e:
            logger.error(f"ASR文本矫正处理失败: {e}", exc_info=True)
            
            # 构建错误响应
            error_response = TextRefineResponse(
                original_segments=asr_segments,
                refined_segments=[],
                new_terms_added=0,
                status="error",
                message=f"处理失败: {str(e)}"
            )
            return error_response