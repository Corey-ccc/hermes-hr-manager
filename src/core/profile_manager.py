"""
Profile管理器 — 增强Profile详情展示（v4.4.0）

功能:
  - 展示Profile基本信息（名称、状态、安全级别、创建时间）
  - 展示全部9种约束类型的详细状态
  - 展示资源配额配置
  - 支持格式化文本输出和JSON输出
"""

import json
from datetime import datetime
from pathlib import Path
from typing import Any, Dict, List, Optional

CONSTRAINTS_DIR = Path.home() / ".hermes" / "constraints" / "profiles"
PLUGINS_DIR = Path.home() / ".hermes" / "plugins"
HOOKS_DIR = Path.home() / ".hermes" / "hooks"
PROFILES_CONFIG_DIR = Path.home() / ".hermes" / "profiles"

# 人类可读的约束类型名称和说明
CONSTRAINT_DESCRIPTIONS = {
    "skill": {
        "label": "Skill可见性",
        "icon": "🧩",
        "desc": "控制Agent可以加载的技能列表",
    },
    "path": {
        "label": "路径访问",
        "icon": "📂",
        "desc": "控制Agent可读取/写入的文件路径",
    },
    "plugin": {
        "label": "插件访问",
        "icon": "🔌",
        "desc": "控制Agent可调用的本地Plugin",
    },
    "tool": {
        "label": "工具访问",
        "icon": "🛠️",
        "desc": "控制Agent可调用的Hermes工具",
    },
    "hook": {
        "label": "Hook访问",
        "icon": "🪝",
        "desc": "控制Agent可注册/监听的事件Hook",
    },
    "script": {
        "label": "脚本执行",
        "icon": "📜",
        "desc": "控制Agent可执行的本地脚本",
    },
    "agents": {
        "label": "AGENTS.md",
        "icon": "📄",
        "desc": "控制Agent可加载的项目AGENTS.md",
    },
    "session": {
        "label": "会话历史",
        "icon": "💬",
        "desc": "控制Agent可访问的历史会话记录",
    },
    "memory": {
        "label": "持久记忆",
        "icon": "🧠",
        "desc": "控制Agent可读写的持久记忆存储",
    },
}


def get_profile_info(profile_name: str) -> Dict[str, Any]:
    """
    获取Profile的完整信息（约束+配额+运行时状态）

    Args:
        profile_name: Profile名称

    Returns:
        包含完整Profile信息的字典
    """
    from src.core.constraint_manager import get_profile_constraints_detail

    info = {
        "profile_name": profile_name,
        "exists": False,
        "basic": {},
        "constraints": {},
        "quota": {},
        "runtime": {},
    }

    # 1. 约束配置
    detail = get_profile_constraints_detail(profile_name)
    if not detail["exists"]:
        return info

    info["exists"] = True

    # 2. 基本信息
    info["basic"] = {
        "name": detail["profile_name"],
        "enabled": detail["enabled"],
        "security_level": detail["security_level"],
        "template_name": detail["template_name"],
    }

    # 3. 约束详情（9种）
    raw_constraints = detail["constraints"]
    info["constraints"] = {}
    for ctype, cdata in raw_constraints.items():
        desc = CONSTRAINT_DESCRIPTIONS.get(ctype, {"label": ctype, "icon": "📋", "desc": ""})
        info["constraints"][ctype] = {
            "enabled": cdata["enabled"],
            "whitelist_count": cdata["whitelist_count"],
            "blacklist_count": cdata["blacklist_count"],
            "whitelist": cdata["whitelist"],
            "blacklist": cdata["blacklist"],
            "label": desc["label"],
            "icon": desc["icon"],
            "description": desc["desc"],
        }

    # 4. 资源配额
    try:
        from src.core.quota_manager import get_profile_quota

        quota = get_profile_quota(profile_name)
        info["quota"] = {
            "api_calls_per_day": quota.get("api_calls_per_day", "unlimited"),
            "token_limit": quota.get("token_limit", "unlimited"),
            "max_concurrent_sessions": quota.get("max_concurrent_sessions", "unlimited"),
            "tools_per_session": quota.get("tools_per_session", "unlimited"),
        }
    except (ImportError, Exception):
        info["quota"] = {
            "api_calls_per_day": "unlimited",
            "token_limit": "unlimited",
            "max_concurrent_sessions": "unlimited",
            "tools_per_session": "unlimited",
        }

    # 5. 运行时状态（Plugin + Hook是否实际加载）
    profile_dir = PROFILES_CONFIG_DIR / profile_name
    info["runtime"] = {
        "config_exists": (profile_dir / "config.yaml").exists(),
        "has_home_dir": profile_dir.exists(),
        "constraints_file_exists": (CONSTRAINTS_DIR / f"{profile_name}.json").exists(),
    }

    return info


