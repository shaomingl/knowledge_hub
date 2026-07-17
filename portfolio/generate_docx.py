"""
Knowledge Hub 作品集 Word 文档生成器
使用 python-docx 生成精美排版的 .docx 文件
"""
import logging
import pathlib
from docx import Document
from docx.shared import (
    Inches, Pt, Cm, RGBColor, Emu,
)
from docx.enum.text import WD_ALIGN_PARAGRAPH
from docx.enum.table import WD_TABLE_ALIGNMENT
from docx.enum.section import WD_ORIENT
from docx.oxml.ns import qn, nsdecls
from docx.oxml import parse_xml
from docx.enum.style import WD_STYLE_TYPE

logging.basicConfig(level=logging.INFO, format="%(message)s")
log = logging.getLogger(__name__)

PORTFOLIO_DIR = pathlib.Path(__file__).parent.resolve()
OUTPUT_PATH = PORTFOLIO_DIR / "Knowledge_Hub_作品集.docx"

# ── 颜色常量 ─────────────────────────────────────────────────────────────
DARK_BLUE  = RGBColor(0x1E, 0x3A, 0x5F)
BLUE       = RGBColor(0x25, 0x63, 0xEB)
LIGHT_BLUE = RGBColor(0xDB, 0xEA, 0xFE)
WHITE      = RGBColor(0xFF, 0xFF, 0xFF)
DARK_GRAY  = RGBColor(0x1E, 0x29, 0x3B)
MID_GRAY   = RGBColor(0x47, 0x56, 0x69)
LIGHT_GRAY = RGBColor(0xF8, 0xFA, 0xFC)
GREEN      = RGBColor(0x05, 0x96, 0x69)
RED        = RGBColor(0xDC, 0x26, 0x26)
AMBER      = RGBColor(0xD9, 0x77, 0x06)
PURPLE     = RGBColor(0x7C, 0x3A, 0xED)
BORDER_GRAY = RGBColor(0xE2, 0xE8, 0xF0)


def _hex_color(color: RGBColor) -> str:
    """Convert RGBColor to hex string."""
    return f"{color[0]:02X}{color[1]:02X}{color[2]:02X}"


def _set_cell_shading(cell, color: RGBColor):
    """设置单元格背景色。"""
    shading = parse_xml(f'<w:shd {nsdecls("w")} w:fill="{_hex_color(color)}"/>')
    cell._tc.get_or_add_tcPr().append(shading)


def _set_cell_border(cell, **kwargs):
    """设置单元格边框。"""
    tc = cell._tc
    tcPr = tc.get_or_add_tcPr()
    tcBorders = parse_xml(f'<w:tcBorders {nsdecls("w")}/>')
    for edge, val in kwargs.items():
        element = parse_xml(
            f'<w:{edge} {nsdecls("w")} w:val="{val.get("val","single")}" '
            f'w:sz="{val.get("sz","4")}" w:color="{val.get("color","E2E8F0")}"/>'
        )
        tcBorders.append(element)
    tcPr.append(tcBorders)


def _add_paragraph(doc, text, style=None, bold=False, size=None, color=None,
                   alignment=None, space_after=None, space_before=None, font_name=None):
    """添加段落并设置格式。"""
    p = doc.add_paragraph(style=style)
    run = p.add_run(text)
    if bold:
        run.bold = True
    if size:
        run.font.size = size
    if color:
        run.font.color.rgb = color
    if font_name:
        run.font.name = font_name
        run._element.rPr.rFonts.set(qn('w:eastAsia'), font_name)
    if alignment is not None:
        p.alignment = alignment
    if space_after is not None:
        p.paragraph_format.space_after = space_after
    if space_before is not None:
        p.paragraph_format.space_before = space_before
    return p


def _add_heading_styled(doc, text, level=1):
    """添加带颜色的标题。"""
    h = doc.add_heading(text, level=level)
    for run in h.runs:
        run.font.color.rgb = DARK_BLUE
        run.font.name = '微软雅黑'
        run._element.rPr.rFonts.set(qn('w:eastAsia'), '微软雅黑')
    return h


def _add_table(doc, headers, rows, col_widths=None):
    """添加专业排版的表格。"""
    table = doc.add_table(rows=1 + len(rows), cols=len(headers))
    table.style = 'Table Grid'
    table.alignment = WD_TABLE_ALIGNMENT.CENTER

    # 表头
    for i, h in enumerate(headers):
        cell = table.rows[0].cells[i]
        cell.text = ''
        p = cell.paragraphs[0]
        run = p.add_run(h)
        run.bold = True
        run.font.size = Pt(10)
        run.font.color.rgb = WHITE
        run.font.name = '微软雅黑'
        run._element.rPr.rFonts.set(qn('w:eastAsia'), '微软雅黑')
        p.alignment = WD_ALIGN_PARAGRAPH.CENTER
        _set_cell_shading(cell, DARK_BLUE)

    # 数据行
    for r_idx, row in enumerate(rows):
        for c_idx, val in enumerate(row):
            cell = table.rows[r_idx + 1].cells[c_idx]
            cell.text = ''
            p = cell.paragraphs[0]
            run = p.add_run(str(val))
            run.font.size = Pt(10)
            run.font.name = '微软雅黑'
            run._element.rPr.rFonts.set(qn('w:eastAsia'), '微软雅黑')
            if r_idx % 2 == 1:
                _set_cell_shading(cell, LIGHT_GRAY)

    if col_widths:
        for i, w in enumerate(col_widths):
            for row in table.rows:
                row.cells[i].width = Cm(w)

    doc.add_paragraph()  # 表后留空
    return table


