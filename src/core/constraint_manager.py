"""
Hermes人事经理 - 约束规则管理器
管理所有Profile的Skill约束和路径约束规则

约束文件存储位置：~/.hermes/constraints/profiles/{profile_name}.json
"""

import os
import json
import shutil
import yaml
from pathlib import Path
from datetime import datetime
from typing import Dict, List, Optional, Any, Tuple

# 约束文件存储路径
CONSTRAINTS_DIR = Path.home() / ".hermes" / "constraints"
PROFILES_DIR = CONSTRAINTS_DIR / "profiles"
from utils.template_resolver import resolve_templates_dir
TEMPLATES_DIR = resolve_templates_dir()
HR_MANAGER_DIR = Path(__file__).resolve().parent.parent.parent  # 项目根目录


def _ensure_dirs():
    """确保必要的目录存在"""
    CONSTRAINTS_DIR.mkdir(parents=True, exist_ok=True)
    PROFILES_DIR.mkdir(parents=True, exist_ok=True)
    (CONSTRAINTS_DIR / "logs").mkdir(parents=True, exist_ok=True)


def _load_template(template_name: str = "default") -> Dict[str, Any]:
    """加载约束模板"""
    template_file = TEMPLATES_DIR / "rules" / f"{template_name}-profile.json"
    if not template_file.exists():
        raise FileNotFoundError(f"约束模板不存在: {template_file}")
    
    with open(template_file, 'r') as f:
        return json.load(f)


def add_profile_constraints(profile_name: str, template: str = "default", 
                            custom_rules: Optional[Dict[str, Any]] = None) -> Dict[str, Any]:
    """
    为新建的Profile添加约束规则
    
    Args:
        profile_name: Profile名称
        template: 模板名称（default/admin/project）
        custom_rules: 自定义规则（可选，覆盖模板默认值）
    
    Returns:
        创建的约束规则字典
    """
    _ensure_dirs()
    
    # 检查约束文件是否已存在
    profile_file = PROFILES_DIR / f"{profile_name}.json"
    if profile_file.exists():
        raise ValueError(f"Profile {profile_name} 的约束规则已存在")
    
    # 加载模板
    constraints = _load_template(template)
    
    # 替换变量
    now = datetime.now().isoformat()
    constraints["profile_name"] = profile_name
    constraints["created_at"] = now
    constraints["updated_at"] = now
    constraints["template"] = template
    
    # 应用自定义规则（如果有）
    if custom_rules:
        if "skill_constraints" in custom_rules:
            constraints["skill_constraints"].update(custom_rules["skill_constraints"])
        if "path_constraints" in custom_rules:
            constraints["path_constraints"].update(custom_rules["path_constraints"])
    
    # 保存约束文件
    with open(profile_file, 'w') as f:
        json.dump(constraints, f, indent=2, ensure_ascii=False)
    
    return constraints


def get_profile_constraints(profile_name: str) -> Optional[Dict[str, Any]]:
    """
    获取指定Profile的约束规则
    
    Args:
        profile_name: Profile名称
    
    Returns:
        约束规则字典，如果不存在则返回None
    """
    profile_file = PROFILES_DIR / f"{profile_name}.json"
    if not profile_file.exists():
        return None
    
    with open(profile_file, 'r') as f:
        return json.load(f)


def update_profile_constraints(profile_name: str, new_rules: Dict[str, Any]) -> Dict[str, Any]:
    """
    更新指定Profile的约束规则
    
    Args:
        profile_name: Profile名称
        new_rules: 新的约束规则（支持部分更新）
    
    Returns:
        更新后的约束规则字典
    """
    _ensure_dirs()
    
    constraints = get_profile_constraints(profile_name)
    if constraints is None:
        raise ValueError(f"Profile {profile_name} 的约束规则不存在")
    
    # 部分更新 — 支持所有9种约束类型
    all_sections = [
        "skill_constraints", "path_constraints", "plugin_constraints",
        "tool_constraints", "hook_constraints", "script_constraints",
        "agents_constraints", "session_constraints", "memory_constraints",
    ]
    for section in all_sections:
        if section in new_rules:
            if section in constraints:
                constraints[section].update(new_rules[section])
            else:
                constraints[section] = new_rules[section]
    
    constraints["updated_at"] = datetime.now().isoformat()
    
    # 版本管理：保存更新前的快照
    _save_constraint_version_snapshot(profile_name, constraints)
    
    # 保存
    profile_file = PROFILES_DIR / f"{profile_name}.json"
    with open(profile_file, 'w') as f:
        json.dump(constraints, f, indent=2, ensure_ascii=False)
    
    return constraints


# ─── 约束版本管理 ──────────────────────────────────────────────

VERSIONS_DIR = CONSTRAINTS_DIR / "versions"


def _save_constraint_version_snapshot(profile_name: str, constraints: Dict[str, Any]):
    """保存约束规则版本快照（在每次更新前自动调用）"""
    VERSIONS_DIR.mkdir(parents=True, exist_ok=True)
    
    version_str = datetime.now().strftime("%Y%m%d_%H%M%S")
    version_file = VERSIONS_DIR / f"{profile_name}.{version_str}.json"
    
    # 添加版本元数据
    snapshot = {
        "_version": version_str,
        "_profile": profile_name,
        "_saved_at": datetime.now().isoformat(),
    }
    # 排除本身的版本元数据
    for k, v in constraints.items():
        if not k.startswith("_"):
            snapshot[k] = v
    
    with open(version_file, 'w') as f:
        json.dump(snapshot, f, indent=2, ensure_ascii=False)


def constraint_version_list(profile_name: str) -> List[Dict[str, Any]]:
    """
    列出指定Profile的约束版本历史

    Args:
        profile_name: Profile名称

    Returns:
        版本信息列表（按时间降序）
    """
    VERSIONS_DIR.mkdir(parents=True, exist_ok=True)
    versions = []
    prefix = f"{profile_name}."
    
    for f in sorted(VERSIONS_DIR.glob(f"{prefix}*.json"), reverse=True):
        try:
            data = json.loads(f.read_text())
            versions.append({
                "version": data.get("_version", f.stem.split(".")[-1]),
                "saved_at": data.get("_saved_at", "unknown"),
                "file": f.name,
            })
        except (json.JSONDecodeError, IOError):
            continue
    
    return versions


def constraint_version_rollback(profile_name: str, version: str = None) -> Dict[str, Any]:
    """
    回滚指定Profile的约束规则到历史版本

    Args:
        profile_name: Profile名称
        version: 版本号（None=回滚到上一个版本）

    Returns:
        回滚后的约束规则字典

    Raises:
        ValueError: 如果版本不存在或无历史版本
    """
    VERSIONS_DIR.mkdir(parents=True, exist_ok=True)
    prefix = f"{profile_name}."
    
    if version:
        # 找到指定版本的文件
        version_file = VERSIONS_DIR / f"{profile_name}.{version}.json"
        if not version_file.exists():
            # 尝试搜索
            candidates = list(VERSIONS_DIR.glob(f"{prefix}{version}*.json"))
            if not candidates:
                raise ValueError(f"版本 '{version}' 不存在")
            version_file = candidates[0]
    else:
        # 回滚到上一个版本（最新的快照）
        versions = sorted(VERSIONS_DIR.glob(f"{prefix}*.json"), reverse=True)
        if not versions:
            raise ValueError(f"Profile '{profile_name}' 没有历史版本")
        version_file = versions[0]
    
    # 加载历史版本数据
    snapshot = json.loads(version_file.read_text())
    
    # 构建回滚后的约束（保留当前的元数据，替换约束数据）
    current = get_profile_constraints(profile_name)
    if current is None:
        current = {}
    
    # 只替换非_开头的字段
    for k, v in snapshot.items():
        if not k.startswith("_"):
            current[k] = v
    
    current["updated_at"] = datetime.now().isoformat()
    current["rolled_back_from"] = snapshot.get("_version", "unknown")
    
    # 保存当前状态为快照（回滚前的状态）
    _save_constraint_version_snapshot(profile_name, current)
    
    # 写回
    profile_file = PROFILES_DIR / f"{profile_name}.json"
    with open(profile_file, 'w') as f:
        json.dump(current, f, indent=2, ensure_ascii=False)
    
    return current


