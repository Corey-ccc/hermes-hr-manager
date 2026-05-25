"""
Hermes人事经理 - 约束系统CLI命令
提供约束系统的部署、卸载、管理功能
"""

import os
import shutil
import click
import json
from pathlib import Path
from datetime import datetime

# 导入约束管理器
from src.core.constraint_manager import (
    add_profile_constraints,
    get_profile_constraints,
    update_profile_constraints,
    remove_profile_constraints,
    list_all_profiles_with_constraints,
    apply_template_to_profile,
    add_skill_to_whitelist,
    remove_skill_from_whitelist,
    add_path_to_allowed,
    add_path_to_denied,
    check_path_access,
    check_skill_access,
    get_constraints_summary,
    enable_profile_constraints,
    disable_profile_constraints,
    get_audit_logs,
    get_audit_statistics,
    clear_audit_logs,
    get_profile_config_hash_record,
    apply_profile_config_template,
    list_profile_config_templates,
    verify_profile_config_integrity,
    get_protected_configs,
    # v4.1 新增
    add_constraint_item,
    remove_constraint_item,
    reset_profile_constraints,
    get_profile_constraints_detail,
    # R4.3.4 新增
    verify_all_profiles_config_integrity,
    auto_restore_config,
    # v4.4.0 审计日志导出归档
    export_audit_logs,
    archive_audit_logs,
    # R4.4.3 版本管理
    constraint_version_list,
    constraint_version_rollback,
)

# 路径配置
HR_MANAGER_DIR = Path(__file__).parent.parent.parent
TEMPLATES_DIR = HR_MANAGER_DIR / "templates" / "constraints"
HERMES_DIR = Path.home() / ".hermes"
CONSTRAINTS_DIR = HERMES_DIR / "constraints"
PLUGINS_DIR = HERMES_DIR / "plugins"
MANIFEST_FILE = CONSTRAINTS_DIR / "deploy_manifest.json"


def _load_manifest() -> dict:
    """加载部署清单"""
    if MANIFEST_FILE.exists():
        with open(MANIFEST_FILE, 'r') as f:
            return json.load(f)
    return {"deployed_at": None, "files": [], "version": "1.0.0"}


def _save_manifest(manifest: dict):
    """保存部署清单"""
    CONSTRAINTS_DIR.mkdir(parents=True, exist_ok=True)
    with open(MANIFEST_FILE, 'w') as f:
        json.dump(manifest, f, indent=2, ensure_ascii=False)


@click.group()
def constraints():
    """约束系统管理命令"""
    pass


@constraints.command()
@click.option('--force', is_flag=True, help='强制覆盖现有文件')
def deploy(force):
    """部署约束系统到主Hermes"""
    
    click.echo("=" * 60)
    click.echo("🚀 开始部署约束系统")
    click.echo("=" * 60)
    
    # 检查是否已部署
    if MANIFEST_FILE.exists() and not force:
        click.echo("\n⚠️  约束系统似乎已部署过")
        click.echo("   使用 --force 参数强制重新部署")
        if not click.confirm("   是否继续部署？", default=True):
            return
    
    # 检查模板目录
    if not TEMPLATES_DIR.exists():
        click.echo(f"\n❌ 模板目录不存在: {TEMPLATES_DIR}")
        return
    
    deployed_files = []
    
    try:
        # 1. 确保目标目录存在
        CONSTRAINTS_DIR.mkdir(parents=True, exist_ok=True)
        (CONSTRAINTS_DIR / "profiles").mkdir(exist_ok=True)
        (CONSTRAINTS_DIR / "logs").mkdir(exist_ok=True)
        PLUGINS_DIR.mkdir(parents=True, exist_ok=True)
        
        click.echo("\n📁 目录结构已创建")
        
        # 2. 部署Skill约束Plugin
        src_skill = TEMPLATES_DIR / "plugins" / "skill-constraint"
        dst_skill = PLUGINS_DIR / "hr-manager-skill-constraint"
        
        if dst_skill.exists() and not force:
            click.echo(f"   ⚠️  Skill约束Plugin已存在，跳过: {dst_skill}")
        else:
            if dst_skill.exists():
                shutil.rmtree(dst_skill)
            shutil.copytree(src_skill, dst_skill)
            deployed_files.append(str(dst_skill))
            click.echo(f"   ✅ Skill约束Plugin已部署: {dst_skill}")
        
        # 3. 部署路径约束Plugin
        src_path = TEMPLATES_DIR / "plugins" / "path-constraint"
        dst_path = PLUGINS_DIR / "hr-manager-path-constraint"
        
        if dst_path.exists() and not force:
            click.echo(f"   ⚠️  路径约束Plugin已存在，跳过: {dst_path}")
        else:
            if dst_path.exists():
                shutil.rmtree(dst_path)
            shutil.copytree(src_path, dst_path)
            deployed_files.append(str(dst_path))
            click.echo(f"   ✅ 路径约束Plugin已部署: {dst_path}")
        
        # 4. 部署全局配置
        src_config = TEMPLATES_DIR / "config" / "config.yaml"
        dst_config = CONSTRAINTS_DIR / "config.yaml"
        
        if src_config.exists():
            if dst_config.exists() and not force:
                click.echo(f"   ⚠️  全局配置已存在，跳过: {dst_config}")
            else:
                shutil.copy2(src_config, dst_config)
                deployed_files.append(str(dst_config))
                click.echo(f"   ✅ 全局配置已部署: {dst_config}")
        
        # 5. 保存部署清单
        manifest = {
            "version": "1.0.0",
            "deployed_at": datetime.now().isoformat(),
            "deployed_by": "hr-manager constraints deploy",
            "files": deployed_files
        }
        _save_manifest(manifest)
        
        click.echo("\n" + "=" * 60)
        click.echo("🎉 约束系统部署完成！")
        click.echo("=" * 60)
        click.echo(f"\n📋 部署文件统计: {len(deployed_files)} 个文件")
        for f in deployed_files:
            click.echo(f"   - {f}")
        click.echo(f"\n📝 部署清单已保存: {MANIFEST_FILE}")
        click.echo("\n💡 下一步:")
        click.echo("   1. 重启Hermes使Plugin生效")
        click.echo("   2. 使用 'hr-manager constraints status' 检查状态")
        click.echo("   3. 创建Profile时会自动应用约束规则")
        
    except Exception as e:
        click.echo(f"\n❌ 部署失败: {e}")
        raise


@constraints.command()
def status():
    """检查约束系统状态"""
    
    summary = get_constraints_summary()
    deployed = summary["deployed"]
    
    click.echo("=" * 60)
    click.echo("📊 约束系统状态检查")
    click.echo("=" * 60)
    
    click.echo(f"\n🎯 部署状态: {'✅ 已部署' if deployed else '❌ 未部署'}")
    
    if deployed:
        manifest = _load_manifest()
        click.echo(f"   部署时间: {manifest.get('deployed_at', 'unknown')}")
        click.echo(f"   部署文件: {len(manifest.get('files', []))} 个")
        
        # 检查Plugin状态
        skill_plugin = PLUGINS_DIR / "hr-manager-skill-constraint" / "__init__.py"
        path_plugin = PLUGINS_DIR / "hr-manager-path-constraint" / "__init__.py"
        
        click.echo(f"\n🔌 Plugin状态:")
        click.echo(f"   Skill约束: {'✅ 存在' if skill_plugin.exists() else '❌ 缺失'}")
        click.echo(f"   路径约束: {'✅ 存在' if path_plugin.exists() else '❌ 缺失'}")
        
        # 显示Profile统计
        click.echo(f"\n👤 Profile约束:")
        click.echo(f"   已配置: {summary['profile_count']} 个")
        
        if summary['profile_count'] > 0:
            click.echo("\n   列表:")
            for p in summary.get('profiles', []):
                click.echo(f"     - {p}")
    
    click.echo("\n" + "=" * 60)
    if not deployed:
        click.echo("💡 使用 'hr-manager constraints deploy' 部署约束系统")