def display_profile_summary(profile_name: str, info: Optional[Dict[str, Any]] = None) -> str:
    """
    展示Profile摘要（一行总结）

    Args:
        profile_name: Profile名称
        info: 预获取的Profile信息（可选，为None时自动获取）

    Returns:
        格式化摘要字符串
    """
    if info is None:
        info = get_profile_info(profile_name)

    if not info["exists"]:
        return f"  ❌ {profile_name} — 约束配置不存在"

    basic = info["basic"]
    status_icon = "✅" if basic["enabled"] else "❌"
    total_wl = sum(c["whitelist_count"] for c in info["constraints"].values())
    total_bl = sum(c["blacklist_count"] for c in info["constraints"].values())
    active_types = [c["label"] for c in info["constraints"].values() if c["whitelist_count"] > 0 or c["blacklist_count"] > 0]

    summary = f"  {status_icon} {basic['name']}\n"
    summary += f"     安全级别: {basic['security_level']}\n"
    summary += f"     约束项: 白名单 {total_wl} 条 / 黑名单 {total_bl} 条\n"
    if active_types:
        summary += f"     生效类型: {', '.join(active_types)}"

    return summary


def display_profile_detail(profile_name: str, info: Optional[Dict[str, Any]] = None) -> str:
    """
    展示Profile完整详情（格式化输出）

    Args:
        profile_name: Profile名称
        info: 预获取的Profile信息（可选）

    Returns:
        格式化的完整详情字符串
    """
    if info is None:
        info = get_profile_info(profile_name)

    if not info["exists"]:
        return f"\n❌ Profile '{profile_name}' 的约束配置不存在\n   请先使用 `hermes-hr constraints apply` 为Profile应用约束模板"

    lines = []
    lines.append("")
    lines.append("=" * 74)
    lines.append(f"  📋 Profile 详情 — {profile_name}")
    lines.append("=" * 74)

    basic = info["basic"]
    status_icon = "✅ 已启用" if basic["enabled"] else "❌ 已禁用"
    lines.append(f"   状态:      {status_icon}")
    lines.append(f"   安全级别:  {basic['security_level']}")
    lines.append(f"   模板来源:  {basic['template_name']}")
    lines.append(f"   部署目录:  {PROFILES_CONFIG_DIR / profile_name}")
    lines.append("")

    # --- 约束状态摘要 ---
    lines.append("  ┌" + "─" * 72 + "┐")
    lines.append("  │ 📋 约束配置摘要                                                 │")
    lines.append("  └" + "─" * 72 + "┘")
    lines.append("")

    for ctype, cdata in info["constraints"].items():
        icon = cdata["icon"]
        label = cdata["label"]
        desc = cdata["description"]
        enabled_icon = "✅" if cdata["enabled"] else "❌"

        wl_count = cdata["whitelist_count"]
        bl_count = cdata["blacklist_count"]

        # 格式化约束主体行
        wl_str = f"白名单 {wl_count} 条" if wl_count > 0 else "白名单 空"
        bl_str = f"黑名单 {bl_count} 条" if bl_count > 0 else "黑名单 空"

        lines.append(f"  {icon} {enabled_icon} {label}  —  {desc}")
        lines.append(f"     ├─ {wl_str}")
        lines.append(f"     └─ {bl_str}")

        # 显示具体内容（超长省略）
        if cdata["whitelist_count"] > 0:
            wl_items = _format_item_list(cdata["whitelist"], prefix="+")
            for item in wl_items:
                lines.append(f"        {item}")
        if cdata["blacklist_count"] > 0:
            bl_items = _format_item_list(cdata["blacklist"], prefix="-")
            for item in bl_items:
                lines.append(f"        {item}")

        lines.append("")

    # --- 资源配额 ---
    lines.append("  ┌" + "─" * 72 + "┐")
    lines.append("  │ 💳 资源配额                                                     │")
    lines.append("  └" + "─" * 72 + "┘")
    lines.append("")

    quota_fields = [
        ("每日API调用上限", info["quota"]["api_calls_per_day"]),
        ("Token上限", info["quota"]["token_limit"]),
        ("最大并发会话", info["quota"]["max_concurrent_sessions"]),
        ("每会话工具调用", info["quota"]["tools_per_session"]),
    ]
    for field_name, field_value in quota_fields:
        val_str = f"{field_value:,}" if isinstance(field_value, int) else str(field_value)
        if val_str.lower() in ("unlimited", "无限制", "-1", "None"):
            val_str = "无限制"
        lines.append(f"    {field_name:<20}  {val_str}")
    lines.append("")

    # --- 运行时状态 ---
    lines.append("  ┌" + "─" * 72 + "┐")
    lines.append("  │ ⚡ 运行时状态                                                    │")
    lines.append("  └" + "─" * 72 + "┘")
    lines.append("")

    runtime = info["runtime"]
    lines.append(f"    config.yaml:      {'✅ 存在' if runtime['config_exists'] else '❌ 不存在'}")
    lines.append(f"    配置目录:          {'✅ 存在' if runtime['has_home_dir'] else '❌ 不存在'}")
    lines.append(f"    约束配置文件:      {'✅ 存在' if runtime['constraints_file_exists'] else '❌ 不存在'}")
    lines.append("")

    # --- 快速操作提示 ---
    lines.append("  ┌" + "─" * 72 + "┐")
    lines.append("  │ 🔧 快捷操作                                                     │")
    lines.append("  └" + "─" * 72 + "┘")
    lines.append("")
    lines.append(f"    hermes-hr constraints show {profile_name}             查看约束详情")
    lines.append(f"    hermes-hr constraints manage {profile_name}           交互式约束管理")
    lines.append(f"    hermes-hr quota show {profile_name}                  查看资源配额")
    lines.append(f"    hermes-hr config-batch-verify --profile {profile_name}  配置完整性校验")
    lines.append("")

    lines.append("=" * 74)

    return "\n".join(lines)