def remove_profile_constraints(profile_name: str, backup: bool = True) -> bool:
    """
    删除指定Profile的约束规则（删除Profile时调用）
    
    Args:
        profile_name: Profile名称
        backup: 是否备份被删除的文件
    
    Returns:
        删除是否成功
    """
    profile_file = PROFILES_DIR / f"{profile_name}.json"
    if not profile_file.exists():
        return False
    
    # 备份
    if backup:
        backup_file = PROFILES_DIR / f"{profile_name}.json.backup.{int(datetime.now().timestamp())}"
        shutil.copy2(profile_file, backup_file)
    
    # 删除
    profile_file.unlink()
    return True


def list_all_profiles_with_constraints() -> List[str]:
    """
    列出所有有约束规则的Profile名称
    
    Returns:
        Profile名称列表
    """
    _ensure_dirs()
    
    profiles = []
    for f in PROFILES_DIR.glob("*.json"):
        if not f.name.endswith(".backup"):
            profiles.append(f.stem)
    
    return sorted(profiles)


def apply_template_to_profile(profile_name: str, template_name: str, 
                              preserve_custom: bool = True) -> Dict[str, Any]:
    """
    为Profile应用新的约束模板
    
    Args:
        profile_name: Profile名称
        template_name: 模板名称
        preserve_custom: 是否保留用户自定义的规则
    
    Returns:
        更新后的约束规则字典
    """
    # 保存现有规则
    old_constraints = get_profile_constraints(profile_name) or {}
    old_skill = old_constraints.get("skill_constraints", {}) if preserve_custom else {}
    old_path = old_constraints.get("path_constraints", {}) if preserve_custom else {}
    
    # 加载新模板
    new_template = _load_template(template_name)
    
    # 合并规则
    if preserve_custom:
        # 模板默认值 + 用户自定义（用户自定义优先）
        if old_skill.get("whitelist"):
            new_template["skill_constraints"]["whitelist"] = list(
                set(new_template["skill_constraints"]["whitelist"] + old_skill["whitelist"])
            )
        if old_skill.get("blacklist"):
            new_template["skill_constraints"]["blacklist"] = list(
                set(new_template["skill_constraints"]["blacklist"] + old_skill["blacklist"])
            )
        if old_path.get("allowed_paths"):
            new_template["path_constraints"]["allowed_paths"] = list(
                set(new_template["path_constraints"]["allowed_paths"] + old_path["allowed_paths"])
            )
        if old_path.get("denied_paths"):
            new_template["path_constraints"]["denied_paths"] = list(
                set(new_template["path_constraints"]["denied_paths"] + old_path["denied_paths"])
            )
    
    # 更新
    return update_profile_constraints(profile_name, {
        "skill_constraints": new_template["skill_constraints"],
        "path_constraints": new_template["path_constraints"],
        "template": template_name
    })


def add_skill_to_whitelist(profile_name: str, skill_name: str) -> bool:
    """
    将Skill添加到Profile的白名单
    
    Args:
        profile_name: Profile名称
        skill_name: Skill名称
    
    Returns:
        是否成功添加（如果已存在则返回False）
    """
    constraints = get_profile_constraints(profile_name)
    if constraints is None:
        raise ValueError(f"Profile {profile_name} 的约束规则不存在")
    
    whitelist = constraints["skill_constraints"].get("whitelist", [])
    if skill_name in whitelist:
        return False
    
    whitelist.append(skill_name)
    constraints["skill_constraints"]["whitelist"] = whitelist
    
    update_profile_constraints(profile_name, {"skill_constraints": constraints["skill_constraints"]})
    return True


def remove_skill_from_whitelist(profile_name: str, skill_name: str) -> bool:
    """
    将Skill从Profile的白名单中移除
    
    Args:
        profile_name: Profile名称
        skill_name: Skill名称
    
    Returns:
        是否成功移除（如果不存在则返回False）
    """
    constraints = get_profile_constraints(profile_name)
    if constraints is None:
        raise ValueError(f"Profile {profile_name} 的约束规则不存在")
    
    whitelist = constraints["skill_constraints"].get("whitelist", [])
    if skill_name not in whitelist:
        return False
    
    whitelist.remove(skill_name)
    constraints["skill_constraints"]["whitelist"] = whitelist
    
    update_profile_constraints(profile_name, {"skill_constraints": constraints["skill_constraints"]})
    return True


def add_path_to_allowed(profile_name: str, path_pattern: str) -> bool:
    """
    将路径模式添加到Profile的允许路径列表
    
    Args:
        profile_name: Profile名称
        path_pattern: 路径模式（支持通配符 * ?）
    
    Returns:
        是否成功添加（如果已存在则返回False）
    """
    constraints = get_profile_constraints(profile_name)
    if constraints is None:
        raise ValueError(f"Profile {profile_name} 的约束规则不存在")
    
    allowed_paths = constraints["path_constraints"].get("allowed_paths", [])
    if path_pattern in allowed_paths:
        return False
    
    allowed_paths.append(path_pattern)
    constraints["path_constraints"]["allowed_paths"] = allowed_paths
    
    update_profile_constraints(profile_name, {"path_constraints": constraints["path_constraints"]})
    return True


def add_path_to_denied(profile_name: str, path_pattern: str) -> bool:
    """
    将路径模式添加到Profile的禁止路径列表

    Args:
        profile_name: Profile名称
        path_pattern: 路径模式（支持通配符 * ?）

    Returns:
        是否成功添加（如果已存在则返回False）
    """
    constraints = get_profile_constraints(profile_name)
    if constraints is None:
        raise ValueError(f"Profile {profile_name} 的约束规则不存在")

    denied_paths = constraints["path_constraints"].get("denied_paths", [])
    if path_pattern in denied_paths:
        return False

    denied_paths.append(path_pattern)
    constraints["path_constraints"]["denied_paths"] = denied_paths

    update_profile_constraints(profile_name, {"path_constraints": constraints["path_constraints"]})
    return True