@constraints.command(name='list')
def list_profiles():
    """列出所有有约束规则的Profile"""
    
    profiles = list_all_profiles_with_constraints()
    
    click.echo("=" * 60)
    click.echo(f"👤 Profile约束列表 (共 {len(profiles)} 个)")
    click.echo("=" * 60)
    
    if not profiles:
        click.echo("\n   暂无Profile约束规则")
        return
    
    for profile in profiles:
        constraints = get_profile_constraints(profile)
        if constraints:
            template = constraints.get('template', 'unknown')
            skill_enabled = constraints.get('skill_constraints', {}).get('enabled', True)
            path_enabled = constraints.get('path_constraints', {}).get('enabled', True)
            all_enabled = skill_enabled and path_enabled
            
            status = "✅ 已启用" if all_enabled else "⚠️  部分禁用"
            
            click.echo(f"\n   {profile} [{template}] - {status}")
            
            # 显示白名单中的Skill（排除全局白名单）
            skill_whitelist = constraints.get('skill_constraints', {}).get('whitelist', [])
            global_whitelist = ["self-improving-agent"]  # 与Plugin中的配置一致
            local_whitelist = [s for s in skill_whitelist if s not in global_whitelist]
            
            if local_whitelist:
                click.echo(f"      Skill白名单: {', '.join(local_whitelist)}")
            if not skill_enabled:
                click.echo("      ⚠️  Skill约束已禁用")
            if not path_enabled:
                click.echo("      ⚠️  路径约束已禁用")


@constraints.command()
@click.argument('profile_name')
def show(profile_name):
    """查看指定Profile的约束规则详情"""
    
    constraints = get_profile_constraints(profile_name)
    
    if not constraints:
        click.echo(f"❌ Profile '{profile_name}' 没有约束规则")
        return
    
    click.echo("=" * 60)
    click.echo(f"📋 Profile: {profile_name} - 约束规则详情")
    click.echo("=" * 60)
    
    click.echo(f"\n📅 基本信息:")
    click.echo(f"   模板: {constraints.get('template', 'unknown')}")
    click.echo(f"   创建时间: {constraints.get('created_at', 'unknown')}")
    click.echo(f"   更新时间: {constraints.get('updated_at', 'unknown')}")
    
    click.echo(f"\n🔐 Skill约束:")
    skill = constraints.get('skill_constraints', {})
    click.echo(f"   状态: {'✅ 已启用' if skill.get('enabled', True) else '❌ 已禁用'}")
    click.echo(f"   白名单 ({len(skill.get('whitelist', []))}):")
    for s in skill.get('whitelist', []):
        if s == "self-improving-agent":
            click.echo(f"      🔒 {s} [全局白名单]")
        else:
            click.echo(f"      - {s}")
    click.echo(f"   黑名单 ({len(skill.get('blacklist', []))}):")
    for s in skill.get('blacklist', []):
        click.echo(f"      - {s}")
    
    click.echo(f"\n🛤️ 路径约束:")
    path = constraints.get('path_constraints', {})
    click.echo(f"   状态: {'✅ 已启用' if path.get('enabled', True) else '❌ 已禁用'}")
    click.echo(f"   允许路径 ({len(path.get('allowed_paths', []))}):")
    for p in path.get('allowed_paths', []):
        click.echo(f"      - {p}")
    click.echo(f"   禁止路径 ({len(path.get('denied_paths', []))}):")
    for p in path.get('denied_paths', []):
        click.echo(f"      - {p}")
    
    click.echo("\n" + "=" * 60)


@constraints.command()
@click.argument('profile_name')
@click.argument('template_name', default='default')
def apply_template(profile_name, template_name):
    """为Profile应用约束模板"""
    
    try:
        constraints = apply_template_to_profile(profile_name, template_name)
        click.echo(f"✅ 已为 Profile '{profile_name}' 应用模板 '{template_name}'")
        click.echo(f"   更新时间: {constraints['updated_at']}")
    except Exception as e:
        click.echo(f"❌ 应用模板失败: {e}")


@constraints.command(name='enable')
@click.argument('profile_name')
def enable_cmd(profile_name):
    """启用指定Profile的所有约束"""
    
    try:
        enable_profile_constraints(profile_name)
        click.echo(f"✅ 已启用 Profile '{profile_name}' 的所有约束")
    except Exception as e:
        click.echo(f"❌ 启用约束失败: {e}")


@constraints.command(name='disable')
@click.argument('profile_name')
def disable_cmd(profile_name):
    """禁用指定Profile的所有约束（调试用）"""
    
    try:
        disable_profile_constraints(profile_name)
        click.echo(f"⚠️  已禁用 Profile '{profile_name}' 的所有约束")
        click.echo("   调试完成后请记得重新启用！")
    except Exception as e:
        click.echo(f"❌ 禁用约束失败: {e}")


@constraints.command()
@click.option('--profile', '-p', help='指定Profile查看审计日志')
@click.option('--limit', '-n', default=50, help='显示最近N条记录（默认50）')
def audit(profile, limit):
    """查看约束系统审计日志"""
    
    logs = get_audit_logs(profile_name=profile, limit=limit)
    
    click.echo("=" * 60)
    if profile:
        click.echo(f"📋 审计日志 - Profile: {profile} (最近 {limit} 条)")
    else:
        click.echo(f"📋 审计日志 - 全部 (最近 {limit} 条)")
    click.echo("=" * 60)
    
    if not logs:
        click.echo("\n   暂无审计日志记录")
    else:
        click.echo(f"\n{'时间':<20} {'类型':<8} {'Profile':<20} {'结果':<6} {'详情'}")
        click.echo("-" * 100)
        
        for log in logs:
            ts = log.get('timestamp', '')[:19]
            constraint_type = log.get('constraint_type', '')
            profile_name = log.get('profile_name', '')
            result = "✅" if log.get('allowed') else "❌"
            detail = log.get('message', '')[:40]
            
            click.echo(f"{ts:<20} {constraint_type:<8} {profile_name:<20} {result:<6} {detail}")
    
    # 显示统计信息
    stats = get_audit_statistics(profile_name=profile)
    click.echo("\n" + "=" * 60)
    click.echo("📊 统计信息:")
    click.echo(f"   总记录数: {stats['total']}")
    click.echo(f"   放行: {stats['allowed']} ({stats['allowed_rate']:.1f}%)")
    click.echo(f"   拦截: {stats['blocked']} ({stats['blocked_rate']:.1f}%)")
    click.echo(f"   异常: {stats['error']}")
    click.echo("=" * 60)


@constraints.command(name='audit-clear')
@click.option('--profile', '-p', help='只清除指定Profile的日志')
@click.confirmation_option(prompt='确认要清除审计日志吗？此操作不可恢复！')
def audit_clear(profile):
    """清除约束系统审计日志"""
    
    try:
        count = clear_audit_logs(profile_name=profile)
        if profile:
            click.echo(f"✅ 已清除 Profile '{profile}' 的 {count} 条审计日志")
        else:
            click.echo(f"✅ 已清除全部 {count} 条审计日志")
    except Exception as e:
        click.echo(f"❌ 清除日志失败: {e}")


# ============================================
# R4.3 配置继承约束系统命令
# ============================================

@constraints.command(name='list-templates')
def list_templates_cmd():
    """列出所有可用的Profile配置模板"""
    
    templates = list_profile_config_templates()
    
    click.echo("=" * 60)
    click.echo("📋 可用Profile配置模板")
    click.echo("=" * 60)
    
    if not templates:
        click.echo("\n   暂无可用模板")
        return
    
    click.echo()
    for template_name in templates:
        template = load_profile_config_template(template_name)
        if template:
            desc = template.get('template_description', '')
            click.echo(f"  ✅ {template_name}")
            click.echo(f"     {desc}")
            click.echo()