def _format_item_list(items: List[str], prefix: str = "+", max_preview: int = 5) -> List[str]:
    """
    格式化约束项列表（超长省略）

    Args:
        items: 约束项列表
        prefix: 行前缀符号
        max_preview: 最大预览条目数

    Returns:
        格式化后的行列表
    """
    result = []
    for i, item in enumerate(items):
        if i >= max_preview:
            remaining = len(items) - max_preview
            result.append(f"... 及其他 {remaining} 项")
            break
        # 超长项截断
        display = item if len(item) <= 80 else item[:77] + "..."
        result.append(f"{prefix} {display}")
    return result


def list_all_profiles(with_detail: bool = False) -> str:
    """
    列出所有Profile的详情

    Args:
        with_detail: 是否显示完整详情（默认只显示摘要）

    Returns:
        格式化的Profile列表
    """
    if not CONSTRAINTS_DIR.exists():
        return "  ℹ️  暂无Profile约束配置"

    config_files = sorted(CONSTRAINTS_DIR.glob("*.json"))
    if not config_files:
        return "  ℹ️  暂无Profile约束配置"

    output_parts = []
    output_parts.append("\n" + "=" * 74)
    output_parts.append(f"  📋 全部 Profile 列表  (共 {len(config_files)} 个)")
    output_parts.append("=" * 74)

    for cf in config_files:
        profile_name = cf.stem
        info = get_profile_info(profile_name)

        if with_detail:
            output_parts.append(display_profile_detail(profile_name, info))
        else:
            output_parts.append(display_profile_summary(profile_name, info))

    output_parts.append("=" * 74)
    return "\n".join(output_parts)