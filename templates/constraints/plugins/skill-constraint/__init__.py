"""
Hermes人事经理 - Skill可见性集中约束Plugin
拦截pre_skill_load事件，实现主hermes层面的Skill权限控制

优先级规则：全局永久白名单 > Profile黑名单 > Profile白名单

函数签名匹配 Plugin API：
    def register(context):
        context.register_hook("pre_skill_load", handle_pre_skill_load)

    def handle_pre_skill_load(**kwargs) -> Optional[dict]:
        return {"action": "block", "message": "..."} or None
"""

import os
import json
import yaml
import logging
from pathlib import Path
from typing import Optional, Dict, Any, List

# Plugin元数据
__version__ = "1.0.0"
__author__ = "hermes-hr-manager"

# 全局配置
GLOBAL_CONFIG = {
    "enabled": True,
    "global_skill_whitelist": ["self-improving-agent"],
    "log_level": "info",
    "dry_run": False
}

# 约束文件存储路径
# 从插件路径定位 ~/.hermes/constraints 目录（兼容 Profile Gateway 环境）
_plugin_dir = Path(__file__).resolve().parent
try:
    _idx = _plugin_dir.parts.index(".hermes")
    CONSTRAINTS_DIR = Path(*_plugin_dir.parts[:_idx+1]) / "constraints"
except ValueError:
    CONSTRAINTS_DIR = Path("/home/ubuntu/.hermes/constraints")
PROFILES_DIR = CONSTRAINTS_DIR / "profiles"
LOG_FILE = CONSTRAINTS_DIR / "logs" / "skill-constraint.log"

# 热重载缓存
_CONFIG_CACHE = {
    "global_config": None,
    "global_config_mtime": 0,
    "profile_configs": {}
}
_HOT_RELOAD_ENABLED = True

# 日志配置
logging.basicConfig(
    level=logging.INFO,
    format='%(asctime)s | %(levelname)s | %(message)s',
    handlers=[
        logging.FileHandler(LOG_FILE),
        logging.StreamHandler()
    ]
)
logger = logging.getLogger(__name__)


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
                GLOBAL_CONFIG.update(config.get("skill_constraint", {}))
        _CONFIG_CACHE["global_config"] = GLOBAL_CONFIG.copy()
        _CONFIG_CACHE["global_config_mtime"] = current_mtime
    except Exception as e:
        logger.warning(f"加载全局配置失败，使用默认配置: {e}")



def _get_profile_name() -> str:
    """获取当前Profile名称，优先从环境变量读取"""
    try:
        from hermes_cli.profiles import get_active_profile_name
        return get_active_profile_name()
    except Exception:
        pass
    profile = os.environ.get("HERMES_PROFILE", "")
    if profile:
        return profile
    return "default"

def _load_profile_constraints(profile_name: str, force_reload: bool = False) -> Dict[str, Any]:
    """加载指定Profile的约束规则（支持热重载）"""
    profile_file = PROFILES_DIR / f"{profile_name}.json"
    if not profile_file.exists():
        return {
            "skill_constraints": {
                "enabled": False,
                "whitelist": [],
                "blacklist": []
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
            "skill_constraints": {
                "enabled": False,
                "whitelist": [],
                "blacklist": []
            }
        }


def _check_skill_allowed(profile_name: str, skill_name: str) -> tuple:
    """
    检查Skill是否允许被Profile使用

    Returns: (是否允许, 原因说明)
    """
    _load_global_config()
    profile_constraints = _load_profile_constraints(profile_name)

    if not GLOBAL_CONFIG["enabled"] or not profile_constraints["skill_constraints"]["enabled"]:
        return True, "约束系统未启用，全部放行"

    # 全局永久白名单 -> 直接放行
    if skill_name in GLOBAL_CONFIG["global_skill_whitelist"]:
        return True, f"全局永久白名单放行：{skill_name}"

    skill_constraints = profile_constraints["skill_constraints"]

    # Profile黑名单 -> 拦截
    if skill_name in skill_constraints.get("blacklist", []):
        return False, f"Profile黑名单拦截：{skill_name}"

    # Profile白名单
    if skill_name in skill_constraints.get("whitelist", []):
        return True, f"Profile白名单放行：{skill_name}"

    # 默认拦截
    return False, f"未匹配任何白名单规则，默认拦截：{skill_name}"


def handle_pre_skill_load(**kwargs) -> Optional[Dict[str, Any]]:
    """
    pre_skill_load事件处理函数

    Returns:
        {"action": "block", "message": "..."} 拦截
        None 放行
    """
    try:
        skill_name = kwargs.get("skill_name", "")
        context = kwargs.get("context", {})

        if not skill_name:
            return None

        profile_name = _get_profile_name()

        # 检查是否允许
        allowed, reason = _check_skill_allowed(profile_name, skill_name)

        if allowed:
            logger.info(f"[放行] Profile: {profile_name} | Skill: {skill_name} | 原因: {reason}")
            return None
        else:
            if GLOBAL_CONFIG.get("dry_run", False):
                logger.warning(f"[Dry-Run: 放行] Profile: {profile_name} | Skill: {skill_name} | 本应拦截原因: {reason}")
                return None

            logger.warning(f"[拦截] Profile: {profile_name} | Skill: {skill_name} | 原因: {reason}")
            return {
                "action": "block",
                "message": f"[HR约束-Skill] {reason}"
            }

    except Exception as e:
        logger.error(f"Skill约束校验异常，已降级拦截: {e}")
        return {
            "action": "block",
            "message": f"[HR约束-Skill] 约束系统异常，安全拦截"
        }
        return None


def register(context):
    context.register_hook("pre_skill_load", handle_pre_skill_load)
    logger.info("[hr-skill-constraint] Skill约束插件已注册")


# 初始化
CONSTRAINTS_DIR.mkdir(parents=True, exist_ok=True)
PROFILES_DIR.mkdir(parents=True, exist_ok=True)
(CONSTRAINTS_DIR / "logs").mkdir(parents=True, exist_ok=True)
LOG_FILE.touch(exist_ok=True)
_load_global_config()