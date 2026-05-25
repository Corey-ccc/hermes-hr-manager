"""
Hermes人事经理 - v3.x到v4.0数据迁移工具
将v3.x版本的Profile本地沙箱配置迁移到v4.0的集中式约束系统
"""

import os
import json
import shutil
from pathlib import Path
from datetime import datetime
from typing import Dict, List, Tuple, Optional, Any

# 约束文件存储路径
CONSTRAINTS_DIR = Path.home() / ".hermes" / "constraints"
PROFILES_DIR = CONSTRAINTS_DIR / "profiles"
OLD_PROFILES_DIR = Path.home() / ".hermes" / "profiles"

# 默认v4.0约束模板
DEFAULT_CONSTRAINTS = {
    "skill_constraints": {
        "enabled": True,
        "whitelist": ["hermes-hr-manager"],
        "blacklist": ["memory-vault", "token-optimize"]
    },
    "path_constraints": {
        "enabled": True,
        "allowed_paths": [
            "/home/*/.hermes/profiles/{profile_name}/**",
            "/home/*/projects/{profile_name}/**"
        ],
        "denied_paths": []
    }
}


def _ensure_dirs():
    """确保必要的目录存在"""
    CONSTRAINTS_DIR.mkdir(parents=True, exist_ok=True)
    PROFILES_DIR.mkdir(parents=True, exist_ok=True)
    (CONSTRAINTS_DIR / "logs").mkdir(parents=True, exist_ok=True)


def _backup_v3_config(profile_name: str) -> bool:
    """备份v3.x的配置"""
    backup_dir = CONSTRAINTS_DIR / "backup" / "v3" / profile_name
    backup_dir.mkdir(parents=True, exist_ok=True)
    
    profile_dir = OLD_PROFILES_DIR / profile_name
    
    # 需要备份的文件
    backup_files = [
        "plugins/hrm-path-sandbox/__init__.py",
        "config/sandbox_config.json",
        "constraints.json",
        ".hermes.json"
    ]
    
    for f in backup_files:
        src = profile_dir / f
        if src.exists():
            dst = backup_dir / f
            dst.parent.mkdir(parents=True, exist_ok=True)
            try:
                shutil.copy2(src, dst)
            except Exception as e:
                pass
    
    return True


def _detect_v3_sandbox(profile_name: str) -> Tuple[bool, Dict[str, Any]]:
    """检测Profile是否有v3.x的沙箱配置"""
    profile_dir = OLD_PROFILES_DIR / profile_name
    
    sandbox_info = {
        "has_path_sandbox": False,
        "has_skill_blacklist": False,
        "allowed_paths": [],
        "denied_paths": [],
        "skill_blacklist": [],
        "skill_whitelist": []
    }
    
    # 检查路径沙箱Plugin
    path_sandbox_file = profile_dir / "plugins" / "hrm-path-sandbox" / "__init__.py"
    if path_sandbox_file.exists():
        sandbox_info["has_path_sandbox"] = True
    
    # 检查沙箱配置文件
    sandbox_config_file = profile_dir / "config" / "sandbox_config.json"
    if sandbox_config_file.exists():
        try:
            with open(sandbox_config_file, 'r') as f:
                config = json.load(f)
                sandbox_info["allowed_paths"] = config.get("allowed_paths", [])
                sandbox_info["denied_paths"] = config.get("denied_paths", [])
        except Exception:
            pass
    
    # 检查旧的约束配置文件
    constraints_file = profile_dir / "constraints.json"
    if constraints_file.exists():
        try:
            with open(constraints_file, 'r') as f:
                config = json.load(f)
                sandbox_info["skill_blacklist"] = config.get("blacklist", [])
                sandbox_info["skill_whitelist"] = config.get("whitelist", [])
                if sandbox_info["skill_blacklist"] or sandbox_info["skill_whitelist"]:
                    sandbox_info["has_skill_blacklist"] = True
        except Exception:
            pass
    
    is_v3 = sandbox_info["has_path_sandbox"] or sandbox_info["has_skill_blacklist"]
    return is_v3, sandbox_info


def _migrate_to_v4(profile_name: str, sandbox_info: Dict[str, Any]) -> Dict[str, Any]:
    """将v3.x配置迁移到v4.0格式"""
    # 基于默认模板
    v4_constraints = {
        "profile_name": profile_name,
        "created_at": datetime.now().isoformat(),
        "updated_at": datetime.now().isoformat(),
        "migrated_from": "v3.x",
        "template": "migrated"
    }
    
    # 迁移Skill约束
    v4_constraints["skill_constraints"] = DEFAULT_CONSTRAINTS["skill_constraints"].copy()
    
    # 如果有v3的黑白名单，合并进去
    if sandbox_info["skill_whitelist"]:
        for skill in sandbox_info["skill_whitelist"]:
            if skill not in v4_constraints["skill_constraints"]["whitelist"]:
                v4_constraints["skill_constraints"]["whitelist"].append(skill)
    
    if sandbox_info["skill_blacklist"]:
        for skill in sandbox_info["skill_blacklist"]:
            if skill not in v4_constraints["skill_constraints"]["blacklist"]:
                v4_constraints["skill_constraints"]["blacklist"].append(skill)
    
    # 迁移路径约束
    v4_constraints["path_constraints"] = DEFAULT_CONSTRAINTS["path_constraints"].copy()
    
    # 如果有v3的路径配置，合并进去
    if sandbox_info["allowed_paths"]:
        for path in sandbox_info["allowed_paths"]:
            if path not in v4_constraints["path_constraints"]["allowed_paths"]:
                v4_constraints["path_constraints"]["allowed_paths"].append(path)
    
    if sandbox_info["denied_paths"]:
        for path in sandbox_info["denied_paths"]:
            if path not in v4_constraints["path_constraints"]["denied_paths"]:
                v4_constraints["path_constraints"]["denied_paths"].append(path)
    
    return v4_constraints


