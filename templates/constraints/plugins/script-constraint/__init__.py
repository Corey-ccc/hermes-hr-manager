"""
Hermes人事经理 - 脚本执行集中约束Plugin v2
拦截pre_tool_call事件（按tool_name=execute_code/terminal过滤）
实现主hermes层面的脚本执行权限控制

优先级规则：
1. 全局禁止脚本 -> 拦截（最高优先级）
2. 全局允许脚本 -> 放行
3. Profile禁止脚本 -> 拦截
4. Profile允许脚本 -> 放行（最低优先级）

匹配规则：
- 脚本名精确匹配或包含匹配
- 支持通配符匹配（如"*.sh", "tests/*"）
- 禁止 > 允许（禁止优先级更高）

函数签名匹配 Plugin API：
    def register(context):
        context.register_hook("pre_tool_call", handle_pre_tool_call)

    def handle_pre_tool_call(**kwargs) -> Optional[dict]:
        return {"action": "block", "message": "..."} or None
"""

import os
import fnmatch
import yaml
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
LOG_FILE = CONSTRAINTS_DIR / "logs" / "script-constraint.log"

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


def _get_command_name(args: dict) -> str:
    """从工具参数中提取脚本/命令名称"""
    command = args.get("command", "") or args.get("code", "")
    if isinstance(command, str) and command.strip():
        return command.split(None, 1)[0]
    return ""


def _check_script_allowed(profile_name: str, tool_name: str, args: dict) -> tuple:
    """检查脚本执行是否允许"""
    command_name = _get_command_name(args)

    # 全局检查
    global_config = _load_global_config()
    gc = global_config.get("script_constraints", {})
    global_denied = gc.get("global_denied_scripts", [])
    if global_denied and fnmatch.filter([command_name], global_denied):
        return False, f"全局禁止脚本: {command_name}"

    global_allowed = gc.get("global_allowed_scripts", [])
    if global_allowed:
        if fnmatch.filter([command_name], global_allowed):
            return True, "全局允许脚本"
        return False, f"脚本不在全局允许列表: {command_name}"

    # Profile检查
    constraints = _load_profile_constraints(profile_name)
    if constraints is None:
        return True, "无Profile约束配置，放行"

    pc = constraints.get("script_constraints", {})
    if not pc.get("enabled", True):
        return True, "脚本约束已禁用"

    # Profile禁止（高于允许）
    profile_denied = pc.get("denied_scripts", [])
    if profile_denied and fnmatch.filter([command_name], profile_denied):
        return False, f"Profile禁止脚本: {command_name}"
    if profile_denied and fnmatch.filter([command_name], profile_denied):
        return False, f"Profile禁止路径: {command_name}"

    # Profile允许
    profile_allowed = pc.get("allowed_scripts", [])
    if profile_allowed and not fnmatch.filter([command_name], profile_allowed):
        return False, f"脚本不在Profile允许列表: {command_name}"

    return True, "脚本执行允许"


def handle_pre_tool_call(**kwargs) -> Optional[Dict[str, Any]]:
    try:
        tool_name = kwargs.get("tool_name", "")
        if tool_name not in ("execute_code", "terminal"):
            return None

        args = kwargs.get("args", {})
        profile_name = _get_profile_name()

        allowed, reason = _check_script_allowed(profile_name, tool_name, args)
        if allowed:
            return None
        else:
            logger.warning(f"[拦截] Profile: {profile_name} | Command: {_get_command_name(args)} | 原因: {reason}")
            return {
                "action": "block",
                "message": f"[HR约束-脚本] {reason}"
            }
    except Exception as e:
        logger.error(f"脚本约束异常，降级放行: {e}")
        return None


def register(context):
    context.register_hook("pre_tool_call", handle_pre_tool_call)
    logger.info("[hr-script-constraint] 脚本约束插件已注册（pre_tool_call模式）")