def add_constraint_item(profile_name: str, constraint_type: str, item: str, mode: str = "whitelist") -> bool:
    """
    通用约束项添加

    支持类型: skill, path, plugin, tool, hook, script, agents, session, memory
    支持模式: whitelist(白名单), blacklist(黑名单/allowed/denied)

    Args:
        profile_name: Profile名称
        constraint_type: 约束类型
        item: 要添加的项
        mode: 白名单/黑名单(whitelist/blacklist/allowed/denied)

    Returns:
        是否成功添加
    """
    constraints = get_profile_constraints(profile_name)
    if constraints is None:
        raise ValueError(f"Profile {profile_name} 的约束规则不存在")

    # 类型→配置路径映射
    type_map = {
        "skill": ("skill_constraints", "whitelist", "blacklist"),
        "path": ("path_constraints", "allowed_paths", "denied_paths"),
        "plugin": ("plugin_constraints", "whitelist", "blacklist"),
        "tool": ("tool_constraints", "allowed_tools", "denied_tools"),
        "hook": ("hook_constraints", "whitelist", "blacklist"),
        "script": ("script_constraints", "allowed_scripts", "denied_scripts"),
        "agents": ("agents_constraints", "blocked_keys", "blocked_keys"),
        "session": ("session_constraints", "allowed_profiles", "allowed_profiles"),
        "memory": ("memory_constraints", "allowed_profiles", "allowed_profiles"),
    }

    if constraint_type not in type_map:
        raise ValueError(f"不支持的约束类型: {constraint_type}。支持的: {', '.join(type_map.keys())}")

    section, whitelist_key, blacklist_key = type_map[constraint_type]

    # 确定目标列表
    if mode in ("whitelist", "allowed"):
        target_key = whitelist_key
    elif mode in ("blacklist", "denied"):
        target_key = blacklist_key
    else:
        raise ValueError(f"不支持的约束模式: {mode}。支持的: whitelist/blacklist/allowed/denied")

    # 确保section存在
    if section not in constraints:
        constraints[section] = {whitelist_key: [], blacklist_key: []}

    target_list = constraints[section].get(target_key, [])
    if item in target_list:
        return False

    target_list.append(item)
    constraints[section][target_key] = target_list

    update_profile_constraints(profile_name, {section: constraints[section]})
    return True


def remove_constraint_item(profile_name: str, constraint_type: str, item: str, mode: str = "whitelist") -> bool:
    """
    通用约束项移除

    Args:
        profile_name: Profile名称
        constraint_type: 约束类型
        item: 要移除的项
        mode: 白名单/黑名单(whitelist/blacklist/allowed/denied)

    Returns:
        是否成功移除
    """
    constraints = get_profile_constraints(profile_name)
    if constraints is None:
        raise ValueError(f"Profile {profile_name} 的约束规则不存在")

    type_map = {
        "skill": ("skill_constraints", "whitelist", "blacklist"),
        "path": ("path_constraints", "allowed_paths", "denied_paths"),
        "plugin": ("plugin_constraints", "whitelist", "blacklist"),
        "tool": ("tool_constraints", "allowed_tools", "denied_tools"),
        "hook": ("hook_constraints", "whitelist", "blacklist"),
        "script": ("script_constraints", "allowed_scripts", "denied_scripts"),
        "agents": ("agents_constraints", "blocked_keys", "blocked_keys"),
        "session": ("session_constraints", "allowed_profiles", "allowed_profiles"),
        "memory": ("memory_constraints", "allowed_profiles", "allowed_profiles"),
    }

    if constraint_type not in type_map:
        raise ValueError(f"不支持的约束类型: {constraint_type}")

    section, whitelist_key, blacklist_key = type_map[constraint_type]

    if mode in ("whitelist", "allowed"):
        target_key = whitelist_key
    elif mode in ("blacklist", "denied"):
        target_key = blacklist_key
    else:
        raise ValueError(f"不支持的约束模式: {mode}")

    if section not in constraints:
        return False

    target_list = constraints[section].get(target_key, [])
    if item not in target_list:
        return False

    target_list.remove(item)
    constraints[section][target_key] = target_list

    update_profile_constraints(profile_name, {section: constraints[section]})
    return True


def reset_profile_constraints(profile_name: str, constraint_type: str = None) -> bool:
    """
    重置Profile的约束规则到模板默认值

    Args:
        profile_name: Profile名称
        constraint_type: 约束类型（None表示全部重置）

    Returns:
        是否成功重置
    """
    constraints = get_profile_constraints(profile_name)
    if constraints is None:
        raise ValueError(f"Profile {profile_name} 的约束规则不存在")

    # 默认模板配置
    default_templates = {
        "skill_constraints": {"whitelist": [], "blacklist": []},
        "path_constraints": {
            "allowed_paths": ["/tmp/**", f"/home/*/.hermes/profiles/{profile_name}/**"],
            "denied_paths": ["/home/*/.hermes/**", "/etc/**", "/root/**"],
        },
        "plugin_constraints": {"whitelist": [], "blacklist": []},
        "tool_constraints": {"allowed_tools": [], "denied_tools": []},
        "hook_constraints": {"whitelist": [], "blacklist": []},
        "script_constraints": {"allowed_scripts": [], "denied_scripts": []},
        "agents_constraints": {"blocked_keys": [], "allow_custom_agents_md": false},
        "session_constraints": {"cross_profile_access": false, "allowed_profiles": []},
        "memory_constraints": {"cross_profile_access": false, "allowed_profiles": []},
    }

    if constraint_type:
        type_to_section = {
            "skill": "skill_constraints",
            "path": "path_constraints",
            "plugin": "plugin_constraints",
            "tool": "tool_constraints",
            "hook": "hook_constraints",
            "script": "script_constraints",
            "agents": "agents_constraints",
            "session": "session_constraints",
            "memory": "memory_constraints",
        }
        if constraint_type not in type_to_section:
            raise ValueError(f"不支持的约束类型: {constraint_type}")
        section = type_to_section[constraint_type]
        new_rules = {section: default_templates[section]}
    else:
        new_rules = default_templates

    update_profile_constraints(profile_name, new_rules)
    return True


def get_profile_constraints_detail(profile_name: str) -> Dict[str, Any]:
    """
    获取Profile的约束详情（含安全级别元数据）

    Args:
        profile_name: Profile名称

    Returns:
        约束详情字典
    """
    constraints = get_profile_constraints(profile_name)
    if constraints is None:
        return {"exists": False, "profile_name": profile_name}

    security_level = constraints.get("metadata", {}).get("security_level", "unknown")
    template_name = constraints.get("metadata", {}).get("template_name", "custom")

    # 统计各约束类型状态
    sections = ["skill_constraints", "path_constraints", "plugin_constraints",
                "tool_constraints", "hook_constraints", "script_constraints",
                "agents_constraints", "session_constraints", "memory_constraints"]

    constraint_status = {}
    for section in sections:
        data = constraints.get(section, {})
        display_name = section.replace("_constraints", "")
        whitelist = data.get("whitelist", data.get("allowed_paths",
                     data.get("allowed_tools", data.get("allowed_scripts",
                     data.get("allowed_profiles",
                     data.get("blocked_keys", []))))))
        blacklist = data.get("blacklist", data.get("denied_paths",
                     data.get("denied_tools", data.get("denied_scripts",
                     data.get("allowed_keys", [])))))
        constraint_status[display_name] = {
            "enabled": True,
            "whitelist_count": len(whitelist),
            "blacklist_count": len(blacklist),
            "whitelist": whitelist,
            "blacklist": blacklist,
        }

    # 加载匹配统计
    stats = get_constraint_stats(profile_name)
    for section in sections:
        display_name = section.replace("_constraints", "")
        if display_name in stats:
            constraint_status[display_name]["match_count"] = stats[display_name].get("match_count", 0)
            constraint_status[display_name]["blocked_count"] = stats[display_name].get("blocked_count", 0)
            constraint_status[display_name]["last_match_time"] = stats[display_name].get("last_match_time")
            constraint_status[display_name]["last_matched_item"] = stats[display_name].get("last_matched_item")
        else:
            constraint_status[display_name].setdefault("match_count", 0)
            constraint_status[display_name].setdefault("blocked_count", 0)
            constraint_status[display_name].setdefault("last_match_time", None)
            constraint_status[display_name].setdefault("last_matched_item", None)

    return {
        "exists": True,
        "profile_name": profile_name,
        "enabled": constraints.get("enabled", True),
        "security_level": security_level,
        "template_name": template_name,
        "constraints": constraint_status,
    }


