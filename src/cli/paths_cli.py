"""
白名单路径管理命令

管理 Profile 的路径沙箱白名单：
- 查看白名单
- 添加白名单路径
- 移除白名单路径

部署路径: src/cli/paths_cli.py
"""

import sys
from pathlib import Path
from typing import List, Tuple

# 添加 src 目录到路径
src_path = Path(__file__).parent.parent
if str(src_path) not in sys.path:
    sys.path.insert(0, str(src_path))

from core.env_writer import EnvWriter


def get_profile_path(profile_name: str) -> Path:
    """获取 Profile 的目录路径"""
    return Path.home() / ".hermes" / "profiles" / profile_name


def check_profile_exists(profile_name: str) -> Tuple[bool, str]:
    """检查 Profile 是否存在"""
    profile_path = get_profile_path(profile_name)
    if not profile_path.exists():
        return False, f"Profile '{profile_name}' 不存在: {profile_path}"
    if not (profile_path / ".env").exists():
        return False, f"Profile '{profile_name}' 的 .env 文件不存在"
    return True, ""


def cmd_paths_list(args):
    """列出 Profile 的当前白名单"""
    profile_name = args.name
    
    # 检查 Profile 是否存在
    exists, error_msg = check_profile_exists(profile_name)
    if not exists:
        print(f"❌ {error_msg}")
        return 1
    
    profile_path = get_profile_path(profile_name)
    env_path = profile_path / ".env"
    
    reader = EnvWriter(str(env_path))
    allowed_paths = reader.get_list("HR_ALLOWED_PATHS", default=[])
    sandbox_mode = reader.get("HR_SANDBOX_MODE", "enforce")
    
    if not allowed_paths:
        print(f"⚠️  Profile '{profile_name}' 尚未配置白名单")
        return 0
    
    print()
    print("=" * 70)
    print(f"📋 Profile: {profile_name}")
    print(f"⚙️  沙箱模式: {sandbox_mode}")
    print(f"📍 当前白名单路径（共 {len(allowed_paths)} 条）：")
    print("=" * 70)
    print()
    
    for i, path in enumerate(allowed_paths, 1):
        path_obj = Path(path)
        exists = "✅" if path_obj.exists() else "❌"
        is_dir = "目录" if path_obj.is_dir() else "文件" if path_obj.is_file() else "其他"
        
        print(f"  [{i}] {exists} {path}")
        print(f"       └─ 类型: {is_dir}")
        print()
    
    print("💡 提示: 使用 `hr-manager paths add/remove` 修改白名单")
    return 0


def is_path_safe(path: str) -> Tuple[bool, str]:
    """
    检查路径是否安全，可以添加到白名单。
    
    返回: (是否安全, 原因说明)
    """
    try:
        normalized = str(Path(path).expanduser().resolve())
    except Exception as e:
        return False, f"路径无法解析: {e}"
    
    # 禁止添加敏感系统目录
    forbidden_prefixes = ["/etc/", "/root/", "/sys/", "/proc/", "/dev/"]
    for prefix in forbidden_prefixes:
        if normalized.startswith(prefix):
            return False, f"路径指向敏感系统目录: {prefix}"
    
    # 禁止添加主目录（可能包含 SSH 密钥等敏感信息）
    home_dir = str(Path.home())
    if normalized == home_dir:
        return False, "禁止直接添加用户主目录"
    
    return True, ""


def cmd_paths_add(args):
    """添加白名单路径"""
    profile_name = args.name
    new_path = args.path
    
    # 检查 Profile 是否存在
    exists, error_msg = check_profile_exists(profile_name)
    if not exists:
        print(f"❌ {error_msg}")
        return 1
    
    profile_path = get_profile_path(profile_name)
    env_path = profile_path / ".env"
    
    # 路径规范化
    try:
        normalized = str(Path(new_path).expanduser().resolve())
    except Exception as e:
        print(f"❌ 路径规范化失败: {e}")
        return 1
    
    # 安全检查
    is_safe, reason = is_path_safe(normalized)
    if not is_safe and not args.force:
        print(f"⛔ 安全检查失败: {reason}")
        print("   如果您确定要添加，请使用 --force 参数")
        return 1
    
    # 检查路径是否存在
    path_exists = Path(normalized).exists()
    if not path_exists and not args.force:
        print(f"⚠️  警告: 路径不存在: {normalized}")
        print("   继续添加可能导致沙箱规则不生效。")
        confirm = input("   继续添加吗？[y/N]: ").strip().lower()
        if confirm != "y":
            print("   已取消")
            return 0
    
    # 读取当前白名单
    writer = EnvWriter(str(env_path))
    current_paths = writer.get_list("HR_ALLOWED_PATHS", default=[])
    
    # 检查是否已存在
    if normalized in current_paths:
        print(f"⚠️  路径已在白名单中: {normalized}")
        return 0
    
    # 添加到白名单
    current_paths.append(normalized)
    writer.set_list("HR_ALLOWED_PATHS", current_paths)
    writer.save()
    
    # 创建日志目录
    logs_dir = profile_path / "logs"
    logs_dir.mkdir(exist_ok=True)
    
    print()
    print("=" * 70)
    print("✅ 成功添加白名单路径")
    print("=" * 70)
    print()
    print(f"Profile: {profile_name}")
    print(f"新增路径: {normalized}")
    if path_exists:
        print(f"路径状态: ✅ 存在")
    else:
        print(f"路径状态: ⚠️  不存在")
    print()
    
    print("📋 更新后的完整白名单：")
    for i, p in enumerate(current_paths, 1):
        marker = " [新]" if p == normalized else ""
        print(f"  {i}. {p}{marker}")
    
    print()
    print("💡 提示: 白名单已热生效，不需要重启 Gateway")
    return 0


