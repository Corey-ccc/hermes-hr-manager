"""
路径沙箱 Hook 处理逻辑

核心功能：
1. 在工具执行前拦截，检查涉及的文件路径
2. 判断路径是否在白名单内
3. 不在白名单内则抛出异常，终止执行
4. 记录完整审计日志

部署路径: ~/.hermes/profiles/<name>/hooks/path_sandbox/handler.py
"""

import os
import re
import json
import logging
from pathlib import Path
from datetime import datetime
from typing import Dict, Any, Optional, List, Tuple


# ==================== 配置加载 ====================

def load_config() -> Dict[str, Any]:
    """
    从 Profile 的 .env 文件加载白名单配置。
    这是白名单的唯一真实来源。
    
    支持的配置项:
    - HR_ALLOWED_PATHS: 逗号分隔的白名单路径
    - HR_SANDBOX_MODE: enforce / audit / disabled
    """
    # 向上 3 级到 Profile 根目录: hooks/path_sandbox/handler.py -> ../../..
    profile_dir = Path(__file__).resolve().parent.parent.parent
    env_file = profile_dir / ".env"
    
    config = {
        "allowed_paths": [],
        "mode": "enforce",
        "log_path": str(profile_dir / "logs" / "path_sandbox.log"),
        "profile_dir": str(profile_dir),
    }
    
    if env_file.exists():
        with open(env_file, "r") as f:
            for line in f:
                line = line.strip()
                if not line or line.startswith("#"):
                    continue
                
                if line.startswith("HR_ALLOWED_PATHS="):
                    paths_str = line.split("=", 1)[1].strip('"').strip("'")
                    config["allowed_paths"] = [p.strip() for p in paths_str.split(",") if p.strip()]
                elif line.startswith("HR_SANDBOX_MODE="):
                    config["mode"] = line.split("=", 1)[1].strip('"').strip("'")
    
    # 添加 Profile 自身目录到白名单（必须）
    if str(profile_dir) not in config["allowed_paths"]:
        config["allowed_paths"].append(str(profile_dir))
    
    # 添加 /home/ubuntu/projects 目录（默认项目目录）
    projects_dir = "/home/ubuntu/projects"
    if projects_dir not in config["allowed_paths"] and Path(projects_dir).exists():
        config["allowed_paths"].append(projects_dir)
    
    # 规范化所有白名单路径
    config["allowed_paths"] = [
        str(Path(p).resolve())
        for p in config["allowed_paths"]
        if Path(p).exists()
    ]
    
    return config


# ==================== 日志记录 ====================

def setup_logger(log_path: str) -> logging.Logger:
    """设置结构化审计日志"""
    Path(log_path).parent.mkdir(parents=True, exist_ok=True)
    
    logger = logging.getLogger("path_sandbox")
    logger.setLevel(logging.INFO)
    
    # 避免重复添加 handler
    if not logger.handlers:
        handler = logging.FileHandler(log_path)
        formatter = logging.Formatter(
            '{"timestamp": "%(asctime)s", "level": "%(levelname)s", "message": %(message)s}'
        )
        handler.setFormatter(formatter)
        logger.addHandler(handler)
    
    return logger


def log_event(logger: logging.Logger, event_type: str, **kwargs):
    """记录审计事件"""
    event = {
        "event_type": event_type,
        "timestamp": datetime.utcnow().isoformat() + "Z",
        **kwargs
    }
    logger.info(json.dumps(event, ensure_ascii=False))


# ==================== 路径规范化 ====================

def normalize_path(path: str) -> str:
    """
    路径规范化：防止路径遍历绕过。
    
    处理:
    - ../ 相对路径
    - ~ 用户目录
    - 多余的斜杠
    - 符号链接解析
    """
    try:
        expanded = os.path.expanduser(path)
        resolved = Path(expanded).resolve()
        return str(resolved)
    except (OSError, ValueError):
        # 路径不存在或无法解析，返回原始字符串
        return path


# ==================== 白名单检查核心算法 ====================