def _match_path_pattern(actual_path: str, pattern: str) -> bool:
    """
    使用fnmatch匹配路径模式
    
    Args:
        actual_path: 实际路径
        pattern: 路径模式（支持 * ? 通配符）
    
    Returns:
        是否匹配
    """
    import fnmatch
    
    # 标准化路径分隔符
    actual_path = actual_path.replace('\\', '/')
    pattern = pattern.replace('\\', '/')
    
    # 处理相对路径和绝对路径
    # 如果模式是目录形式，匹配该目录下的所有内容
    if pattern.endswith('/'):
        pattern = pattern + '*'
    
    return fnmatch.fnmatch(actual_path, pattern) or fnmatch.fnmatch(actual_path, pattern + '/*')


# ─── 约束匹配次数统计 ──────────────────────────────────────────────

STATS_FILE = CONSTRAINTS_DIR / "stats.json"


def _load_stats() -> Dict[str, Any]:
    """加载约束匹配统计数据"""
    if STATS_FILE.exists():
        try:
            with open(STATS_FILE, 'r') as f:
                return json.load(f)
        except (json.JSONDecodeError, IOError):
            pass
    return {}


def _save_stats(stats: Dict[str, Any]):
    """保存约束匹配统计数据"""
    STATS_FILE.parent.mkdir(parents=True, exist_ok=True)
    with open(STATS_FILE, 'w') as f:
        json.dump(stats, f, indent=2, ensure_ascii=False)


def record_constraint_match(profile_name: str, constraint_type: str, item: str, allowed: bool):
    """
    记录一次约束匹配事件（供Plugin/Hook调用）

    Args:
        profile_name: Profile名称
        constraint_type: 约束类型（path/skill/plugin/tool/hook/script/agents/session/memory）
        item: 被检查的具体项（路径名/Skill名/工具名等）
        allowed: 是否通过
    """
    stats = _load_stats()
    now = datetime.now().isoformat()

    if profile_name not in stats:
        stats[profile_name] = {}

    if constraint_type not in stats[profile_name]:
        stats[profile_name][constraint_type] = {
            "match_count": 0,
            "blocked_count": 0,
            "last_match_time": None,
            "last_matched_item": None,
        }

    entry = stats[profile_name][constraint_type]
    entry["match_count"] = entry.get("match_count", 0) + 1
    entry["last_match_time"] = now
    entry["last_matched_item"] = item
    if not allowed:
        entry["blocked_count"] = entry.get("blocked_count", 0) + 1

    _save_stats(stats)


def get_constraint_stats(profile_name: str = None) -> Dict[str, Any]:
    """
    获取约束匹配统计数据

    Args:
        profile_name: 可选，指定Profile名称

    Returns:
        统计数据字典
    """
    stats = _load_stats()
    if profile_name:
        return stats.get(profile_name, {})
    return stats


def reset_constraint_stats(profile_name: str = None) -> bool:
    """
    重置约束匹配统计（调试用）

    Args:
        profile_name: 可选，指定Profile名称

    Returns:
        是否成功重置
    """
    stats = _load_stats()
    if profile_name:
        if profile_name in stats:
            del stats[profile_name]
    else:
        stats.clear()
    _save_stats(stats)
    return True


def check_path_access(profile_name: str, target_path: str) -> tuple[bool, str]:
    """
    检查Profile是否有权限访问指定路径
    
    检查规则：
    1. 先检查禁止路径列表 - 如果匹配则直接禁止
    2. 如果允许路径列表为空，默认允许所有（开放模式）
    3. 如果允许路径列表非空，必须匹配至少一个允许路径
    
    Args:
        profile_name: Profile名称
        target_path: 要访问的目标路径
    
    Returns:
        (是否允许, 原因说明)
    """
    constraints = get_profile_constraints(profile_name)
    if constraints is None:
        return (True, "Profile无约束规则，默认允许")
    
    # 检查约束是否启用
    if not constraints.get("enabled", True):
        return (True, "约束已禁用，默认允许")
    
    path_constraints = constraints.get("path_constraints", {})
    allowed_paths = path_constraints.get("allowed_paths", [])
    denied_paths = path_constraints.get("denied_paths", [])
    
    # 先检查禁止路径（黑名单优先）
    for pattern in denied_paths:
        if _match_path_pattern(target_path, pattern):
            return (False, f"路径匹配禁止模式: {pattern}")
    
    # 如果允许路径列表为空，默认允许所有（开放模式）
    if not allowed_paths:
        return (True, "允许路径列表为空，默认允许所有")
    
    # 检查允许路径
    for pattern in allowed_paths:
        if _match_path_pattern(target_path, pattern):
            return (True, f"路径匹配允许模式: {pattern}")
    
    # 没有匹配任何允许路径，禁止访问
    return (False, "路径不匹配任何允许模式")


def check_skill_access(profile_name: str, skill_name: str) -> tuple[bool, str]:
    """
    检查Profile是否有权限使用指定Skill
    
    检查规则：
    1. 先检查黑名单 - 如果在黑名单中则直接禁止
    2. 如果白名单为空，默认允许所有
    3. 如果白名单非空，必须在白名单中才允许
    
    Args:
        profile_name: Profile名称
        skill_name: Skill名称
    
    Returns:
        (是否允许, 原因说明)
    """
    constraints = get_profile_constraints(profile_name)
    if constraints is None:
        return (True, "Profile无约束规则，默认允许")
    
    # 检查约束是否启用
    if not constraints.get("enabled", True):
        return (True, "约束已禁用，默认允许")
    
    skill_constraints = constraints.get("skill_constraints", {})
    whitelist = skill_constraints.get("whitelist", [])
    blacklist = skill_constraints.get("blacklist", [])
    
    # 先检查黑名单
    if skill_name in blacklist:
        return (False, f"Skill '{skill_name}' 在黑名单中")
    
    # 如果白名单为空，默认允许所有
    if not whitelist:
        return (True, "白名单为空，默认允许所有Skill")
    
    # 检查白名单
    if skill_name in whitelist:
        return (True, f"Skill '{skill_name}' 在白名单中")
    
    # 不在白名单中，禁止使用
    return (False, f"Skill '{skill_name}' 不在白名单中")


