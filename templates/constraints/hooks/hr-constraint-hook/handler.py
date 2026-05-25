"""
Hermes HR Manager 集中约束Hook处理器

在主hermes层面拦截所有Profile的工具调用，实现集中约束。

关键：函数签名必须是 def handle(event_type, context)，否则会被Gateway静默忽略。
"""

import json
import os
from pathlib import Path

# 约束系统根目录
CONSTRAINTS_ROOT = Path.home() / ".hermes" / "constraints"
GLOBAL_CONFIG = CONSTRAINTS_ROOT / "global_config.json"


def load_global_config():
    """加载全局配置"""
    if GLOBAL_CONFIG.exists():
        with open(GLOBAL_CONFIG, 'r') as f:
            return json.load(f)
    return {
        "enabled": True,
        "global_path_whitelist": [],
        "global_skill_whitelist": []
    }


def load_profile_constraints(profile_name):
    """加载指定Profile的约束配置"""
    profile_config = CONSTRAINTS_ROOT / "profiles" / f"{profile_name}.json"
    if profile_config.exists():
        with open(profile_config, 'r') as f:
            return json.load(f)
    return None


def check_path_constraint(path, profile_name, global_config):
    """检查路径约束"""
    # 全局白名单
    global_whitelist = global_config.get("global_path_whitelist", [])
    for allowed_path in global_whitelist:
        if path.startswith(allowed_path):
            return True, "全局白名单允许"
    
    # Profile级白名单
    profile_config = load_profile_constraints(profile_name)
    if profile_config:
        path_whitelist = profile_config.get("path_whitelist", [])
        for allowed_path in path_whitelist:
            if path.startswith(allowed_path):
                return True, "Profile白名单允许"
    
    return False, "路径不在白名单中"


def handle(event_type, context):
    """
    Hook入口函数 - 注意：签名必须是 (event_type, context)！
    
    Args:
        event_type: 事件类型，如 "pre_tool_call"
        context: 事件上下文，包含 tool_name, args, profile_name 等
    
    Returns:
        dict: 包含 "allowed" 字段表示是否允许执行
    """
    # 只处理 pre_tool_call 事件
    if event_type != "pre_tool_call":
        return {"allowed": True}
    
    try:
        config = load_global_config()
        
        # 如果约束系统被禁用，直接放行
        if not config.get("enabled", True):
            return {"allowed": True}
        
        tool_name = context.get("tool_name", "")
        profile_name = context.get("profile_name", "default")
        args = context.get("args", {})
        
        # 路径类工具检查
        path_tools = ["read_file", "write_file", "search_files", "execute_code", "terminal"]
        
        if tool_name in path_tools:
            # 检查路径参数
            path = args.get("path", "")
            if path:
                # 解析真实路径（处理符号链接）
                real_path = os.path.realpath(path)
                allowed, reason = check_path_constraint(real_path, profile_name, config)
                
                if not allowed:
                    return {
                        "allowed": False,
                        "reason": f"[HR约束] 路径访问被拒绝: {reason}",
                        "blocked_by": "hr-constraint-hook",
                        "path": real_path
                    }
        
        # 所有检查通过
        return {"allowed": True}
        
    except Exception as e:
        # Hook出错时默认放行，避免影响正常使用
        return {
            "allowed": True,
            "warning": f"Hook检查出错: {str(e)}"
        }