def _add_highlight_card(doc, title, body, border_color=BLUE):
    """添加一个高亮卡片(单个段落模拟)。"""
    p = doc.add_paragraph()
    p.paragraph_format.space_before = Pt(4)
    p.paragraph_format.space_after = Pt(4)
    p.paragraph_format.left_indent = Cm(0.5)

    # 彩色竖线 + 标题
    run_icon = p.add_run("▌ ")
    run_icon.font.size = Pt(14)
    run_icon.font.color.rgb = border_color

    run_title = p.add_run(title + "  ")
    run_title.bold = True
    run_title.font.size = Pt(11)
    run_title.font.color.rgb = DARK_BLUE
    run_title.font.name = '微软雅黑'
    run_title._element.rPr.rFonts.set(qn('w:eastAsia'), '微软雅黑')

    run_body = p.add_run(body)
    run_body.font.size = Pt(10)
    run_body.font.color.rgb = MID_GRAY
    run_body.font.name = '微软雅黑'
    run_body._element.rPr.rFonts.set(qn('w:eastAsia'), '微软雅黑')
    return p


def _add_architecture_box(doc, text, sub_text, bg_color, fg_color, width_cm=3.5):
    """在表格中模拟架构图方块。"""
    table = doc.add_table(rows=1, cols=1)
    table.style = 'Table Grid'
    table.alignment = WD_TABLE_ALIGNMENT.CENTER
    cell = table.rows[0].cells[0]
    cell.width = Cm(width_cm)
    _set_cell_shading(cell, bg_color)

    # 主文本
    p = cell.paragraphs[0]
    p.alignment = WD_ALIGN_PARAGRAPH.CENTER
    run = p.add_run(text)
    run.bold = True
    run.font.size = Pt(10)
    run.font.color.rgb = fg_color
    run.font.name = '微软雅黑'
    run._element.rPr.rFonts.set(qn('w:eastAsia'), '微软雅黑')

    # 副文本
    p2 = cell.add_paragraph()
    p2.alignment = WD_ALIGN_PARAGRAPH.CENTER
    run2 = p2.add_run(sub_text)
    run2.font.size = Pt(8)
    run2.font.color.rgb = fg_color
    run2.font.name = '微软雅黑'
    run2._element.rPr.rFonts.set(qn('w:eastAsia'), '微软雅黑')

    return table


def _add_pipeline_step(doc, text, sub_text, bg_color=BLUE):
    """添加 Pipeline 步骤卡片。"""
    table = doc.add_table(rows=1, cols=1)
    table.style = 'Table Grid'
    table.alignment = WD_TABLE_ALIGNMENT.CENTER
    cell = table.rows[0].cells[0]
    cell.width = Cm(2.5)
    _set_cell_shading(cell, bg_color)

    p = cell.paragraphs[0]
    p.alignment = WD_ALIGN_PARAGRAPH.CENTER
    run = p.add_run(text)
    run.bold = True
    run.font.size = Pt(9)
    run.font.color.rgb = WHITE
    run.font.name = '微软雅黑'
    run._element.rPr.rFonts.set(qn('w:eastAsia'), '微软雅黑')

    p2 = cell.add_paragraph()
    p2.alignment = WD_ALIGN_PARAGRAPH.CENTER
    run2 = p2.add_run(sub_text)
    run2.font.size = Pt(7)
    run2.font.color.rgb = RGBColor(0xBF, 0xDB, 0xFE)
    run2.font.name = '微软雅黑'
    run2._element.rPr.rFonts.set(qn('w:eastAsia'), '微软雅黑')

    return table


# ═════════════════════════════════════════════════════════════════════════
# 主要内容
# ═════════════════════════════════════════════════════════════════════════

