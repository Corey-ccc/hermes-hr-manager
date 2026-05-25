"""
Hermes人事经理 - 资源配额管理器 (QuotaManager)

管理所有Profile的资源配额和实际使用量统计。
支持4种配额类型：每日API调用数、每日Token数、并发会话数、每会话工具调用数。

配额文件存储位置：~/.hermes/constraints/quotas/{profile_name}.json
统计文件存储位置：~/.hermes/constraints/quotas/{profile_name}_stats.json
"""

import json
import time
from pathlib import Path
from datetime import datetime, date
from typing import Dict, List, Optional, Any, Tuple

# ========== 路径常量 ==========
CONSTRAINTS_DIR = Path.home() / ".hermes" / "constraints"
QUOTAS_DIR = CONSTRAINTS_DIR / "quotas"

# ========== 默认值 ==========
DEFAULT_QUOTA_CONFIG = {
    "max_api_calls_per_day": 0,        # 0 = 无限制
    "max_tokens_per_day": 0,           # 0 = 无限制
    "max_concurrent_sessions": 0,      # 0 = 无限制
    "max_tool_calls_per_session": 0,   # 0 = 无限制
}

QUOTA_TYPES = [
    "max_api_calls_per_day",
    "max_tokens_per_day",
    "max_concurrent_sessions",
    "max_tool_calls_per_session",
]

QUOTA_LABELS = {
    "max_api_calls_per_day": "每日API调用次数上限",
    "max_tokens_per_day": "每日Token消耗上限",
    "max_concurrent_sessions": "最大并发会话数",
    "max_tool_calls_per_session": "每会话最大工具调用数",
}


# ========== 目录初始化 ==========

def _ensure_dirs():
    """确保配额目录存在"""
    QUOTAS_DIR.mkdir(parents=True, exist_ok=True)
    (QUOTAS_DIR / "logs").mkdir(parents=True, exist_ok=True)


def _quota_file(profile_name: str) -> Path:
    """获取指定Profile的配额配置文件路径"""
    return QUOTAS_DIR / f"{profile_name}.json"


def _stats_file(profile_name: str) -> Path:
    """获取指定Profile的使用统计文件路径"""
    return QUOTAS_DIR / f"{profile_name}_stats.json"


# ========== 配额配置管理 ==========

def get_quota_config(profile_name: str) -> Dict[str, Any]:
    """
    获取指定Profile的配额配置
    
    Args:
        profile_name: Profile名称
    
    Returns:
        dict: 配额配置（含默认值）
    """
    qf = _quota_file(profile_name)
    if qf.exists():
        try:
            with open(qf, 'r') as f:
                config = json.load(f)
            # 补全缺失的配额类型
            for key in QUOTA_TYPES:
                if key not in config:
                    config[key] = 0
            return config
        except (json.JSONDecodeError, IOError):
            pass
    
    # 返回默认配置
    return dict(DEFAULT_QUOTA_CONFIG)


def set_quota(profile_name: str, quota_type: str, value: int) -> Dict[str, Any]:
    """
    设置指定Profile的配额值
    
    Args:
        profile_name: Profile名称
        quota_type: 配额类型（如 max_api_calls_per_day）
        value: 配额值（0 = 无限制，-1 = 完全禁止）
    
    Returns:
        dict: 更新后的完整配额配置
    
    Raises:
        ValueError: 如果 quota_type 无效
    """
    _ensure_dirs()
    
    if quota_type not in QUOTA_TYPES:
        raise ValueError(f"无效的配额类型: {quota_type}。有效类型: {', '.join(QUOTA_TYPES)}")
    
    if not isinstance(value, int) or value < -1:
        raise ValueError("配额值必须是整数且 >= -1（-1=完全禁止，0=无限制）")
    
    config = get_quota_config(profile_name)
    config[quota_type] = value
    config["updated_at"] = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
    
    with open(_quota_file(profile_name), 'w') as f:
        json.dump(config, f, indent=2, ensure_ascii=False)
    
    return config


