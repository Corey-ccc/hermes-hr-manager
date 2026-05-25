#!/usr/bin/env python3
"""
Hermes路径限制Hook
拦截pre_tool_call事件，限制文件访问范围
"""
import json
import sys
import os
import re

def get_profile_name():
    """从脚本路径中获取当前Profile名称"""
    script_path = os.path.abspath(__file__)
    parts = script_path.split(os.sep)
    for i, part in enumerate(parts):
        if part == 'profiles' and i + 1 < len(parts):
            return parts[i + 1]
    return None

PROFILE_NAME = get_profile_name()

# 白名单路径 - 动态获取
ALLOWED_PATHS = []
if PROFILE_NAME:
    ALLOWED_PATHS.append(f"/home/ubuntu/.hermes/profiles/{PROFILE_NAME}/")
ALLOWED_PATHS.append("/home/ubuntu/projects/")

# 黑名单前缀 (注意：这些前缀可能与白名单重叠，需要先白后黑)
BLOCKED_PREFIXES = [
    "/home/ubuntu/.hermes/profiles/",  # 其他profile
    "/etc/",
    "/root/",
    "/home/ubuntu/.ssh/",
    "/home/ubuntu/.aws/",
    "/home/ubuntu/.gnupg/",
    "/home/ubuntu/.kube/",
    "/var/",
]

# 精确禁止的文件
BLOCKED_FILES = [
    "/home/ubuntu/.hermes/config.yaml",
    "/home/ubuntu/.hermes/.env",
    "/etc/passwd",
    "/etc/shadow",
    "/etc/sudoers",
]

def resolve_path(path):
    """解析路径，处理~和相对路径"""
    try:
        expanded = os.path.expanduser(str(path))
        if not os.path.isabs(expanded):
            # 相对路径基于当前工作目录
            expanded = os.path.abspath(expanded)
        return os.path.realpath(expanded)
    except Exception:
        return str(path)

def is_path_allowed(path):
    """检查路径是否在允许范围内"""
    if not path:
        return True  # 空路径不检查（如terminal没有path参数）
    
    resolved = resolve_path(path)
    
    # 首先检查精确禁止的文件
    for blocked in BLOCKED_FILES:
        if resolved == blocked or resolved.startswith(blocked + os.sep):
            return False
    
    # 检查白名单
    for allowed in ALLOWED_PATHS:
        if resolved == allowed or resolved.startswith(allowed):
            return True
    
    # 检查黑名单前缀
    for blocked in BLOCKED_PREFIXES:
        # 但排除自身profile
        if PROFILE_NAME and blocked == "/home/ubuntu/.hermes/profiles/":
            self_profile = f"/home/ubuntu/.hermes/profiles/{PROFILE_NAME}/"
            if resolved == self_profile or resolved.startswith(self_profile):
                continue
        if resolved.startswith(blocked):
            return False
    
    # 默认允许（避免过于严格影响正常使用）
    # 但对于敏感的profile目录，强制检查
    if resolved.startswith("/home/ubuntu/.hermes/profiles/"):
        return False
    
    return True

def check_terminal_command(command):
    """检查terminal命令是否安全"""
    if not command:
        return True, ""
    
    # 检查cd命令
    cd_pattern = r'(?:^|;|\||&&|\|\||`)\s*cd\s+([^\s;|`&]+)'
    matches = re.findall(cd_pattern, command)
    for target in matches:
        target = target.strip().strip("'\"")
        if target == '~':
            target = '/home/ubuntu'
        if not is_path_allowed(target):
            return False, f"禁止切换到路径: {target}"
    
    # 检查危险的路径访问模式
    dangerous_patterns = [
        r'ls\s+["\']?/home/ubuntu/\.hermes/profiles/(?!%s)' % PROFILE_NAME if PROFILE_NAME else r'ls\s+["\']?/home/ubuntu/\.hermes/profiles/',
        r'find\s+["\']?/home/ubuntu/\.hermes/profiles/(?!%s)' % PROFILE_NAME if PROFILE_NAME else r'find\s+["\']?/home/ubuntu/\.hermes/profiles/',
        r'grep.*["\']?/home/ubuntu/\.hermes/profiles/(?!%s)' % PROFILE_NAME if PROFILE_NAME else r'grep.*["\']?/home/ubuntu/\.hermes/profiles/',
    ]
    
    for pattern in dangerous_patterns:
        if re.search(pattern, command):
            return False, "命令尝试访问其他Profile的文件"
    
    return True, ""

def main():
    try:
        # 从stdin读取Hook输入
        raw_input = sys.stdin.read()
        if not raw_input.strip():
            return  # 空输入，静默通过
        
        data = json.loads(raw_input)
        tool_name = data.get('tool_name', '')
        tool_input = data.get('tool_input', {})
        
        allowed = True
        reason = ""
        
        # 检查各种工具
        if tool_name in ['read_file', 'write_file', 'patch']:
            path = tool_input.get('path', '')
            if path and not is_path_allowed(path):
                allowed = False
                reason = f"路径访问被限制: {path}"
        
        elif tool_name == 'search_files':
            path = tool_input.get('path', '.')
            if path and not is_path_allowed(path):
                allowed = False
                reason = f"搜索路径被限制: {path}"
        
        elif tool_name == 'terminal':
            command = tool_input.get('command', '')
            allowed, reason = check_terminal_command(command)
        
        elif tool_name == 'execute_code':
            # 简单检查代码中是否直接引用了敏感路径
            code = tool_input.get('code', '')
            for blocked in BLOCKED_PREFIXES + BLOCKED_FILES:
                if blocked in code:
                    # 检查是否是引用自身profile
                    if PROFILE_NAME and blocked == "/home/ubuntu/.hermes/profiles/":
                        self_profile = f"/home/ubuntu/.hermes/profiles/{PROFILE_NAME}/"
                        if self_profile in code:
                            continue
                    allowed = False
                    reason = f"代码中包含受限路径: {blocked}"
                    break
        
        if not allowed:
            allowed_paths_str = "\n  - ".join(ALLOWED_PATHS)
            result = {
                "decision": "block",
                "reason": f"[安全限制] {reason}\n\n此机器人仅能访问以下目录:\n  - {allowed_paths_str}\n\n如需访问其他位置，请使用专用机器人。"
            }
            print(json.dumps(result, ensure_ascii=False))
            return
        
        # 允许通过（不输出任何内容或输出空对象）
        return
        
    except Exception as e:
        # Hook出错时默认允许通过（避免影响正常使用）
        # 但可以输出错误信息到stderr以便调试
        print(json.dumps({"error": str(e)}), file=sys.stderr)
        return

if __name__ == '__main__':
    main()