def build_cover(doc):
    """封面。"""
    # 空行撑满首屏
    for _ in range(6):
        doc.add_paragraph()

    p = doc.add_paragraph()
    p.alignment = WD_ALIGN_PARAGRAPH.CENTER
    run = p.add_run("Knowledge Hub")
    run.bold = True
    run.font.size = Pt(36)
    run.font.color.rgb = DARK_BLUE
    run.font.name = '微软雅黑'
    run._element.rPr.rFonts.set(qn('w:eastAsia'), '微软雅黑')

    p2 = doc.add_paragraph()
    p2.alignment = WD_ALIGN_PARAGRAPH.CENTER
    run2 = p2.add_run("AI 驱动的团队知识管理平台")
    run2.font.size = Pt(16)
    run2.font.color.rgb = MID_GRAY
    run2.font.name = '微软雅黑'
    run2._element.rPr.rFonts.set(qn('w:eastAsia'), '微软雅黑')

    # 分割线
    p_div = doc.add_paragraph()
    p_div.alignment = WD_ALIGN_PARAGRAPH.CENTER
    run_div = p_div.add_run("━" * 20)
    run_div.font.size = Pt(8)
    run_div.font.color.rgb = BLUE

    # 技术栈标签
    p_tags = doc.add_paragraph()
    p_tags.alignment = WD_ALIGN_PARAGRAPH.CENTER
    tags = ["Python 3.11+", "FastAPI", "MongoDB", "Redis", "ChromaDB", "Claude API", "RAG", "AI Assisted Dev"]
    for tag in tags:
        run_t = p_tags.add_run(f"  {tag}  ")
        run_t.font.size = Pt(9)
        run_t.font.color.rgb = WHITE
        # 用表格模拟标签较复杂,这里使用 · 分隔
    p_tags2 = doc.add_paragraph()
    p_tags2.alignment = WD_ALIGN_PARAGRAPH.CENTER
    run_tags2 = p_tags2.add_run(" · ".join(tags))
    run_tags2.font.size = Pt(9)
    run_tags2.font.color.rgb = BLUE
    run_tags2.font.name = '微软雅黑'
    run_tags2._element.rPr.rFonts.set(qn('w:eastAsia'), '微软雅黑')

    doc.add_paragraph()

    # 关键数据
    stats = [("54", "源文件"), ("~8,000", "行代码"), ("178", "测试用例"), ("26", "API 端点"), ("6", "Milestone")]
    tbl = doc.add_table(rows=1, cols=len(stats))
    tbl.style = 'Table Grid'
    tbl.alignment = WD_TABLE_ALIGNMENT.CENTER
    for i, (num, label) in enumerate(stats):
        cell = tbl.rows[0].cells[i]
        cell.width = Cm(2.5)
        _set_cell_shading(cell, RGBColor(0xF1, 0xF5, 0xF9))
        p = cell.paragraphs[0]
        p.alignment = WD_ALIGN_PARAGRAPH.CENTER
        r1 = p.add_run(num + "\n")
        r1.bold = True
        r1.font.size = Pt(18)
        r1.font.color.rgb = BLUE
        r2 = cell.add_paragraph()
        r2.alignment = WD_ALIGN_PARAGRAPH.CENTER
        r3 = r2.add_run(label)
        r3.font.size = Pt(9)
        r3.font.color.rgb = MID_GRAY

    doc.add_paragraph()
    p_desc = doc.add_paragraph()
    p_desc.alignment = WD_ALIGN_PARAGRAPH.CENTER
    r_desc = p_desc.add_run("从零到一完整构建 · 生产级 RAG 自研 · AI 协同开发实践")
    r_desc.font.size = Pt(11)
    r_desc.font.color.rgb = MID_GRAY
    r_desc.font.name = '微软雅黑'
    r_desc._element.rPr.rFonts.set(qn('w:eastAsia'), '微软雅黑')

    doc.add_page_break()


def build_overview(doc):
    """项目概览。"""
    _add_heading_styled(doc, "一、项目概览", level=1)

    # 一句话
    p = doc.add_paragraph()
    p.paragraph_format.left_indent = Cm(0.5)
    run = p.add_run("Knowledge Hub 是一个 AI 驱动的团队知识管理平台,以 RAG(检索增强生成)为核心,实现从文档上传、自动处理、语义检索到智能问答的全链路闭环,采用 6 个渐进式 Milestone 从零到一完整构建。")
    run.font.size = Pt(11)
    run.bold = True
    run.font.color.rgb = DARK_BLUE
    run.font.name = '微软雅黑'
    run._element.rPr.rFonts.set(qn('w:eastAsia'), '微软雅黑')

    _add_heading_styled(doc, "解决的核心问题", level=2)
    _add_table(doc,
        ["痛点", "传统方案", "Knowledge Hub 方案"],
        [
            ["知识孤岛", "文档散落在群聊/网盘/个人笔记中", "Workspace 隔离 + Collection 分类,统一知识入口"],
            ["检索低效", "关键词搜索无法理解自然语言", "Hybrid Retrieval(语义向量 + BM25 双路融合)"],
            ["无法溯源", "AI 回答无法验证信息来源", "Citation 四级溯源链(Chunk-Doc-Collection-Workspace)"],
            ["无对话记忆", "每次提问都是新对话", "双层上下文(Redis 工作记忆 + ChromaDB 历史记忆 + 自动压缩)"],
            ["无权限控制", "所有成员看到所有文档", "四级 RBAC(Owner/Admin/Editor/Viewer)+ Workspace 访问控制"],
        ],
        col_widths=[2.5, 4.5, 6.5]
    )

    _add_heading_styled(doc, "核心能力全景", level=2)

    # 六层架构图(用嵌套表格模拟)
    _add_architecture_box(doc, "📂 Workspace", "多租户隔离 + 四级 RBAC", RGBColor(0xDB, 0xEA, 0xFE), RGBColor(0x1E, 0x40, 0xAF))
    doc.add_paragraph("▼").alignment = WD_ALIGN_PARAGRAPH.CENTER
    _add_architecture_box(doc, "📁 Collection", "知识分类 + 跨空间迁移", RGBColor(0xBF, 0xDB, 0xFE), RGBColor(0x1E, 0x40, 0xAF))
    doc.add_paragraph("▼").alignment = WD_ALIGN_PARAGRAPH.CENTER
    _add_architecture_box(doc, "📄 Document", "全生命周期 + 版本管理 + 状态机", RGBColor(0xA5, 0xF3, 0xFC), RGBColor(0x15, 0x5E, 0x75))
    doc.add_paragraph("▼").alignment = WD_ALIGN_PARAGRAPH.CENTER
    _add_architecture_box(doc, "🔧 Pipeline", "4格式解析→清洗→4策略切片→元数据", RGBColor(0xE0, 0xE7, 0xFF), RGBColor(0x37, 0x30, 0xA3))
    doc.add_paragraph("▼").alignment = WD_ALIGN_PARAGRAPH.CENTER
    _add_architecture_box(doc, "🔍 Hybrid Retrieval", "向量+BM25→RRF→Cross-Encoder重排", RGBColor(0xFE, 0xF3, 0xC7), RGBColor(0x92, 0x40, 0x0E))
    doc.add_paragraph("▼").alignment = WD_ALIGN_PARAGRAPH.CENTER
    _add_architecture_box(doc, "💬 Knowledge QA", "6步RAG编排 + Citation溯源 + Streaming", RGBColor(0xFD, 0xE6, 0x8A), RGBColor(0x78, 0x35, 0x0F))


