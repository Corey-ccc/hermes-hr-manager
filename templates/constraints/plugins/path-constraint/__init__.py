"""
Hermes人事经理 - 路径访问集中约束Plugin
拦截pre_tool_call事件，实现主hermes层面的路径访问控制

优先级规则：全局禁止 > 全局允许 > Profile禁止 > Profile允许
1. 全局禁止路径 -> 拦截（最高优先级）
2. 全局允许路径 -> 放行
3. Profile禁止路径 -> 拦截
4. Profile允许路径 -> 放行
5. 默认 -> 拦截（严格模式）

路径匹配支持通配符：
- *  匹配任意字符（不包含路径分隔符/）
- ** 匹配任意字符（包含路径分隔符/）
- {profile_name} 变量替换为当前Profile名称
"""

import os
import re
import json
import yaml
import logging
from pathlib import Path
from typing import Tuple, Dict, Any, List, Optional


# Plugin元数据
__version__ = "2.0.0"
__author__ = "hermes-hr-manager"

# 全局配置
GLOBAL_CONFIG = {
    "enabled": True,
    "global_allowed_paths": ["/home/*/projects/**"],
    "global_denied_paths": [
        "/etc/**",
        "/boot/**",
        "/root/**",
        "/home/*/.ssh/**",
        "/home/*/.gnupg/**",
        "/sys/**",
        "/proc/**",
        "/home/*/.hermes/**",
    ],
    "log_level": "info",
    "dry_run": False,
}

# 约束文件存储路径
# 从插件路径定位 ~/.hermes/constraints 目录
_plugin_dir = Path(__file__).resolve().parent
try:
    _idx = _plugin_dir.parts.index(".hermes")
    CONSTRAINTS_DIR = Path(*_plugin_dir.parts[:_idx+1]) / "constraints"
except ValueError:
    CONSTRAINTS_DIR = Path("/home/ubuntu/.hermes/constraints")
PROFILES_DIR = CONSTRAINTS_DIR / "profiles"
LOG_FILE = CONSTRAINTS_DIR / "logs" / "path-constraint.log"

# 热重载缓存
_CONFIG_CACHE = {
    "global_config": None,
    "global_config_mtime": 0,
    "profile_configs": {}
}
_HOT_RELOAD_ENABLED = True

# 日志配置（force=True 确保覆盖已有的根日志配置）
logging.basicConfig(
    level=logging.INFO,
    format='%(asctime)s | %(levelname)s | %(message)s',
    handlers=[
        logging.FileHandler(LOG_FILE),
        logging.StreamHandler()
    ],
    force=True,
)
logger = logging.getLogger(__name__)


def _glob_to_regex(pattern: str) -> str:
    """将glob通配符转换为正则表达式"""
    pattern = re.escape(pattern)
    pattern = pattern.replace(r'\*\*', r'.*')
    pattern = pattern.replace(r'\*', r'[^/]*')
    return f'^{pattern}$'


def _replace_profile_vars(pattern: str, profile_name: str) -> str:
    """替换路径模式中的Profile变量"""
    return pattern.replace('{profile_name}', profile_name)


def _match_path(path: str, patterns: List[str], profile_name: str) -> bool:
    """检查路径是否匹配任意一个模式"""
    for pattern in patterns:
        pattern = _replace_profile_vars(pattern, profile_name)
        regex = _glob_to_regex(pattern)
        if re.match(regex, path):
            return True
    return False


def _load_global_config(force_reload: bool = False):
    """加载全局配置文件（支持热重载）"""
    global GLOBAL_CONFIG

    config_file = CONSTRAINTS_DIR / "config.yaml"
    if not config_file.exists():
        return

    try:
        current_mtime = config_file.stat().st_mtime

        if not force_reload and _HOT_RELOAD_ENABLED:
            if current_mtime == _CONFIG_CACHE["global_config_mtime"] and _CONFIG_CACHE["global_config"] is not None:
                GLOBAL_CONFIG = _CONFIG_CACHE["global_config"]
                return

        with open(config_file, 'r') as f:
            config = yaml.safe_load(f)
            if config:
                GLOBAL_CONFIG.update(config.get("path_constraint", {}))

        _CONFIG_CACHE["global_config"] = GLOBAL_CONFIG.copy()
        _CONFIG_CACHE["global_config_mtime"] = current_mtime

    except Exception as e:
        logger.warning(f"加载全局配置失败，使用默认配置: {e}")


def _load_profile_constraints(profile_name: str, force_reload: bool = False) -> Dict[str, Any]:
    """加载指定Profile的约束规则（支持热重载）"""
    profile_file = PROFILES_DIR / f"{profile_name}.json"
    if not profile_file.exists():
        return {
            "path_constraints": {
                "enabled": True,
                "allowed_paths": [
                    "/home/*/.hermes/profiles/{profile_name}/**",
                    "/home/*/projects/{profile_name}/**"
                ],
                "denied_paths": []
            }
        }

    try:
        current_mtime = profile_file.stat().st_mtime

        if not force_reload and _HOT_RELOAD_ENABLED:
            cached = _CONFIG_CACHE["profile_configs"].get(profile_name)
            if cached is not None and cached["mtime"] == current_mtime:
                return cached["config"]

        with open(profile_file, 'r') as f:
            config = json.load(f)

        _CONFIG_CACHE["profile_configs"][profile_name] = {
            "config": config,
            "mtime": current_mtime
        }

        return config
    except Exception as e:
        logger.error(f"加载Profile {profile_name} 约束规则失败: {e}")
        return {
            "path_constraints": {
                "enabled": True,
                "allowed_paths": [],
                "denied_paths": []
            }
        }