@constraints.command(name='apply-template')
@click.argument('profile_name')
@click.argument('template_name', default='standard')
@click.option('--project-name', help='项目名称（用于替换模板变量）')
def apply_template_cmd(profile_name, template_name, project_name):
    """为Profile应用配置模板"""
    
    variables = {}
    if project_name:
        variables['project_name'] = project_name
    
    success, msg, config = apply_profile_config_template(profile_name, template_name, variables)
    
    if success:
        click.echo(f"✅ {msg}")
        click.echo(f"   Profile: {profile_name}")
        click.echo(f"   模板: {template_name}")
        click.echo(f"   配置项: {len(config)} 项")
    else:
        click.echo(f"❌ {msg}")


@constraints.command(name='verify-config')
@click.argument('profile_name')
@click.option('--config-file', help='当前配置文件路径（可选，用于对比）')
def verify_config_cmd(profile_name, config_file):
    """校验Profile配置完整性"""
    import json
    
    if config_file and os.path.exists(config_file):
        with open(config_file, 'r') as f:
            current_config = json.load(f)
    else:
        # 如果没有提供配置文件，使用模板重新生成作为参考
        hash_record = get_profile_config_hash_record(profile_name)
        if hash_record:
            template_name = hash_record.get('template_name', 'standard')
            template = load_profile_config_template(template_name)
            variables = {
                "profile_name": profile_name,
                "timestamp": hash_record.get('applied_at', '')
            }
            config_json = json.dumps(template.get("config", {}), ensure_ascii=False)
            for key, value in variables.items():
                config_json = config_json.replace(f"{{{key}}}", value)
            current_config = json.loads(config_json)
        else:
            click.echo(f"❌ 未找到 Profile '{profile_name}' 的配置哈希记录")
            click.echo("   请先使用 apply-template 应用配置模板")
            return
    
    integrity_ok, tampered_items = verify_profile_config_integrity(profile_name, current_config)
    
    click.echo("=" * 60)
    click.echo(f"🔍 配置完整性校验 - Profile: {profile_name}")
    click.echo("=" * 60)
    
    if integrity_ok:
        click.echo("\n   ✅ 配置完整性校验通过，未检测到篡改")
    else:
        click.echo("\n   ❌ 检测到配置被篡改！")
        click.echo("\n   篡改的配置项:")
        for item in tampered_items:
            click.echo(f"     ⚠️  {item}")
    
    # 显示哈希记录信息
    hash_record = get_profile_config_hash_record(profile_name)
    if hash_record:
        click.echo(f"\n   📋 哈希记录信息:")
        click.echo(f"      模板: {hash_record.get('template_name')}")
        click.echo(f"      应用时间: {hash_record.get('applied_at')}")
        click.echo(f"      配置哈希: {hash_record.get('config_hash')}")
    
    click.echo("\n" + "=" * 60)


@constraints.command(name='list-protected')
def list_protected_cmd():
    """列出所有禁止覆盖的配置项"""
    
    protected = get_protected_configs()
    
    click.echo("=" * 60)
    click.echo("🔒 禁止覆盖的配置项")
    click.echo("=" * 60)
    click.echo()
    
    for i, config in enumerate(protected, 1):
        click.echo(f"   {i}. {config}")
    
    click.echo()
    click.echo(f"   共 {len(protected)} 个受保护的配置项")
    click.echo("   这些配置项由主hermes统一管理，Profile无法修改")
    click.echo("=" * 60)


# ============================================
# v4.1 Click命令 - 单项约束管理
# ============================================

@constraints.command(name='show')
@click.argument('profile_name')
@click.argument('constraint_type', required=False, default=None)
def show_cmd(profile_name, constraint_type):
    """查看Profile约束详情"""
    detail = get_profile_constraints_detail(profile_name)

    if not detail["exists"]:
        click.echo('\n❌ Profile \'{}\' 的约束配置不存在'.format(profile_name))
        return

    click.echo('\n' + '=' * 60)
    click.echo('📋 约束详情 - ' + profile_name)
    click.echo('=' * 60)
    click.echo('   状态:     ' + ('✅ 已启用' if detail['enabled'] else '❌ 已禁用'))
    click.echo('   安全级别: ' + detail['security_level'])
    click.echo('   模板来源: ' + detail['template_name'])
    click.echo()

    constraints = detail["constraints"]

    if constraint_type:
        if constraint_type not in constraints:
            click.echo('❌ 无效约束类型: ' + constraint_type)
            return
        _print_constraint_type_click(constraint_type, constraints[constraint_type])
    else:
        for ctype, cdata in constraints.items():
            _print_constraint_type_click(ctype, cdata)

    click.echo('=' * 60)


def _print_constraint_type_click(ctype: str, cdata: dict):
    """打印单个约束类型详情 (click版)"""
    click.echo('  🏷️  ' + ctype)
    click.echo('      白名单: {} 条'.format(cdata['whitelist_count']))
    if cdata["whitelist"]:
        for item in cdata["whitelist"]:
            click.echo('        + ' + item)
    click.echo('      黑名单: {} 条'.format(cdata['blacklist_count']))
    if cdata["blacklist"]:
        for item in cdata["blacklist"]:
            click.echo('        - ' + item)


@constraints.command(name='add')
@click.argument('profile_name')
@click.argument('constraint_type')
@click.argument('item')
@click.option('--mode', default='whitelist', type=click.Choice(['whitelist', 'blacklist']), help='约束模式')
def add_cmd(profile_name, constraint_type, item, mode):
    """添加约束项到Profile"""
    try:
        result = add_constraint_item(profile_name, constraint_type, item, mode)
        if result:
            click.echo('✅ 约束项已添加: {}/{}/{}: {}'.format(profile_name, constraint_type, mode, item))
        else:
            click.echo('ℹ️  约束项已存在: ' + item)
    except Exception as e:
        click.echo('❌ 添加失败: ' + str(e))


@constraints.command(name='remove')
@click.argument('profile_name')
@click.argument('constraint_type')
@click.argument('item')
@click.option('--mode', default='whitelist', type=click.Choice(['whitelist', 'blacklist']), help='约束模式')
def remove_cmd(profile_name, constraint_type, item, mode):
    """从Profile移除约束项"""
    try:
        result = remove_constraint_item(profile_name, constraint_type, item, mode)
        if result:
            click.echo('✅ 约束项已移除: {}/{}/{}: {}'.format(profile_name, constraint_type, mode, item))
        else:
            click.echo('ℹ️  约束项不存在: ' + item)
    except Exception as e:
        click.echo('❌ 移除失败: ' + str(e))


@constraints.command(name='reset')
@click.argument('profile_name')
@click.option('--type', 'constraint_type', help='约束类型（不指定则重置全部）')
@click.confirmation_option(prompt='⚠️  确定要重置约束吗？')
def reset_cmd(profile_name, constraint_type):
    """重置Profile约束到默认值"""
    try:
        reset_profile_constraints(profile_name, constraint_type)
        if constraint_type:
            click.echo('✅ 约束已重置: {}/{}'.format(profile_name, constraint_type))
        else:
            click.echo('✅ 全部约束已重置: ' + profile_name)
    except Exception as e:
        click.echo('❌ 重置失败: ' + str(e))


if __name__ == '__main__':
    constraints()

# ═══════════════════════════════════════════════════════════
# R4.4.3 版本管理 + 一键同步 - argparse处理函数
# ═══════════════════════════════════════════════════════════

