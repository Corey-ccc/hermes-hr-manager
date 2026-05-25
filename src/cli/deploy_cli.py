"""hermes-hr deploy 命令

独立部署命令，将约束系统从项目模板复制到 ~/.hermes/。

功能：
- 部署 Hook 到 ~/.hermes/hooks/hr-constraint-hook/
- 部署 Plugin 到 ~/.hermes/plugins/hr-path-constraint/ 和 hr-skill-constraint/
- 创建 ~/.hermes/constraints/ 目录结构和全局配置
- 创建 /usr/local/bin/hermes-hr 软链接
- 验证部署完整性
- 提示 Gateway 重启

单独运行：
  hermes-hr deploy
"""

import os
import shutil
import stat
from datetime import datetime
from pathlib import Path
from utils.template_resolver import resolve_templates_dir, resolve_project_root

# 目标路径
HERMES_DIR = Path.home() / ".hermes"
PLUGINS_DIR = HERMES_DIR / "plugins"
HOOKS_DIR = HERMES_DIR / "hooks"
CONSTRAINTS_DIR = HERMES_DIR / "constraints"
SYMLINK_PATH = Path("/usr/local/bin/hermes-hr")


def print_header():
    print("=" * 60)
    print("🚀 Hermes HR Manager — 约束系统部署")
    print("=" * 60)


def print_summary(deployed, results):
    """打印部署摘要"""
    print()
    print("=" * 60)
    if deployed:
        print("🎉 约束系统部署完成！")
    else:
        print("⚠️  部分部署完成，存在问题")
    print("=" * 60)

    print(f"\n📋 部署摘要:")
    for name, status in results.items():
        icon = "✅" if status.get("success") else "❌"
        print(f"   {icon} {name}: {status.get('detail', '')}")

    if deployed:
        print(f"\n📝 部署清单已保存: {CONSTRAINTS_DIR / 'deploy_manifest.json'}")

    print("\n💡 下一步:")
    print("   1. 重启 Gateway: hermes <profile-name> gateway restart")
    print("   2. 验证状态: hermes-hr constraints verify")
    print("   3. 创建 Profile: hermes-hr create")


def _ensure_dir(path: Path, name: str = "") -> dict:
    """确保目录存在"""
    try:
        path.mkdir(parents=True, exist_ok=True)
        return {"success": True, "detail": f"已创建/确认: {path}"}
    except Exception as e:
        return {"success": False, "detail": str(e)}


def _copy_template(src: Path, dst: Path, force: bool = False) -> dict:
    """复制模板目录，跳过已存在的（除非 force）"""
    if not src.exists():
        return {"success": False, "detail": f"模板不存在: {src}"}

    if dst.exists():
        if not force:
            return {"success": True, "detail": f"已存在,跳过: {dst}"}
        shutil.rmtree(dst)

    shutil.copytree(src, dst, ignore=shutil.ignore_patterns("__pycache__"))
    return {"success": True, "detail": f"已部署: {dst}"}


def _copy_file(src: Path, dst: Path, force: bool = False) -> dict:
    """复制单个文件"""
    if not src.exists():
        return {"success": False, "detail": f"模板不存在: {src}"}

    if dst.exists() and not force:
        return {"success": True, "detail": f"已存在,跳过: {dst}"}

    dst.parent.mkdir(parents=True, exist_ok=True)
    shutil.copy2(src, dst)
    return {"success": True, "detail": f"已部署: {dst}"}


def _create_symlink() -> dict:
    """创建全局 CLI 软链接"""
    # 使用项目根目录下的 bin/hermes-hr
    project_root = resolve_project_root()
    target = project_root / "bin" / "hermes-hr"
    if not target.exists():
        return {"success": False, "detail": f"入口脚本不存在: {target}"}

    if SYMLINK_PATH.exists():
        if SYMLINK_PATH.resolve() == target:
            return {"success": True, "detail": f"软链接已存在: {SYMLINK_PATH} → {target}"}
        # 指向其他位置，需要更新
        SYMLINK_PATH.unlink()
    elif not SYMLINK_PATH.parent.exists():
        # /usr/local/bin 可能不存在，尝试创建
        try:
            SYMLINK_PATH.parent.mkdir(parents=True, exist_ok=True)
        except PermissionError:
            return {"success": False, "detail": f"无权限创建 {SYMLINK_PATH}，请手动: sudo ln -s {target} {SYMLINK_PATH}"}

    try:
        SYMLINK_PATH.symlink_to(target)
        return {"success": True, "detail": f"已创建: {SYMLINK_PATH} → {target}"}
    except PermissionError:
        return {"success": False, "detail": f"无权限写入 {SYMLINK_PATH.parent}，请手动: sudo ln -s {target} {SYMLINK_PATH}"}


def _create_global_config() -> dict:
    """部署全局约束配置"""
    global_config = CONSTRAINTS_DIR / "global_config.json"
    if global_config.exists():
        return {"success": True, "detail": f"已存在: {global_config}"}

    try:
        import json
        global_config.parent.mkdir(parents=True, exist_ok=True)
        with open(global_config, 'w') as f:
            json.dump({
                "enabled": True,
                "auto_deployed_at": datetime.now().isoformat(),
                "auto_deployed_by": "hermes-hr deploy"
            }, f, ensure_ascii=False, indent=2)
        return {"success": True, "detail": f"已创建: {global_config}"}
    except Exception as e:
        return {"success": False, "detail": str(e)}


