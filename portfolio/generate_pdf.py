"""
Knowledge Hub 作品集 PDF 生成器
使用 Microsoft Edge headless 模式将 HTML 渲染为 PDF
"""
import logging
import pathlib
import subprocess
import sys

logging.basicConfig(level=logging.INFO, format="%(message)s")
log = logging.getLogger(__name__)

PORTFOLIO_DIR = pathlib.Path(__file__).parent.resolve()
HTML_PATH = PORTFOLIO_DIR / "portfolio.html"
PDF_PATH = PORTFOLIO_DIR / "Knowledge_Hub_作品集.pdf"


def find_edge() -> str | None:
    """查找 Microsoft Edge 路径。"""
    candidates = [
        r"C:\Program Files (x86)\Microsoft\Edge\Application\msedge.exe",
        r"C:\Program Files\Microsoft\Edge\Application\msedge.exe",
    ]
    for path in candidates:
        if pathlib.Path(path).exists():
            return path
    return None


def generate_with_edge() -> bool:
    """使用 Edge headless 模式生成 PDF。"""
    edge = find_edge()
    if not edge:
        return False

    log.info("📖 使用 Microsoft Edge 渲染 PDF...")
    pdf_path_abs = str(PDF_PATH.resolve())
    html_path_abs = str(HTML_PATH.resolve())

    # Edge 需要 file:// URL 或绝对路径
    cmd = [
        edge,
        "--headless=new",
        "--disable-gpu",
        "--no-sandbox",
        f"--print-to-pdf={pdf_path_abs}",
        "--no-pdf-header-footer",
        "--print-to-pdf-no-header",
        html_path_abs,
    ]

    try:
        result = subprocess.run(
            cmd,
            capture_output=False,  # stderr 可能含二进制，不捕获
            timeout=60,
        )
        if result.returncode != 0:
            log.error(f"Edge 退出码: {result.returncode}")
            return False
    except subprocess.TimeoutExpired:
        log.error("Edge 执行超时")
        return False
    except FileNotFoundError:
        return False

    return PDF_PATH.exists()


def generate_with_playwright() -> bool:
    """使用 Playwright (Chromium) 生成 PDF。"""
    try:
        from playwright.sync_api import sync_playwright
    except ImportError:
        return False

    log.info("📖 使用 Playwright (Chromium) 渲染 PDF...")

    try:
        with sync_playwright() as p:
            browser = p.chromium.launch()
            page = browser.new_page()
            page.goto(f"file:///{str(HTML_PATH.resolve())}", wait_until="networkidle")
            page.pdf(
                path=str(PDF_PATH),
                format="A4",
                margin={"top": "15mm", "bottom": "15mm", "left": "15mm", "right": "15mm"},
                print_background=True,
            )
            browser.close()
    except Exception as e:
        log.error(f"Playwright 失败: {e}")
        return False

    return PDF_PATH.exists()


def generate() -> bool:
    """生成 PDF，尝试多种引擎。"""
    log.info("=" * 60)
    log.info("📄 Knowledge Hub 作品集 PDF 生成")
    log.info("=" * 60)

    if not HTML_PATH.exists():
        log.error(f"❌ HTML 源文件未找到: {HTML_PATH}")
        return False

    log.info(f"📖 读取: {HTML_PATH.name}")

    # 尝试顺序：Edge > Playwright
    engines = [
        ("Microsoft Edge", generate_with_edge),
        ("Playwright", generate_with_playwright),
    ]

    for name, fn in engines:
        log.info(f"🖨️  尝试 {name} 引擎...")
        try:
            if fn():
                size_kb = PDF_PATH.stat().st_size / 1024
                log.info(f"✅ 生成成功! {PDF_PATH.name} ({size_kb:.0f} KB)")
                log.info(f"📂 路径: {PDF_PATH}")
                log.info("=" * 60)
                return True
        except Exception as e:
            log.warning(f"{name} 失败: {e}")

    log.error("❌ 所有 PDF 引擎均失败")
    log.info("💡 手动方案: 在浏览器中打开 portfolio.html → Ctrl+P → 另存为 PDF")
    return False


if __name__ == "__main__":
    success = generate()
    if not success:
        exit(1)
