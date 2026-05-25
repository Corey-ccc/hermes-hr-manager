"""
Hermes HR Manager - 主入口文件

统一入口，整合所有功能。

部署路径: /home/ubuntu/projects/hermes-hr-manager/src/main.py
"""

import sys
import argparse
from pathlib import Path

# 添加src目录到路径
src_path = Path(__file__).parent
if str(src_path) not in sys.path:
    sys.path.insert(0, str(src_path))

# 导入模块
from cli.paths_cli import register_paths_commands
from cli.constraints_cli import register_constraints_commands
from core.create_mode import create_new_profile
from core.clone_mode import ProfileCloner
from core.purity_check import PurityChecker
from core.project_mgmt import get_all_projects, ProjectManager
from core.form_engine import run_create_form, run_clone_form
from core.constraint_manager import remove_profile_constraints
from cli.deploy_cli import cmd_deploy, cmd_deploy_status
from cli.quota_cli import register_quota_commands
from core.profile_manager import (
    display_profile_detail,
    display_profile_summary,
    list_all_profiles,
)


def print_banner():
    """打印欢迎横幅"""
    banner = """
╔══════════════════════════════════════════════════════════════╗
║                    Hermes HR Manager                          ║
║              Profile 创建与管理工具 v4.7.1                    ║
╚══════════════════════════════════════════════════════════════╝
"""
    print(banner)


def cmd_create(args):
    """创建Profile命令 - T3-002: 新建/克隆命令分离
    
    全新创建模式（100%纯净）:
    - 唯一预装Skill: self-improving-agent（来自SkillHub）
    - 自动部署路径安全沙箱
    - 创建后自动启动
    """
    import json
    import sys
    from core.form_engine import FormEngine, run_create_form
    from core.clone_mode import ProfileCloner
    from core.create_mode import create_new_profile
    
    # ---- 向导模式 [--guide] ----
    if args.guide:
        form = FormEngine()
        schema = form.guide_schema_create()
        print(json.dumps(schema, indent=2, ensure_ascii=False))
        return 0
    
    # ---- 向导执行模式 [--guide-execute] ----
    if args.guide_execute is not None:
        answers_raw = args.guide_execute
        if answers_raw == "-":
            answers_raw = sys.stdin.read()
        try:
            answers = json.loads(answers_raw)
        except json.JSONDecodeError as e:
            print(f"  ❌ JSON解析失败: {e}")
            print("  📖 用法: hermes-hr create --guide-execute '{\"profile_name\":\"...\", \"app_id\":\"...\", \"app_secret\":\"...\", \"security_level\":\"standard\"}'")
            return 1
        
        print_banner()
        form = FormEngine()
        success, result = form.guide_execute_create(answers)
        if not success:
            print(f"  ❌ 验证失败: {result.get('error', '未知错误')}")
            return 1
        
        print("  🚀 开始创建...")
        create_result = create_new_profile(
            profile_name=result["profile_name"],
            feishu_app_id=result["app_id"],
            feishu_app_secret=result["app_secret"],
            enable_systemd=not args.no_systemd,
            security_level=result.get("security_level", "standard"),
            auto_start=True,
            install_skills=True,
        )
        if create_result.get("success"):
            print(f"\n✅ Profile 创建成功！")
            return 0
        else:
            print(f"\n❌ 创建失败: {create_result.get('error', '未知错误')}")
            return 1
    
    print_banner()
    
    # 如果提供了app_id和app_secret，自动生成默认名称并直接创建
    if args.app_id and args.app_secret:
        # 自动生成默认名称（如果没有提供）
        if not args.name:
            app_id_suffix = args.app_id[-8:]
            args.name = f"profile-{app_id_suffix}"
        print(f"📦 使用参数创建 Profile: {args.name}")
        print(f"   模式: 全新创建（100%纯净）")
        print(f"   预装Skill: self-improving-agent（来自SkillHub）")
        print(f"   创建后自动启动: 是")
        print()
        
        result = create_new_profile(
            profile_name=args.name,
            feishu_app_id=args.app_id,
            feishu_app_secret=args.app_secret,
            enable_systemd=not args.no_systemd,
            security_level=args.security_level or "standard",
            auto_start=True,
            install_skills=True,
        )
        return 0 if result.get("success") else 1
    else:
        # 启动新的交互式创建向导（v4.1 4步流程）
        print("  📋 启动交互式创建向导...")
        print()
        form = FormEngine()
        try:
            success, state = form.run_create()
            if not success:  # 用户取消
                print("  ❌ 创建已取消")
                return 1
        except KeyboardInterrupt:
            print("\n  ⚠️  用户中断")
            return 1
        
        # 使用表单结果创建Profile
        print(f"\n🚀 开始创建 Profile: {state.profile_name}")
        
        result = create_new_profile(
            profile_name=state.profile_name,
            feishu_app_id=state.app_id,
            feishu_app_secret=state.app_secret,
            enable_systemd=True,  # v4.1: 默认自动启动
            security_level=state.security_level or "standard",
            auto_start=True,
            install_skills=True,
        )
        
        if result.get("success"):
            print(f"\n✅ Profile 创建成功！")
            return 0
        else:
            error = result.get("error", "未知错误")
            print(f"\n❌ Profile 创建失败: {error}")
            return 1