def cmd_constraints_version_list(args):
    """列出指定Profile的约束版本历史 (R4.4.3)"""
    profile_name = args.profile_name

    print("\n" + "=" * 70)
    print(f"📋 约束版本历史 - Profile: {profile_name}")
    print("=" * 70)

    try:
        versions = constraint_version_list(profile_name)

        if not versions:
            print("  ℹ️  暂无版本历史记录")
            return 0

        print(f"\n{'#':<4} {'版本号':<20} {'保存时间':<30} {'文件':<30}")
        print("-" * 84)

        for i, ver in enumerate(versions, 1):
            v = ver.get('version', '?')
            t = ver.get('saved_at', '?')[:19]
            f = ver.get('file', '?')
            print(f"{i:<4} {v:<20} {t:<30} {f:<30}")

        print(f"\n总共 {len(versions)} 个版本")
        print("\n💡 使用 `hr-manager constraints version-rollback <profile> [version]` 回滚")

    except Exception as e:
        print(f"❌ 获取版本历史失败: {e}")
        return 1

    return 0


def cmd_constraints_version_rollback(args):
    """回滚指定Profile的约束规则到历史版本 (R4.4.3)"""
    profile_name = args.profile_name
    version = args.version

    print("\n" + "=" * 70)
    if version:
        print(f"🔄 回滚约束规则 - Profile: {profile_name} → 版本: {version}")
    else:
        print(f"🔄 回滚约束规则 - Profile: {profile_name} → 上一版本")
    print("=" * 70)

    try:
        result = constraint_version_rollback(profile_name, version)

        rolled_back_from = result.get('rolled_back_from', 'unknown')
        updated_at = result.get('updated_at', 'unknown')

        print(f"\n  ✅ 回滚成功!")
        print(f"  📋 Profile: {profile_name}")
        print(f"  🔙 回滚自版本: {rolled_back_from}")
        print(f"  🕐 更新时间: {updated_at[:19] if len(updated_at) > 19 else updated_at}")

        # 显示当前的约束摘要
        skill = result.get('skill_constraints', {})
        path = result.get('path_constraints', {})
        print(f"\n  📊 当前约束摘要:")
        print(f"     Skill白名单: {len(skill.get('whitelist', []))} 项")
        print(f"     Skill黑名单: {len(skill.get('blacklist', []))} 项")
        print(f"     路径白名单: {len(path.get('allowed_paths', []))} 项")
        print(f"     路径黑名单: {len(path.get('denied_paths', []))} 项")

    except ValueError as e:
        print(f"\n  ❌ 回滚失败: {e}")
        return 1
    except Exception as e:
        print(f"\n  ❌ 回滚异常: {e}")
        return 1

    return 0


def cmd_constraints_sync(args):
    """一键同步约束规则 - 推送规则到主hermes拦截器并验证 (R4.4.3)"""
    profile_name = getattr(args, 'profile_name', None)
    all_profiles = getattr(args, 'all', False)

    print("\n" + "=" * 70)
    print("🔄 约束规则一键同步 - R4.4.3")
    print("=" * 70)

    try:
        # 获取要同步的Profiles
        if all_profiles:
            profiles = list_all_profiles_with_constraints()
            if not profiles:
                print("\n  ℹ️  暂无Profile约束规则")
                return 0
        elif profile_name:
            constraints = get_profile_constraints(profile_name)
            if not constraints:
                print(f"\n  ❌ Profile '{profile_name}' 没有约束规则")
                return 1
            profiles = [profile_name]
        else:
            print("\n  ❌ 请指定 --profile 或 --all")
            return 1

        success_count = 0
        fail_count = 0
        fail_details = []

        for pname in profiles:
            print(f"\n  📌 同步 {pname}...", end="")

            try:
                # 1. 重新读取约束文件，确保它存在且合法
                constraints = get_profile_constraints(pname)
                if not constraints:
                    fail_count += 1
                    fail_details.append(f"{pname}: 约束文件不存在或为空")
                    print(" ❌ (文件缺失)")
                    continue

                # 2. 验证约束数据的完整性
                skill = constraints.get('skill_constraints', {})
                path = constraints.get('path_constraints', {})

                if 'whitelist' not in skill and 'blacklist' not in skill:
                    print(" ⚠️ (Skill约束字段不完整)")
                if 'allowed_paths' not in path and 'denied_paths' not in path:
                    print(" ⚠️ (路径约束字段不完整)")

                # 3. 检查Plugin拦截器是否就绪
                from pathlib import Path
                HERMES_DIR = Path.home() / ".hermes"
                skill_plugin = HERMES_DIR / "plugins" / "hr-manager-skill-constraint" / "__init__.py"
                path_plugin = HERMES_DIR / "plugins" / "hr-manager-path-constraint" / "__init__.py"

                plugin_issues = []
                if not skill_plugin.exists():
                    plugin_issues.append("Skill约束插件缺失")
                if not path_plugin.exists():
                    plugin_issues.append("路径约束插件缺失")

                if plugin_issues:
                    print(f" ⚠️ ({', '.join(plugin_issues)})")
                else:
                    print(" ✅")

                # 4. 保存版本快照（标记此次同步）
                _save_sync_snapshot(pname, constraints)

                success_count += 1

            except Exception as e:
                fail_count += 1
                fail_details.append(f"{pname}: {e}")
                print(f" ❌ ({e})")

        # 汇总报告
        print("\n" + "=" * 70)
        print("📊 同步完成")
        print("=" * 70)
        print(f"\n  ✅ 成功: {success_count}")
        if fail_count > 0:
            print(f"  ❌ 失败: {fail_count}")
            for detail in fail_details:
                print(f"     - {detail}")

        if success_count > 0:
            print("\n  💡 约束规则已推送到插件拦截器")
            print("  💡 插件读文件模式，下次拦截检查自动生效（无需重启）")

    except Exception as e:
        print(f"\n  ❌ 同步异常: {e}")
        return 1

    return 0


def _save_sync_snapshot(profile_name: str, constraints: dict):
    """保存同步版本快照到约束目录"""
    from pathlib import Path
    CONSTRAINTS_DIR = Path.home() / ".hermes" / "constraints"
    snapshots_dir = CONSTRAINTS_DIR / "sync-snapshots"
    snapshots_dir.mkdir(parents=True, exist_ok=True)

    from datetime import datetime
    ts = datetime.now().strftime("%Y%m%d_%H%M%S")
    snapshot_file = snapshots_dir / f"{profile_name}.sync.{ts}.json"

    snapshot = {
        "_sync_version": ts,
        "_profile": profile_name,
        "_synced_at": datetime.now().isoformat(),
    }
    for k, v in constraints.items():
        if not k.startswith("_"):
            snapshot[k] = v

    with open(snapshot_file, 'w') as f:
        json.dump(snapshot, f, indent=2, ensure_ascii=False)


# ═══════════════════════════════════════════════════════════
# argparse注册（R4.4.3 增加版本管理+同步命令）
# ═══════════════════════════════════════════════════════════