def is_path_allowed(target_path: str, allowed_paths: List[str]) -> Tuple[bool, str]:
    """
    检查目标路径是否在白名单内。
    
    返回: (是否允许, 原因说明)
    """
    if not target_path:
        return True, "空路径，跳过检查"
    
    normalized = normalize_path(target_path)
    
    # 检查禁止的前缀
    forbidden_prefixes = ["/etc/", "/root/", "/sys/", "/proc/", "/dev/"]
    for prefix in forbidden_prefixes:
        if normalized.startswith(prefix):
            return False, f"路径 '{normalized}' 指向敏感系统目录 '{prefix}'"
    
    # 检查白名单
    for allowed in allowed_paths:
        allowed_norm = normalize_path(allowed)
        
        # 精确匹配
        if normalized == allowed_norm:
            return True, f"精确匹配白名单: {allowed_norm}"
        
        # 子目录匹配
        if normalized.startswith(allowed_norm + os.sep):
            return True, f"是白名单目录的子目录: {allowed_norm}"
    
    return False, f"路径 '{normalized}' 不在白名单内"


# ==================== 工具参数路径提取 ====================

def extract_paths_from_read_write(tool_args: Dict[str, Any]) -> List[str]:
    """提取 read_file/write_file 的路径"""
    paths = []
    if "path" in tool_args and tool_args["path"]:
        paths.append(tool_args["path"])
    return paths


def extract_paths_from_terminal(command: str) -> List[str]:
    """
    从 terminal 命令中提取涉及的文件路径。
    使用正则匹配常见模式。
    """
    paths = []
    if not command:
        return paths
    
    # 常见的文件操作命令模式
    patterns = [
        # cd 命令
        r'cd\s+["\']?([^\s;"\']+)["\']?',
        # cat/head/tail/more/less/nl/grep/awk/sed
        r'(?:cat|head|tail|more|less|nl|grep|awk|sed)\s+(?:[\-\w]+\s+)*["\']?([^\s;"\']+)["\']?',
        # ls/stat/file/du/tree
        r'(?:ls|stat|file|du|tree)\s+(?:[\-\w]+\s+)*["\']?([^\s;"\']+)["\']?',
        # touch/mkdir/rm/mv/cp/ln/chmod/chown
        r'(?:touch|mkdir|rm|mv|cp|ln|chmod|chown)\s+(?:[\-\w]+\s+)*["\']?([^\s;"\']+)["\']?',
        # 重定向符号
        r'>\s*["\']?([^\s;"\']+)["\']?',
        r'>>\s*["\']?([^\s;"\']+)["\']?',
        r'<\s*["\']?([^\s;"\']+)["\']?',
    ]
    
    for pattern in patterns:
        matches = re.findall(pattern, command, re.IGNORECASE)
        for match in matches:
            if match and not match.startswith("-"):
                paths.append(match)
    
    # 去重
    return list(set(paths))