def cmd_paths_remove(args):
    """移除白名单路径"""
    profile_name = args.name
    remove_path = args.path
    
    # 检查 Profile 是否存在
    exists, error_msg = check_profile_exists(profile_name)
    if not exists:
        print(f"❌ {error_msg}")
        return 1
    
    profile_path = get_profile_path(profile_name)
    env_path = profile_path / ".env"
    
    # 路径规范化
    try:
        normalized = str(Path(remove_path).expanduser().resolve())
    except Exception as e:
        print(f"❌ 路径规范化失败: {e}")
        return 1
    
    # 读取当前白名单
    writer = EnvWriter(str(env_path))
    current_paths = writer.get_list("HR_ALLOWED_PATHS", default=[])
    
    # 检查是否在白名单中
    if normalized not in current_paths:
        print(f"⚠️  路径不在白名单中: {normalized}")
        print()
        print("当前白名单：")
        for i, p in enumerate(current_paths, 1):
            print(f"  {i}. {p}")
        return 0
    
    # 保护路径检查
    protected_paths = [
        str(profile_path.resolve()),  # Profile 自身目录
        "/home/ubuntu/projects",  # 默认项目目录
        "/home/ubuntu/projects/",  # 带斜杠版本
    ]
    
    if normalized in protected_paths and not args.force:
        print(f"⛔ 错误: 不能移除保护路径")
        print()
        print(f"路径: {normalized}")
        print(f"原因: 这是 Profile 正常运行必需的路径")
        print()
        print("如需强制移除，请使用 --force 参数（非常不推荐！）")
        return 1
    
    # 移除路径
    current_paths.remove(normalized)
    writer.set_list("HR_ALLOWED_PATHS", current_paths)
    writer.save()
    
    print()
    print("=" * 70)
    print("✅ 成功移除白名单路径")
    print("=" * 70)
    print()
    print(f"Profile: {profile_name}")
    print(f"移除路径: {normalized}")
    print()
    
    print("📋 更新后的完整白名单：")
    if current_paths:
        for i, p in enumerate(current_paths, 1):
            print(f"  {i}. {p}")
    else:
        print("  (白名单为空 - 这可能导致沙箱拦截所有操作！)")
    
    print()
    print("💡 提示: 白名单已热生效，不需要重启 Gateway")
    return 0


def register_paths_commands(subparsers):
    """注册 paths 子命令到 argparse"""
    
    # paths 主命令
    paths_parser = subparsers.add_parser(
        "paths",
        help="管理 Profile 路径沙箱白名单",
        description="查看、添加、移除 Profile 的路径白名单"
    )
    
    paths_subparsers = paths_parser.add_subparsers(
        dest="paths_command",
        title="paths 子命令",
        help="可用的子命令"
    )
    
    # paths list
    list_parser = paths_subparsers.add_parser(
        "list",
        help="列出 Profile 的当前白名单",
        description="显示 Profile 的所有白名单路径和沙箱模式"
    )
    list_parser.add_argument("name", help="Profile 名称")
    list_parser.set_defaults(func=cmd_paths_list)
    
    # paths add
    add_parser = paths_subparsers.add_parser(
        "add",
        help="添加白名单路径",
        description="添加新的路径到白名单"
    )
    add_parser.add_argument("name", help="Profile 名称")
    add_parser.add_argument("path", help="要添加的路径")
    add_parser.add_argument(
        "--force",
        action="store_true",
        help="强制添加，跳过安全检查（不推荐）"
    )
    add_parser.set_defaults(func=cmd_paths_add)
    
    # paths remove
    remove_parser = paths_subparsers.add_parser(
        "remove",
        help="移除白名单路径",
        description="从白名单中移除路径"
    )
    remove_parser.add_argument("name", help="Profile 名称")
    remove_parser.add_argument("path", help="要移除的路径")
    remove_parser.add_argument(
        "--force",
        action="store_true",
        help="强制移除保护路径（非常不推荐！）"
    )
    remove_parser.set_defaults(func=cmd_paths_remove)