def register_constraints_commands(subparsers):
    """注册约束管理子命令"""
    constraints_parser = subparsers.add_parser("constraints", help="约束系统管理")
    constraints_subparsers = constraints_parser.add_subparsers(dest="subcommand", help="约束管理命令")
    
    # constraints list - 列出所有约束
    list_parser = constraints_subparsers.add_parser("list", help="列出所有Profile的约束配置")
    list_parser.set_defaults(func=cmd_constraints_list)
    
    # constraints enable/disable - 启用/禁用约束系统
    enable_parser = constraints_subparsers.add_parser("enable", help="全局启用约束系统")
    enable_parser.set_defaults(func=cmd_constraints_enable)
    
    disable_parser = constraints_subparsers.add_parser("disable", help="全局禁用约束系统")
    disable_parser.set_defaults(func=cmd_constraints_disable)
    
    # constraints apply - 为Profile应用约束模板
    apply_parser = constraints_subparsers.add_parser("apply", help="为Profile应用约束模板")
    apply_parser.add_argument("profile_name", help="Profile名称")
    apply_parser.add_argument("--template", default="default", help="模板名称 (default/project/admin/restricted)")
    apply_parser.set_defaults(func=cmd_constraints_apply)
    
    # constraints path add/remove - 路径白名单管理
    path_add_parser = constraints_subparsers.add_parser("path-add", help="添加路径到白名单")
    path_add_parser.add_argument("profile_name", help="Profile名称")
    path_add_parser.add_argument("path", help="要添加的路径")
    path_add_parser.set_defaults(func=cmd_constraints_path_add)
    
    path_remove_parser = constraints_subparsers.add_parser("path-remove", help="从白名单移除路径")
    path_remove_parser.add_argument("profile_name", help="Profile名称")
    path_remove_parser.add_argument("path", help="要移除的路径")
    path_remove_parser.set_defaults(func=cmd_constraints_path_remove)
    
    # constraints verify - 验证约束系统是否生效
    verify_parser = constraints_subparsers.add_parser("verify", help="验证约束系统是否正常工作")
    verify_parser.set_defaults(func=cmd_constraints_verify)

    # === v4.1 新增命令 ===

    # constraints show <profile> [constraint_type] - 查看约束详情
    show_parser = constraints_subparsers.add_parser("show", help="查看Profile约束详情")
    show_parser.add_argument("profile_name", help="Profile名称")
    show_parser.add_argument("constraint_type", nargs="?", default=None, help="约束类型 (skill/path/plugin/tool/hook/script/agents/session/memory)")
    show_parser.set_defaults(func=cmd_constraints_show)

    # constraints add <profile> <type> <item> --mode whitelist|blacklist
    add_parser = constraints_subparsers.add_parser("add", help="添加约束项")
    add_parser.add_argument("profile_name", help="Profile名称")
    add_parser.add_argument("constraint_type", help="约束类型 (skill/path/plugin/tool/hook/script/agents/session/memory)")
    add_parser.add_argument("item", help="要添加的项")
    add_parser.add_argument("--mode", default="whitelist", choices=["whitelist", "blacklist"], help="约束模式 (默认: whitelist)")
    add_parser.set_defaults(func=cmd_constraints_add)

    # constraints remove <profile> <type> <item> --mode whitelist|blacklist
    remove_parser = constraints_subparsers.add_parser("remove", help="移除约束项")
    remove_parser.add_argument("profile_name", help="Profile名称")
    remove_parser.add_argument("constraint_type", help="约束类型 (skill/path/plugin/tool/hook/script/agents/session/memory)")
    remove_parser.add_argument("item", help="要移除的项")
    remove_parser.add_argument("--mode", default="whitelist", choices=["whitelist", "blacklist"], help="约束模式 (默认: whitelist)")
    remove_parser.set_defaults(func=cmd_constraints_remove)

    # constraints reset <profile> [--type TYPE|--all] - 重置约束
    reset_parser = constraints_subparsers.add_parser("reset", help="重置约束到默认值")
    reset_parser.add_argument("profile_name", help="Profile名称")
    reset_group = reset_parser.add_mutually_exclusive_group()
    reset_group.add_argument("--type", dest="constraint_type", help="约束类型 (skill/path/plugin/...)")
    reset_group.add_argument("--all", action="store_true", help="重置全部约束")
    reset_parser.set_defaults(func=cmd_constraints_reset)

    # constraints manage <profile> - 交互式约束管理（v4.4.0）
    manage_parser = constraints_subparsers.add_parser("manage", help="交互式约束管理（按类型逐项配置）")
    manage_parser.add_argument("profile_name", help="Profile名称")
    manage_parser.set_defaults(func=cmd_constraints_manage)

    # constraints audit-export <profile> [--format json|csv] [--output PATH] — 审计日志导出（v4.4.0）
    audit_export_parser = constraints_subparsers.add_parser("audit-export", help="导出审计日志到JSON/CSV")
    audit_export_parser.add_argument("profile_name", nargs="?", default=None, help="Profile名称（可选，不指定则导出全部）")
    audit_export_parser.add_argument("--format", default="json", choices=["json", "csv"], help="导出格式（默认: json）")
    audit_export_parser.add_argument("--output", default=None, help="输出文件路径（可选，自动生成）")
    audit_export_parser.set_defaults(func=cmd_audit_export)

    # constraints audit-archive [--days 30] — 审计日志归档（v4.4.0）
    audit_archive_parser = constraints_subparsers.add_parser("audit-archive", help="归档旧的审计日志文件")
    audit_archive_parser.add_argument("--days", type=int, default=30, help="归档多少天前的日志（默认: 30）")
    audit_archive_parser.add_argument("--profile", default=None, help="Profile名称（可选）")
    audit_archive_parser.set_defaults(func=cmd_audit_archive)

    # ═══════════════════════════════════════════════════════════
    # R4.4.3 版本管理 + 一键同步
    # ═══════════════════════════════════════════════════════════

    # constraints version-list <profile> — 查看版本历史
    ver_list_parser = constraints_subparsers.add_parser("version-list", help="查看指定Profile的约束版本历史 (R4.4.3)")
    ver_list_parser.add_argument("profile_name", help="Profile名称")
    ver_list_parser.set_defaults(func=cmd_constraints_version_list)

    # constraints version-rollback <profile> [version] — 回滚到历史版本
    ver_rollback_parser = constraints_subparsers.add_parser("version-rollback", help="回滚指定Profile的约束规则到历史版本 (R4.4.3)")
    ver_rollback_parser.add_argument("profile_name", help="Profile名称")
    ver_rollback_parser.add_argument("version", nargs="?", default=None, help="版本号（不指定则回滚到上一个版本）")
    ver_rollback_parser.set_defaults(func=cmd_constraints_version_rollback)

    # constraints sync —profile PROFILE|--all — 一键同步约束规则到拦截器
    sync_parser = constraints_subparsers.add_parser("sync", help="一键同步约束规则到主hermes拦截器并验证 (R4.4.3)")
    sync_group = sync_parser.add_mutually_exclusive_group(required=True)
    sync_group.add_argument("--profile", dest="profile_name", help="要同步的Profile名称")
    sync_group.add_argument("--all", action="store_true", help="同步所有Profile")
    sync_parser.set_defaults(func=cmd_constraints_sync)


# ============================================
# 约束管理命令实现
# ============================================

def cmd_constraints_list(args):
    """列出所有Profile的约束配置 (v4.1: 安全级别+完整约束状态)"""
    print("\n" + "="*70)
    print("📋 所有 Profile 约束配置")
    print("="*70)

    profiles_dir = Path.home() / ".hermes" / "constraints" / "profiles"

    if not profiles_dir.exists():
        print("  ℹ️  暂无Profile约束配置")
        return 0

    config_files = list(profiles_dir.glob("*.json"))

    if not config_files:
        print("  ℹ️  暂无Profile约束配置")
        return 0

    for cf in sorted(config_files):
        profile_name = cf.stem

        # 使用 get_profile_constraints_detail 获取详细信息
        detail = get_profile_constraints_detail(profile_name)

        if not detail["exists"]:
            print(f"\n  ⚠️  {profile_name} (无法加载详情)")
            continue

        enabled = detail["enabled"]
        security_level = detail["security_level"]

        status_icon = "✅" if enabled else "❌"

        # 统计各约束类型
        constraints = detail["constraints"]
        total_whitelist = sum(c["whitelist_count"] for c in constraints.values())
        total_blacklist = sum(c["blacklist_count"] for c in constraints.values())
        active_types = [t for t, c in constraints.items() if c["whitelist_count"] > 0 or c["blacklist_count"] > 0]

        print(f"\n  {status_icon} {profile_name}")
        print(f"     安全级别: {security_level}")
        print(f"     约束项:  白名单 {total_whitelist} 条 / 黑名单 {total_blacklist} 条")
        if active_types:
            print(f"     生效类型: {', '.join(active_types)}")
        else:
            print(f"     生效类型: (无)")

    print(f"\n  总计: {len(config_files)} 个 Profile")
    print("="*70)
    return 0


