"""
Hook 部署器

在创建 Profile 时自动部署 path_sandbox Hook 和其他必要的 Hook。

部署路径: src/utils/hook_deployer.py
"""

import shutil
from pathlib import Path
from typing import Dict, Tuple


class HookDeployer:
    """Hook 部署器"""
    
    def __init__(self, profile_name: str, profile_path: str = None):
        self.profile_name = profile_name
        if profile_path:
            self.profile_path = Path(profile_path)
        else:
            self.profile_path = Path.home() / ".hermes" / "profiles" / profile_name
        
        # Hook 模板目录
        self.hook_templates_dir = Path(__file__).parent.parent.parent / "scripts" / "hooks"
    
    def deploy_all(self) -> Dict:
        """部署所有 Hook"""
        results = {
            'deployed': [],
            'failed': []
        }
        
        # 1. 部署 path_sandbox Hook（核心沙箱）
        success, msg = self.deploy_path_sandbox()
        if success:
            results['deployed'].append({'name': 'path_sandbox Hook', 'message': msg})
        else:
            results['failed'].append({'name': 'path_sandbox Hook', 'message': msg})
        
        return results
    
    def deploy_path_sandbox(self) -> Tuple[bool, str]:
        """
        部署 path_sandbox Hook。
        
        从 scripts/hooks/path_sandbox/ 复制到 Profile 的 hooks/path_sandbox/ 目录。
        """
        try:
            source_dir = self.hook_templates_dir / "path_sandbox"
            target_dir = self.profile_path / "hooks" / "path_sandbox"
            
            if not source_dir.exists():
                return False, f"Hook 模板不存在: {source_dir}"
            
            # 确保 hooks 目录存在
            target_dir.parent.mkdir(parents=True, exist_ok=True)
            
            # 如果目标目录已存在，先删除（确保使用最新版本）
            if target_dir.exists():
                shutil.rmtree(target_dir)
            
            # 复制 Hook 文件
            shutil.copytree(source_dir, target_dir)
            
            # 创建 logs 目录
            logs_dir = self.profile_path / "logs"
            logs_dir.mkdir(exist_ok=True)
            
            return True, f"已部署到 {target_dir}"
        
        except Exception as e:
            return False, f"部署失败: {str(e)}"
    
    def verify_deployment(self) -> Tuple[bool, str]:
        """验证 Hook 部署是否正确"""
        required_files = [
            self.profile_path / "hooks" / "path_sandbox" / "hook.yaml",
            self.profile_path / "hooks" / "path_sandbox" / "handler.py",
        ]
        
        missing = []
        for f in required_files:
            if not f.exists():
                missing.append(str(f))
        
        if missing:
            return False, f"缺失文件: {', '.join(missing)}"
        
        return True, "所有 Hook 文件验证通过"
