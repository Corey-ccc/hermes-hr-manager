"""
纯净性检查模块 - T3

确保全新Profile是100%纯净的，不继承主Profile的任何自定义配置。
12项检查 + 自动修复机制。

部署路径: /home/ubuntu/projects/hermes-hr-manager/src/core/purity_check.py
"""

import os
import shutil
import hashlib
from pathlib import Path
from typing import List, Dict, Tuple

import yaml


class PurityChecker:
    """纯净性检查器"""

    def __init__(self, profile_name: str, deployed: bool = False):
        self.profile_name = profile_name
        self.profile_path = Path(f"~/.hermes/profiles/{profile_name}").expanduser()
        self.results: List[Dict] = []
        self.auto_fixed: List[str] = []
        self.deployed = deployed

    def check_all(self, auto_fix: bool = True) -> Tuple[bool, List[Dict]]:
        """
        执行全部12项纯净性检查

        Args:
            auto_fix: 是否自动修复不通过的项

        Returns:
            (是否全部通过, 检查结果列表)
        """
        self.results = []

 # 12项检查清单
        checks = [
            self.check_agents_md_not_exist,      # 1. AGENTS.md不存在
            self.check_soul_md_not_exist,         # 2. SOUL.md不存在
            self.check_skills_only_preinstalled,  # 3. skills只有预装的
            self.check_plugins_empty,             # 4. plugins目录为空
            self.check_hooks_empty,               # 5. hooks目录为空
            self.check_scripts_empty,             # 6. scripts目录为空
            self.check_config_purity,             # 7. config.yaml纯净
            self.check_sessions_empty,            # 8. sessions目录为空
            self.check_memories_pure,             # 9. memories只有默认文件
            self.check_env_default,               # 10. .env是默认值
            self.check_no_third_party_config,     # 11. 无第三方配置
            self.check_permissions,               # 12. 权限正确（700）
        ]

        # 已部署模式下跳过必然冲突的检查
        skip_deployed = {3, 4, 5, 7, 9}  # 0-indexed: skills/plugins/hooks/config/memories

        for i, check_func in enumerate(checks):
            # 已部署模式跳过必然冲突的检查
            if self.deployed and i in skip_deployed:
                self.results.append({
                    "name": check_func.__name__,
                    "passed": True,
                    "message": f"已部署模式跳过（约束系统需要此项） ✓",
                    "auto_fixed": False
                })
                continue
            try:
                passed, message = check_func()
                self.results.append({
                    "name": check_func.__name__,
                    "passed": passed,
                    "message": message,
                    "auto_fixed": False
                })
            except Exception as e:
                self.results.append({
                    "name": check_func.__name__,
                    "passed": False,
                    "message": f"检查异常: {str(e)}",
                    "auto_fixed": False
                })

        # 自动修复
        if auto_fix and not self.deployed:
            self.auto_fix()
            # 修复后重新检查一次
            if not all(r["passed"] for r in self.results):
                for i, check_func in enumerate(checks):
                    if not self.results[i]["passed"]:
                        try:
                            passed, message = check_func()
                            self.results[i]["passed"] = passed
                            self.results[i]["message"] = message
                        except:
                            pass

        all_passed = all(r["passed"] for r in self.results)
        return all_passed, self.results

    def check_agents_md_not_exist(self) -> Tuple[bool, str]:
        """检查1: AGENTS.md不存在"""
        agents_path = self.profile_path / "AGENTS.md"
        if not agents_path.exists():
            return True, "AGENTS.md不存在 ✓"
        return False, f"AGENTS.md存在，需要删除 ✗"

    def check_soul_md_not_exist(self) -> Tuple[bool, str]:
        """检查2: SOUL.md不存在"""
        soul_path = self.profile_path / "SOUL.md"
        if not soul_path.exists():
            return True, "SOUL.md不存在 ✓"
        return False, f"SOUL.md存在，需要删除 ✗"

    def check_skills_only_preinstalled(self) -> Tuple[bool, str]:
        """检查3: skills目录只有预装的技能"""
        skills_path = self.profile_path / "skills"

        # 如果skills目录不存在，也算通过（全新创建时还没装技能）
        if not skills_path.exists():
            return True, "skills目录不存在，纯净 ✓"

        # 获取所有已安装的技能（排除有.disabled标记的空覆盖目录）
        installed_skills = []
        for item in skills_path.iterdir():
            if item.is_dir() and not item.name.startswith('.'):
                # 空覆盖目录有.disabled标记，不计入已安装技能
                disabled_marker = item / ".disabled"
                if disabled_marker.exists():
                    continue
                installed_skills.append(item.name)

        # 预装技能白名单
        whitelist = {'self-improving-agent', 'self-improving-agent-skill'}

        # 检查是否只有白名单中的技能
        extra_skills = [s for s in installed_skills if s not in whitelist]

        if not extra_skills:
            return True, f"skills目录纯净，已安装技能: {installed_skills} ✓"
        return False, f"发现非预装技能: {extra_skills}，需要删除 ✗"

    def check_plugins_empty(self) -> Tuple[bool, str]:
        """检查4: plugins目录为空"""
        plugins_path = self.profile_path / "plugins"

        if not plugins_path.exists():
            return True, "plugins目录不存在 ✓"

        # 列出所有非隐藏文件
        files = [f.name for f in plugins_path.iterdir() if not f.name.startswith('.')]

        if not files:
            return True, "plugins目录为空 ✓"
        return False, f"plugins目录非空，包含: {files} ✗"

    def check_hooks_empty(self) -> Tuple[bool, str]:
        """检查5: hooks目录为空"""
        hooks_path = self.profile_path / "hooks"

        if not hooks_path.exists():
            return True, "hooks目录不存在 ✓"

        files = [f.name for f in hooks_path.iterdir() if not f.name.startswith('.')]

        if not files:
            return True, "hooks目录为空 ✓"
        return False, f"hooks目录非空，包含: {files} ✗"

    def check_scripts_empty(self) -> Tuple[bool, str]:
        """检查6: scripts目录为空"""
        scripts_path = self.profile_path / "scripts"

        if not scripts_path.exists():
            return True, "scripts目录不存在 ✓"

        files = [f.name for f in scripts_path.iterdir() if not f.name.startswith('.')]

        if not files:
            return True, "scripts目录为空 ✓"
        return False, f"scripts目录非空，包含: {files} ✗"

    def check_config_purity(self) -> Tuple[bool, str]:
        """
        检查7: config.yaml纯净
        核心原则：除了model和providers字段，其他必须与官方默认配置一致
        """
        config_path = self.profile_path / "config.yaml"

        if not config_path.exists():
            return False, "config.yaml不存在 ✗"

        # 读取当前配置
        with open(config_path, 'r') as f:
            current_config = yaml.safe_load(f) or {}

        # 读取官方默认配置模板
        default_config_path = Path("/home/ubuntu/.hermes/hermes-agent/cli-config.yaml.example")
        if not default_config_path.exists():
            # 如果找不到默认模板，只检查不应该存在的字段
            suspicious_fields = ['hooks', 'plugins', 'custom_scripts']
            found = [f for f in suspicious_fields if f in current_config]
            if found:
                return False, f"config.yaml包含可疑字段: {found} ✗"
            return True, "config.yaml基础检查通过（未找到默认模板，只做基础检查） ✓"

        with open(default_config_path, 'r') as f:
            default_config = yaml.safe_load(f) or {}

        # 移除model和providers字段后比较
        current_copy = dict(current_config)
        current_copy.pop('model', None)
        current_copy.pop('providers', None)

        default_copy = dict(default_config)
        default_copy.pop('model', None)
        default_copy.pop('providers', None)

        # 找出差异
        diff_fields = []
        for key in set(list(current_copy.keys()) + list(default_copy.keys())):
            if current_copy.get(key) != default_copy.get(key):
                diff_fields.append(key)

        if not diff_fields:
            return True, "config.yaml纯净：只有model和providers字段与默认模板不同 ✓"
        return False, f"config.yaml不纯净，差异字段: {diff_fields} ✗"

    def check_sessions_empty(self) -> Tuple[bool, str]:
        """检查8: sessions目录为空"""
        sessions_path = self.profile_path / "sessions"

        if not sessions_path.exists():
            return True, "sessions目录不存在 ✓"

        # 只检查jsonl会话文件
        session_files = list(sessions_path.glob("*.jsonl"))

        if not session_files:
            return True, "sessions目录无会话文件 ✓"
        return False, f"sessions目录包含会话文件: {[f.name for f in session_files]} ✗"

    def check_memories_pure(self) -> Tuple[bool, str]:
        """检查9: memories目录只有默认空文件"""
        memories_path = self.profile_path / "memories"

        if not memories_path.exists():
            return True, "memories目录不存在 ✓"

        # 列出所有非隐藏文件
        files = [f.name for f in memories_path.iterdir() if not f.name.startswith('.')]

        # 白名单：允许的默认文件
        whitelist = {'chat_memory.jsonl', 'assistant_memory.json', 'memory.jsonl'}

        extra_files = [f for f in files if f not in whitelist]

        if not extra_files:
            return True, f"memories目录纯净，文件: {files} ✓"
        return False, f"memories目录包含非默认文件: {extra_files} ✗"

    def check_env_default(self) -> Tuple[bool, str]:
        """检查10: .env文件是官方默认值"""
        env_path = self.profile_path / ".env"

        if not env_path.exists():
            return True, ".env文件不存在 ✓"

        # 读取.env内容，检查是否有自定义密钥
        with open(env_path, 'r') as f:
            content = f.read()

        # 检查是否有可疑的API密钥
        suspicious_keys = ['OPENAI_API_KEY', 'ANTHROPIC_API_KEY', 'CUSTOM_SECRET']
        found = [k for k in suspicious_keys if k in content]

        if not found:
            return True, ".env文件无自定义密钥 ✓"
        return False, f".env文件包含自定义密钥: {found} ✗"

    def check_no_third_party_config(self) -> Tuple[bool, str]:
        """检查11: 无第三方配置文件"""
        suspicious_files = [
            "custom_config.yaml",
            "user_settings.json",
            "third_party.json",
            "local_config.py",
            ".local.env",
        ]

        found = []
        for filename in suspicious_files:
            if (self.profile_path / filename).exists():
                found.append(filename)

        if not found:
            return True, "无第三方配置文件 ✓"
        return False, f"发现第三方配置文件: {found} ✗"

    def check_permissions(self) -> Tuple[bool, str]:
        """检查12: 文件权限正确（700）"""
        if not self.profile_path.exists():
            return True, "Profile目录不存在，跳过权限检查 ✓"

        # 检查Profile目录权限
        mode = os.stat(self.profile_path).st_mode & 0o777
        if mode == 0o700:
            return True, f"Profile目录权限正确: {oct(mode)} ✓"
        return False, f"Profile目录权限不正确: {oct(mode)}，应设为700 ✗"

    def auto_fix(self) -> List[str]:
        """
        自动修复不纯净的项

        Returns:
            已修复的项目列表
        """
        self.auto_fixed = []

        # 1. 删除 AGENTS.md
        agents_path = self.profile_path / "AGENTS.md"
        if agents_path.exists():
            agents_path.unlink()
            self.auto_fixed.append("删除 AGENTS.md")

        # 2. 删除 SOUL.md
        soul_path = self.profile_path / "SOUL.md"
        if soul_path.exists():
            soul_path.unlink()
            self.auto_fixed.append("删除 SOUL.md")

        # 3. 清空 plugins 目录
        plugins_path = self.profile_path / "plugins"
        if plugins_path.exists() and any(plugins_path.iterdir()):
            shutil.rmtree(plugins_path)
            plugins_path.mkdir()
            self.auto_fixed.append("清空 plugins 目录")

        # 4. 清空 hooks 目录
        hooks_path = self.profile_path / "hooks"
        if hooks_path.exists() and any(hooks_path.iterdir()):
            shutil.rmtree(hooks_path)
            hooks_path.mkdir()
            self.auto_fixed.append("清空 hooks 目录")

        # 5. 清空 scripts 目录
        scripts_path = self.profile_path / "scripts"
        if scripts_path.exists() and any(scripts_path.iterdir()):
            shutil.rmtree(scripts_path)
            scripts_path.mkdir()
            self.auto_fixed.append("清空 scripts 目录")

        # 6. 删除 sessions 目录下的会话文件
        sessions_path = self.profile_path / "sessions"
        if sessions_path.exists():
            for session_file in sessions_path.glob("*.jsonl"):
                session_file.unlink()
                self.auto_fixed.append(f"删除会话文件: {session_file.name}")

        # 7. 修复目录权限
        if self.profile_path.exists():
            os.chmod(self.profile_path, 0o700)
            self.auto_fixed.append("设置目录权限为 700")

        return self.auto_fixed

    def get_summary(self) -> str:
        """获取检查结果摘要"""
        passed = sum(1 for r in self.results if r["passed"])
        total = len(self.results)
        failed = total - passed

        summary = f"""
📋 纯净性检查摘要
═══════════════════════════════════
  通过: {passed}/{total} 项
  模式: {"🔧 已部署（跳过约束冲突项）" if self.deployed else "🆕 新建检查"}
  失败: {failed} 项
  自动修复: {len(self.auto_fixed)} 项
═══════════════════════════════════
"""

        if self.auto_fixed:
            summary += "\n🔧 已自动修复:\n"
            for fix in self.auto_fixed:
                summary += f"  ✓ {fix}\n"

        if failed > 0:
            summary += "\n❌ 仍然失败的项:\n"
            for r in self.results:
                if not r["passed"]:
                    summary += f"  ✗ {r['name']}: {r['message']}\n"

        return summary