def cmd_clone(args):
    """克隆Profile命令 - T3-002: 新建/克隆命令分离
    
    克隆创建模式（100%一致）:
    - 完整复制配置、技能、历史记录
    - 自动排除飞书配置，重新输入
    - 端口自动重新分配
    - 创建后自动启动
    """
    from core.form_engine import FormEngine, run_clone_form
    from core.clone_mode import ProfileCloner
    
    # ---- 向导模式 [--guide] ----
    if args.guide:
        form = FormEngine()
        schema = form.guide_schema_clone()
        print(json.dumps(schema, indent=2, ensure_ascii=False))
        return 0
    
    # ---- 向导执行模式 [--guide-execute] ----
    if args.guide_execute is not None:
        import json
        import sys
        answers_raw = args.guide_execute
        if answers_raw == "-":
            answers_raw = sys.stdin.read()
        try:
            answers = json.loads(answers_raw)
        except json.JSONDecodeError as e:
            print(f"  ❌ JSON解析失败: {e}")
            print("  📖 用法: hermes-hr clone --guide-execute '{\"source_profile\":\"...\", \"profile_name\":\"...\", \"app_id\":\"...\", \"app_secret\":\"...\"}'")
            return 1
        
        print_banner()
        form = FormEngine()
        success, result = form.guide_execute_clone(answers)
        if not success:
            print(f"  ❌ 验证失败: {result.get('error', '未知错误')}")
            return 1
        
        print(f"  🔄 开始克隆 Profile: {result['source_profile']} -> {result['profile_name']}")
        cloner = ProfileCloner(
            source_profile=result["source_profile"],
            target_profile=result["profile_name"],
            new_app_id=result["app_id"],
            new_app_secret=result["app_secret"],
            enable_systemd=not args.no_systemd,
            copy_projects=False,
            auto_start=True,
        )
        clone_result = cloner.clone()
        if clone_result.get("success"):
            print(f"  ✅ 克隆成功！")
            return 0
        else:
            print(f"  ❌ 克隆失败: {clone_result.get('error', '未知错误')}")
            return 1
    
    print_banner()
    
    # 如果提供了所有必要参数，直接克隆
    if args.source and args.target:
        print(f"🔄 使用参数克隆 Profile: {args.source} -> {args.target}")
        print(f"   模式: 克隆创建（100%一致）")
        print(f"   端口自动重新分配: 是")
        print(f"   创建后自动启动: 是")
        print()
        
        # 参数模式需要额外提供飞书凭证
        if not args.app_id or not args.app_secret:
            print("❌ 克隆模式需要 --app-id 和 --app-secret 参数（目标Profile的新飞书配置）")
            print("   或不带参数使用交互式向导")
            return 1
        
        cloner = ProfileCloner(
            source_profile=args.source,
            target_profile=args.target,
            new_app_id=args.app_id,
            new_app_secret=args.app_secret,
            enable_systemd=not args.no_systemd,
            copy_projects=False,  # 默认不复制项目目录
            auto_start=True  # T3-005: 创建后自动启动
        )
        result = cloner.clone()
        
        if result.get("success"):
            print(f"✅ 克隆成功！")
            return 0
        else:
            print(f"❌ 克隆失败")
            return 1
    else:
        # 启动交互式克隆向导（v4.1 4步流程）
        print("  📋 启动交互式克隆向导...")
        print()
        form = FormEngine()
        try:
            success, state = form.run_clone()
            if not success:  # 用户取消
                print("  ❌ 克隆已取消")
                return 1
        except KeyboardInterrupt:
            print("\n  ⚠️  用户中断")
            return 1
        
        # 使用表单结果克隆Profile
        print(f"\n🚀 开始克隆 Profile: {state.source_profile} -> {state.profile_name}")
        
        cloner = ProfileCloner(
            source_profile=state.source_profile,
            target_profile=state.profile_name,
            new_app_id=state.app_id,
            new_app_secret=state.app_secret,
            enable_systemd=True,  # v4.1: 默认自动启动
            copy_projects=False,
            auto_start=True
        )
        result = cloner.clone()
        
        if result.get("success"):
            print(f"\n✅ Profile 克隆成功！")
            return 0
        else:
            error = result.get("error", "未知错误")
            print(f"\n❌ Profile 克隆失败: {error}")
            return 1


