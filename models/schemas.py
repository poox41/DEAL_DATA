from pydantic import BaseModel, Field
from typing import List, Optional


class ASRSegment(BaseModel):
    """ASR片段模型"""
    id: str = Field(..., description="片段ID")
    start: float = Field(..., description="开始时间")
    end: float = Field(..., description="结束时间")
    text: str = Field(..., description="原始ASR文本")


class RefinedSegment(BaseModel):
    """矫正后的ASR片段模型"""
    id: str = Field(..., description="片段ID")
    start: float = Field(..., description="开始时间")
    end: float = Field(..., description="结束时间")
    original_text: str = Field(..., description="原始ASR文本")
    refined_text: str = Field(..., description="矫正后的文本")
    changes: Optional[List[str]] = Field(default=None, description="修改记录")


class TextRefineResponse(BaseModel):
    """ASR文本矫正响应模型"""
    original_segments: List[ASRSegment] = Field(..., description="原始ASR片段列表")
    refined_segments: List[RefinedSegment] = Field(..., description="矫正后的ASR片段列表")
    new_terms_added: int = Field(default=0, description="新增专业词汇数量")
    status: str = Field(default="success", description="处理状态")
    message: str = Field(default="", description="状态消息")


class GlossaryResponse(BaseModel):
    """词汇表响应模型"""
    terms: List[str] = Field(..., description="专业词汇列表")
    count: int = Field(..., description="词汇数量")


class ErrorResponse(BaseModel):
    """错误响应模型"""
    code: int = Field(..., description="错误代码")
    message: str = Field(..., description="错误消息")
    details: Optional[str] = Field(default=None, description="错误详情")