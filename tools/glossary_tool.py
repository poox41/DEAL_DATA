import json
from pathlib import Path
from typing import List
from core.logging import get_logger
from core.config import settings

logger = get_logger(__name__)


class GlossaryManager:
    def __init__(self, file_path: Path = None):
        self.file_path = file_path or settings.glossary_file
        self._ensure_exists()

    def _ensure_exists(self):
        """确保词汇文件存在"""
        try:
            if not self.file_path.exists():
                self.file_path.parent.mkdir(parents=True, exist_ok=True)
                self.file_path.write_text(json.dumps(["思创", "高潜人才"], ensure_ascii=False))
                logger.info(f"创建了新的词汇文件: {self.file_path}")
        except Exception as e:
            logger.error(f"初始化词汇文件失败: {e}", exc_info=True)
            raise

    def get_glossary_terms(self) -> List[str]:
        """获取当前所有专业名词库"""
        try:
            terms = json.loads(self.file_path.read_text(encoding="utf-8"))
            logger.debug(f"获取到 {len(terms)} 个专业词汇")
            return terms
        except Exception as e:
            logger.error(f"读取词汇文件失败: {e}", exc_info=True)
            return ["思创", "高潜人才"]  # 返回默认值

    def add_new_terms(self, terms: List[str]) -> str:
        """入库新词"""
        try:
            current = self.get_glossary_terms()
            added = [t for t in terms if t not in current]
            
            if added:
                current.extend(added)
                self.file_path.write_text(json.dumps(current, ensure_ascii=False, indent=2))
                logger.info(f"新增了 {len(added)} 个专业词汇: {added}")
                return f"已存入新词: {added}"
            else:
                logger.debug("没有需要添加的新词")
                return "没有新词需添加"
        except Exception as e:
            logger.error(f"添加新词失败: {e}", exc_info=True)
            return f"添加新词失败: {str(e)}"

    def add_term(self, term: str) -> bool:
        """添加单个专业术语"""
        """
        添加单个专业术语
        
        Args:
            term: 要添加的专业术语
            
        Returns:
            bool: 添加成功返回True，失败返回False
        """
        try:
            current = self.get_glossary_terms()
            if term not in current:
                current.append(term)
                self.file_path.write_text(json.dumps(current, ensure_ascii=False, indent=2))
                logger.info(f"成功添加专业术语: {term}")
                return True
            else:
                logger.debug(f"专业术语已存在: {term}")
                return False
        except Exception as e:
            logger.error(f"添加专业术语失败: {e}", exc_info=True)
            return False

    def delete_term(self, term: str) -> bool:
        """删除专业术语"""
        """
        删除专业术语
        
        Args:
            term: 要删除的专业术语
            
        Returns:
            bool: 删除成功返回True，失败或术语不存在返回False
        """
        try:
            current = self.get_glossary_terms()
            if term in current:
                current.remove(term)
                self.file_path.write_text(json.dumps(current, ensure_ascii=False, indent=2))
                logger.info(f"成功删除专业术语: {term}")
                return True
            else:
                logger.debug(f"专业术语不存在: {term}")
                return False
        except Exception as e:
            logger.error(f"删除专业术语失败: {e}", exc_info=True)
            return False

    def clear_terms(self) -> bool:
        """清空所有专业术语"""
        """
        清空所有专业术语
        
        Returns:
            bool: 清空成功返回True，失败返回False
        """
        try:
            self.file_path.write_text(json.dumps([], ensure_ascii=False, indent=2))
            logger.info("成功清空所有专业术语")
            return True
        except Exception as e:
            logger.error(f"清空专业术语失败: {e}", exc_info=True)
            return False

    def search_terms(self, keyword: str) -> List[str]:
        """搜索专业术语"""
        """
        根据关键词搜索专业术语
        
        Args:
            keyword: 搜索关键词
            
        Returns:
            List[str]: 匹配的专业术语列表
        """
        try:
            current = self.get_glossary_terms()
            if not keyword:
                return current
            
            matched = [term for term in current if keyword in term]
            logger.debug(f"搜索关键词 '{keyword}'，找到 {len(matched)} 个匹配的专业术语")
            return matched
        except Exception as e:
            logger.error(f"搜索专业术语失败: {e}", exc_info=True)
            return []

    def import_terms_from_file(self, import_file: Path) -> int:
        """从文件导入专业术语"""
        """
        从JSON文件导入专业术语
        
        Args:
            import_file: 包含专业术语的JSON文件路径
            
        Returns:
            int: 成功导入的术语数量
        """
        try:
            if not import_file.exists():
                logger.error(f"导入文件不存在: {import_file}")
                return 0
            
            with import_file.open(encoding="utf-8") as f:
                import_terms = json.load(f)
            
            if not isinstance(import_terms, list):
                logger.error(f"导入文件格式错误，不是JSON数组")
                return 0
            
            # 过滤掉非字符串项
            import_terms = [term for term in import_terms if isinstance(term, str)]
            
            current = self.get_glossary_terms()
            added = [term for term in import_terms if term not in current]
            
            if added:
                current.extend(added)
                self.file_path.write_text(json.dumps(current, ensure_ascii=False, indent=2))
                logger.info(f"从文件成功导入 {len(added)} 个专业术语")
                return len(added)
            else:
                logger.debug("没有新的专业术语需要导入")
                return 0
        except Exception as e:
            logger.error(f"导入专业术语失败: {e}", exc_info=True)
            return 0

    def export_terms_to_file(self, export_file: Path) -> bool:
        """导出专业术语到文件"""
        """
        将专业术语导出到JSON文件
        
        Args:
            export_file: 导出文件路径
            
        Returns:
            bool: 导出成功返回True，失败返回False
        """
        try:
            terms = self.get_glossary_terms()
            export_file.parent.mkdir(parents=True, exist_ok=True)
            export_file.write_text(json.dumps(terms, ensure_ascii=False, indent=2))
            logger.info(f"成功导出 {len(terms)} 个专业术语到文件: {export_file}")
            return True
        except Exception as e:
            logger.error(f"导出专业术语失败: {e}", exc_info=True)
            return False