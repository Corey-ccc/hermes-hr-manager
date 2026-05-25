#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
Path Sandbox Plugin - 路径安全沙箱

Hook: pre_tool_call
功能: 在每个工具调用前，检查涉及的文件路径，
      如果不在当前 Profile 的白名单内则抛出异常终止执行。
"""

import os
import logging
from pathlib import Path
from typing import Dict, Any, Optional, List, Tuple


def get_current_profile_dir() -> Optional[Path]:
    """识别当前运行的 Profile 目录"""
    # 方式1: 从 HR_PROFILE_NAME 环境变量
    profile_name = os.environ.get("HR_PROFILE_NAME")
    if profile_name:
        profile_dir = Path.home() / ".hermes" / "profiles" / profile_name
        if profile_dir.exists():
            return profile_dir
    
    # 方式2: 从命令行参数
    try:
        with open('/proc/self/cmdline', 'rb') as f:
            cmdline = f.read().decode()
        args = cmdline.split('\x00')
        for i, arg in enumerate(args):
            if arg == '--profile' and i + 1 < len(args):
                profile_name = args[i + 1]
                profile_dir = Path.home() / ".hermes" / "profiles" / profile_name
                if profile_dir.exists():
                    return profile_dir
    except Exception:
        pass
    
    return None


def load_allowed_paths(profile_dir: Path) -> Tuple[List[str], str]:
    """从 Profile 的 .env 文件加载白名单配置"""
    env_file = profile_dir / ".env"
    if not env_file.exists():
        return [], "enforce"
    
    allowed_paths = []
    sandbox_mode = "enforce"
    
    with open(env_file, "r", encoding="utf-8") as f:
        for line in f:
            line = line.strip()
            if line.startswith("HR_ALLOWED_PATHS="):
                paths_str = line.split("=", 1)[1].strip()
                allowed_paths = [p.strip() for p in paths_str.split(",") if p.strip()]
            elif line.startswith("HR_SANDBOX_MODE="):
                sandbox_mode = line.split("=", 1)[1].strip().lower()
    
    # 始终允许 Profile 自己的目录
    allowed_paths.append(str(profile_dir))
    
    # 规范化路径
    normalized_paths = []
    for p in allowed_paths:
        expanded = os.path.abspath(os.path.expanduser(p))
        normalized_paths.append(expanded)
    
    return normalized_paths, sandbox_mode


def is_path_allowed(path: str, allowed_paths: List[str]) -> bool:
    """检查路径是否在白名单内"""
    try:
        real_path = os.path.realpath(os.path.expanduser(path))
        abs_path = os.path.abspath(real_path)
        
        for allowed in allowed_paths:
            allowed_real = os.path.realpath(os.path.expanduser(allowed))
            if abs_path == allowed_real or abs_path.startswith(allowed_real + os.sep):
                return True
        
        return False
    except Exception:
        return False  # 安全优先


def extract_paths_from_tool_call(tool_name: str, tool_args: Dict[str, Any]) -> List[str]:
    """从工具调用参数中提取所有文件路径"""
    paths = []
    
    # 直接的 path/file 参数
    for key in ["path", "file", "filename", "cwd", "dir", "directory"]:
        if key in tool_args and isinstance(tool_args[key], str):
            value = tool_args[key]
            if value.startswith(("/", "~", "./", "../")) or "/" in value:
                paths.append(value)
    
    # 检查 terminal 命令中的路径
    if tool_name == "terminal" and "command" in tool_args:
        cmd = tool_args["command"]
        if isinstance(cmd, str):
            import shlex
            try:
                tokens = shlex.split(cmd)
                for token in tokens:
                    if token.startswith(("/", "~", "./", "../")) or "/" in token:
                        if len(token) > 2:
                            paths.append(token)
            except Exception:
                pass
    
    return paths


def setup_logger(profile_dir: Path) -> logging.Logger:
    """设置审计日志"""
    log_dir = profile_dir / "logs"
    log_dir.mkdir(parents=True, exist_ok=True)
    log_file = log_dir / "path_sandbox.log"
    
    logger = logging.getLogger("path_sandbox")
    logger.setLevel(logging.INFO)
    
    if not logger.handlers:
        handler = logging.FileHandler(log_file, encoding="utf-8")
        formatter = logging.Formatter("%(asctime)s - %(levelname)s - %(message)s")
        handler.setFormatter(formatter)
        logger.addHandler(handler)
    
    return logger


def pre_tool_call_handler(tool_name: str, tool_args: Dict[str, Any], context: Dict[str, Any]) -> Dict[str, Any]:
    """pre_tool_call Hook 处理函数"""
    profile_dir = get_current_profile_dir()
    if not profile_dir:
        return {"status": "skipped", "reason": "无法识别 Profile，跳过路径检查"}
    
    profile_name = profile_dir.name
    allowed_paths, sandbox_mode = load_allowed_paths(profile_dir)
    paths_to_check = extract_paths_from_tool_call(tool_name, tool_args)
    
    if not paths_to_check:
        return {"status": "allowed", "profile": profile_name, "paths_checked": 0}
    
    blocked_paths = []
    for path in paths_to_check:
        if not is_path_allowed(path, allowed_paths):
            blocked_paths.append(path)
    
    logger = setup_logger(profile_dir)
    
    if blocked_paths:
        for path in blocked_paths:
            logger.warning(f"BLOCKED - Tool: {tool_name} - Path: {path} - Mode: {sandbox_mode}")
        
        if sandbox_mode == "enforce":
            block_msg = (
                f"\n❌ 路径访问被安全沙箱拦截！\n"
                f"   工具: {tool_name}\n"
                f"   访问路径: {', '.join(blocked_paths)}\n"
                f"   当前 Profile: {profile_name}\n"
                f"   如需访问此路径，请使用: hr-manager paths add {profile_name} <path>\n"
            )
            return {
                "block": True,
                "reason": block_msg,
                "profile": profile_name,
                "blocked_paths": blocked_paths,
                "mode": sandbox_mode
            }
        else:
            return {
                "status": "audit_only",
                "profile": profile_name,
                "blocked_paths": blocked_paths,
                "mode": sandbox_mode
            }
    else:
        for path in paths_to_check:
            logger.info(f"ALLOWED - Tool: {tool_name} - Path: {path} - Profile: {profile_name}")
        
        return {
            "status": "allowed",
            "profile": profile_name,
            "paths_checked": len(paths_to_check)
        }


def register(context):
    """Plugin 注册入口"""
    context.register_hook("pre_tool_call", pre_tool_call_handler)
    print("[path-sandbox] 路径安全沙箱插件已加载")
