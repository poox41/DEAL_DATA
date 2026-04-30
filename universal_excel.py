from __future__ import annotations

import re
from pathlib import Path
from typing import Dict, Any

from openpyxl import Workbook
from openpyxl.utils import get_column_letter
from openpyxl.styles import Font, Alignment, PatternFill, Border, Side

from universal_config import safe_filename


def create_excel_from_structure(
        table_data: Dict[str, Any],
        output_path: Path,
        title: str = ""
) -> Path:
    """
    根据表格结构创建Excel文件
    """
    wb = Workbook()
    ws = wb.active

    # 设置工作表名称
    if title:
        safe_title = re.sub(r'[\\/:*?"<>|]', '', title[:31])
        ws.title = safe_title

    # 获取表头和数据
    headers = table_data.get("headers", ["序号", "内容"])
    rows = table_data.get("rows", [])

    print(f"[Excel] 创建表格，表头: {headers}, 行数: {len(rows)}")

    # 写入标题（如果有）
    header_start_row = 1
    if title:
        ws.cell(row=1, column=1, value=title)
        title_cell = ws.cell(row=1, column=1)
        title_cell.font = Font(bold=True, size=14)
        # 合并单元格作为标题
        if len(headers) > 1:
            ws.merge_cells(start_row=1, start_column=1, end_row=1, end_column=len(headers))
        header_start_row = 2

    # 写入表头
    for col_idx, header in enumerate(headers, 1):
        cell = ws.cell(row=header_start_row, column=col_idx, value=header)
        cell.font = Font(bold=True, color="FFFFFF", size=11)
        cell.alignment = Alignment(horizontal='center', vertical='center')
        cell.fill = PatternFill(fill_type="solid", start_color="366092")  # 深蓝色

    # 写入数据
    for row_idx, row_data in enumerate(rows, header_start_row + 1):
        if not isinstance(row_data, list):
            row_data = [str(row_data)] if row_data else [""]

        for col_idx, cell_value in enumerate(row_data, 1):
            if col_idx > len(headers):
                break

            cell = ws.cell(row=row_idx, column=col_idx, value=str(cell_value))

            # 交替行颜色
            if row_idx % 2 == 0:
                cell.fill = PatternFill(fill_type="solid", start_color="F2F2F2")

    # 自动调整列宽
    for col_idx in range(1, len(headers) + 1):
        col_letter = get_column_letter(col_idx)
        max_length = 0

        # 计算最大长度
        for row in ws.iter_rows(min_row=header_start_row, max_row=ws.max_row,
                                min_col=col_idx, max_col=col_idx):
            cell = row[0]
            if cell.value:
                cell_length = len(str(cell.value))
                max_length = max(max_length, cell_length)

        # 设置列宽（限制最大宽度）
        adjusted_width = min(max_length + 2, 50)
        ws.column_dimensions[col_letter].width = adjusted_width

    # 添加边框
    thin_border = Border(
        left=Side(style='thin'),
        right=Side(style='thin'),
        top=Side(style='thin'),
        bottom=Side(style='thin')
    )

    # 应用边框到数据区域
    for row in ws.iter_rows(min_row=header_start_row, max_row=ws.max_row,
                            min_col=1, max_col=len(headers)):
        for cell in row:
            cell.border = thin_border

    # 冻结表头
    ws.freeze_panes = ws.cell(row=header_start_row + 1, column=1)

    # 保存文件
    output_path.parent.mkdir(parents=True, exist_ok=True)
    wb.save(output_path)

    print(f"[Excel] 文件已保存: {output_path}")
    return output_path