def cmd_check(args):
    """纯净性检查命令"""
    if not args.name:
        print("❌ 请提供Profile名称")
        return 1

    print(f"🔍 检查 Profile 纯净性: {args.name}")

    checker = PurityChecker(args.name, deployed=args.deployed)
    passed, results = checker.check_all()

    print(checker.get_summary())

    return 0 if passed else 1


def cmd_list(args):
    """列出所有项目命令"""
    print("📋 所有 Hermes Profile 项目:")
    print("-" * 60)

    projects = get_all_projects()

    if not projects:
        print("   暂无项目")
        return 0

    for i, proj in enumerate(projects, 1):
        status = "✅ 活跃" if proj.get("status") == "active" else "⏸️  非活跃"
        print(f"   {i}. {proj.get('name', 'N/A')}")
        print(f"      类型: {proj.get('type', 'N/A')}")
        print(f"      路径: {proj.get('path', 'N/A')}")
        print(f"      状态: {status}")
        print()

    print(f"   总计: {len(projects)} 个项目")
    return 0


def cmd_version(args):
    """显示版本命令"""
    print_banner()
    print("   版本: v4.7.1")
    print("   作者: Hermes HR Team")
    print("   发布: 2026-05-24")
    print("   阶段: 第四阶段 - 主Hermes集中约束 (v4.7.1 Path.home()修复+约束Plugin全兼容Profile Gateway)")
    print()
    print("   新增功能:")
    print("     ✅ 3个约束Plugin Path.home()→_plugin_dir — systemd环境下正常工作")
    print("     ✅ 3层约束Plugin同步到2个Profile + Git模板 (md5校验一致)")
    print("     ✅ 两个Profile Gateway: 16 found, 11 enabled, 0 WARNING")
    print("     ✅ 版本号同步 v4.7.0→v4.7.1 (pyproject.toml + CLI横幅 + Git tag)")
    print()
    return 0


def cmd_status(args):
    """TASK-019: 查看 Profile 运行状态"""
    from core.runtime_manager import ProfileRuntimeManager

    print("\n" + "=" * 70)
    print("📊 Profile 运行状态")
    print("=" * 70)

    if args.name:
        manager = ProfileRuntimeManager(args.name)
        status = manager.get_status()
        _print_status(status)
    else:
        all_status = ProfileRuntimeManager.list_all_status()
        for i, status in enumerate(all_status, 1):
            print(f"\n📍 Profile {i}: {status.name}")
            _print_status(status, indent=3)

    print()
    print("=" * 70)
    return 0