def _ensure_constraint_dirs() -> dict:
    """确保约束目录结构完整"""
    try:
        for sub in ["profiles", "logs", "config", "templates", "rules", "config_hashes"]:
            (CONSTRAINTS_DIR / sub).mkdir(parents=True, exist_ok=True)
        return {"success": True, "detail": f"目录结构已创建: {CONSTRAINTS_DIR}"}
    except Exception as e:
        return {"success": False, "detail": str(e)}


def _save_manifest(results: dict):
    """保存部署清单"""
    import json
    manifest = {
        "version": "4.2.0",
        "deployed_at": datetime.now().isoformat(),
        "deployed_by": "hermes-hr deploy",
        "components": {k: v.get("detail", "") for k, v in results.items() if v.get("success")}
    }
    with open(CONSTRAINTS_DIR / "deploy_manifest.json", 'w') as f:
        json.dump(manifest, f, ensure_ascii=False, indent=2)


def cmd_deploy(force: bool = False) -> int:
    """执行部署（独立调用入口，不依赖 Click）"""
    print_header()

    template_base = resolve_templates_dir()
    if not template_base.exists():
        print(f"\n❌ 模板目录不存在: {template_base}")
        return 1

    results = {}

    # 1. 约束目录结构
    results["约束目录"] = _ensure_constraint_dirs()

    # 2. Hook
    results["约束Hook"] = _copy_template(
        template_base / "hooks" / "hr-constraint-hook",
        HOOKS_DIR / "hr-constraint-hook",
        force
    )

    # 3-9. 7个约束 Plugin
    PLUGIN_MAP = {
        "路径约束Plugin": ("path-constraint", "hr-path-constraint"),
        "Skill约束Plugin": ("skill-constraint", "hr-skill-constraint"),
        "工具约束Plugin": ("tool-constraint", "hr-tool-constraint"),
        "脚本约束Plugin": ("script-constraint", "hr-script-constraint"),
        "AGENTS约束Plugin": ("agents-constraint", "hr-agents-constraint"),
        "记忆约束Plugin": ("memory-constraint", "hr-memory-constraint"),
        "会话约束Plugin": ("session-constraint", "hr-session-constraint"),
    }
    for name, (template_name, plugin_name) in PLUGIN_MAP.items():
        results[name] = _copy_template(
            template_base / "plugins" / template_name,
            PLUGINS_DIR / plugin_name,
            force
        )

    # 5. 全局 config.yaml
    results["全局配置"] = _copy_file(
        template_base / "config" / "config.yaml",
        CONSTRAINTS_DIR / "config" / "config.yaml",
        force
    )

    # 6. 全局 global_config.json
    results["约束启用标记"] = _create_global_config()

    # 7. CLI 软链接
    results["CLI软链接"] = _create_symlink()

    # 8. 约束模板文件
    results["约束模板"] = _copy_template(
        template_base / "templates",
        CONSTRAINTS_DIR / "templates",
        force
    )

    all_success = all(r.get("success") for r in results.values())
    _save_manifest(results)
    print_summary(all_success, results)

    return 0 if all_success else 1


def cmd_deploy_status() -> int:
    """检查部署状态"""
    import json

    print("=" * 60)
    print("📊 约束系统部署状态")
    print("=" * 60)

    manifest_file = CONSTRAINTS_DIR / "deploy_manifest.json"
    deployed = manifest_file.exists()
    print(f"\n🎯 部署状态: {'✅ 已部署' if deployed else '❌ 未部署'}")

    if deployed:
        with open(manifest_file) as f:
            manifest = json.load(f)
        print(f"   部署时间: {manifest.get('deployed_at', 'unknown')}")
        print(f"   部署工具: {manifest.get('deployed_by', 'unknown')}")
        print(f"   组件数: {len(manifest.get('components', {}))}")

    # 检查各组件
    print(f"\n🔌 组件状态:")
    components = {
        "约束Hook": HOOKS_DIR / "hr-constraint-hook",
        "路径约束Plugin": PLUGINS_DIR / "hr-path-constraint",
        "Skill约束Plugin": PLUGINS_DIR / "hr-skill-constraint",
        "工具约束Plugin": PLUGINS_DIR / "hr-tool-constraint",
        "脚本约束Plugin": PLUGINS_DIR / "hr-script-constraint",
        "AGENTS约束Plugin": PLUGINS_DIR / "hr-agents-constraint",
        "记忆约束Plugin": PLUGINS_DIR / "hr-memory-constraint",
        "会话约束Plugin": PLUGINS_DIR / "hr-session-constraint",
        "约束目录": CONSTRAINTS_DIR,
        "CLI软链接": SYMLINK_PATH,
    }
    for name, path in components.items():
        ok = path.exists()
        print(f"   {'✅' if ok else '❌'} {name}: {'存在' if ok else '缺失'}")

    # 提示
    if not deployed:
        print(f"\n💡 使用 'hermes-hr deploy' 部署约束系统")
        return 1
    return 0