def _cleanup_v3_sandbox(profile_name: str, dry_run: bool = False) -> List[str]:
    """清理v3.x的沙箱文件"""
    profile_dir = OLD_PROFILES_DIR / profile_name
    
    # 需要清理的文件/目录
    cleanup_items = [
        "plugins/hrm-path-sandbox",
        "config/sandbox_config.json",
        "constraints.json"
    ]
    
    cleaned = []
    for item in cleanup_items:
        path = profile_dir / item
        if path.exists():
            if not dry_run:
                try:
                    if path.is_dir():
                        shutil.rmtree(path)
                    else:
                        path.unlink()
                    cleaned.append(str(item))
                except Exception:
                    pass
            else:
                cleaned.append(str(item))
    
    return cleaned


def migrate_profile(profile_name: str, dry_run: bool = False, cleanup: bool = False) -> Dict[str, Any]:
    """
    迁移单个Profile
    
    Args:
        profile_name: Profile名称
        dry_run: 是否只预览不实际执行
        cleanup: 是否清理v3.x沙箱文件
    
    Returns:
        迁移结果
    """
    _ensure_dirs()
    
    result = {
        "profile_name": profile_name,
        "success": False,
        "is_v3": False,
        "sandbox_info": {},
        "migrated_config": None,
        "cleaned_items": [],
        "backup_created": False,
        "message": ""
    }
    
    # 检测v3.x沙箱
    is_v3, sandbox_info = _detect_v3_sandbox(profile_name)
    result["is_v3"] = is_v3
    result["sandbox_info"] = sandbox_info
    
    if not is_v3:
        result["message"] = "未检测到v3.x沙箱配置，跳过迁移"
        result["success"] = True
        return result
    
    # 备份v3.x配置
    if not dry_run:
        _backup_v3_config(profile_name)
        result["backup_created"] = True
    
    # 转换为v4.0格式
    v4_config = _migrate_to_v4(profile_name, sandbox_info)
    result["migrated_config"] = v4_config
    
    # 保存v4.0配置
    if not dry_run:
        output_file = PROFILES_DIR / f"{profile_name}.json"
        with open(output_file, 'w') as f:
            json.dump(v4_config, f, indent=2, ensure_ascii=False)
    
    # 清理v3.x沙箱文件
    if cleanup:
        cleaned = _cleanup_v3_sandbox(profile_name, dry_run=dry_run)
        result["cleaned_items"] = cleaned
    
    result["success"] = True
    result["message"] = f"成功从v3.x迁移到v4.0集中约束系统"
    
    return result


def migrate_all_profiles(dry_run: bool = False, cleanup: bool = False) -> List[Dict[str, Any]]:
    """
    迁移所有Profile
    
    Args:
        dry_run: 是否只预览不实际执行
        cleanup: 是否清理v3.x沙箱文件
    
    Returns:
        所有Profile的迁移结果列表
    """
    results = []
    
    if not OLD_PROFILES_DIR.exists():
        return results
    
    for profile_dir in OLD_PROFILES_DIR.iterdir():
        if profile_dir.is_dir():
            result = migrate_profile(
                profile_dir.name,
                dry_run=dry_run,
                cleanup=cleanup
            )
            results.append(result)
    
    return results


def get_migration_summary(results: List[Dict[str, Any]]) -> Dict[str, Any]:
    """获取迁移摘要"""
    total = len(results)
    v3_count = sum(1 for r in results if r.get("is_v3"))
    success_count = sum(1 for r in results if r.get("success"))
    with_backup = sum(1 for r in results if r.get("backup_created"))
    with_cleanup = sum(1 for r in results if r.get("cleaned_items"))
    
    return {
        "total_profiles": total,
        "v3_profiles": v3_count,
        "success_count": success_count,
        "backup_count": with_backup,
        "cleanup_count": with_cleanup,
        "migrated_count": v3_count
    }


if __name__ == "__main__":
    import sys
    
    print("=" * 70)
    print("  Hermes人事经理 - v3.x到v4.0数据迁移工具")
    print("=" * 70)
    print()
    
    dry_run = "--dry-run" in sys.argv or "-n" in sys.argv
    cleanup = "--cleanup" in sys.argv or "-c" in sys.argv
    
    if dry_run:
        print("⚠️   预览模式（Dry-Run）：不会实际修改文件")
        print()
    
    print("🔍  正在扫描所有Profile...")
    print()
    
    results = migrate_all_profiles(dry_run=dry_run, cleanup=cleanup)
    summary = get_migration_summary(results)
    
    print("📊 迁移结果:")
    print(f"  总Profile数: {summary['total_profiles']}")
    print(f"  v3.x沙箱Profile数: {summary['v3_profiles']}")
    print(f"  成功迁移: {summary['migrated_count']}")
    print(f"  已备份: {summary['backup_count']}")
    print(f"  已清理v3.x文件: {summary['cleanup_count']}")
    print()
    
    if results:
        print("📋 详细结果:")
        for result in results:
            status = "✅" if result["success"] else "❌"
            v3_tag = "[v3.x]" if result["is_v3"] else "[新]"
            print(f"  {status} {v3_tag} {result['profile_name']}: {result['message']}")
            if result.get("cleaned_items"):
                print(f"      清理文件: {', '.join(result['cleaned_items'])}")
    
    print()
    print("=" * 70)
    if dry_run:
        print("  💡 预览完成。去掉 --dry-run 参数执行实际迁移")
    else:
        print("  ✅ 迁移完成！所有v3.x沙箱配置已迁移到集中约束系统")
    print("=" * 70)
