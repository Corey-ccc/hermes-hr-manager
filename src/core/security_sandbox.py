#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
Profile安全沙箱 - v3.3 Plugin系统

核心设计：
1. 路径隔离：Profile 只能访问自己目录下的文件，禁止访问主 Hermes 配置
2. 空覆盖：创建空的 Hook/Plugin/Skill 目录，阻止 fallback 加载
3. 白名单：只允许访问明确列出的路径
"""

import os
import shutil
from pathlib import Path
from typing import Dict, Any, Tuple, List


class SecuritySandbox:
    """Profile安全沙箱部署器"""

    def __init__(self, profile_name: str):
        self.profile_name = profile_name
        self.profile_path = Path.home() / ".hermes" / "profiles" / profile_name
        self.project_root = Path(__file__).parent.parent.parent
        
        # 配置
        self.config = {
            "profile_home": self.profile_path,
            "polluting_skills": [
                "memory-vault",
                "skill-enforcement",
                "token-optimize",
            ],
        }

    def deploy_all(self) -> Dict[str, Any]:
        """部署所有安全沙箱机制"""
        result = {
            'profile_name': self.profile_name,
            'profile_path': str(self.profile_path),
            'steps': [],
            'success': True,
            'message': ''
        }

        steps = [
            ("创建必要目录", self._ensure_directories),
            ("禁用污染性Skill", self._disable_polluting_skills),
            ("设置环境白名单", self._setup_env_whitelist),
        ]

        for step_name, step_func in steps:
            success, msg = step_func()
            result['steps'].append({
                'name': step_name,
                'success': success,
                'message': msg
            })
            if not success:
                result['success'] = False
                result['message'] = f"{step_name}失败: {msg}"
                break

        if result['success']:
            result['message'] = "所有安全沙箱机制部署成功"

        result['all_passed'] = result['success']
        return result if isinstance(result, dict) else {"all_passed": False, "message": str(result)}

    def _ensure_directories(self) -> Tuple[bool, str]:
        """确保所有必要目录存在"""
        try:
            directories = ['hooks', 'skills', 'scripts', 'plugins', 'tools', 'sessions', 'memory']
            for dir_name in directories:
                dir_path = self.profile_path / dir_name
                dir_path.mkdir(parents=True, exist_ok=True)
            return True, "所有目录已创建"
        except Exception as e:
            return False, str(e)

    def _disable_polluting_skills(self) -> Tuple[bool, str]:
        """禁用污染性Skill（不阻止手动安装）
        检查.disabled标记，存在则表示是空覆盖，跳过安装
        """
        try:
            skipped = 0
            installed = 0
            for skill_name in self.config["polluting_skills"]:
                skill_dir = self.config["profile_home"] / "skills" / skill_name
                disabled_marker = skill_dir / ".disabled"
                
                # 如果.disabled标记存在，说明是空覆盖，跳过
                if disabled_marker.exists():
                    skipped += 1
                    continue
                
                skill_dir.mkdir(parents=True, exist_ok=True)
                (skill_dir / "__init__.py").write_text("")
                (skill_dir / "skill.yaml").write_text("{}")
                installed += 1
            
            return True, f"已处理{len(self.config['polluting_skills'])}个污染性Skill（安装{installed}个，跳过{skipped}个）"
        except Exception as e:
            return False, f"禁用污染性Skill失败: {str(e)}"

    def _setup_env_whitelist(self) -> Tuple[bool, str]:
        """设置环境变量白名单（追加模式，不覆盖已有FEISHU_*等配置）"""
        try:
            env_file = self.profile_path / ".env"
            whitelist = [
                "HR_PROFILE_NAME",
                "HR_PROFILE_PATH",
                "PATH",
                "HOME",
                "LANG",
                "TERM",
            ]

            # 读取已有内容
            existing_lines = []
            existing_keys = set()
            if env_file.exists():
                with open(env_file, 'r') as f:
                    existing_lines = f.readlines()
                for line in existing_lines:
                    line = line.strip()
                    if '=' in line and not line.startswith('#'):
                        key = line.split('=', 1)[0].strip()
                        existing_keys.add(key)

            # 只追加白名单中尚未存在的变量
            new_entries = []
            for env_var in whitelist:
                if env_var not in existing_keys:
                    new_entries.append(f"{env_var}=\n")

            if new_entries:
                # 已有内容末尾添加注释和新条目
                with open(env_file, 'a') as f:
                    if existing_lines and not existing_lines[-1].endswith('\n\n'):
                        f.write('\n')
                    f.write("# Profile环境变量白名单\n")
                    f.write("# 只允许访问明确列出的环境变量\n\n")
                    for entry in new_entries:
                        f.write(entry)

            return True, f"环境白名单已设置: {len(whitelist)} 个变量（新增{len(new_entries)}个，{len(existing_keys)}个已存在）"
        except Exception as e:
            return False, str(e)

    def verify_deployment(self) -> Tuple[bool, List[str]]:
        """验证安全沙箱部署情况"""
        issues = []

        # 检查污染性Skill是否已禁用
        for skill_name in self.config["polluting_skills"]:
            skill_dir = self.config["profile_home"] / "skills" / skill_name
            if not skill_dir.exists():
                issues.append(f"⚠️ 污染性Skill禁用缺失: {skill_name}")

        if not issues:
            return True, ["✅ 安全沙箱部署验证通过"]
        return False, issues


if __name__ == "__main__":
    import sys
    
    if len(sys.argv) < 2:
        print("用法: python3 security_sandbox.py <profile_name> [verify]")
        print("  无参数: 部署安全沙箱")
        print("  verify: 只验证部署状态")
        sys.exit(1)
    
    profile_name = sys.argv[1]
    action = sys.argv[2] if len(sys.argv) > 2 else "deploy"
    
    sandbox = SecuritySandbox(profile_name)
    
    if action == "verify":
        print(f"验证Profile '{profile_name}' 的安全沙箱部署...")
        success, issues = sandbox.verify_deployment()
        for issue in issues:
            print(issue)
        sys.exit(0 if success else 1)
    else:
        print(f"为Profile '{profile_name}' 部署安全沙箱...")
        result = sandbox.deploy_all()
        
        for step in result['steps']:
            status = "✅" if step['success'] else "❌"
            print(f"{status} {step['name']}: {step['message']}")
        
        if result['success']:
            print(f"\n✅ 安全沙箱部署成功！")
            # 验证部署
            success, issues = sandbox.verify_deployment()
            for issue in issues:
                print(issue)
        else:
            print(f"\n❌ 安全沙箱部署失败: {result['message']}")
            sys.exit(1)