def build_architecture(doc):
    """架构设计。"""
    doc.add_page_break()
    _add_heading_styled(doc, "二、架构设计", level=1)

    _add_heading_styled(doc, "三层分层架构", level=2)

    # Router 层
    _add_architecture_box(doc, "🎯 Router 层 -- 8 个 Router", "HTTP 路由注册 + 参数校验 + 响应格式化\n(不包含业务逻辑、不访问数据库)",
                          RGBColor(0xD1, 0xFA, 0xE5), RGBColor(0x06, 0x5F, 0x46), width_cm=14)
    doc.add_paragraph("▼  依赖注入 (Depends)").alignment = WD_ALIGN_PARAGRAPH.CENTER

    # Service 层
    _add_architecture_box(doc, "⚙️ Service 层 -- 10 个 Service", "业务规则校验 + 权限检查 + 跨 Repository 协调\n(不直接操作 MongoDB collection)",
                          RGBColor(0xFE, 0xF3, 0xC7), RGBColor(0x92, 0x40, 0x0E), width_cm=14)
    doc.add_paragraph("▼  构造函数注入").alignment = WD_ALIGN_PARAGRAPH.CENTER

    # Repository 层
    _add_architecture_box(doc, "🗄️ Repository 层 -- 7 个 Repository", "MongoDB CRUD + ObjectId 转换 + 分页查询\n(不包含业务规则、不抛 HTTPException)",
                          RGBColor(0xED, 0xE9, 0xFE), RGBColor(0x5B, 0x21, 0xB6), width_cm=14)
    doc.add_paragraph("▼").alignment = WD_ALIGN_PARAGRAPH.CENTER

    # 基础设施
    infra_tbl = doc.add_table(rows=1, cols=4)
    infra_tbl.style = 'Table Grid'
    infra_tbl.alignment = WD_TABLE_ALIGNMENT.CENTER
    infra_items = [
        ("MongoDB", "元数据", RGBColor(0xFC, 0xE7, 0xF3), RGBColor(0x9D, 0x17, 0x4D)),
        ("Redis", "会话缓存", RGBColor(0xFC, 0xE7, 0xF3), RGBColor(0x9D, 0x17, 0x4D)),
        ("ChromaDB", "向量存储", RGBColor(0xFC, 0xE7, 0xF3), RGBColor(0x9D, 0x17, 0x4D)),
        ("Claude API", "LLM 调用", RGBColor(0xFC, 0xE7, 0xF3), RGBColor(0x9D, 0x17, 0x4D)),
    ]
    for i, (name, desc, bg, fg) in enumerate(infra_items):
        cell = infra_tbl.rows[0].cells[i]
        cell.width = Cm(3.5)
        _set_cell_shading(cell, bg)
        p = cell.paragraphs[0]
        p.alignment = WD_ALIGN_PARAGRAPH.CENTER
        r1 = p.add_run(name + "\n")
        r1.bold = True
        r1.font.size = Pt(10)
        r1.font.color.rgb = fg
        r2 = p.add_run(desc)
        r2.font.size = Pt(8)
        r2.font.color.rgb = fg

    doc.add_paragraph()

    _add_heading_styled(doc, "四大设计原则", level=2)

    _add_highlight_card(doc, "🧩 Repository 独立",
        "ObjectId 转换、分页、输出格式化全在 Repository 内部。切换数据库(MongoDB→PostgreSQL)只改 Repository,Service 零改动。")
    _add_highlight_card(doc, "⚙️ Service 独立",
        "权限校验、标题重复检查、Collection 存在性验证都在 Service 层。新增业务规则只改 Service,Router 不变。")
    _add_highlight_card(doc, "🔌 Pipeline 可插拔",
        "处理流程(Parser→Cleaner→Splitter)每一步都是独立路由点。新增 Parser 格式或处理步骤通过注册/钩子插入,主流程不修改。")
    _add_highlight_card(doc, "🤖 AI Service 统一入口",
        "所有 LLM 调用集中到 AIService:统一 token 管理、超时重试(60s/3次)、原生 Streaming。替换模型只改一处配置。")

    _add_heading_styled(doc, "技术选型理由", level=2)
    _add_table(doc,
        ["组件", "用途", "为什么不选替代方案"],
        [
            ["MongoDB", "结构化元数据(空间/文档/标签/权限)",
             "文档模型更适合 metadata 字段可变的场景;PostgreSQL JSONB 查询不如 MongoDB 原生"],
            ["Redis", "会话级工作记忆(24h TTL)",
             "高频读写、数据可丢弃;不需要持久化,Redis 的 List/String 操作最轻量"],
            ["ChromaDB", "384 维向量 + HNSW 索引",
             "内置 HNSW 索引(10K+ 向量下比 pgvector 快 3-5x);支持 HTTP 服务 + 本地嵌入式双模式"],
            ["Claude API", "LLM 调用(生成 + 重排 + 摘要)",
             "原生 Streaming SDK、200K 上下文窗口、DeepSeek 兼容 base_url"],
        ],
        col_widths=[2, 3, 8.5]
    )