def cmd_constraints_enable(args):
    """全局启用约束系统"""
    global_config = Path.home() / ".hermes" / "constraints" / "global_config.json"
    
    if global_config.exists():
        with open(global_config, 'r') as f:
            config = json.load(f)
    else:
        config = {}
    
    config["enabled"] = True
    
    with open(global_config, 'w') as f:
        json.dump(config, f, ensure_ascii=False, indent=2)
    
    print("✅ 约束系统已全局启用")
    return 0


def cmd_constraints_disable(args):
    """全局禁用约束系统"""
    global_config = Path.home() / ".hermes" / "constraints" / "global_config.json"
    
    if global_config.exists():
        with open(global_config, 'r') as f:
            config = json.load(f)
    else:
        config = {}
    
    config["enabled"] = False
    
    with open(global_config, 'w') as f:
        json.dump(config, f, ensure_ascii=False, indent=2)
    
    print("⚠️  约束系统已全局禁用")
    return 0


def cmd_constraints_apply(args):
    """为Profile应用约束模板"""
    profile_name = args.profile_name
    template_name = args.template
    
    print(f"🔧 为 Profile '{profile_name}' 应用约束模板: {template_name}")
    
    templates_dir = Path.home() / ".hermes" / "constraints" / "templates"
    template_file = templates_dir / f"{template_name}.json"
    
    if not template_file.exists():
        print(f"❌ 模板不存在: {template_name}")
        print(f"   可用模板: {[f.stem for f in templates_dir.glob('*.json')]}")
        return 1
    
    with open(template_file, 'r') as f:
        template = json.load(f)
    
    # 保存Profile约束配置
    profiles_dir = Path.home() / ".hermes" / "constraints" / "profiles"
    profiles_dir.mkdir(exist_ok=True)
    
    profile_config = profiles_dir / f"{profile_name}.json"
    with open(profile_config, 'w') as f:
        json.dump(template, f, ensure_ascii=False, indent=2)
    
    print(f"✅ 约束模板已应用到 {profile_name}")
    return 0


def cmd_constraints_path_add(args):
    """添加路径到白名单"""
    profile_name = args.profile_name
    path = args.path
    
    profiles_dir = Path.home() / ".hermes" / "constraints" / "profiles"
    profile_config = profiles_dir / f"{profile_name}.json"
    
    if profile_config.exists():
        with open(profile_config, 'r') as f:
            config = json.load(f)
    else:
        config = {"enabled": True, "path_whitelist": []}
    
    if "path_whitelist" not in config:
        config["path_whitelist"] = []
    
    if path not in config["path_whitelist"]:
        config["path_whitelist"].append(path)
    
    profiles_dir.mkdir(exist_ok=True)
    with open(profile_config, 'w') as f:
        json.dump(config, f, ensure_ascii=False, indent=2)
    
    print(f"✅ 路径已添加到白名单: {path}")
    return 0


def cmd_constraints_path_remove(args):
    """从白名单移除路径"""
    profile_name = args.profile_name
    path = args.path
    
    profiles_dir = Path.home() / ".hermes" / "constraints" / "profiles"
    profile_config = profiles_dir / f"{profile_name}.json"
    
    if not profile_config.exists():
        print(f"❌ Profile 约束配置不存在: {profile_name}")
        return 1
    
    with open(profile_config, 'r') as f:
        config = json.load(f)
    
    if "path_whitelist" in config and path in config["path_whitelist"]:
        config["path_whitelist"].remove(path)
    
        with open(profile_config, 'w') as f:
            json.dump(config, f, ensure_ascii=False, indent=2)
        
        print(f"✅ 路径已从白名单移除: {path}")
    else:
        print(f"ℹ️  路径不在白名单中: {path}")
    
    return 0


def cmd_constraints_verify(args):
    """验证约束系统是否正常工作 — 全量检查：基础设施 + 每个Profile的9类约束完整性"""
    CONSTRAINT_SECTIONS = [
        "skill_constraints", "path_constraints", "plugin_constraints",
        "tool_constraints", "hook_constraints", "script_constraints",
        "agents_constraints", "session_constraints", "memory_constraints",
    ]
    SECTION_LABELS = {
        "skill_constraints": "Skill约束",
        "path_constraints": "路径约束",
        "plugin_constraints": "Plugin约束",
        "tool_constraints": "工具约束",
        "hook_constraints": "Hook约束",
        "script_constraints": "脚本约束",
        "agents_constraints": "Agent配置约束",
        "session_constraints": "会话隔离约束",
        "memory_constraints": "记忆隔离约束",
    }

    print("\n" + "=" * 70)
    print("🔍 约束系统全量验证")
    print("=" * 70)

    passed, failed = 0, 0
    details = []

    def _check(name, ok):
        nonlocal passed, failed
        if ok:
            passed += 1
            details.append(("  ✅", name))
        else:
            failed += 1
            details.append(("  ❌", name))

    # ── 第一组：基础设施 ──
    print("\n┌─ 基础设施验证")
    HOOK_DIR = Path.home() / ".hermes" / "hooks" / "hr-constraint-hook"
    hook_exists = HOOK_DIR.exists() and (HOOK_DIR / "handler.py").exists()
    _check("约束Hook已部署", hook_exists)

    for plugin_name in ["hr-path-constraint", "hr-skill-constraint"]:
        p = Path.home() / ".hermes" / "plugins" / plugin_name
        _check(f"Plugin '{plugin_name}' 已部署", p.exists() and (p / "__init__.py").exists())

    gcfg = Path.home() / ".hermes" / "constraints" / "global_config.json"
    _check("全局配置存在 (global_config.json)", gcfg.exists())

    if hook_exists:
        with open(HOOK_DIR / "handler.py") as f:
            content = f.read()
        _check("Hook函数签名 handle(event_type, context)", "def handle(event_type, context)" in content)
        hook_yaml = HOOK_DIR / "HOOK.yaml"
        if hook_yaml.exists():
            with open(hook_yaml) as f:
                yaml_content = f.read()
            _check("HOOK.yaml注册正确 (events: agent:step)", "agent:step" in yaml_content)
        else:
            _check("HOOK.yaml文件存在", False)

    templates_dir = Path.home() / ".hermes" / "profile_templates"
    _check("约束模板目录 ~/.hermes/profile_templates/", templates_dir.exists())
    if templates_dir.exists():
        for tf in ["standard.yaml", "restricted.yaml", "minimal.yaml"]:
            _check(f"模板文件 {tf} 存在", (templates_dir / tf).exists())

    # ── 第二组：每Profile约束Section完整性 ──
    print("\n┌─ 每Profile约束Section完整性验证")
    profiles_dir = Path.home() / ".hermes" / "constraints" / "profiles"
    if profiles_dir.exists():
        profile_files = [pf for pf in profiles_dir.iterdir() if pf.suffix == ".json"]
        if not profile_files:
            _check("存在已部署的Profile约束配置", False)
        else:
            _check(f"存在 {len(profile_files)} 个Profile约束配置", True)
            for pf in sorted(profile_files):
                pname = pf.stem
                try:
                    with open(pf) as f:
                        data = json.load(f)
                except (json.JSONDecodeError, OSError):
                    _check(f"[Profile {pname}] 约束JSON文件有效", False)
                    continue

                _check(f"[Profile {pname}] enabled=True", data.get("enabled", False))
                missing = [s for s in CONSTRAINT_SECTIONS if s not in data]
                if missing:
                    names = ", ".join(SECTION_LABELS.get(m, m) for m in missing)
                    _check(f"[Profile {pname}] 缺少 {len(missing)} 个: {names}", False)
                else:
                    _check(f"[Profile {pname}] 全部9类约束Section完整", True)

                for section in CONSTRAINT_SECTIONS:
                    sec = data.get(section, {})
                    label = SECTION_LABELS[section]
                    if not isinstance(sec, dict):
                        _check(f"[Profile {pname}] {label} 格式无效", False)
                        continue
                    sec_enabled = sec.get("enabled", False)
                    _check(f"[Profile {pname}] {label} 已启用", bool(sec_enabled))
    else:
        _check("约束Profiles目录存在", False)

    print("\n" + "=" * 70)
    total = passed + failed
    if failed == 0:
        print(f"✅ 全量验证通过！{passed}/{total} 项检查全部通过")
    else:
        print(f"⚠️  验证完成：{passed} ✅ / {failed} ❌  (共 {total} 项)")
    print("=" * 70)

    print("\n详细结果:")
    for icon, name in details:
        print(f"{icon} {name}")

    return 0 if failed == 0 else 1