def _extract_paths_from_args(tool_name: str, args: Dict[str, Any]) -> List[str]:
    """只检查明确的路径字段"""
    params_by_tool = {
        "read_file": ["path"],
        "write_file": ["path"],
        "patch": ["path"],
        "execute_code": [],
        "terminal": ["workdir"],
    }
    check = params_by_tool.get(tool_name, [])
    paths = []
    for p in check:
        v = args.get(p)
        if v and isinstance(v, str):
            paths.append(os.path.abspath(os.path.expanduser(v)))
    return paths

def _get_profile_name() -> str:
    """从当前运行环境推断 Profile 名称"""
    try:
        from hermes_cli.profiles import get_active_profile_name
        return get_active_profile_name()
    except Exception:
        pass
    return os.environ.get("HERMES_PROFILE", "default")


def _check_path_allowed(profile_name: str, path: str) -> Tuple[bool, str]:
    """
    检查单个路径是否允许被Profile访问

    优先级规则：
    1. 全局禁止路径 -> 拦截（最高优先级）
    2. 全局允许路径 -> 放行
    3. Profile禁止路径 -> 拦截
    4. Profile允许路径 -> 放行
    5. 默认 -> 拦截

    Returns: (是否允许, 原因说明)
    """
    _load_global_config()
    profile_constraints = _load_profile_constraints(profile_name)

    if not GLOBAL_CONFIG["enabled"] or not profile_constraints["path_constraints"]["enabled"]:
        return True, "约束系统未启用，全部放行"

    path_constraints = profile_constraints["path_constraints"]

    # 第一步：检查全局禁止路径，命中则拦截（最高优先级）
    if _match_path(path, GLOBAL_CONFIG["global_denied_paths"], profile_name):
        return False, f"全局禁止路径拦截：{path}"

    # 第二步：检查全局允许路径，命中则放行
    if _match_path(path, GLOBAL_CONFIG["global_allowed_paths"], profile_name):
        return True, f"全局允许路径放行：{path}"

    # 第三步：检查Profile禁止路径，命中则拦截
    if _match_path(path, path_constraints.get("denied_paths", []), profile_name):
        return False, f"Profile禁止路径拦截：{path}"

    # 第四步：检查Profile允许路径，命中则放行
    if _match_path(path, path_constraints.get("allowed_paths", []), profile_name):
        return True, f"Profile允许路径放行：{path}"

    # 默认拦截
    return False, f"未匹配任何允许路径规则，默认拦截：{path}"


def handle_pre_tool_call(**kwargs) -> Optional[Dict[str, Any]]:
    """
    pre_tool_call事件处理函数

    Args:
        **kwargs: 来自get_pre_tool_call_block_message的关键字参数
            tool_name: 要调用的工具名称
            args: 工具参数字典
            task_id, session_id, tool_call_id: 上下文标识符

    Returns:
        {"action": "block", "message": "..."} 拦截
        None 或 非block字典放行
    """
    try:
        tool_name = kwargs.get("tool_name", "")
        tool_args = kwargs.get("args", {})

        profile_name = _get_profile_name()

        # 只对文件系统相关工具进行检查
        fs_tools = ['read_file', 'write_file', 'search_files', 'patch', 'execute_code', 'terminal']
        if tool_name not in fs_tools:
            return None

        paths = _extract_paths_from_args(tool_name, tool_args)
        if not paths:
            return None

        blocked_paths = []
        allowed_paths = []

        for path in paths:
            allowed, reason = _check_path_allowed(profile_name, path)
            if allowed:
                allowed_paths.append((path, reason))
            else:
                blocked_paths.append((path, reason))

        if blocked_paths:
            block_reason = "; ".join([f"{p}: {r}" for p, r in blocked_paths])

            if GLOBAL_CONFIG.get("dry_run", False):
                logger.warning(f"[Dry-Run: 放行] Profile: {profile_name} | Tool: {tool_name} | 本应拦截原因: {block_reason}")
                return {
                    "action": "skip",
                    "message": f"Dry-Run模式: 本应拦截但已放行 - {block_reason}"
                }

            logger.warning(f"[拦截] Profile: {profile_name} | Tool: {tool_name} | 原因: {block_reason}")
            return {
                "action": "block",
                "message": f"路径访问被约束系统拦截：{block_reason}"
            }

        allow_reason = "; ".join([f"{p}: {r}" for p, r in allowed_paths])
        logger.info(f"[放行] Profile: {profile_name} | Tool: {tool_name} | 原因: {allow_reason}")
        return None

    except Exception as e:
        logger.error(f"路径约束校验异常，已降级为拒绝: {e}")
        return {"action": "block", "message": f"[HR约束-路径] 校验异常: {e}"}


def register(context):
    """Plugin 注册入口 - 将本插件的约束钩子注册到 PluginManager"""
    context.register_hook("pre_tool_call", handle_pre_tool_call)
    logger.info(f"[hr-path-constraint] 路径约束插件已注册")


def _init():
    """初始化：确保目录存在并加载全局配置"""
    try:
        CONSTRAINTS_DIR.mkdir(parents=True, exist_ok=True)
    except OSError:
        pass
    try:
        PROFILES_DIR.mkdir(parents=True, exist_ok=True)
    except OSError:
        pass
    try:
        (CONSTRAINTS_DIR / "logs").mkdir(parents=True, exist_ok=True)
        LOG_FILE.touch(exist_ok=True)
    except OSError:
        pass
    _load_global_config()


# 模块加载时自动初始化
_init()