def build_rag_pipeline(doc):
    """RAG 全链路。"""
    doc.add_page_break()
    _add_heading_styled(doc, "三、RAG 全链路解析", level=1)

    p = doc.add_paragraph()
    p.paragraph_format.left_indent = Cm(0.5)
    run = p.add_run("Knowledge Hub 没有使用 LangChain 或 LlamaIndex。Embedding、BM25、RRF Fusion、Cross-Encoder Rerank、Citation 全部自研或深度定制。")
    run.bold = True
    run.font.size = Pt(11)
    run.font.color.rgb = BLUE
    run.font.name = '微软雅黑'
    run._element.rPr.rFonts.set(qn('w:eastAsia'), '微软雅黑')

    _add_heading_styled(doc, "完整检索链路(7 步)", level=2)

    # Pipeline 流程图(用表格模拟)
    steps = [
        ("1. Embedding", "MiniLM 384维"),
        ("2a. 向量检索", "ChromaDB HNSW"),
        ("2b. BM25", "纯Python实现"),
        ("3. RRF Fusion", "K=60, 0.6:0.4"),
        ("4. Cross-Encoder", "语义验证重排"),
        ("5. Context Builder", "Token Budget"),
        ("6. LLM 生成", "Claude API"),
        ("7. Citation", "四级溯源"),
    ]

    pipe_tbl = doc.add_table(rows=1, cols=len(steps))
    pipe_tbl.style = 'Table Grid'
    pipe_tbl.alignment = WD_TABLE_ALIGNMENT.CENTER
    for i, (title, sub) in enumerate(steps):
        cell = pipe_tbl.rows[0].cells[i]
        cell.width = Cm(2)
        _set_cell_shading(cell, BLUE)
        p = cell.paragraphs[0]
        p.alignment = WD_ALIGN_PARAGRAPH.CENTER
        r1 = p.add_run(title + "\n")
        r1.bold = True
        r1.font.size = Pt(8)
        r1.font.color.rgb = WHITE
        r2 = p.add_run(sub)
        r2.font.size = Pt(7)
        r2.font.color.rgb = RGBColor(0xBF, 0xDB, 0xFE)

    doc.add_paragraph()

    _add_heading_styled(doc, "为什么需要 Hybrid(混合检索)", level=2)

    # 双栏对比
    cmp_tbl = doc.add_table(rows=1, cols=2)
    cmp_tbl.style = 'Table Grid'
    cmp_tbl.alignment = WD_TABLE_ALIGNMENT.CENTER

    cell_v = cmp_tbl.rows[0].cells[0]
    cell_v.width = Cm(7)
    _set_cell_shading(cell_v, LIGHT_BLUE)
    p_v = cell_v.paragraphs[0]
    r_v1 = p_v.add_run("🔵 向量检索(语义理解)\n")
    r_v1.bold = True
    r_v1.font.size = Pt(11)
    r_v1.font.color.rgb = DARK_BLUE
    r_v2 = p_v.add_run("理解「哨兵模式 ~ Sentinel ~ 高可用」\n优点:泛化能力强,能召回同义表达\n缺点:精确术语匹配差,Docker 可能被「容器化」稀释")
    r_v2.font.size = Pt(10)

    cell_b = cmp_tbl.rows[0].cells[1]
    cell_b.width = Cm(7)
    _set_cell_shading(cell_b, RGBColor(0xFE, 0xF3, 0xC7))
    p_b = cell_b.paragraphs[0]
    r_b1 = p_b.add_run("🟡 BM25(精确匹配)\n")
    r_b1.bold = True
    r_b1.font.size = Pt(11)
    r_b1.font.color.rgb = RGBColor(0x92, 0x40, 0x0E)
    r_b2 = p_b.add_run('精确匹配 "sentinel.conf"、"redis-cli"\n优点:稀有词权重高(IDF),配置文件名精确命中\n缺点:不理解语义,搜"哨兵"找不到"Sentinel"')
    r_b2.font.size = Pt(10)

    doc.add_paragraph()
    p_rrf = doc.add_paragraph()
    p_rrf.paragraph_format.left_indent = Cm(0.5)
    rrf = p_rrf.add_run('RRF 融合(K=60, 权重 0.6:0.4):两路互补----向量主导语义理解,BM25 兜底精确匹配。Cross-Encoder 最终验证排序,避免 RRF 的"基于位置而非内容"偏差。')
    rrf.bold = True
    rrf.font.size = Pt(10)
    rrf.font.color.rgb = DARK_BLUE

    _add_heading_styled(doc, "关键参数设计", level=2)
    _add_table(doc,
        ["参数", "值", "原因"],
        [
            ["Chunk Size", "500 字符", "太小丢失上下文,太大稀释语义,~200-300 tokens,MiniLM 384 维信息密度最优"],
            ["Chunk Overlap", "50 字符", "确保边界信息被相邻 Chunk 共同覆盖,检索不因边界切分丢信息"],
            ["切片策略", "4 种", "Recursive(通用)/ Fixed(等长)/ Markdown Header(技术文档)/ Sentence(对话)"],
            ["Token Budget", "120K", "Claude 200K 的 60%,留 40% 给 Prompt 指令和生成输出"],
            ["RRF K 值", "60", "学术界标准值,在中文技术文档场景验证过最优"],
            ["RRF 权重", "0.6 : 0.4", "偏向向量检索----自然语言问题语义理解比精确匹配更重要"],
        ],
        col_widths=[2.5, 2.5, 8.5]
    )

    _add_heading_styled(doc, "Citation 四级溯源链", level=2)
    p_code = doc.add_paragraph()
    p_code.paragraph_format.left_indent = Cm(1)
    code_text = ("Citation {\n"
                 "  chunk_id:        \"doc1_chunk_3\",\n"
                 "  document_title:  \"Redis 集群部署指南\",\n"
                 "  collection_name: \"后端运维\",\n"
                 "  workspace_id:    \"ws_frontend_team\",\n"
                 "  content:         \"sentinel.conf 需要设置...\",\n"
                 "  relevance_score: 0.95,\n"
                 "  search_method:   \"both\"          # 向量+关键词双路\n"
                 "}")
    r_code = p_code.add_run(code_text)
    r_code.font.size = Pt(9)
    r_code.font.name = 'Consolas'
    r_code.font.color.rgb = DARK_GRAY

    _add_heading_styled(doc, "与传统方案对比", level=2)
    _add_table(doc,
        ["维度", "传统搜索", "LangChain 套壳", "Knowledge Hub(本项目)"],
        [
            ["检索方式", "关键词匹配", "调包 + 黑盒", "自研双路融合(向量+BM25→RRF→Rerank)"],
            ["结果形式", "文档列表", "AI回答(无溯源)", "AI 回答 + Citation 溯源链"],
            ["理解能力", "不理解语义", "依赖框架默认", "语义理解 + 精确匹配互补"],
            ["上下文", "单次搜索", "部分支持", "双层记忆 + 自动压缩"],
            ["深度", "-", "pip install + 10行代码", "深入 Embedding/BM25/RRF/Rerank 每一层"],
            ["权限", "无", "通常忽略", "多租户 + 四级 RBAC"],
        ],
        col_widths=[2, 3, 3, 5.5]
    )