def reset_to_default(profile_name: str) -> Dict[str, Any]:
    """
    重置指定Profile的配额为默认值（全部无限制）
    
    Args:
        profile_name: Profile名称
    
    Returns:
        dict: 重置后的配额配置
    """
    _ensure_dirs()
    config = dict(DEFAULT_QUOTA_CONFIG)
    config["profile_name"] = profile_name
    config["created_at"] = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
    config["updated_at"] = config["created_at"]
    
    with open(_quota_file(profile_name), 'w') as f:
        json.dump(config, f, indent=2, ensure_ascii=False)
    
    # 重置统计
    reset_stats(profile_name)
    
    return config


def set_all_quotas(profile_name: str, config: Dict[str, Any]) -> Dict[str, Any]:
    """
    批量设置所有配额
    
    Args:
        profile_name: Profile名称
        config: 完整配额配置字典
    
    Returns:
        dict: 保存后的配置
    """
    _ensure_dirs()
    
    result = dict(DEFAULT_QUOTA_CONFIG)
    for key in QUOTA_TYPES:
        if key in config and isinstance(config[key], int) and config[key] >= -1:
            result[key] = config[key]
    
    result["profile_name"] = profile_name
    result["updated_at"] = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
    
    with open(_quota_file(profile_name), 'w') as f:
        json.dump(result, f, indent=2, ensure_ascii=False)
    
    return result


# ========== 使用统计管理 ==========

def get_usage_stats(profile_name: str, date_str: Optional[str] = None) -> Dict[str, Any]:
    """
    获取指定Profile的使用统计
    
    Args:
        profile_name: Profile名称
        date_str: 日期字符串（格式: YYYY-MM-DD），默认今天
    
    Returns:
        dict: 使用统计数据
    """
    if date_str is None:
        date_str = date.today().strftime("%Y-%m-%d")
    
    sf = _stats_file(profile_name)
    if sf.exists():
        try:
            with open(sf, 'r') as f:
                all_stats = json.load(f)
            return all_stats.get(date_str, _empty_stats(date_str))
        except (json.JSONDecodeError, IOError):
            pass
    
    return _empty_stats(date_str)


def _empty_stats(date_str: str) -> Dict[str, Any]:
    """创建空的统计数据"""
    return {
        "date": date_str,
        "api_calls": 0,
        "tokens_used": 0,
        "active_sessions": 0,
        "tool_calls": 0,
    }


def record_api_call(profile_name: str, tokens: int = 0) -> None:
    """
    记录一次API调用
    
    Args:
        profile_name: Profile名称
        tokens: 本次调用消耗的token数
    """
    today_str = date.today().strftime("%Y-%m-%d")
    
    sf = _stats_file(profile_name)
    if sf.exists():
        try:
            with open(sf, 'r') as f:
                all_stats = json.load(f)
        except (json.JSONDecodeError, IOError):
            all_stats = {}
    else:
        all_stats = {}
    
    if today_str not in all_stats:
        all_stats[today_str] = _empty_stats(today_str)
    
    all_stats[today_str]["api_calls"] += 1
    all_stats[today_str]["tokens_used"] += tokens
    all_stats[today_str]["active_sessions"] = max(
        all_stats[today_str]["active_sessions"], 
        _count_active_sessions(profile_name)
    )
    
    with open(sf, 'w') as f:
        json.dump(all_stats, f, indent=2, ensure_ascii=False)


def record_tool_call(profile_name: str) -> None:
    """记录一次工具调用"""
    today_str = date.today().strftime("%Y-%m-%d")
    
    sf = _stats_file(profile_name)
    if sf.exists():
        try:
            with open(sf, 'r') as f:
                all_stats = json.load(f)
        except (json.JSONDecodeError, IOError):
            all_stats = {}
    else:
        all_stats = {}
    
    if today_str not in all_stats:
        all_stats[today_str] = _empty_stats(today_str)
    
    all_stats[today_str]["tool_calls"] += 1
    
    with open(sf, 'w') as f:
        json.dump(all_stats, f, indent=2, ensure_ascii=False)


