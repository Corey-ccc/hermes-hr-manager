"""
Hermes人事经理 - 工具调用集中约束Plugin v2
拦截pre_tool_call事件（按tool_name过滤）
实现主hermes层面的工具调用权限控制

优先级规则：全局禁止 > 全局允许 > Profile禁止 > Profile允许
1. 全局禁止工具 -> 拦截（最高优先级）
2. 全局允许工具 -> 放行
3. Profile禁止工具 -> 拦截
4. Profile允许工具 -> 放行（最低优先级）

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
LOG_FILE = CONSTRAINTS_DIR / "logs" / "tool-constraint.log"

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


def _load_global_config() -> dict:
    global_config = CONSTRAINTS_DIR / "global_config.json"
    if not global_config.exists():
        return {}
    try:
        with open(global_config) as f:
            return json.load(f)
    except Exception:
        return {}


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


def _tool_matches(tool_name: str, patterns: list) -> bool:
    """检查工具名是否匹配模式列表"""
    if not patterns:
        return False
    for pattern in patterns:
        if fnmatch.fnmatch(tool_name, pattern):
            return True
    return False


def _check_tool_allowed(tool_name: str) -> tuple:
    """检查工具调用是否允许"""
    try:
        global_config = _load_global_config()
        tc = global_config.get("tool_constraints", {})

        # 全局禁止（最高优先级）
        global_denied = tc.get("global_denied_tools", None)
        if global_denied and _tool_matches(tool_name, global_denied):
            return False, "全局禁止此工具"

        # 全局允许
        global_allowed = tc.get("global_allowed_tools", None)
        if global_allowed:
            if _tool_matches(tool_name, global_allowed):
                return True, "全局允许此工具"
            return False, "工具不在全局允许列表中"

        # Profile级别检查
        profile_name = _get_profile_name()
        constraints = _load_profile_constraints(profile_name)
        if constraints is None:
            return True, "无Profile约束配置，放行"

        pc = constraints.get("tool_constraints", {})
        if not pc.get("enabled", True):
            return True, "工具约束已禁用"

        # Profile禁止（高于允许）
        profile_denied = pc.get("denied_tools", [])
        if _tool_matches(tool_name, profile_denied):
            return False, f"Profile禁止工具: {tool_name}"

        # Profile允许
        profile_allowed = pc.get("allowed_tools", None)
        if profile_allowed is not None:
            if not _tool_matches(tool_name, profile_allowed):
                return False, f"工具不在Profile允许列表中: {tool_name}"

        return True, "工具调用允许"

    except Exception as e:
        logger.error(f"工具约束检查异常，降级放行: {e}")
        return True, "异常降级放行"


def handle_pre_tool_call(**kwargs) -> Optional[Dict[str, Any]]:
    try:
        tool_name = kwargs.get("tool_name", "")
        if not tool_name:
            return None

        allowed, reason = _check_tool_allowed(tool_name)
        if allowed:
            return None
        else:
            logger.warning(f"[拦截] Profile: {_get_profile_name()} | Tool: {tool_name} | 原因: {reason}")
            return {
                "action": "block",
                "message": f"[HR约束-工具] {reason}"
            }
    except Exception as e:
        logger.error(f"工具约束异常，降级放行: {e}")
        return None


def register(context):
    context.register_hook("pre_tool_call", handle_pre_tool_call)
    logger.info("[hr-tool-constraint] 工具约束插件已注册")