def build_highlights(doc):
    """核心亮点。"""
    doc.add_page_break()
    _add_heading_styled(doc, "四、核心亮点", level=1)

    highlights = [
        ("🚀 AI 协同开发实践",
         "54 源文件全部 AI Assisted。6 个渐进式 Milestone,从 40h 提速到 1.5h(最高 16x 效率提升)。6 次 Code Review 累计发现 5 Critical + 20 Major。Mock 模式成熟后 AI 首测通过率从 63% 升至 100%。"),
        ("🔬 完整自研 RAG",
         "非调包项目。深入实现 Embedding(MiniLM ONNX)、BM25(零依赖纯 Python)、RRF Fusion(K=60 参数调优)、Cross-Encoder Rerank(ms-marco)。100 篇文档 MRR 0.87,纯向量 0.81,纯 BM25 0.72。"),
        ("🏗️ 企业级工程化",
         "严格三层架构(Router→Service→Repository)、依赖注入(13 组件可 Mock)、全局异常处理(26 端点零 try/except)、状态机(Document 5 状态 + 合法流转矩阵)、真正的 LLM Streaming(Anthropic SDK 原生,TTFT ~500ms)。"),
        ("🔒 安全与权限",
         "四级 RBAC(Owner/Admin/Editor/Viewer)、19 项细粒度操作权限。Code Review 发现并修复 Workspace 越权访问漏洞(C1 级安全缺陷)、Prometheus 监控 + 熔断器保护。"),
        ("🧪 完整测试体系",
         "178 个测试用例,Schema/Service/Router 三层全覆盖。分层 Mock 策略(Service Mock Repo、Router Mock Service)、dependency_overrides 替换。所有测试 100% 通过。"),
        ("♻️ 可替换架构",
         "替换 Vector DB → 只改 VectorRepository(6 方法)。替换 LLM → 只改 AIService(3 方法)。新增 Parser → parser.register() 一行。新增 Pipeline 步骤 → add_post_step() 一行。"),
    ]

    for title, body in highlights:
        _add_highlight_card(doc, title, body)
        doc.add_paragraph()  # 卡片间隔