def check_plugin_access(profile_name: str, plugin_name: str) -> tuple[bool, str]:
    """
    检查Profile是否有权限加载指定插件

    检查规则：
    1. 先检查黑名单 - 如果在黑名单中则直接禁止
    2. 如果白名单为空，默认允许所有
    3. 如果白名单非空，必须在白名单中才允许

    Args:
        profile_name: Profile名称
        plugin_name: 插件名称

    Returns:
        (是否允许, 原因说明)
    """
    constraints = get_profile_constraints(profile_name)
    if constraints is None:
        return (True, "Profile无约束规则，默认允许")

    # 检查约束是否启用
    if not constraints.get("enabled", True):
        return (True, "约束已禁用，默认允许")

    plugin_constraints = constraints.get("plugin_constraints", {})
    whitelist = plugin_constraints.get("whitelist", [])
    blacklist = plugin_constraints.get("blacklist", [])

    # 先检查黑名单
    if plugin_name in blacklist:
        return (False, f"Plugin '{plugin_name}' 在黑名单中")

    # 如果白名单为空，默认允许所有
    if not whitelist:
        return (True, "白名单为空，默认允许所有插件")

    # 检查白名单
    if plugin_name in whitelist:
        return (True, f"Plugin '{plugin_name}' 在白名单中")

    # 不在白名单中，禁止加载
    return (False, f"Plugin '{plugin_name}' 不在白名单中")


def check_hook_access(profile_name: str, hook_type: str) -> tuple[bool, str]:
    """
    检查Profile是否有权限注册指定类型的Hook

    检查规则：
    1. 先检查黑名单 - 如果在黑名单中则直接禁止
    2. 如果白名单为空，默认允许所有
    3. 如果白名单非空，必须在白名单中才允许

    Args:
        profile_name: Profile名称
        hook_type: Hook事件类型（如 pre_tool_call, post_tool_call, agent-start 等）

    Returns:
        (是否允许, 原因说明)
    """
    constraints = get_profile_constraints(profile_name)
    if constraints is None:
        return (True, "Profile无约束规则，默认允许")

    # 检查约束是否启用
    if not constraints.get("enabled", True):
        return (True, "约束已禁用，默认允许")

    hook_constraints = constraints.get("hook_constraints", {})
    whitelist = hook_constraints.get("whitelist", [])
    blacklist = hook_constraints.get("blacklist", [])

    # 先检查黑名单
    if hook_type in blacklist:
        return (False, f"Hook类型 '{hook_type}' 在黑名单中")

    # 如果白名单为空，默认允许所有
    if not whitelist:
        return (True, "白名单为空，默认允许所有Hook类型")

    # 检查白名单
    if hook_type in whitelist:
        return (True, f"Hook类型 '{hook_type}' 在白名单中")

    # 不在白名单中，禁止注册
    return (False, f"Hook类型 '{hook_type}' 不在白名单中")


def disable_profile_constraints(profile_name: str) -> bool:
    """
    临时禁用Profile的所有约束（调试用）
    
    Args:
        profile_name: Profile名称
    
    Returns:
        是否成功禁用
    """
    constraints = get_profile_constraints(profile_name)
    if constraints is None:
        raise ValueError(f"Profile {profile_name} 的约束规则不存在")
    
    return update_profile_constraints(profile_name, {
        "skill_constraints": {"enabled": False},
        "path_constraints": {"enabled": False}
    })


def enable_profile_constraints(profile_name: str) -> bool:
    """
    启用Profile的所有约束
    
    Args:
        profile_name: Profile名称
    
    Returns:
        是否成功启用
    """
    constraints = get_profile_constraints(profile_name)
    if constraints is None:
        raise ValueError(f"Profile {profile_name} 的约束规则不存在")
    
    return update_profile_constraints(profile_name, {
        "skill_constraints": {"enabled": True},
        "path_constraints": {"enabled": True}
    })


def get_constraints_summary() -> Dict[str, Any]:
    """
    获取约束系统总体概览
    
    Returns:
        包含统计信息的字典
    """
    _ensure_dirs()
    
    profiles = list_all_profiles_with_constraints()
    
    enabled_count = 0
    disabled_count = 0
    
    for profile_name in profiles:
        constraints = get_profile_constraints(profile_name)
        if constraints:
            skill_enabled = constraints.get("skill_constraints", {}).get("enabled", True)
            path_enabled = constraints.get("path_constraints", {}).get("enabled", True)
            if skill_enabled and path_enabled:
                enabled_count += 1
            else:
                disabled_count += 1
    
    return {
        "total_profiles": len(profiles),
        "enabled_profiles": enabled_count,
        "disabled_profiles": disabled_count,
        "constraints_dir": str(CONSTRAINTS_DIR),
        "profiles_dir": str(PROFILES_DIR),
        "profiles": profiles
    }


def get_audit_logs(profile_name: str = None, limit: int = 100) -> List[Dict[str, Any]]:
    """
    获取审计日志
    
    Args:
        profile_name: Profile名称（可选，None表示获取所有）
        limit: 返回条数限制
    
    Returns:
        审计日志列表
    """
    logs_dir = CONSTRAINTS_DIR / "logs"
    logs_dir.mkdir(parents=True, exist_ok=True)
    
    all_logs = []
    
    # 读取Skill约束日志
    skill_log_file = logs_dir / "skill-constraint.log"
    if skill_log_file.exists():
        try:
            with open(skill_log_file, 'r') as f:
                for line in f:
                    line = line.strip()
                    if not line:
                        continue
                    # 解析日志格式: 时间 | 级别 | 消息
                    parts = line.split(' | ', 2)
                    if len(parts) >= 3:
                        log_type = "skill_constraint"
                        if "[放行]" in parts[2]:
                            action = "allow"
                        elif "[拦截]" in parts[2]:
                            action = "block"
                        elif "异常" in parts[2]:
                            action = "error"
                        else:
                            action = "other"
                        
                        all_logs.append({
                            "timestamp": parts[0],
                            "level": parts[1],
                            "type": log_type,
                            "action": action,
                            "message": parts[2],
                            "raw": line
                        })
        except Exception as e:
            pass
    
    # 读取路径约束日志
    path_log_file = logs_dir / "path-constraint.log"
    if path_log_file.exists():
        try:
            with open(path_log_file, 'r') as f:
                for line in f:
                    line = line.strip()
                    if not line:
                        continue
                    # 解析日志格式: 时间 | 级别 | 消息
                    parts = line.split(' | ', 2)
                    if len(parts) >= 3:
                        log_type = "path_constraint"
                        if "[放行]" in parts[2]:
                            action = "allow"
                        elif "[拦截]" in parts[2]:
                            action = "block"
                        elif "异常" in parts[2]:
                            action = "error"
                        else:
                            action = "other"
                        
                        all_logs.append({
                            "timestamp": parts[0],
                            "level": parts[1],
                            "type": log_type,
                            "action": action,
                            "message": parts[2],
                            "raw": line
                        })
        except Exception as e:
            pass
    
    # 按时间排序（最新的在前）
    all_logs.sort(key=lambda x: x.get("timestamp", ""), reverse=True)
    
    # 按Profile过滤（如果指定）
    if profile_name:
        filtered = []
        for log in all_logs:
            if f"Profile: {profile_name}" in log.get("message", ""):
                filtered.append(log)
        all_logs = filtered
    
    return all_logs[:limit]


