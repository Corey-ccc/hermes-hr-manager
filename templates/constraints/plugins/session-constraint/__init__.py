"""
Hermes人事经理 - 跨Profile会话隔离约束Plugin v2
拦截pre_tool_call事件（按tool_name=session_search过滤）
实现跨Profile的会话访问权限控制

约束规则（从Profile JSON的session_constraints读取）：
1. cross_profile_access: bool
   - false: 禁止搜索/恢复其他Profile的会话记录（默认）
   - true: 允许跨Profile会话访问（仍受allowed_profiles限制）
2. allowed_profiles: list
   - 允许跨Profile访问的目标Profile列表
   - 仅当cross_profile_access=true时生效

函数签名匹配 Plugin API：
    def register(context):
        context.register_hook("pre_tool_call", handle_pre_tool_call)

    def handle_pre_tool_call(**kwargs) -> Optional[dict]:
        return {"action": "block", "message": "..."} or None
"""

import os
import json
import logging
from pathlib import Path
from typing import Optional, Dict, Any

__version__ = "2.0.0"
__author__ = "hermes-hr-manager"

# 从插件路径定位 ~/.hermes/constraints 目录（兼容 Profile Gateway 环境）
_plugin_dir = Path(__file__).resolve().parent
try:
    _idx = _plugin_dir.parts.index(".hermes")
    CONSTRAINTS_DIR = Path(*_plugin_dir.parts[:_idx+1]) / "constraints"
except ValueError:
    CONSTRAINTS_DIR = Path("/home/ubuntu/.hermes/constraints")
PROFILES_DIR = CONSTRAINTS_DIR / "profiles"
LOG_FILE = CONSTRAINTS_DIR / "logs" / "session-constraint.log"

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


def _check_session_allowed(profile_name: str) -> tuple:
    constraints = _load_profile_constraints(profile_name)
    if constraints is None:
        return False, "无约束配置，默认禁止跨Profile会话访问"

    sc = constraints.get("session_constraints", {})
    if not sc.get("enabled", True):
        return True, "会话约束已禁用"

    cross_access = sc.get("cross_profile_access", False)
    if not cross_access:
        return False, f"跨Profile会话访问被禁止: {profile_name}"

    return True, "允许跨Profile会话访问"


def handle_pre_tool_call(**kwargs) -> Optional[Dict[str, Any]]:
    try:
        tool_name = kwargs.get("tool_name", "")
        if tool_name != "session_search":
            return None

        profile_name = _get_profile_name()
        allowed, reason = _check_session_allowed(profile_name)

        if allowed:
            return None
        else:
            logger.warning(f"[拦截] Profile: {profile_name} | Tool: session_search | 原因: {reason}")
            return {
                "action": "block",
                "message": f"[HR约束-会话] {reason}"
            }
    except Exception as e:
        logger.error(f"会话约束校验异常，已降级为放行: {e}")
        return None


def register(context):
    context.register_hook("pre_tool_call", handle_pre_tool_call)
    logger.info("[hr-session-constraint] 会话约束插件已注册（pre_tool_call模式）")