def build_milestones(doc):
    """开发历程。"""
    doc.add_page_break()
    _add_heading_styled(doc, "五、开发历程与数据", level=1)

    _add_heading_styled(doc, "6 个 Milestone 渐进交付", level=2)
    _add_table(doc,
        ["#", "Milestone", "内容", "AI 首测通过率", "效率提升"],
        [
            ["M1", "Workspace 基础", "空间 CRUD + 四级 RBAC + 成员管理", "89% (50/56)", "3.3x (40h→12h)"],
            ["M2", "Collection", "集合 CRUD + 跨空间 Move + 双权限校验", "63% (15/24)", "15x (30h→2h)"],
            ["M3", "Document", "文档全生命周期 + 状态机 + 版本管理", "100% (28/28)", "13x (20h→1.5h)"],
            ["M4", "Pipeline", "4 格式解析 + 清洗 + 4 策略切片", "94% (29/31)", "16x (25h→1.5h)"],
            ["M5", "Hybrid Retrieval", "向量+BM25→RRF→Rerank→Citation", "100% (14/14)", "15x (30h→2h)"],
            ["M6", "Knowledge QA", "6步RAG编排 + Streaming + Memory", "91% (10/11)", "13x (20h→1.5h)"],
        ],
        col_widths=[1, 2.5, 4, 2.5, 3.5]
    )

    _add_heading_styled(doc, "关键指标", level=2)
    _add_table(doc,
        ["指标", "数值", "说明"],
        [
            ["测试通过率", "178/178 (100%)", "Schema/Service/Router 全覆盖"],
            ["检索 MRR", "0.87", "Hybrid(RRF+Rerank),纯向量 0.81,纯 BM25 0.72"],
            ["代码保留率", "~72%", "Sprint 1 去客服化重构,净删 316 行"],
            ["首个 Token 延迟", "~500ms", "Anthropic 原生 Streaming,此前模拟版 ~3s"],
            ["LLM 容错", "60s 超时 + 3次重试", "指数退避 (1.5x),保障生产可用性"],
        ],
        col_widths=[3, 3, 7.5]
    )

    _add_heading_styled(doc, "26 个 API 端点全景", level=2)
    _add_table(doc,
        ["模块", "端点", "关键能力"],
        [
            ["Workspace", "9 个", "CRUD + 成员管理 + 角色变更 + 统计聚合"],
            ["Collection", "6 个", "CRUD + 跨空间 Move(双权限校验)+ 级联文档查询"],
            ["Document", "6 个", "CRUD + 状态流转 + 版本递增"],
            ["Processing", "2 个", "触发 Pipeline + 查看切片结果"],
            ["Search", "1 个", "混合检索(向量+BM25→RRF→Rerank→Citations)"],
            ["Chat", "2 个", "RAG 问答 + 流式 RAG(Anthropic 原生 SSE)"],
            ["合计", "26", "统一响应格式 + 全局异常处理(5 种 ServiceError 子类)"],
        ],
        col_widths=[2.5, 2, 9]
    )


def build_ai_practice(doc):
    """AI 协同开发实践。"""
    doc.add_page_break()
    _add_heading_styled(doc, "六、AI 协同开发深度实践", level=1)

    _add_heading_styled(doc, "AI 与人工的分工", level=2)
    _add_table(doc,
        ["AI 完成", "人工完成"],
        [
            ["Schema 生成(7 文件,Pydantic V2 完整校验)", "架构设计(分层/解耦/可插拔)"],
            ["Repository 生成(7 文件,CRUD+索引+分页)", "Prompt 设计(10 个 .md 任务文件)"],
            ["Service 生成(10 文件,业务+权限)", "安全审查(发现 Workspace 越权漏洞)"],
            ["Router 生成(8 文件,APIRouter+Depends)", "Code Review(12 维度 × 6 次评审)"],
            ["测试生成(178 用例,Mock+TestClient)", "架构修正(跨层调用重构、N+1 消除)"],
            ["Code Review 报告(6 份)+ Milestone 报告(6 份)", "公式验证(RRF K=60、BM25 k1=1.5)"],
        ],
        col_widths=[7, 6.5]
    )

    p = doc.add_paragraph()
    p.paragraph_format.left_indent = Cm(0.5)
    r = p.add_run('关键认知:架构决策、安全审查、跨模块集成、"胶水逻辑"----这些是只有人工审查才能发现的关键问题。AI 可以生成"可以运行的代码",但无法判断"最优的架构"。')
    r.bold = True
    r.font.size = Pt(10)
    r.font.color.rgb = BLUE

    _add_heading_styled(doc, "Code Review 代表性缺陷与修复", level=2)
    _add_table(doc,
        ["#", "级别", "问题", "修复"],
        [
            ["C1", "🔴 Critical", "Workspace 越权访问:/chat 端点不校验用户是否属于目标 Workspace",
             "KnowledgeQAService.ask() 第一步加入 MemberRepository.find_role()"],
            ["C2", "🔴 Critical", "跨层调用:workspace_service 直接操作 db[\"members\"]",
             "创建 MemberRepository 独立封装,Service 从 810 行降到 276 行"],
            ["C3", "🔴 Critical", "假 Streaming:/chat/stream 是完整生成后模拟切块",
             "改用 Anthropic SDK messages.stream() → text_stream 原生迭代器"],
            ["M1", "🟡 Major", "Pipeline 中 _repo 直接访问 Service 私有属性",
             "DocumentService 新增公开方法 get_document_raw() / update_metadata()"],
            ["M2", "🟡 Major", "KnowledgeQAService 漏掉 ConversationContextManager 集成",
             "ask() 增加 Step 0b: get_context() + add_message()"],
        ],
        col_widths=[0.8, 2, 4.5, 6.2]
    )