def get_audit_statistics(profile_name: str = None) -> Dict[str, Any]:
    """
    获取审计统计信息
    
    Args:
        profile_name: Profile名称（可选，None表示统计所有）
    
    Returns:
        统计信息字典
    """
    logs = get_audit_logs(profile_name=profile_name, limit=10000)
    
    total_count = len(logs)
    allow_count = sum(1 for log in logs if log.get("action") == "allow")
    block_count = sum(1 for log in logs if log.get("action") == "block")
    error_count = sum(1 for log in logs if log.get("action") == "error")
    
    skill_count = sum(1 for log in logs if log.get("type") == "skill_constraint")
    path_count = sum(1 for log in logs if log.get("type") == "path_constraint")
    
    return {
        "total_count": total_count,
        "allow_count": allow_count,
        "block_count": block_count,
        "error_count": error_count,
        "skill_constraint_count": skill_count,
        "path_constraint_count": path_count,
        "block_rate": round(block_count / total_count * 100, 2) if total_count > 0 else 0
    }


def clear_audit_logs(profile_name: str = None) -> bool:
    """
    清空审计日志

    Args:
        profile_name: Profile名称（可选，None表示清空所有）

    Returns:
        是否清空成功
    """
    logs_dir = CONSTRAINTS_DIR / "logs"
    if not logs_dir.exists():
        return True

    for log_file in logs_dir.glob("*.log"):
        with open(log_file, 'w') as f:
            f.truncate(0)

    return True


def export_audit_logs(profile_name: str = None, output_format: str = "json", output_path: Optional[str] = None) -> str:
    """
    导出审计日志到JSON或CSV文件（v4.4.0）

    Args:
        profile_name: Profile名称（可选，None表示导出所有）
        output_format: 导出格式，json 或 csv
        output_path: 输出文件路径（可选，None则自动生成）

    Returns:
        导出文件的路径
    """
    from datetime import datetime

    logs = get_audit_logs(profile_name=profile_name, limit=100000)
    if not logs:
        print("  ℹ️  无审计日志可导出")
        return ""

    # 自动生成输出路径
    if not output_path:
        logs_dir = CONSTRAINTS_DIR / "exports"
        logs_dir.mkdir(parents=True, exist_ok=True)
        timestamp = datetime.now().strftime("%Y%m%d_%H%M%S")
        suffix = profile_name if profile_name else "all"
        output_path = str(logs_dir / f"audit_export_{suffix}_{timestamp}.{output_format}")

    if output_format == "json":
        with open(output_path, 'w', encoding='utf-8') as f:
            json.dump({
                "export_time": datetime.now().isoformat(),
                "profile_name": profile_name or "all",
                "total_count": len(logs),
                "logs": logs,
            }, f, ensure_ascii=False, indent=2)
        print(f"  ✅ 已导出 {len(logs)} 条审计日志到 JSON: {output_path}")

    elif output_format == "csv":
        import csv
        with open(output_path, 'w', newline='', encoding='utf-8') as f:
            fieldnames = ["timestamp", "level", "type", "action", "message"]
            writer = csv.DictWriter(f, fieldnames=fieldnames, extrasaction='ignore')
            writer.writeheader()
            for log in logs:
                writer.writerow(log)
        print(f"  ✅ 已导出 {len(logs)} 条审计日志到 CSV: {output_path}")

    else:
        raise ValueError(f"不支持的导出格式: {output_format}，支持: json, csv")

    return output_path


def archive_audit_logs(days_old: int = 30, profile_name: str = None) -> Dict[str, Any]:
    """
    归档旧的审计日志文件（v4.4.0）

    备份旧的 .log 文件到 archive/ 目录，并添加时间戳后缀。

    Args:
        days_old: 归档多少天前的日志（默认30天）
        profile_name: Profile名称（可选）

    Returns:
        归档结果统计
    """
    import shutil
    from datetime import datetime, timedelta

    logs_dir = CONSTRAINTS_DIR / "logs"
    archive_dir = logs_dir / "archive"
    archive_dir.mkdir(parents=True, exist_ok=True)

    cutoff = datetime.now() - timedelta(days=days_old)
    archived_count = 0
    total_size = 0

    for log_file in logs_dir.glob("*.log"):
        # 跳过已在archive中的文件
        if log_file.stat().st_size == 0:
            continue

        # 按文件修改时间归档
        mtime = datetime.fromtimestamp(log_file.stat().st_mtime)
        if mtime < cutoff:
            # 生成归档文件名
            date_str = mtime.strftime("%Y%m%d")
            archive_name = f"{log_file.stem}_{date_str}.log.gz"
            archive_path = archive_dir / archive_name

            # gzip压缩归档
            import gzip
            with open(log_file, 'rb') as f_in:
                with gzip.open(archive_path, 'wb') as f_out:
                    f_out.write(f_in.read())

            archived_size = log_file.stat().st_size
            total_size += archived_size

            # 清空原文件
            with open(log_file, 'w') as f:
                f.truncate(0)

            archived_count += 1
            print(f"  📦 已归档: {log_file.name} → {archive_name} ({archived_size} bytes)")

    result = {
        "archived_count": archived_count,
        "total_size": total_size,
        "archive_dir": str(archive_dir),
    }

    if archived_count == 0:
        print(f"  ℹ️  无需要归档的日志（{days_old}天前）")
    else:
        print(f"  ✅ 已归档 {archived_count} 个日志文件 ({total_size} bytes)")

    return result


# ============================================
# R4.3 配置继承约束系统
# ============================================

# Profile配置模板存储路径
PROFILE_TEMPLATES_DIR = HR_MANAGER_DIR / "templates" / "profiles"
PROFILE_CONFIG_HASHES_DIR = CONSTRAINTS_DIR / "config_hashes"

# 禁止覆盖的配置项
PROTECTED_CONFIGS = [
    "cache_dir",
    "terminal.cwd",
    "plugins.enabled",
    "skills.include_paths",
    "skills.exclude_paths"
]


def _ensure_profile_config_dirs():
    """确保Profile配置相关目录存在"""
    PROFILE_CONFIG_HASHES_DIR.mkdir(parents=True, exist_ok=True)


def _get_nested_value(config: dict, key_path: str) -> Any:
    """获取嵌套配置值"""
    keys = key_path.split('.')
    value = config
    for key in keys:
        if isinstance(value, dict) and key in value:
            value = value[key]
        else:
            return None
    return value


def _calculate_config_hash(config: dict) -> str:
    """计算配置的MD5哈希值"""
    import hashlib
    config_json = json.dumps(config, sort_keys=True, ensure_ascii=False)
    return hashlib.md5(config_json.encode('utf-8')).hexdigest()


def list_profile_config_templates() -> List[str]:
    """
    列出所有可用的Profile配置模板
    
    Returns:
        模板名称列表
    """
    if not PROFILE_TEMPLATES_DIR.exists():
        return []
    
    templates = []
    for f in PROFILE_TEMPLATES_DIR.iterdir():
        if f.suffix in ['.yaml', '.yml', '.json']:
            templates.append(f.stem)
    return sorted(templates)


def load_profile_config_template(template_name: str = "standard") -> Optional[dict]:
    """
    加载Profile配置模板
    
    Args:
        template_name: 模板名称
    
    Returns:
        模板配置字典，不存在则返回None
    """
    template_file = PROFILE_TEMPLATES_DIR / f"{template_name}.yaml"
    if not template_file.exists():
        template_file = PROFILE_TEMPLATES_DIR / f"{template_name}.json"
    
    if not template_file.exists():
        return None
    
    try:
        with open(template_file, 'r') as f:
            if template_file.suffix == '.json':
                return json.load(f)
            else:
                return yaml.safe_load(f)
    except Exception as e:
        logger.error(f"加载Profile配置模板失败: {e}")
        return None


