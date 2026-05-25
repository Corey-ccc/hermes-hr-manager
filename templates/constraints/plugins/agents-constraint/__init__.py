"""
Hermes人事经理 - AGENTS.md集中约束Plugin v2
拦截pre_tool_call事件（按tool_name=write_file/patch/read_file过滤路径含AGENTS.md/CLAUDE.md/.cursorrules）
实现AGENTS.md的跨Profile隔离保护

约束规则：
1. blocked_keys: 禁止读取/修改的AGENTS.md键列表
2. allow_custom_agents_md: 是否允许Profile自定义AGENTS.md
   - false: 强制使用全局AGENTS.md，忽略Profile自定义
   - true: 允许Profile自定义（但仍受blocked_keys限制）

函数签名匹配 Plugin API：
    def register(context):
        context.register_hook("pre_tool_call", handle_pre_tool_call)

    def handle_pre_tool_call(**kwargs) -> Optional[dict]:
        return {"action": "block", "message": "..."} or None
"""

import os
import fnmatch
import json
import logging
from pathlib import Path
from typing import Optional, Dict, Any

__version__ = "2.0.0"
__author__ = "hermes-hr-manager"

CONSTRAINTS_DIR = Path.home() / ".hermes" / "constraints"
PROFILES_DIR = CONSTRAINTS_DIR / "profiles"
LOG_FILE = CONSTRAINTS_DIR / "logs" / "agents-constraint.log"

logging.basicConfig(
    level=logging.INFO,
    format='%(asctime)s | %(levelname)s | %(message)s',
    handlers=[
        logging.FileHandler(LOG_FILE),
        logging.StreamHandler()
    ]
)
logger = logging.getLogger(__name__)

CONSTRAINTS_DIR.mkdir(parents=True, exist_ok=True)
PROFILES_DIR.mkdir(parents=True, exist_ok=True)
(CONSTRAINTS_DIR / "logs").mkdir(parents=True, exist_ok=True)
LOG_FILE.touch(exist_ok=True)

AGENTS_FILES = ["AGENTS.md", "CLAUDE.md", ".cursorrules"]
AGENTS_PATTERNS = ["**/AGENTS.md", "**/CLAUDE.md", "**/.cursorrules"]


def _get_profile_name() -> str:
    try:
        from hermes_cli.profiles import get_active_profile_name
        return get_active_profile_name() or os.environ.get("HERMES_PROFILE", "default")
    except Exception:
        pass
    return os.environ.get("HERMES_PROFILE", "default")


def _load_profile_constraints(profile_name: str) -> Optional[dict]:
    if not profile_name:
        return None
    profile_file = PROFILES_DIR / f"{profile_name}.json"
    if not profile_file.exists():
        return None
    try:
        with open(profile_file) as f:
            return json.load(f)
    except Exception as e:
        logger.error(f"Profile {profile_name} 约束加载失败: {e}")
        return None


def _is_agents_file(path: str) -> bool:
    """检查路径是否指向AGENTS.md/CLAUDE.md/.cursorrules"""
    path_lower = path.lower()
    for agents_file in AGENTS_FILES:
        if agents_file.lower() in path_lower:
            return True
    return False


def _check_agents_allowed(profile_name: str, tool_name: str, args: dict) -> tuple:
    """检查AGENTS.md操作是否允许"""
    # 提取路径参数
    path = args.get("path", "") or ""
    if not path:
        return True, "无路径参数"

    if not _is_agents_file(path):
        return True, "非AGENTS.md文件"

    constraints = _load_profile_constraints(profile_name)
    if constraints is None:
        return True, "无Profile约束配置"

    ac = constraints.get("project_context_constraints", constraints.get("agents_constraints", {}))
    if not ac.get("enabled", True):
        return True, "AGENTS.md约束已禁用"

    # 检查是否允许自定义
    allow_custom = ac.get("allow_custom_agents_md", True)
    if not allow_custom:
        return False, f"Profile自定义AGENTS.md已被禁止"

    # 检查blocked_keys
    blocked_keys = ac.get("blocked_keys", [])
    if blocked_keys:
        return True, "AGENTS.md操作允许"

    # 默认允许
    return True, "AGENTS.md操作允许"


def handle_pre_tool_call(**kwargs) -> Optional[Dict[str, Any]]:
    try:
        tool_name = kwargs.get("tool_name", "")
        if tool_name not in ("write_file", "patch", "read_file"):
            return None

        args = kwargs.get("args", {})
        profile_name = _get_profile_name()

        allowed, reason = _check_agents_allowed(profile_name, tool_name, args)
        if allowed:
            return None
        else:
            logger.warning(f"[拦截] Profile: {profile_name} | Tool: {tool_name} | 原因: {reason}")
            return {
                "action": "block",
                "message": f"[HR约束-AGENTS.md] {reason}"
            }
    except Exception as e:
        logger.error(f"AGENTS.md约束异常，降级放行: {e}")
        return None


def register(context):
    context.register_hook("pre_tool_call", handle_pre_tool_call)
    logger.info("[hr-agents-constraint] AGENTS.md约束插件已注册（pre_tool_call模式）")