def reset_stats(profile_name: str) -> None:
    """重置指定Profile的所有统计"""
    sf = _stats_file(profile_name)
    if sf.exists():
        sf.unlink()


def _count_active_sessions(profile_name: str) -> int:
    """估算当前活跃会话数（基于系统日志）"""
    try:
        sessions_dir = Path.home() / ".hermes" / "sessions"
        if sessions_dir.exists():
            count = 0
            now = time.time()
            for f in sessions_dir.iterdir():
                if f.suffix == ".json" and f.stat().st_mtime > now - 3600:  # 1小时内
                    session_name = f.stem
                    if profile_name in session_name or profile_name == "default":
                        count += 1
            return count
    except Exception:
        pass
    return 0


# ========== 配额检查 ==========

def check_execution_allowed(profile_name: str) -> Tuple[bool, str]:
    """
    检查指定Profile是否被允许执行（基于配额限制）
    
    Returns:
        (bool, str): (是否允许, 原因说明)
    """
    config = get_quota_config(profile_name)
    today_str = date.today().strftime("%Y-%m-%d")
    stats = get_usage_stats(profile_name, today_str)
    
    # 检查每日API调用数
    limit = config.get("max_api_calls_per_day", 0)
    if limit > 0 and stats["api_calls"] >= limit:
        return False, f"每日API调用配额已用完 ({stats['api_calls']}/{limit})"
    
    # 检查每日Token数
    limit = config.get("max_tokens_per_day", 0)
    if limit > 0 and stats["tokens_used"] >= limit:
        return False, f"每日Token配额已用完 ({stats['tokens_used']}/{limit})"
    
    # 检查并发会话数
    limit = config.get("max_concurrent_sessions", 0)
    if limit > 0:
        active = _count_active_sessions(profile_name)
        if active >= limit:
            return False, f"并发会话数已达上限 ({active}/{limit})"
    
    # 检查每会话工具调用数
    limit = config.get("max_tool_calls_per_session", 0)
    if limit > 0 and stats["tool_calls"] >= limit:
        return False, f"每会话工具调用数已达上限 ({stats['tool_calls']}/{limit})"
    
    return True, "配额检查通过"


# ========== CLI 接口 ==========

def format_quota_status(profile_name: str) -> str:
    """
    格式化显示指定Profile的配额状态
    
    Returns:
        str: 格式化后的多行状态文本
    """
    config = get_quota_config(profile_name)
    today_str = date.today().strftime("%Y-%m-%d")
    stats = get_usage_stats(profile_name, today_str)
    
    lines = [f"📊 Profile: {profile_name}", f"   日期: {today_str}", ""]
    
    for qt in QUOTA_TYPES:
        label = QUOTA_LABELS.get(qt, qt)
        limit = config.get(qt, 0)
        
        if qt == "max_api_calls_per_day":
            used = stats["api_calls"]
        elif qt == "max_tokens_per_day":
            used = stats["tokens_used"]
        elif qt == "max_concurrent_sessions":
            used = stats["active_sessions"]
        elif qt == "max_tool_calls_per_session":
            used = stats["tool_calls"]
        else:
            used = 0
        
        if limit == -1:
            status = "🔴 完全禁止"
            bar = f"{used} / 禁止"
        elif limit == 0:
            status = "🟢 无限制"
            bar = f"{used} / ∞"
        elif used >= limit:
            status = "🔴 已达上限"
            bar = f"{used} / {limit} (已满)"
        else:
            pct = used / limit * 100
            bar = f"{used} / {limit} ({pct:.1f}%)"
        
        lines.append(f"  {label}: {bar}")
    
    return "\n".join(lines)


def list_all_quotas() -> Dict[str, Dict[str, Any]]:
    """列出所有Profile的配额配置"""
    _ensure_dirs()
    result = {}
    
    for qf in QUOTAS_DIR.iterdir():
        if qf.suffix == ".json" and not qf.stem.endswith("_stats"):
            try:
                with open(qf, 'r') as f:
                    result[qf.stem] = json.load(f)
            except (json.JSONDecodeError, IOError):
                pass
    
    return result


# 模块加载时确保目录存在
_ensure_dirs()