def apply_profile_config_template(profile_name: str, template_name: str = "standard",
                                  variables: dict = None) -> Tuple[bool, str, dict]:
    """
    为Profile应用配置模板
    
    Args:
        profile_name: Profile名称
        template_name: 模板名称
        variables: 变量替换字典
    
    Returns:
        (是否成功, 消息, 生成的配置)
    """
    _ensure_profile_config_dirs()
    
    # 加载模板
    template = load_profile_config_template(template_name)
    if not template:
        return False, f"模板 '{template_name}' 不存在", {}
    
    # 默认变量
    default_vars = {
        "profile_name": profile_name,
        "timestamp": datetime.now().isoformat()
    }
    if variables:
        default_vars.update(variables)
    
    # 替换模板中的变量
    config_json = json.dumps(template.get("config", {}), ensure_ascii=False)
    for key, value in default_vars.items():
        config_json = config_json.replace(f"{{{key}}}", value)
    config = json.loads(config_json)
    
    # 计算配置哈希并保存
    config_hash = _calculate_config_hash(config)
    hash_file = PROFILE_CONFIG_HASHES_DIR / f"{profile_name}.json"
    with open(hash_file, 'w') as f:
        json.dump({
            "profile_name": profile_name,
            "template_name": template_name,
            "applied_at": datetime.now().isoformat(),
            "config_hash": config_hash,
            "protected_configs": PROTECTED_CONFIGS
        }, f, indent=2, ensure_ascii=False)
    
    return True, f"成功应用模板 '{template_name}'", config


def verify_profile_config_integrity(profile_name: str, current_config: dict) -> Tuple[bool, List[str]]:
    """
    校验Profile配置完整性
    
    Args:
        profile_name: Profile名称
        current_config: 当前配置字典
    
    Returns:
        (是否完整, 篡改的配置项列表)
    """
    _ensure_profile_config_dirs()
    
    hash_file = PROFILE_CONFIG_HASHES_DIR / f"{profile_name}.json"
    if not hash_file.exists():
        return False, ["未找到配置哈希记录，无法校验"]
    
    try:
        with open(hash_file, 'r') as f:
            hash_record = json.load(f)
    except Exception as e:
        return False, [f"读取哈希记录失败: {e}"]
    
    # 检查禁止覆盖的配置项是否被修改
    tampered_items = []
    protected_configs = hash_record.get("protected_configs", PROTECTED_CONFIGS)
    
    # 重新应用模板并计算期望的配置
    template_name = hash_record.get("template_name", "standard")
    template = load_profile_config_template(template_name)
    
    if template:
        variables = {"profile_name": profile_name, "timestamp": hash_record.get("applied_at", "")}
        config_json = json.dumps(template.get("config", {}), ensure_ascii=False)
        for key, value in variables.items():
            config_json = config_json.replace(f"{{{key}}}", value)
        expected_config = json.loads(config_json)
        
        # 检查每个受保护的配置项
        for protected_key in protected_configs:
            expected_value = _get_nested_value(expected_config, protected_key)
            actual_value = _get_nested_value(current_config, protected_key)
            
            if expected_value != actual_value:
                tampered_items.append(f"{protected_key}: 期望值={expected_value}, 实际值={actual_value}")
    else:
        tampered_items.append("无法加载模板进行校验")
    
    return len(tampered_items) == 0, tampered_items


def get_protected_configs() -> List[str]:
    """
    获取禁止覆盖的配置项列表
    
    Returns:
        禁止覆盖的配置项列表
    """
    return PROTECTED_CONFIGS.copy()


def get_profile_config_hash_record(profile_name: str) -> Optional[dict]:
    """
    获取Profile的配置哈希记录
    
    Args:
        profile_name: Profile名称
    
    Returns:
        哈希记录字典，不存在则返回None
    """
    _ensure_profile_config_dirs()
    
    hash_file = PROFILE_CONFIG_HASHES_DIR / f"{profile_name}.json"
    if not hash_file.exists():
        return None
    
    try:
        with open(hash_file, 'r') as f:
            return json.load(f)
    except Exception:
        return None


def list_all_profiles_with_config_hashes() -> List[str]:
    """
    列出所有有配置哈希记录的Profile
    
    Returns:
        Profile名称列表
    """
    _ensure_profile_config_dirs()
    
    profiles = []
    for f in PROFILE_CONFIG_HASHES_DIR.iterdir():
        if f.suffix == '.json':
            profiles.append(f.stem)
    return sorted(profiles)


# ═══════════════════════════════════════════════════════════════════════════
# R4.3 配置继承约束系统 — 模板加载 + 纯净注入 + 禁止覆盖校验
# ═══════════════════════════════════════════════════════════════════════════

# 配置模板目录
PROFILE_TEMPLATES_DIR = Path.home() / ".hermes" / "profile_templates"


def _resolve_template_path(template_name: str) -> Path:
    """解析模板文件路径，支持.yaml和.yml后缀"""
    for ext in [".yaml", ".yml"]:
        p = PROFILE_TEMPLATES_DIR / f"{template_name}{ext}"
        if p.exists():
            return p
    raise FileNotFoundError(
        f"配置模板 '{template_name}' 不存在于 {PROFILE_TEMPLATES_DIR}"
    )


def get_profile_template(
    template_name: str = "standard",
    profile_name: str = "",
    app_id: str = "",
    app_secret: str = "",
    timestamp: str = "",
) -> dict:
    """
    加载配置模板并替换变量（R4.3.1）
    
    支持变量替换：{profile_name}, {app_id}, {app_secret}, {timestamp}
    
    Args:
        template_name: 模板名称 (minimal/standard/restricted)
        profile_name: Profile名称
        app_id: 飞书App ID
        app_secret: 飞书App Secret
        timestamp: 创建时间
    
    Returns:
        替换变量后的模板字典
    
    Raises:
        FileNotFoundError: 模板文件不存在
    """
    template_path = _resolve_template_path(template_name)
    
    from datetime import datetime
    timestamp = timestamp or datetime.now().strftime("%Y-%m-%d %H:%M:%S")
    
    # 读取模板文件
    with open(template_path, "r") as f:
        content = f.read()
    
    # 变量替换
    try:
        content = content.format(
            profile_name=profile_name,
            app_id=app_id or "{{app_id}}",
            app_secret=app_secret or "{{app_secret}}",
            timestamp=timestamp,
        )
    except KeyError as e:
        print(f"[constraint_manager] 模板变量替换失败（缺少变量 {e}），使用原始模板")
    
    return yaml.safe_load(content)


