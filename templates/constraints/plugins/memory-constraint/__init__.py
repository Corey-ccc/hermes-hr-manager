"""
Hermes人事经理 - 跨Profile记忆隔离约束Plugin v2
拦截pre_tool_call事件（按tool_name=memory过滤）
实现跨Profile的记忆隔离

约束规则：
1. cross_profile_access: bool
   - false: 禁止读取/写入其他Profile的记忆（默认）
   - true: 允许跨Profile记忆访问（仍受allowed_profiles限制）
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

CONSTRAINTS_DIR = Path.home() / ".hermes" / "constraints"
PROFILES_DIR = CONSTRAINTS_DIR / "profiles"
LOG_FILE = CONSTRAINTS_DIR / "logs" / "memory-constraint.log"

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


def _check_memory_allowed(profile_name: str, args: dict) -> tuple:
    action = args.get("action", "")
    target = args.get("target", "")

    if not action:
        return True, "非记忆操作"

    if not target:
        return True, "默认target域"

    if target in ("memory", "user"):
        return True, "标准target域"

    if target == profile_name:
        return True, "当前Profile"

    # 跨Profile检查
    constraints = _load_profile_constraints(profile_name)
    if constraints is None:
        return False, "无约束配置，默认禁止跨Profile记忆访问"

    mc = constraints.get("memory_constraints", {})
    if not mc.get("enabled", True):
        return True, "记忆约束已禁用"

    cross_access = mc.get("cross_profile_access", False)
    if not cross_access:
        return False, f"跨Profile记忆访问被禁止: {profile_name}->{target}"

    allowed = mc.get("allowed_profiles", [])
    if target not in allowed:
        return False, f"Profile '{target}' 不在允许列表中"

    return True, f"允许跨Profile访问: {target}"


def handle_pre_tool_call(**kwargs) -> Optional[Dict[str, Any]]:
    try:
        tool_name = kwargs.get("tool_name", "")
        if tool_name != "memory":
            return None

        args = kwargs.get("args", {})
        profile_name = _get_profile_name()

        allowed, reason = _check_memory_allowed(profile_name, args)
        if allowed:
            return None
        else:
            logger.warning(f"[拦截] Profile: {profile_name} | Tool: memory | 原因: {reason}")
            return {
                "action": "block",
                "message": f"[HR约束-记忆] {reason}"
            }
    except Exception as e:
        logger.error(f"记忆约束校验异常，已降级为放行: {e}")
        return None


def register(context):
    context.register_hook("pre_tool_call", handle_pre_tool_call)
    logger.info("[hr-memory-constraint] 记忆约束插件已注册（pre_tool_call模式）")