def _print_status(status, indent=0):
    """格式化打印 Profile 状态"""
    prefix = " " * indent
    status_icon = "✅" if status.is_running else "❌"
    print(f"{prefix}{status_icon} 运行状态: {'运行中' if status.is_running else '未运行'}")
    if status.pid:
        print(f"{prefix}   PID: {status.pid}")
    if status.port:
        print(f"{prefix}   端口: {status.port}")
    if status.memory_mb is not None:
        print(f"{prefix}   内存: {status.memory_mb:.1f} MB")
    if status.cpu_percent is not None:
        print(f"{prefix}   CPU: {status.cpu_percent:.1f}%")
    if status.uptime_seconds is not None:
        hours = int(status.uptime_seconds // 3600)
        minutes = int((status.uptime_seconds % 3600) // 60)
        print(f"{prefix}   运行时间: {hours} 小时 {minutes} 分钟")
    systemd_status = "✅ 启用" if status.systemd_enabled else "❌ 未启用"
    print(f"{prefix}   systemd: {systemd_status}")
    if status.systemd_enabled:
        systemd_active = "✅ 活跃" if status.systemd_active else "❌ 不活跃"
        print(f"{prefix}   systemd 状态: {systemd_active}")


def cmd_start(args):
    """TASK-020: 启动 Profile"""
    from core.runtime_manager import ProfileRuntimeManager

    print(f"\n🚀 启动 Profile: {args.name}")

    manager = ProfileRuntimeManager(args.name)
    success, msg = manager.start(use_systemd=not args.no_systemd)

    if success:
        print(f"✅ {msg}")
        status = manager.get_status()
        _print_status(status, indent=3)
        return 0
    else:
        print(f"❌ {msg}")
        return 1


def cmd_stop(args):
    """TASK-020: 停止 Profile"""
    from core.runtime_manager import ProfileRuntimeManager

    print(f"\n⏹️  停止 Profile: {args.name}")

    manager = ProfileRuntimeManager(args.name)
    success, msg = manager.stop()

    if success:
        print(f"✅ {msg}")
        return 0
    else:
        print(f"❌ {msg}")
        return 1


def cmd_restart(args):
    """TASK-020: 重启 Profile"""
    from core.runtime_manager import ProfileRuntimeManager

    print(f"\n🔄 重启 Profile: {args.name}")

    manager = ProfileRuntimeManager(args.name)
    success, msg = manager.restart()

    if success:
        print(f"✅ {msg}")
        status = manager.get_status()
        _print_status(status, indent=3)
        return 0
    else:
        print(f"❌ {msg}")
        return 1


def cmd_audit(args):
    """查看审计日志"""
    from core.runtime_manager import ProfileRuntimeManager

    print(f"\n📋 审计日志 - {args.name} (最近 {args.limit} 条)")
    print("=" * 70)

    manager = ProfileRuntimeManager(args.name)
    logs = manager.get_audit_logs(limit=args.limit)

    if not logs:
        print("   暂无审计日志")
        return 0

    for i, log in enumerate(reversed(logs), 1):
        timestamp = log.get("timestamp", "N/A")[:19] if isinstance(log.get("timestamp"), str) else "N/A"
        tool = log.get("tool", "N/A")
        allowed = log.get("allowed", "N/A")
        status_icon = "✅" if allowed else "🚫"
        print(f"\n{i}. [{timestamp}] {status_icon} {tool}")
        if "paths" in log and log["paths"]:
            for path in log["paths"]:
                print(f"       {path}")
        if "reason" in log and log["reason"]:
            print(f"       原因: {log['reason']}")
        if "user_id" in log and log["user_id"]:
            print(f"       用户: {log['user_id']}")

    print()
    print("=" * 70)
    return 0


def cmd_delete(args):
    """删除Profile及其约束规则
    
    删除流程：
    1. 先删除约束规则（自动备份）
    2. 停止Profile服务
    3. 删除Profile目录
    4. 删除项目目录
    """
    import shutil
    
    profile_name = args.name
    profile_path = Path.home() / ".hermes" / "profiles" / profile_name
    project_path = Path.home() / "projects" / profile_name
    
    print(f"\n🗑️  删除 Profile: {profile_name}")
    print("=" * 70)
    
    # 检查Profile是否存在
    if not profile_path.exists():
        print(f"❌ Profile不存在: {profile_name}")
        return 1
    
    # 确认提示
    if not args.force:
        print(f"\n⚠️  即将删除:")
        print(f"   Profile目录: {profile_path}")
        print(f"   项目目录: {project_path}")
        print(f"   约束规则: 自动备份后删除")
        print()
        confirm = input("确认删除？(yes/no): ").strip().lower()
        if confirm not in ["yes", "y"]:
            print("已取消删除")
            return 0
    
    print("\n📋 步骤 1/4: 删除约束规则...")
    try:
        backup = not args.no_backup
        removed = remove_profile_constraints(profile_name, backup=backup)
        if removed:
            print(f"   ✅ 约束规则已删除{'（已备份）' if backup else ''}")
        else:
            print(f"   ℹ️  未找到约束规则")
    except Exception as e:
        print(f"   ⚠️  删除约束规则失败: {e}")
    
    print("\n📋 步骤 2/4: 停止Profile服务...")
    try:
        from core.systemd_service import SystemdServiceManager
        manager = SystemdServiceManager(profile_name)
        manager.stop_service()
        manager.disable_service()
        manager.remove_service_file()
        print(f"   ✅ 服务已停止并卸载")
    except Exception as e:
        print(f"   ⚠️  停止服务失败: {e}")
    
    print("\n📋 步骤 3/4: 删除Profile目录...")
    try:
        if profile_path.exists():
            shutil.rmtree(profile_path)
            print(f"   ✅ Profile目录已删除")
        else:
            print(f"   ℹ️  Profile目录不存在")
    except Exception as e:
        print(f"   ❌ 删除Profile目录失败: {e}")
        return 1
    
    print("\n📋 步骤 4/4: 删除项目目录...")
    try:
        if project_path.exists():
            shutil.rmtree(project_path)
            print(f"   ✅ 项目目录已删除")
        else:
            print(f"   ℹ️  项目目录不存在")
    except Exception as e:
        print(f"   ⚠️  删除项目目录失败: {e}")
    
    print("\n" + "=" * 70)
    print(f"✅ Profile {profile_name} 已成功删除")
    print()
    return 0


def auto_deploy_check():
    """自动检测约束系统是否已部署到主hermes，未部署则自动部署
    
    这是"开箱即用"的核心机制——用户安装hermes-hr后第一次运行，
    就会自动完成所有约束组件的部署。
    """
    import shutil
    from datetime import datetime
    
    hermes_dir = Path.home() / ".hermes"
    plugins_dir = hermes_dir / "plugins"
    hooks_dir = hermes_dir / "hooks"
    constraints_dir = hermes_dir / "constraints"
    
    # 模板目录（通过模板解析器查找，支持 dev/install 两种模式）
    from utils.template_resolver import resolve_templates_dir
    template_base = resolve_templates_dir()
    
    # 需要部署的目标路径
    targets = [
        ("路径约束Plugin", 
         template_base / "plugins" / "path-constraint",
         plugins_dir / "hr-path-constraint"),
        ("Skill约束Plugin",
         template_base / "plugins" / "skill-constraint",
         plugins_dir / "hr-skill-constraint"),
        ("约束Hook",
         template_base / "hooks" / "hr-constraint-hook",
         hooks_dir / "hr-constraint-hook"),
    ]
    
    # 检查是否有缺失
    missing = []
    for name, src, dst in targets:
        if not dst.exists() or not (dst / "__init__.py").exists():
            missing.append((name, src, dst))
    
    if not missing:
        return  # 全部已部署，跳过
    
    print(f"\n🔧 检测到约束系统组件未部署，开始自动部署...")
    
    # 确保目录存在
    constraints_dir.mkdir(parents=True, exist_ok=True)
    (constraints_dir / "profiles").mkdir(exist_ok=True)
    (constraints_dir / "logs").mkdir(exist_ok=True)
    (constraints_dir / "config").mkdir(exist_ok=True)
    (constraints_dir / "templates").mkdir(exist_ok=True)
    plugins_dir.mkdir(parents=True, exist_ok=True)
    hooks_dir.mkdir(parents=True, exist_ok=True)
    
    for name, src, dst in missing:
        if not src.exists():
            print(f"   ⚠️  模板不存在，跳过: {src}")
            continue
        
        if dst.exists():
            shutil.rmtree(dst)
        
        shutil.copytree(src, dst, ignore=shutil.ignore_patterns("__pycache__"))
        print(f"   ✅ {name}已部署: {dst}")
    
    # 复制约束配置模板
    templates_src = template_base / "templates"
    templates_dst = constraints_dir / "templates"
    if templates_src.exists() and not templates_dst.exists():
        shutil.copytree(templates_src, templates_dst, dirs_exist_ok=True)
        print(f"   ✅ 约束配置模板已部署")
    
    # 部署全局config.yaml
    config_src = template_base / "config" / "config.yaml"
    config_dst = constraints_dir / "config" / "config.yaml"
    if config_src.exists() and not config_dst.exists():
        config_dst.parent.mkdir(parents=True, exist_ok=True)
        shutil.copy2(config_src, config_dst)
        print(f"   ✅ 全局约束配置已部署")
    
    # 创建全局启用配置
    global_config = constraints_dir / "global_config.json"
    if not global_config.exists():
        with open(global_config, 'w') as f:
            import json
            json.dump({
                "enabled": True,
                "auto_deployed_at": datetime.now().isoformat(),
                "auto_deployed_by": "hermes-hr auto_deploy_check"
            }, f, ensure_ascii=False, indent=2)
        print(f"   ✅ 全局约束配置已创建并启用")
    
    print(f"   🎉 自动部署完成！约束系统已就绪\n")


def cmd_profile(args):
    """展示Profile详情（v4.4.0）"""
    action = args.action
    profile_name = args.profile_name

    if action == "list":
        print(list_all_profiles())
        return 0
    elif action == "show":
        if not profile_name:
            print("  ❌ 请指定 Profile 名称")
            print("  用法: hermes-hr profile show <profile_name>")
            return 1
        detail = display_profile_detail(profile_name)
        print(detail)
        return 0

    return 1


def main():
    """主函数"""
    # 启动时自动检测并部署约束系统（开箱即用）
    auto_deploy_check()
    
    parser = argparse.ArgumentParser(
        description="Hermes HR Manager - Profile 创建与管理工具",
        formatter_class=argparse.RawDescriptionHelpFormatter,
        epilog="""
示例:
  hermes-hr create              # 交互式创建
  hermes-hr create --name my-bot --app-id cli_xxx --app-secret xxx
  hermes-hr clone --source old-bot --target new-bot
  hermes-hr check --name my-bot
  hermes-hr list
  hermes-hr deploy              # 部署约束系统
  hermes-hr deploy --force      # 强制重新部署
  hermes-hr deploy status       # 查看部署状态
        """
    )

    subparsers = parser.add_subparsers(dest="command", help="可用命令")

    # create 命令
    create_parser = subparsers.add_parser("create", help="创建新的Profile")
    create_parser.add_argument("--name", help="Profile名称")
    create_parser.add_argument("--app-id", help="飞书App ID")
    create_parser.add_argument("--app-secret", help="飞书App Secret")
    create_parser.add_argument("--no-systemd", action="store_true", help="不注册systemd服务")
    create_parser.add_argument("--security-level", default="standard", choices=["minimal", "standard", "admin", "custom"], help="安全限制级别（默认: standard）")
    create_parser.add_argument("--guide", action="store_true", help="（Agent模式）输出表单字段Schema，不执行创建")
    create_parser.add_argument("--guide-execute", nargs="?", const="-", default=None,
                               help="（Agent模式）执行向导：传JSON格式的答案，或传-从stdin读取")

    # clone 命令
    clone_parser = subparsers.add_parser("clone", help="克隆现有Profile（100%%一致复制）")
    clone_parser.add_argument("--source", help="源Profile名称（可选，不带参数则进入交互式）")
    clone_parser.add_argument("--target", help="目标Profile名称（可选，不带参数则进入交互式）")
    clone_parser.add_argument("--app-id", help="目标Profile的飞书App ID（克隆模式必需）")
    clone_parser.add_argument("--app-secret", help="目标Profile的飞书App Secret（克隆模式必需）")
    clone_parser.add_argument("--no-systemd", action="store_true", help="不注册systemd服务")
    clone_parser.add_argument("--guide", action="store_true", help="（Agent模式）输出表单字段Schema，不执行克隆")
    clone_parser.add_argument("--guide-execute", nargs="?", const="-", default=None,
                                help="（Agent模式）执行克隆向导：传JSON格式的答案，或传-从stdin读取")

    # check 命令
    check_parser = subparsers.add_parser("check", help="检查Profile纯净性")
    check_parser.add_argument("--name", required=True, help="Profile名称")
    check_parser.add_argument("--deployed", action="store_true", help="已部署模式：跳过已部署约束必然会冲突的检查项（plugins/hooks/skills/config/memories）")

    # list 命令
    subparsers.add_parser("list", help="列出所有项目")

    # version 命令
    subparsers.add_parser("version", help="显示版本信息")

    # profile 命令（Profile详情展示 v4.4.0）
    profile_parser = subparsers.add_parser("profile", help="查看Profile详情")
    profile_parser.add_argument("action", nargs="?", default="list", choices=["show", "list"],
                                help="show: 显示详情 | list: 列表（默认）")
    profile_parser.add_argument("profile_name", nargs="?", default=None, help="Profile名称（show模式必需）")
    
    # paths 命令（白名单管理）
    register_paths_commands(subparsers)
    register_constraints_commands(subparsers)
    register_quota_commands(subparsers)
    
    # deploy 命令（约束系统部署）
    deploy_parser = subparsers.add_parser("deploy", help="部署约束系统到主hermes")
    deploy_parser.add_argument("--force", action="store_true", help="强制重新部署")
    deploy_parser.add_argument("sub", nargs="?", choices=["status"], help="status: 查看部署状态")
    
    # ========== 运行时管理命令 ==========
    
    # status 命令
    status_parser = subparsers.add_parser("status", help="查看 Profile 运行状态")
    status_parser.add_argument("--name", help="Profile 名称（不指定则显示所有）")
    
    # start 命令
    start_parser = subparsers.add_parser("start", help="启动 Profile")
    start_parser.add_argument("--name", required=True, help="Profile 名称")
    start_parser.add_argument("--no-systemd", action="store_true", help="不使用 systemd")
    
    # stop 命令
    stop_parser = subparsers.add_parser("stop", help="停止 Profile")
    stop_parser.add_argument("--name", required=True, help="Profile 名称")
    
    # restart 命令
    restart_parser = subparsers.add_parser("restart", help="重启 Profile")
    restart_parser.add_argument("--name", required=True, help="Profile 名称")
    
    # audit 命令
    audit_parser = subparsers.add_parser("audit", help="查看审计日志")
    audit_parser.add_argument("--name", required=True, help="Profile 名称")
    audit_parser.add_argument("--limit", type=int, default=50, help="显示条数")

    # delete 命令
    delete_parser = subparsers.add_parser("delete", help="删除Profile及其约束规则")
    delete_parser.add_argument("--name", required=True, help="Profile 名称")
    delete_parser.add_argument("--force", action="store_true", help="强制删除，不提示确认")
    delete_parser.add_argument("--no-backup", action="store_true", help="不备份约束规则")

    args = parser.parse_args()

    if args.command is None:
        parser.print_help()
        return 0
    
    # 处理 paths 子命令
    if args.command == "paths":
        if args.paths_command is None:
            print("❌ 请指定 paths 子命令: list, add, remove")
            return 1
        return args.func(args)

    commands = {
        "create": cmd_create,
        "clone": cmd_clone,
        "check": cmd_check,
        "list": cmd_list,
        "version": cmd_version,
        "status": cmd_status,
        "start": cmd_start,
        "stop": cmd_stop,
        "restart": cmd_restart,
        "audit": cmd_audit,
        "delete": cmd_delete,
        "profile": cmd_profile,
        "constraints": lambda args: args.func(args) if hasattr(args, 'func') else print(
            "约束系统管理\n\n"
            "子命令:\n"
            "  list        列出所有Profile的约束配置\n"
            "  enable      全局启用约束系统\n"
            "  disable     全局禁用约束系统\n"
            "  apply       为Profile应用约束模板\n"
            "  path-add    添加路径到白名单\n"
            "  path-remove 从白名单移除路径\n"
            "  verify      验证约束系统是否正常工作\n"
        ),
        "quota": lambda args: args.func(args) if hasattr(args, 'func') else print(
            "资源配额管理\n\n"
            "子命令:\n"
            "  show <profile>    显示配额状态\n"
            "  set <profile> <type> <value>   设置配额\n"
            "  reset <profile>   重置为默认（无限制）\n"
            "  list              列出所有Profile的配额\n"
            "  check <profile>   检查配额是否允许执行\n"
            "  stats <profile>   显示使用统计\n"
        ),
        "deploy": lambda args: cmd_deploy(force=getattr(args, 'force', False)) if not getattr(args, 'sub', None) else cmd_deploy_status(),
    }

    if args.command in commands:
        return commands[args.command](args)
    else:
        parser.print_help()
        return 1


if __name__ == "__main__":
    sys.exit(main())