def build_skills(doc):
    """技术能力与展望。"""
    doc.add_page_break()
    _add_heading_styled(doc, "七、技术能力与展望", level=1)

    _add_heading_styled(doc, "项目中展现的能力", level=2)
    _add_table(doc,
        ["能力领域", "具体体现"],
        [
            ["RAG 全链路", "Embedding→检索→Prompt→生成→Citation 完整闭环"],
            ["架构设计", "三层分层、可插拔 Pipeline、多数据库协同、依赖注入"],
            ["Code Review", "12 维度评审体系,6 次实践累计发现 50+ 缺陷"],
            ["AI 协同开发", "Prompt 工程→AI 生成→人工审查→迭代修复完整工作流"],
            ["Python 工程化", "Pydantic V2、Motor async MongoDB、ChromaDB、sentence-transformers"],
            ["测试工程", "Mock 策略、TestClient + dependency_overrides、AsyncMock 陷阱"],
        ],
        col_widths=[3, 10.5]
    )

    _add_heading_styled(doc, "未来优化方向", level=2)
    optimizations = [
        "Embedding 模型 lifespan 预加载 -- 消除首次请求 ~2s 冷启动",
        "Pipeline 后台异步化 -- Celery/ARQ 处理大文件,解放同步请求",
        "BM25 增量索引 -- 新增 Chunk 追加到索引,替代全量重建",
        "混合检索并行化 -- Vector + BM25 改为 asyncio.gather 并行",
        "GraphRAG -- 在 Chunk 之上建立知识图谱,支持多跳推理",
        "MCP 协议 -- ToolRegistry 改造为标准 MCP Server(供外部 Agent 调用)",
        "多模态问答 -- 图片/表格/代码块混合检索和对比",
        "LLM 可观测性 -- Langfuse/OpenTelemetry 全链路 tracing",
    ]
    for opt in optimizations:
        p = doc.add_paragraph(style='List Bullet')
        p.paragraph_format.space_after = Pt(2)
        r = p.add_run(opt)
        r.font.size = Pt(10)
        r.font.name = '微软雅黑'
        r._element.rPr.rFonts.set(qn('w:eastAsia'), '微软雅黑')

    doc.add_paragraph()
    doc.add_paragraph()

    # 总结
    _add_heading_styled(doc, "总结", level=1)
    p = doc.add_paragraph()
    p.paragraph_format.left_indent = Cm(1)
    r = p.add_run(
        "Knowledge Hub 是企业级 RAG 知识管理平台的完整自研实现----"
        "从文档上传、自动处理、混合检索到智能问答的全链路闭环,"
        "以 6 个渐进式 Milestone 从零到一完整构建。\n\n"
        "54 个源文件、178 个测试、26 个 API 端点,"
        "展示了从架构设计、RAG 深度、工程实践到 AI 协同开发的完整技术能力。\n\n"
        "这不是一个调包项目。每一个参数(RRF K=60, Chunk=500, Overlap=50, Token Budget=80%)"
        '都有验证过的工程理由,而非"因为 LangChain 默认"。'
    )
    r.font.size = Pt(12)
    r.bold = True
    r.font.color.rgb = DARK_BLUE
    r.font.name = '微软雅黑'
    r._element.rPr.rFonts.set(qn('w:eastAsia'), '微软雅黑')


# ═════════════════════════════════════════════════════════════════════════
# 主流程
# ═════════════════════════════════════════════════════════════════════════

def generate():
    log.info("=" * 60)
    log.info("📄 Knowledge Hub 作品集 Word 生成")
    log.info("=" * 60)

    doc = Document()

    # 设置默认字体和页面
    style = doc.styles['Normal']
    font = style.font
    font.name = '微软雅黑'
    font.size = Pt(10.5)
    style.element.rPr.rFonts.set(qn('w:eastAsia'), '微软雅黑')

    # 页面设置
    for section in doc.sections:
        section.top_margin = Cm(2.0)
        section.bottom_margin = Cm(2.0)
        section.left_margin = Cm(2.2)
        section.right_margin = Cm(2.2)

    # 构建各章节
    build_cover(doc)
    build_overview(doc)
    build_architecture(doc)
    build_rag_pipeline(doc)
    build_highlights(doc)
    build_milestones(doc)
    build_ai_practice(doc)
    build_skills(doc)

    # 保存
    doc.save(str(OUTPUT_PATH))
    size_kb = OUTPUT_PATH.stat().st_size / 1024
    log.info(f"✅ 生成成功! {OUTPUT_PATH.name} ({size_kb:.0f} KB)")
    log.info(f"📂 路径: {OUTPUT_PATH}")
    log.info("=" * 60)


if __name__ == "__main__":
    generate()