def cmd_constraints_show(args):
    """查看Profile约束详情 (v4.1)"""
    profile_name = args.profile_name
    constraint_type = args.constraint_type

    detail = get_profile_constraints_detail(profile_name)

    if not detail["exists"]:
        print(f"\n❌ Profile '{profile_name}' 的约束配置不存在")
        print("   请先使用 `hermes-hr constraints apply` 为Profile应用约束模板")
        return 1

    print("\n" + "=" * 70)
    print(f"📋 约束详情 - {profile_name}")
    print("=" * 70)
    print(f"   状态:     {'✅ 已启用' if detail['enabled'] else '❌ 已禁用'}")
    print(f"   安全级别: {detail['security_level']}")
    print(f"   模板来源: {detail['template_name']}")
    print()

    constraints = detail["constraints"]

    if constraint_type:
        # 只显示指定类型
        if constraint_type not in constraints:
            valid_types = ", ".join(constraints.keys())
            print(f"❌ 无效约束类型: {constraint_type}")
            print(f"   有效类型: {valid_types}")
            return 1
        _print_constraint_type(profile_name, constraint_type, constraints[constraint_type])
    else:
        # 显示所有类型
        for ctype, cdata in constraints.items():
            _print_constraint_type(profile_name, ctype, cdata)

    print("=" * 70)
    return 0


def cmd_constraints_manage(args):
    """交互式约束管理（v4.4.0）"""
    profile_name = args.profile_name

    detail = get_profile_constraints_detail(profile_name)
    if not detail["exists"]:
        print(f"\n❌ Profile '{profile_name}' 的约束配置不存在")
        print("   请先使用 `hermes-hr constraints apply` 为Profile应用约束模板")
        return 1

    print("\n" + "=" * 70)
    print(f"🔧 交互式约束管理 - {profile_name}")
    print("=" * 70)

    constraints = detail["constraints"]
    type_names = sorted(constraints.keys())

    while True:
        print(f"\n  当前 Profile: {profile_name}（{'✅ 已启用' if detail['enabled'] else '❌ 已禁用'}）")
        print("\n  ┌──────┬─────────────────────────┬──────────┬──────────┐")
        print("  │ 序号 │ 约束类型                │ 白名单   │ 黑名单   │")
        print("  ├──────┼─────────────────────────┼──────────┼──────────┤")
        for i, ctype in enumerate(type_names, 1):
            c = constraints[ctype]
            print(f"  │ {i:<4} │ {ctype:<23} │ {c['whitelist_count']:<8} │ {c['blacklist_count']:<8} │")
        print("  ├──────┼─────────────────────────┼──────────┼──────────┤")
        print("  │ A    │ 显示全部详情            │          │          │")
        print("  │ Q    │ 退出管理                │          │          │")
        print("  └──────┴─────────────────────────┴──────────┴──────────┘")

        choice = input(f"\n  请选择要管理的约束类型（1-{len(type_names)}/A/Q）: ").strip().upper()

        if choice == "Q":
            print("\n  ✅ 交互式约束管理已退出")
            break
        elif choice == "A":
            for ctype in type_names:
                _print_constraint_type(profile_name, ctype, constraints[ctype])
            continue
        else:
            try:
                idx = int(choice) - 1
                if idx < 0 or idx >= len(type_names):
                    print(f"  ❌ 无效选择，请输入 1-{len(type_names)}")
                    continue
                ctype = type_names[idx]
            except ValueError:
                print(f"  ❌ 无效输入，请输入 1-{len(type_names)}/A/Q")
                continue

        # 管理单个约束类型
        cdata = constraints[ctype]
        _manage_single_constraint(profile_name, ctype, cdata)

        # 刷新约束数据
        detail = get_profile_constraints_detail(profile_name)
        constraints = detail["constraints"]

    return 0


def _manage_single_constraint(profile_name: str, ctype: str, cdata: dict):
    """管理单个约束类型的交互子菜单"""
    while True:
        print(f"\n  ─── 🏷️  管理: {ctype} ───")
        print(f"      白名单: {cdata['whitelist_count']} 条")
        for item in cdata["whitelist"]:
            print(f"        + {item}")
        print(f"      黑名单: {cdata['blacklist_count']} 条")
        for item in cdata["blacklist"]:
            print(f"        - {item}")
        print()
        print("      ┌──────┬──────────────────────────────────┐")
        print("      │ 序号 │ 操作                             │")
        print("      ├──────┼──────────────────────────────────┤")
        print("      │ 1    │ 添加白名单项                     │")
        print("      │ 2    │ 添加黑名单项                     │")
        print("      │ 3    │ 移除白名单项                     │")
        print("      │ 4    │ 移除黑名单项                     │")
        print("      │ 5    │ 清空白名单                       │")
        print("      │ 6    │ 清空黑名单                       │")
        print("      │ B    │ 返回上级菜单                     │")
        print("      └──────┴──────────────────────────────────┘")
        sub_choice = input("  请选择操作 (1-6/B): ").strip().upper()

        if sub_choice == "B":
            break
        elif sub_choice == "1":
            item = input("  输入要添加的白名单项: ").strip()
            if item:
                add_constraint_item(profile_name, ctype, item, "whitelist")
                cdata = get_profile_constraints_detail(profile_name)["constraints"][ctype]
        elif sub_choice == "2":
            item = input("  输入要添加的黑名单项: ").strip()
            if item:
                add_constraint_item(profile_name, ctype, item, "blacklist")
                cdata = get_profile_constraints_detail(profile_name)["constraints"][ctype]
        elif sub_choice == "3":
            if not cdata["whitelist"]:
                print("  ℹ️  白名单为空，无需移除")
                continue
            print("  白名单项:")
            for i, item in enumerate(cdata["whitelist"], 1):
                print(f"    {i}. {item}")
            idx = input("  选择要移除的序号: ").strip()
            try:
                item = cdata["whitelist"][int(idx) - 1]
                remove_constraint_item(profile_name, ctype, item, "whitelist")
                cdata = get_profile_constraints_detail(profile_name)["constraints"][ctype]
            except (ValueError, IndexError):
                print("  ❌ 无效序号")
        elif sub_choice == "4":
            if not cdata["blacklist"]:
                print("  ℹ️  黑名单为空，无需移除")
                continue
            print("  黑名单项:")
            for i, item in enumerate(cdata["blacklist"], 1):
                print(f"    {i}. {item}")
            idx = input("  选择要移除的序号: ").strip()
            try:
                item = cdata["blacklist"][int(idx) - 1]
                remove_constraint_item(profile_name, ctype, item, "blacklist")
                cdata = get_profile_constraints_detail(profile_name)["constraints"][ctype]
            except (ValueError, IndexError):
                print("  ❌ 无效序号")
        elif sub_choice == "5":
            confirm = input("  ⚠️  确认清空白名单? (y/N): ").strip().lower()
            if confirm == "y":
                for item in list(cdata["whitelist"]):
                    remove_constraint_item(profile_name, ctype, item, "whitelist")
                cdata = get_profile_constraints_detail(profile_name)["constraints"][ctype]
                print("  ✅ 白名单已清空")
        elif sub_choice == "6":
            confirm = input("  ⚠️  确认清空黑名单? (y/N): ").strip().lower()
            if confirm == "y":
                for item in list(cdata["blacklist"]):
                    remove_constraint_item(profile_name, ctype, item, "blacklist")
                cdata = get_profile_constraints_detail(profile_name)["constraints"][ctype]
                print("  ✅ 黑名单已清空")
        else:
            print("  ❌ 无效输入")