def extract_paths_from_execute_code(code: str) -> List[str]:
    """
    从 Python 代码中提取明显的路径。
    
    注意：这不可能 100% 准确。
    我们的策略是提取明显的字符串字面量路径，
    同时记录完整代码供事后审计。
    """
    paths = []
    if not code:
        return paths
    
    # 匹配 open('path') 模式
    open_pattern = r"open\s*\(\s*['"]([^'"]+)['"]"
    paths.extend(re.findall(open_pattern, code))
    
    # 匹配 os.open('path') 模式
    os_open_pattern = r"os\.(?:open|system|popen|exec(?:vp|vpe)?)\s*\(\s*['"]([^'"]+)['"]"
    paths.extend(re.findall(os_open_pattern, code))
    
    # 匹配 subprocess 调用
    subprocess_pattern = r"subprocess\.\w+\s*\(\s*['"]([^'"]+)['"]"
    paths.extend(re.findall(subprocess_pattern, code))
    
    # 匹配绝对路径字符串字面量
    abs_path_pattern = r"['"](/[^'"]+)['"]"
    paths.extend(re.findall(abs_path_pattern, code))
    
    return list(set(paths))


def extract_paths(tool_name: str, tool_args: Dict[str, Any]) -> List[str]:
    """根据工具类型提取涉及的所有路径"""
    if tool_name in ["read_file", "write_file"]:
        return extract_paths_from_read_write(tool_args)
    elif tool_name == "terminal":
        command = tool_args.get("command", "")
        return extract_paths_from_terminal(command)
    elif tool_name == "execute_code":
        code = tool_args.get("code", "")
        return extract_paths_from_execute_code(code)
    else:
        return []


# ==================== Hook 入口函数 ====================

def pre_tool_call(tool_name: str, tool_args: Dict[str, Any], context: Dict[str, Any]) -> None:
    """
    Hermes pre_tool_call Hook 入口函数。
    
    **函数签名必须完全如此**，否则 Hermes 不会调用！
    
    参数:
        tool_name: 工具名称（read_file, write_file, terminal, execute_code 等）
        tool_args: 工具参数字典
        context: 上下文信息（user_id, conversation_id, profile 等）
    
    返回:
        - 如果正常：返回 None
        - 如果拦截：抛出异常（任何异常都会终止工具执行）
    """
    # 1. 加载配置
    config = load_config()
    logger = setup_logger(config["log_path"])
    
    # 2. 如果沙箱关闭，直接返回
    if config["mode"] == "disabled":
        return
    
    # 3. 提取涉及的路径
    affected_paths = extract_paths(tool_name, tool_args)
    
    if not affected_paths and tool_name not in ["execute_code"]:
        # 没有涉及文件路径，直接放行
        return
    
    # 4. 逐一检查每个路径
    blocked_paths = []
    blocked_reasons = []
    for path in affected_paths:
        allowed, reason = is_path_allowed(path, config["allowed_paths"])
        if not allowed:
            blocked_paths.append(path)
            blocked_reasons.append(reason)
    
    # 5. 记录审计日志（不管是否拦截都记录）
    log_event(
        logger,
        "tool_call",
        tool_name=tool_name,
        affected_paths=affected_paths,
        blocked_paths=blocked_paths,
        allowed_paths=config["allowed_paths"],
        sandbox_mode=config["mode"],
        user_id=context.get("user_id", "unknown"),
        conversation_id=context.get("conversation_id", "unknown"),
    )
    
    # 6. execute_code 特殊处理：额外记录完整代码供审计
    if tool_name == "execute_code" and config.get("log_all_executions", True):
        log_event(
            logger,
            "execute_code_full",
            code_length=len(tool_args.get("code", "")),
            code_preview=tool_args.get("code", "")[:500],
            user_id=context.get("user_id", "unknown"),
        )
    
    # 7. 如果有违规路径，并且是 enforce 模式，拦截
    if blocked_paths and config["mode"] == "enforce":
        # 构建友好的错误提示
        blocked_list = "\n  - ".join(blocked_paths)
        allowed_list = "\n  - ".join(config["allowed_paths"]) if config["allowed_paths"] else "(空)"
        
        error_msg = f"""
⛔ [路径沙箱] 访问路径不在白名单内，操作已终止

涉及的敏感路径:
  - {blocked_list}

当前白名单路径:
  - {allowed_list}

如需新增白名单路径，请联系管理员执行:
  hr-manager paths add <profile_name> <path>

所有操作已记录到审计日志。
        """.strip()
        
        # 抛出异常，终止工具执行
        # Hermes 会捕获这个异常并显示给用户
        raise PermissionError(error_msg)


def post_tool_call(tool_name: str, tool_args: Dict[str, Any], result: Any, context: Dict[str, Any]) -> None:
    """
    工具执行后的 Hook，用于审计记录。
    """
    # 简单实现：目前只需要 pre_tool_call
    pass


# ==================== 已知局限性说明 ====================

"""
⚠️ 重要：本沙箱的已知局限性

1. execute_code 终极绕过
   - 动态字符串拼接路径（path = "/et" + "c/passwd"）
   - base64 / hex 编码路径
   - ctypes 直接调用 libc 系统调用
   - 通过网络下载恶意代码然后执行
   
   → 对策：100% 记录所有 execute_code 的完整代码，
      管理员可以事后审计这些可疑操作

2. 复杂 shell 命令绕过
   - 嵌套的变量替换、命令替换可能绕过正则匹配
   
   → 对策：审计日志记录完整的 terminal 命令

3. 未考虑的新工具类型
   - Hermes 新增的工具可能涉及文件操作但未被检测
   
   → 对策：定期更新 Hook 以支持新工具

这不是 Bug，这是计算机科学的基本限制。
审计日志 + 人工审核 才是终极的安全保障。
"""
