"""模板路径解析工具

在 开发模式（pip install -e）和 安装模式（pip install）下
都能正确找到 templates/constraints 目录。
"""

from pathlib import Path


def resolve_templates_dir() -> Path:
    """解析模板目录的绝对路径

    优先级:
    1. 项目根目录下的 templates/constraints/（开发/可编辑模式）
    2. 安装包内的 templates/constraints/（完整 pip 安装）
    """
    # 先从当前文件位置回溯（支持 dev 和 editable install）
    # 这个文件在 src/utils/ 下
    src_utils = Path(__file__).resolve().parent
    src_dir = src_utils.parent          # src/
    project_root = src_dir.parent        # 项目根

    # 方案1：项目根目录下的 templates（最常见）
    templates_dir = project_root / "templates" / "constraints"
    if templates_dir.is_dir():
        return templates_dir

    # 方案2：src 包内的 templates（pip install -e 时 .parent 可能不是项目根）
    templates_dir = src_dir / "templates" / "constraints"
    if templates_dir.is_dir():
        return templates_dir

    # 方案3：pip install 后 templates 被打包在 site-packages 中
    try:
        from importlib.resources import files
        templates_dir = files("src") / "templates" / "constraints"  # type: ignore
        if templates_dir.is_dir():
            return templates_dir  # type: ignore
    except (ImportError, ModuleNotFoundError, TypeError):
        pass

    # 全部失败，返回预期位置（调用方会处理不存在的情况）
    return project_root / "templates" / "constraints"


def resolve_project_root() -> Path:
    """解析项目根目录"""
    src_utils = Path(__file__).resolve().parent
    src_dir = src_utils.parent
    project_root = src_dir.parent

    # 确认一下是不是真正的项目根（有 pyproject.toml）
    if (project_root / "pyproject.toml").exists():
        return project_root
    if (src_dir / "pyproject.toml").exists():
        return src_dir

    return project_root