def cmd_audit_export(args):
    """导出审计日志（v4.4.0）"""
    profile_name = args.profile_name
    fmt = getattr(args, 'format', 'json')
    output_path = getattr(args, 'output', None)

    print(f"\n  📦 导出审计日志")
    print(f"     Profile:   {profile_name or '全部'}")
    print(f"     格式:      {fmt}")
    print(f"     输出路径:  {output_path or '自动生成'}")

    try:
        result_path = export_audit_logs(
            profile_name=profile_name,
            output_format=fmt,
            output_path=output_path,
        )
        if result_path:
            return 0
        return 1
    except Exception as e:
        print(f"\n  ❌ 导出失败: {e}")
        return 1


def cmd_audit_archive(args):
    """归档审计日志（v4.4.0）"""
    days = args.days
    profile_name = getattr(args, 'profile', None)

    print(f"\n  📦 归档审计日志")
    print(f"     归档天数:  {days}天前")
    print(f"     Profile:   {profile_name or '全部'}")

    try:
        result = archive_audit_logs(days_old=days, profile_name=profile_name)
        return 0
    except Exception as e:
        print(f"\n  ❌ 归档失败: {e}")
        return 1


def _print_constraint_type(profile_name: str, ctype: str, cdata: dict):
    """打印单个约束类型详情"""
    whitelist_name = "白名单"
    blacklist_name = "黑名单"

    print(f"  🏷️  {ctype}")
    print(f"      {whitelist_name}: {cdata['whitelist_count']} 条")
    if cdata["whitelist"]:
        for item in cdata["whitelist"]:
            print(f"        + {item}")
    print(f"      {blacklist_name}: {cdata['blacklist_count']} 条")
    if cdata["blacklist"]:
        for item in cdata["blacklist"]:
            print(f"        - {item}")


def cmd_constraints_add(args):
    """添加约束项 (v4.1)"""
    profile_name = args.profile_name
    constraint_type = args.constraint_type
    item = args.item
    mode = args.mode

    print(f"🔧 添加约束项")
    print(f"   Profile: {profile_name}")
    print(f"   类型:    {constraint_type}")
    print(f"   模式:    {mode}")
    print(f"   项:      {item}")

    try:
        result = add_constraint_item(profile_name, constraint_type, item, mode)
        if result:
            print(f"\n✅ 约束项已添加")
            print(f"   {profile_name}/{constraint_type}/{mode}: {item}")
            return 0
        else:
            print(f"\nℹ️  约束项已存在，无需重复添加")
            return 0
    except Exception as e:
        print(f"\n❌ 添加失败: {e}")
        return 1


def cmd_constraints_remove(args):
    """移除约束项 (v4.1)"""
    profile_name = args.profile_name
    constraint_type = args.constraint_type
    item = args.item
    mode = args.mode

    print(f"🔧 移除约束项")
    print(f"   Profile: {profile_name}")
    print(f"   类型:    {constraint_type}")
    print(f"   模式:    {mode}")
    print(f"   项:      {item}")

    try:
        result = remove_constraint_item(profile_name, constraint_type, item, mode)
        if result:
            print(f"\n✅ 约束项已移除")
            print(f"   {profile_name}/{constraint_type}/{mode}: {item}")
            return 0
        else:
            print(f"\nℹ️  约束项不存在，无需移除")
            return 0
    except Exception as e:
        print(f"\n❌ 移除失败: {e}")
        return 1


def cmd_constraints_reset(args):
    """重置约束到默认值 (v4.1)"""
    profile_name = args.profile_name
    constraint_type = args.constraint_type if not args.all else None

    if constraint_type:
        print(f"🔧 重置约束: {profile_name}/{constraint_type}")
    else:
        print(f"🔧 重置全部约束: {profile_name}")

    confirm = input(f"\n⚠️  确定要重置{'全部' if not constraint_type else ''}约束吗？(y/N): ")
    if confirm.lower() not in ("y", "yes"):
        print("   ❌ 已取消")
        return 1

    try:
        reset_profile_constraints(profile_name, constraint_type)
        if constraint_type:
            print(f"\n✅ 约束已重置: {profile_name}/{constraint_type}")
        else:
            print(f"\n✅ 全部约束已重置: {profile_name}")
        return 0
    except Exception as e:
        print(f"\n❌ 重置失败: {e}")
        return 1


@constraints.command(name="config-batch-verify")
@click.option("--auto-restore", is_flag=True, help="自动恢复有违规的Profile")
def cmd_config_batch_verify(auto_restore):
    """批量校验所有Profile的配置完整性 (R4.3.4)"""
    click.echo("=" * 60)
    click.echo("🔍 批量校验所有Profile的配置完整性")
    click.echo("=" * 60)
    click.echo()

    try:
        results = verify_all_profiles_config_integrity()

        total = len(results)
        violated = sum(1 for v in results.values() if v)
        compliant = total - violated

        click.echo()
        click.echo(f"📊 汇总: 共 {total} 个Profile, {compliant} 合规, {violated} 违规")

        if violated > 0:
            click.echo()
            click.echo("违规详情:")
            for pname, violations in sorted(results.items()):
                if violations:
                    click.echo(f"  ⚠️  {pname}:")
                    for v in violations[:5]:
                        click.echo(f"     - {v}")
                    if len(violations) > 5:
                        click.echo(f"     ... 还有 {len(violations)-5} 项")

            if auto_restore:
                click.echo()
                click.echo("🔄 开始自动恢复...")
                restored = 0
                failed = 0
                for pname, violations in sorted(results.items()):
                    if violations and not violations[0].startswith("["):
                        if auto_restore_config(pname):
                            restored += 1
                        else:
                            failed += 1
                click.echo(f"   恢复完成: {restored} 成功, {failed} 失败")

        return 0
    except Exception as e:
        click.echo(f"\\n❌ 批量校验失败: {e}")
        return 1


@constraints.command(name="config-auto-restore")
@click.argument("profile_name", required=False, default=None)
def cmd_config_auto_restore(profile_name):
    """自动恢复Profile配置到模板基线 (R4.3.4)"""
    if profile_name:
        click.echo(f"🔄 自动恢复Profile配置: {profile_name}")
        click.echo("=" * 40)

        if auto_restore_config(profile_name):
            click.echo(f"\\n✅ 配置已恢复: {profile_name}")
            return 0
        else:
            click.echo(f"\\n❌ 配置恢复失败: {profile_name}")
            return 1
    else:
        click.echo("📋 没有指定Profile，将扫描所有违规的Profile并逐一恢复")
        click.echo()
        results = verify_all_profiles_config_integrity()

        violated = [(p, v) for p, v in results.items() if v and not v[0].startswith("[")]
        if not violated:
            click.echo("\\n✅ 所有Profile均合规，无需恢复")
            return 0

        click.echo()
        click.echo(f"发现 {len(violated)} 个有违规记录的Profile:")
        for pname, v in violated:
            click.echo(f"  ⚠️  {pname}: {len(v)} 项违规")

        confirm = input(f"\\n是否恢复所有 {len(violated)} 个Profiles？(y/N): ")
        if confirm.lower() not in ("y", "yes"):
            click.echo("   ❌ 已取消")
            return 1

        restored = 0
        for pname, _ in violated:
            if auto_restore_config(pname):
                restored += 1

        click.echo(f"\\n恢复完成: {restored}/{len(violated)}")
        return 0
