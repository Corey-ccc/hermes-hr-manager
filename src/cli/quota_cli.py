"""
Hermes人事经理 - 配额管理CLI命令 (hermes-hr quota)
提供资源配额的查看、设置、重置和统计功能。

用法:
  hermes-hr quota show <profile_name>      显示配额状态
  hermes-hr quota set <profile_name> <type> <value>  设置配额
  hermes-hr quota reset <profile_name>     重置为默认（无限制）
  hermes-hr quota list                     列出所有Profile的配额
  hermes-hr quota check <profile_name>     检查配额是否允许执行
  hermes-hr quota stats <profile_name>     显示使用统计
"""

from src.core.quota_manager import (
    get_quota_config,
    set_quota,
    reset_to_default,
    get_usage_stats,
    check_execution_allowed,
    format_quota_status,
    list_all_quotas,
    QUOTA_TYPES,
    QUOTA_LABELS,
)


def register_quota_commands(subparsers):
    """注册配额管理子命令"""
    quota_parser = subparsers.add_parser("quota", help="资源配额管理")
    quota_subparsers = quota_parser.add_subparsers(dest="subcommand", help="配额管理命令")
    
    # quota show <profile> - 显示配额状态
    show_parser = quota_subparsers.add_parser("show", help="显示指定Profile的配额状态")
    show_parser.add_argument("profile_name", help="Profile名称")
    show_parser.set_defaults(func=cmd_quota_show)
    
    # quota set <profile> <type> <value> - 设置配额
    set_parser = quota_subparsers.add_parser("set", help="设置指定Profile的配额")
    set_parser.add_argument("profile_name", help="Profile名称")
    set_parser.add_argument("quota_type", help="配额类型 (max_api_calls_per_day / max_tokens_per_day / max_concurrent_sessions / max_tool_calls_per_session)")
    set_parser.add_argument("value", type=int, help="配额值（0=无限制，-1=完全禁止）")
    set_parser.set_defaults(func=cmd_quota_set)
    
    # quota reset <profile> - 重置配额
    reset_parser = quota_subparsers.add_parser("reset", help="重置指定Profile的配额为默认")
    reset_parser.add_argument("profile_name", help="Profile名称")
    reset_parser.set_defaults(func=cmd_quota_reset)
    
    # quota list - 列出所有配额
    list_parser = quota_subparsers.add_parser("list", help="列出所有Profile的配额配置")
    list_parser.set_defaults(func=cmd_quota_list)
    
    # quota check <profile> - 检查配额
    check_parser = quota_subparsers.add_parser("check", help="检查指定Profile是否允许执行")
    check_parser.add_argument("profile_name", help="Profile名称")
    check_parser.set_defaults(func=cmd_quota_check)
    
    # quota stats <profile> - 使用统计
    stats_parser = quota_subparsers.add_parser("stats", help="显示指定Profile的详细使用统计")
    stats_parser.add_argument("profile_name", help="Profile名称")
    stats_parser.set_defaults(func=cmd_quota_stats)


# ========== 命令处理函数 ==========

def cmd_quota_show(args):
    """处理 quota show 命令"""
    try:
        status = format_quota_status(args.profile_name)
        print(status)
    except Exception as e:
        print(f"❌ 查询配额失败: {e}")


def cmd_quota_set(args):
    """处理 quota set 命令"""
    try:
        result = set_quota(args.profile_name, args.quota_type, args.value)
        label = QUOTA_LABELS.get(args.quota_type, args.quota_type)
        desc = { -1: "完全禁止", 0: "无限制" }.get(args.value, str(args.value))
        print(f"✅ 已设置 {args.profile_name}.{label} = {desc}")
        print()
        print(format_quota_status(args.profile_name))
    except ValueError as e:
        print(f"❌ 参数错误: {e}")
    except Exception as e:
        print(f"❌ 设置配额失败: {e}")


def cmd_quota_reset(args):
    """处理 quota reset 命令"""
    try:
        result = reset_to_default(args.profile_name)
        print(f"✅ 已重置 {args.profile_name} 的配额为默认值（全部无限制）")
    except Exception as e:
        print(f"❌ 重置配额失败: {e}")


def cmd_quota_list(args):
    """处理 quota list 命令"""
    try:
        quotas = list_all_quotas()
        if not quotas:
            print("没有找到任何配额配置")
            return
        
        print(f"📋 所有Profile配额配置 ({len(quotas)}):")
        print()
        
        for profile_name, config in sorted(quotas.items()):
            print(f"  📊 {profile_name}:")
            for qt in QUOTA_TYPES:
                label = QUOTA_LABELS.get(qt, qt)
                val = config.get(qt, 0)
                desc = { -1: "完全禁止 🔴", 0: "无限制 🟢" }.get(val, str(val))
                print(f"    ├─ {label}: {desc}")
            print()
    except Exception as e:
        print(f"❌ 列出配额失败: {e}")


def cmd_quota_check(args):
    """处理 quota check 命令"""
    try:
        allowed, reason = check_execution_allowed(args.profile_name)
        if allowed:
            print(f"✅ 配额检查通过: {reason}")
        else:
            print(f"🔴 配额检查失败: {reason}")
    except Exception as e:
        print(f"❌ 配额检查异常: {e}")


def cmd_quota_stats(args):
    """处理 quota stats 命令"""
    try:
        config = get_quota_config(args.profile_name)
        
        print(f"📊 {args.profile_name} 使用统计:")
        print()
        
        from datetime import date, timedelta
        for i in range(6, -1, -1):
            ds = (date.today() - timedelta(days=i)).strftime("%Y-%m-%d")
            stats = get_usage_stats(args.profile_name, ds)
            
            print(f"  📅 {ds}:")
            print(f"    ├─ API调用: {stats['api_calls']} / {config.get('max_api_calls_per_day', 0) or '∞'}")
            print(f"    ├─ Token消耗: {stats['tokens_used']} / {config.get('max_tokens_per_day', 0) or '∞'}")
            print(f"    ├─ 活跃会话: {stats['active_sessions']} / {config.get('max_concurrent_sessions', 0) or '∞'}")
            print(f"    └─ 工具调用: {stats['tool_calls']} / {config.get('max_tool_calls_per_session', 0) or '∞'}")
    except Exception as e:
        print(f"❌ 查询统计失败: {e}")