def inject_clean_config(
    profile_name: str,
    template_name: str = "standard",
    app_id: str = "",
    app_secret: str = "",
) -> bool:
    """
    从模板直接注入纯净配置，不继承主hermes配置（R4.3.3）
    
    创建Profile时调用此方法替代hermes-cli的默认配置继承逻辑。
    生成的config.yaml中所有protected_configs字段强制使用模板值。
    
    Args:
        profile_name: Profile名称
        template_name: 模板名称 (minimal/standard/restricted)
        app_id: 飞书App ID
        app_secret: 飞书App Secret
    
    Returns:
        是否成功注入
    """
    from datetime import datetime
    
    profile_dir = Path.home() / ".hermes" / "profiles" / profile_name
    
    if not profile_dir.exists():
        print(f"[constraint_manager] Profile目录不存在: {profile_dir}")
        return False
    
    try:
        # 加载模板
        template = get_profile_template(
            template_name=template_name,
            profile_name=profile_name,
            app_id=app_id,
            app_secret=app_secret,
            timestamp=datetime.now().strftime("%Y-%m-%d %H:%M:%S"),
        )
        
        # 从模板构建config.yaml（仅包含非meta字段）
        config = {}
        for key, value in template.items():
            if key in ("protected_configs",):
                continue  # protected_configs不写入最终配置
            config[key] = value
        
        # ─── FIX-9: 保留现有model/providers（防止auto_restore破坏推理配置） ───
        config_path = profile_dir / "config.yaml"
        if config_path.exists():
            try:
                import yaml
                with open(config_path, "r") as f:
                    existing = yaml.safe_load(f) or {}
                for preserve_key in ("model", "providers"):
                    if preserve_key in existing:
                        config[preserve_key] = existing[preserve_key]
                        print(f"[constraint_manager] ✅ 已保留 {preserve_key}（防止auto_restore丢失）")
            except Exception as e:
                print(f"[constraint_manager] ⚠️ 读取现有config.yaml失败: {e}")
        
        # 写入config.yaml
        with open(config_path, "w") as f:
            yaml.dump(config, f, default_flow_style=False, allow_unicode=True)
        
        # 计算并保存MD5
        from hashlib import md5 as _md5
        with open(config_path, "rb") as f:
            file_hash = _md5(f.read()).hexdigest()
        
        hash_file = PROFILE_CONFIG_HASHES_DIR / f"{profile_name}.json"
        with open(hash_file, "w") as f:
            json.dump({
                "hash": file_hash,
                "template": template_name,
                "profile_name": profile_name,
                "protected_configs": template.get("protected_configs", PROTECTED_CONFIGS),
                "app_id": app_id,
                "app_secret": app_secret,
                "created_at": datetime.now().isoformat(),
                "updated_at": datetime.now().isoformat(),
            }, f, indent=2, ensure_ascii=False)
        
        print(f"[constraint_manager] 纯净配置已注入: {profile_name} (template={template_name})")
        return True
    
    except Exception as e:
        print(f"[constraint_manager] 纯净配置注入失败: {profile_name}: {e}")
        return False


def verify_protected_configs(profile_name: str) -> List[str]:
    """
    检查Profile配置中是否有禁止覆盖的配置项被修改（R4.3.2）
    
    对比当前config.yaml的内容与首次创建时的MD5哈希记录。
    如果发现protected_configs中的字段被修改，则返回违规列表。
    
    Args:
        profile_name: Profile名称
    
    Returns:
        违规配置项列表（空列表表示全部合规）
    """
    violations = []
    profile_dir = Path.home() / ".hermes" / "profiles" / profile_name
    config_path = profile_dir / "config.yaml"
    
    if not config_path.exists():
        return ["[Profile config.yaml 不存在]"]
    
    # 获取哈希记录
    hash_record = get_profile_config_hash_record(profile_name)
    if hash_record is None:
        return ["[无哈希记录，无法校验]"]
    
    # 获取当前MD5
    from hashlib import md5 as _md5
    with open(config_path, "rb") as f:
        current_hash = _md5(f.read()).hexdigest()
    
    # 如果MD5匹配，说明配置未被修改
    if current_hash == hash_record.get("hash", ""):
        return []
    
    # MD5不匹配，逐项检查protected_configs
    protected_list = hash_record.get("protected_configs", PROTECTED_CONFIGS)
    
    # 重新加载config.yaml检查具体字段
    with open(config_path, "r") as f:
        current_config = yaml.safe_load(f) or {}
    
    # 获取模板中的原始值
    profile_name_in_config = hash_record.get("profile_name", profile_name)
    template_name = hash_record.get("template", "standard")
    
    violations = []
    for field in protected_list:
        # 支持点号分隔的嵌套字段（如 "terminal.cwd"）
        parts = field.split(".")
        current_value = current_config
        for part in parts:
            if isinstance(current_value, dict):
                current_value = current_value.get(part)
            else:
                current_value = None
                break
        
        # Protected_configs field存在且非空 → 违反规则
        if current_value is not None and current_value != "":
            violations.append(field)
    
    if violations:
        print(f"[constraint_manager] Profile '{profile_name}' 配置违规: {', '.join(violations)}")
    
    return violations


def verify_all_profiles_config_integrity() -> Dict[str, List[str]]:
    """扫描所有Profile并返回配置完整性校验结果（R4.3.4）

    Returns:
        {profile_name: [违规项列表]} — 空列表表示合规，空字典表示无Profile
    """
    profiles_dir = Path.home() / ".hermes" / "profiles"
    if not profiles_dir.exists():
        print("[constraint_manager] 未找到profiles目录")
        return {}

    results = {}
    for item in sorted(profiles_dir.iterdir()):
        if not item.is_dir():
            continue
        pname = item.name
        # 跳过隐藏目录
        if pname.startswith("."):
            continue

        # 使用verify_protected_configs进行检查
        violations = verify_protected_configs(pname)
        results[pname] = violations

        if violations:
            print(f"  ⚠️  {pname}: {len(violations)}项违规 — {', '.join(violations[:3])}...")
        else:
            print(f"  ✅ {pname}: 合规")

    return results


def auto_restore_config(profile_name: str) -> bool:
    """从模板自动恢复有违规的Profile配置（R4.3.4）

    读取哈希记录中的template_name，然后通过inject_clean_config重新注入。

    Args:
        profile_name: Profile名称

    Returns:
        是否恢复成功
    """
    from datetime import datetime

    violations = verify_protected_configs(profile_name)
    if not violations:
        print(f"[constraint_manager] {profile_name}: 无违规，无需恢复")
        return True

    if violations[0].startswith("["):
        print(f"[constraint_manager] {profile_name}: 无法恢复 — {violations[0]}")
        return False

    # 读取哈希记录获取模板名
    hash_record = get_profile_config_hash_record(profile_name)
    if hash_record is None:
        print(f"[constraint_manager] {profile_name}: 无哈希记录，无法确定模板")
        return False

    template_name = hash_record.get("template", "standard")

    # 获取profile路径
    profile_dir = Path.home() / ".hermes" / "profiles" / profile_name
    config_path = profile_dir / "config.yaml"

    # 备份当前配置
    import shutil
    backup_path = profile_dir / f"config.yaml.bak.{datetime.now().strftime('%Y%m%d_%H%M%S')}"
    if config_path.exists():
        shutil.copy2(config_path, backup_path)
        print(f"[constraint_manager] 已备份: {backup_path.name}")

    # 从模板恢复
    success = inject_clean_config(
        profile_name=profile_name,
        template_name=template_name,
        app_id=hash_record.get("app_id", ""),
        app_secret=hash_record.get("app_secret", ""),
    )

    if success:
        print(f"[constraint_manager] {profile_name}: 已从模板 '{template_name}' 恢复")
        return True
    else:
        print(f"[constraint_manager] {profile_name}: 恢复失败")
        return False


# 初始化目录
_ensure_dirs()
_ensure_profile_config_dirs()
