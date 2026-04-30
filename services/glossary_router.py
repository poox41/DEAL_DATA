from fastapi import APIRouter, HTTPException, Query, UploadFile, File
from typing import List
from pathlib import Path
from tools.glossary_tool import GlossaryManager
from core.config import settings
from core.logging import get_logger
import tempfile

logger = get_logger(__name__)

# 创建词汇管理器实例
_glossary_mgr = GlossaryManager()

# 创建路由器
router = APIRouter(
    prefix="/api/v1/glossary",
    tags=["glossary"],
    responses={404: {"description": "Not found"}},
)


@router.get("/terms", response_model=List[str], summary="获取所有专业术语")
def get_all_terms():
    """
    获取当前词汇库中所有专业术语
    
    Returns:
        List[str]: 专业术语列表
    """
    try:
        terms = _glossary_mgr.get_glossary_terms()
        logger.info(f"获取了 {len(terms)} 个专业术语")
        return terms
    except Exception as e:
        logger.error(f"获取专业术语失败: {e}", exc_info=True)
        raise HTTPException(status_code=500, detail="获取专业术语失败")


@router.post("/terms", response_model=dict, summary="添加单个专业术语")
def add_single_term(term: str = Query(..., description="要添加的专业术语")):
    """
    向词汇库中添加单个专业术语
    
    Args:
        term: 要添加的专业术语
        
    Returns:
        dict: 添加结果
    """
    try:
        if _glossary_mgr.add_term(term):
            logger.info(f"成功添加专业术语: {term}")
            return {"message": "添加成功", "term": term}
        else:
            logger.debug(f"专业术语已存在: {term}")
            raise HTTPException(status_code=409, detail="专业术语已存在")
    except HTTPException:
        raise
    except Exception as e:
        logger.error(f"添加专业术语失败: {e}", exc_info=True)
        raise HTTPException(status_code=500, detail="添加专业术语失败")


@router.post("/terms/batch", response_model=dict, summary="批量添加专业术语")
def batch_add_terms(terms: List[str] = Query(..., description="要添加的专业术语列表", examples=["术语1", "术语2"])):
    """
    向词汇库中批量添加专业术语
    
    Args:
        terms: 要添加的专业术语列表
        
    Returns:
        dict: 添加结果
    """
    try:
        result = _glossary_mgr.add_new_terms(terms)
        # 解析结果消息，提取添加数量
        added_count = 0
        if "已存入新词" in result:
            added_count = len([t.strip() for t in result.replace("已存入新词: [", "").replace("]", "").split(",") if t.strip()])
        logger.info(f"批量添加了 {added_count} 个专业术语")
        return {"message": result, "added_count": added_count}
    except Exception as e:
        logger.error(f"批量添加专业术语失败: {e}", exc_info=True)
        raise HTTPException(status_code=500, detail="批量添加专业术语失败")


@router.delete("/terms/{term}", response_model=dict, summary="删除专业术语")
def delete_term(term: str):
    """
    从词汇库中删除指定的专业术语
    
    Args:
        term: 要删除的专业术语
        
    Returns:
        dict: 删除结果
    """
    try:
        if _glossary_mgr.delete_term(term):
            logger.info(f"成功删除专业术语: {term}")
            return {"message": "删除成功", "term": term}
        else:
            logger.debug(f"专业术语不存在: {term}")
            raise HTTPException(status_code=404, detail="专业术语不存在")
    except HTTPException:
        raise
    except Exception as e:
        logger.error(f"删除专业术语失败: {e}", exc_info=True)
        raise HTTPException(status_code=500, detail="删除专业术语失败")


@router.delete("/terms", response_model=dict, summary="清空所有专业术语")
def clear_all_terms():
    """
    清空词汇库中所有专业术语
    
    Returns:
        dict: 清空结果
    """
    try:
        if _glossary_mgr.clear_terms():
            logger.info("成功清空所有专业术语")
            return {"message": "清空成功"}
        else:
            raise HTTPException(status_code=500, detail="清空失败")
    except HTTPException:
        raise
    except Exception as e:
        logger.error(f"清空专业术语失败: {e}", exc_info=True)
        raise HTTPException(status_code=500, detail="清空专业术语失败")


@router.get("/search", response_model=List[str], summary="搜索专业术语")
def search_terms(keyword: str = Query(..., description="搜索关键词")):
    """
    根据关键词搜索专业术语
    
    Args:
        keyword: 搜索关键词
        
    Returns:
        List[str]: 匹配的专业术语列表
    """
    try:
        matched = _glossary_mgr.search_terms(keyword)
        logger.info(f"搜索关键词 '{keyword}'，找到 {len(matched)} 个匹配的专业术语")
        return matched
    except Exception as e:
        logger.error(f"搜索专业术语失败: {e}", exc_info=True)
        raise HTTPException(status_code=500, detail="搜索专业术语失败")


@router.post("/import", response_model=dict, summary="从文件导入专业术语")
async def import_terms(file: UploadFile = File(..., description="包含专业术语的JSON文件")):
    """
    从JSON文件中导入专业术语
    
    Args:
        file: 包含专业术语的JSON文件，文件内容应为字符串数组
        
    Returns:
        dict: 导入结果
    """
    try:
        # 检查文件类型
        if not file.filename.lower().endswith(".json"):
            raise HTTPException(status_code=400, detail="仅支持JSON文件")
        
        # 保存临时文件
        with tempfile.NamedTemporaryFile(delete=False, suffix=".json") as tmp:
            tmp.write(await file.read())
            tmp_path = Path(tmp.name)
        
        try:
            # 导入术语
            imported_count = _glossary_mgr.import_terms_from_file(tmp_path)
            logger.info(f"从文件 {file.filename} 成功导入 {imported_count} 个专业术语")
            return {"message": "导入成功", "imported_count": imported_count, "filename": file.filename}
        finally:
            # 清理临时文件
            tmp_path.unlink(missing_ok=True)
    except HTTPException:
        raise
    except Exception as e:
        logger.error(f"导入专业术语失败: {e}", exc_info=True)
        raise HTTPException(status_code=500, detail="导入专业术语失败")


@router.get("/export", response_model=dict, summary="导出专业术语到文件")
def export_terms(file_path: str = Query(None, description="导出文件路径（可选，默认使用系统配置路径）")):
    """
    将专业术语导出到JSON文件
    
    Args:
        file_path: 导出文件路径（可选）
        
    Returns:
        dict: 导出结果
    """
    try:
        if file_path:
            export_path = Path(file_path)
        else:
            # 使用默认导出路径
            export_path = settings.data_dir / "exported_glossary.json"
        
        if _glossary_mgr.export_terms_to_file(export_path):
            terms = _glossary_mgr.get_glossary_terms()
            logger.info(f"成功导出 {len(terms)} 个专业术语到文件: {export_path}")
            return {"message": "导出成功", "file_path": str(export_path), "exported_count": len(terms)}
        else:
            raise HTTPException(status_code=500, detail="导出失败")
    except HTTPException:
        raise
    except Exception as e:
        logger.error(f"导出专业术语失败: {e}", exc_info=True)
        raise HTTPException(status_code=500, detail="导出专业术语失败")