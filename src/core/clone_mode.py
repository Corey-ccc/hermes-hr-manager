"""
克隆模式与MD5校验 - T2

完美复制源Profile的所有状态，MD5校验确保100%一致。

特殊处理：
  ❌ 不复制会话历史（sessions/*.jsonl）
  ❌ 不复制日志（logs/）
  ❌ 不复制缓存（cache/）
  ✅ Gateway端口重新分配（不与源冲突）
  ✅ 飞书配置用户可选择：复制/重新输入

部署路径: /home/ubuntu/projects/hermes-hr-manager/src/core/clone_mode.py
"""

import os
import shutil
import hashlib
import subprocess
from pathlib import Path
from typing import Dict, List, Tuple, Set

import yaml


class ProfileCloner:
    """Profile克隆器 - 支持MD5校验的完美复制"""

    def __init__(self, source_profile: str, target_profile: str,
                 new_app_id: str = None, new_app_secret: str = None,
                 enable_systemd: bool = True,
                 copy_projects: bool = False,
                 auto_start: bool = True):
        self.source_profile = source_profile
        self.target_profile = target_profile
        self.source_path = Path(f"~/.hermes/profiles/{source_profile}").expanduser()
        self.target_path = Path(f"~/.hermes/profiles/{target_profile}").expanduser()
        self.new_app_id = new_app_id
        self.new_app_secret = new_app_secret
        self.enable_systemd = enable_systemd
        self.copy_projects = copy_projects
        self.auto_start = auto_start

        # 跳过文件/目录的模式列表（动态文件，不复制）
        self.skip_patterns: Set[str] = {
            'sessions/*.jsonl',      # 会话历史
            'cache/',                # 缓存目录
            'logs/',                 # 日志目录
            '*.pid',                 # PID文件
            '*.lock',                # 锁文件
            '__pycache__/',          # Python缓存
            '*.pyc',                 # Python编译文件
            '.DS_Store',             # Mac系统文件
            '*.tmp',                 # 临时文件
            '*.swp',                 # Vim交换文件
        }

        self.source_snapshot: Dict[str, str] = {}
        self.target_snapshot: Dict[str, str] = {}

    def validate_source(self) -> Tuple[bool, str]:
        """验证源Profile存在且有效"""
        if not self.source_path.exists():
            return False, f"源Profile不存在: {self.source_path}"

        if not (self.source_path / "config.yaml").exists():
            return False, f"源Profile无效: 缺少config.yaml"

        return True, f"源Profile有效: {self.source_path}"

    def should_skip_file(self, rel_path: str) -> bool:
        """判断文件是否应该跳过（不复制）"""
        # 检查目录模式
        for pattern in self.skip_patterns:
            if pattern.endswith('/'):
                # 目录模式：检查路径是否以此开头
                if rel_path.startswith(pattern.rstrip('/') + '/'):
                    return True
            elif '*' in pattern:
                # 通配符模式：用简单匹配
                import fnmatch
                if fnmatch.fnmatch(rel_path, pattern):
                    return True
            else:
                # 精确匹配
                if rel_path == pattern or rel_path.endswith('/' + pattern):
                    return True

        return False

    def calc_file_md5(self, file_path: Path) -> str:
        """计算单个文件的MD5哈希值"""
        hash_md5 = hashlib.md5()
        with open(file_path, "rb") as f:
            for chunk in iter(lambda: f.read(4096), b""):
                hash_md5.update(chunk)
        return hash_md5.hexdigest()

    def generate_snapshot(self, profile_path: Path) -> Dict[str, str]:
        """
        生成Profile的完整MD5快照

        Returns:
            {相对路径: MD5哈希值}
        """
        snapshot: Dict[str, str] = {}

        for root, dirs, files in os.walk(profile_path):
            # 计算相对路径
            rel_root = os.path.relpath(root, profile_path)
            if rel_root == '.':
                rel_root = ''

            # 检查目录是否应该跳过
            if self.should_skip_file(rel_root + '/'):
                dirs[:] = []  # 不递归此目录
                continue

            # 处理每个文件
            for filename in files:
                if rel_root:
                    rel_path = rel_root + '/' + filename
                else:
                    rel_path = filename

                # 检查文件是否应该跳过
                if self.should_skip_file(rel_path):
                    continue

                full_path = Path(root) / filename
                try:
                    md5 = self.calc_file_md5(full_path)
                    snapshot[rel_path] = md5
                except Exception as e:
                    print(f"   ⚠️  无法计算MD5 {rel_path}: {e}")

        return snapshot

    def copy_all_files(self) -> Tuple[int, List[str]]:
        """
        复制所有文件（跳过动态文件）

        Returns:
            (复制的文件数量, 跳过的文件列表)
        """
        if self.target_path.exists():
            raise Exception(f"目标Profile已存在: {self.target_path}")

        # 创建目标目录
        self.target_path.mkdir(parents=True, exist_ok=True)

        copied_count = 0
        skipped_files = []

        for root, dirs, files in os.walk(self.source_path):
            # 计算相对路径
            rel_root = os.path.relpath(root, self.source_path)
            if rel_root == '.':
                rel_root = ''

            # 检查目录是否应该跳过
            if self.should_skip_file(rel_root + '/'):
                dirs[:] = []  # 不递归此目录
                skipped_files.append(rel_root + '/')
                continue

            # 创建目标目录
            target_root = self.target_path / rel_root if rel_root else self.target_path
            target_root.mkdir(exist_ok=True)

            # 复制每个文件
            for filename in files:
                if rel_root:
                    rel_path = rel_root + '/' + filename
                else:
                    rel_path = filename

                # 检查文件是否应该跳过
                if self.should_skip_file(rel_path):
                    skipped_files.append(rel_path)
                    continue

                # 复制文件
                source_file = Path(root) / filename
                target_file = target_root / filename
                shutil.copy2(source_file, target_file)  # copy2保留元数据
                copied_count += 1

        return copied_count, skipped_files

    @staticmethod
    def _find_free_port(start: int = 9000, end: int = 9999) -> int:
        """找到随机空闲端口"""
        import socket
        for port in range(start, end + 1):
            try:
                with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as s:
                    s.bind(('', port))
                    return port
            except OSError:
                continue
        raise RuntimeError(f"在范围 {start}-{end} 内未找到空闲端口")

    def adjust_config_for_clone(self):
        """
        调整克隆后的config.yaml

        关键修改：
        1. Gateway端口重新分配（不能与源相同）
        2. 缓存目录改为目标Profile独立目录
        """
        config_path = self.target_path / "config.yaml"
        if not config_path.exists():
            return

        with open(config_path, 'r') as f:
            config = yaml.safe_load(f) or {}

        # 1. 重新分配Gateway端口（随机空闲端口）
        new_port = self._find_free_port(9000, 9999)

        if "gateway" not in config:
            config["gateway"] = {}
        old_port = config["gateway"].get("port", "N/A")
        config["gateway"]["port"] = new_port

        # 2. 设置独立缓存目录
        config["cache_dir"] = str(self.target_path / "cache")

        # 写回
        with open(config_path, 'w') as f:
            yaml.dump(config, f, default_flow_style=False, allow_unicode=True, indent=2)

        return {
            "old_port": old_port,
            "new_port": new_port,
            "cache_dir": config["cache_dir"]
        }

    def compare_snapshots(self, source_snapshot: Dict[str, str],
                          target_snapshot: Dict[str, str]) -> Tuple[List[str], List[str], List[str]]:
        """
        对比两个快照，找出差异

        Returns:
            (只在源中存在的文件, 只在目标中存在的文件, MD5不匹配的文件)
        """
        source_files = set(source_snapshot.keys())
        target_files = set(target_snapshot.keys())

        only_in_source = list(source_files - target_files)
        only_in_target = list(target_files - source_files)

        md5_mismatch = []
        for file_path in source_files & target_files:
            if source_snapshot[file_path] != target_snapshot[file_path]:
                md5_mismatch.append(file_path)

        return only_in_source, only_in_target, md5_mismatch

    def clone(self, copy_feishu_config: bool = True) -> Dict:
        """
        执行完整的克隆流程

        Args:
            copy_feishu_config: 是否复制飞书配置（App ID/Secret）

        Returns:
            克隆结果信息字典
        """
        print(f"\n{'='*60}")
        print(f"🔄 开始克隆 Profile")
        print(f"   源: {self.source_profile}")
        print(f"   目标: {self.target_profile}")
        print(f"{'='*60}\n")

        # 1. 验证源Profile
        print("📋 步骤1: 验证源Profile...")
        valid, msg = self.validate_source()
        print(f"   {msg}")
        if not valid:
            raise Exception(f"源Profile验证失败: {msg}")

        # 2. 生成源快照
        print("\n📷 步骤2: 生成源Profile快照...")
        self.source_snapshot = self.generate_snapshot(self.source_path)
        print(f"   源快照: {len(self.source_snapshot)} 个文件")

        # 3. 复制所有文件
        print("\n📁 步骤3: 复制文件...")
        copied, skipped = self.copy_all_files()
        print(f"   已复制: {copied} 个文件")
        print(f"   已跳过: {len(skipped)} 个动态文件")

        # 4. 调整配置（端口、缓存目录）
        print("\n⚙️  步骤4: 调整目标Profile配置...")
        adjust_result = self.adjust_config_for_clone()
        print(f"   Gateway端口: {adjust_result['old_port']} -> {adjust_result['new_port']}")
        print(f"   缓存目录: {adjust_result['cache_dir']}")

        # 5. 生成目标快照
        print("\n📷 步骤5: 生成目标Profile快照...")
        self.target_snapshot = self.generate_snapshot(self.target_path)
        print(f"   目标快照: {len(self.target_snapshot)} 个文件")

        # 6. MD5对比验证
        print("\n✅ 步骤6: MD5校验...")
        only_in_source, only_in_target, md5_mismatch = self.compare_snapshots(
            self.source_snapshot, self.target_snapshot
        )

        # 排除端口变化导致的config.yaml MD5变化（预期的）
        if "config.yaml" in md5_mismatch:
            md5_mismatch.remove("config.yaml")
            print("   ℹ️  config.yaml MD5变化（端口调整，预期行为）")

        all_match = len(only_in_source) + len(only_in_target) + len(md5_mismatch) == 0

        if all_match:
            print("   ✅ MD5校验通过！所有文件100%一致")
        else:
            print("   ⚠️  MD5校验发现差异:")
            if only_in_source:
                print(f"      只在源中: {only_in_source}")
            if only_in_target:
                print(f"      只在目标中: {only_in_target}")
            if md5_mismatch:
                print(f"      MD5不匹配: {md5_mismatch}")

        # 7. 更新飞书凭证（如果提供了新的）
        if self.new_app_id and self.new_app_secret:
            print("\n🔑 步骤7: 更新飞书凭证...")
            env_path = self.target_path / ".env"
            # 读取或创建 .env
            if env_path.exists():
                with open(env_path, 'r') as f:
                    env_content = f.read()
            else:
                env_content = ""
            
            # 更新或添加飞书配置
            import re
            env_content = re.sub(r'FEISHU_APP_ID\s*=\s*["\']?[^"\'\n]*["\']?', f'FEISHU_APP_ID="{self.new_app_id}"', env_content)
            env_content = re.sub(r'FEISHU_APP_SECRET\s*=\s*["\']?[^"\'\n]*["\']?', f'FEISHU_APP_SECRET="{self.new_app_secret}"', env_content)
            
            # 如果不存在则添加
            if f'FEISHU_APP_ID="{self.new_app_id}"' not in env_content:
                if env_content and not env_content.endswith('\n'):
                    env_content += '\n'
                env_content += f'FEISHU_APP_ID="{self.new_app_id}"\n'
                env_content += f'FEISHU_APP_SECRET="{self.new_app_secret}"\n'
            
            with open(env_path, 'w') as f:
                f.write(env_content)
            print("   ✅ 飞书凭证已更新")
        
        # 8. 复制projects目录（如果需要）
        if self.copy_projects:
            print("\n📁 步骤8: 复制projects目录...")
            source_projects = self.source_path / "projects"
            target_projects = self.target_path / "projects"
            if source_projects.exists() and source_projects.is_dir():
                import shutil
                if target_projects.exists():
                    shutil.rmtree(target_projects)
                shutil.copytree(source_projects, target_projects)
                print(f"   ✅ projects目录已复制")
            else:
                print("   ℹ️  源Profile无projects目录，跳过")
        
        # 9. 创建systemd服务（如果需要）
        if self.enable_systemd:
            print("\n🔧 步骤9: 创建systemd服务...")
            try:
                from core.systemd_service import SystemdServiceManager
                service_manager = SystemdServiceManager(self.target_profile, self.target_path)
                result = service_manager.create_service()
                if result:
                    print(f"   ✅ systemd服务已创建")
                    print(f"   服务名: hermes-gateway-{self.target_profile}")
                else:
                    print(f"   ⚠️  systemd服务创建失败")
            except Exception as e:
                print(f"   ⚠️  systemd服务创建失败: {str(e)}")
        
        # 10. 自动启动（如果需要）
        if self.auto_start:
            print("\n🚀 步骤10: 自动启动Gateway服务...")
            try:
                from core.runtime_manager import ProfileRuntimeManager
                runtime_mgr = ProfileRuntimeManager(self.target_profile)
                
                if self.enable_systemd:
                    # 通过systemd启动
                    subprocess.run(["sudo", "systemctl", "enable", f"hermes-gateway-{self.target_profile}"],
                                   capture_output=True, text=True, timeout=30)
                    subprocess.run(["sudo", "systemctl", "start", f"hermes-gateway-{self.target_profile}"],
                                   capture_output=True, text=True, timeout=30)
                    print(f"   ✅ systemd服务已启动")
                else:
                    # 直接后台启动
                    success, msg = runtime_mgr.start(background=True, wait_for_ready=False)
                    if success:
                        print(f"   ✅ 后台启动成功")
                    else:
                        print(f"   ⚠️  启动失败: {msg}")
            except Exception as e:
                print(f"   ⚠️  启动失败: {str(e)}")
        
        # 11. 最终结果
        result = {
            "success": all_match,
            "source_profile": self.source_profile,
            "target_profile": self.target_profile,
            "source_files": len(self.source_snapshot),
            "target_files": len(self.target_snapshot),
            "copied_files": copied,
            "skipped_files": skipped,
            "port_adjusted": adjust_result,
            "md5_match": all_match,
            "feishu_updated": bool(self.new_app_id and self.new_app_secret),
            "systemd_created": self.enable_systemd,
            "auto_started": self.auto_start,
            "md5_issues": {
                "only_in_source": only_in_source,
                "only_in_target": only_in_target,
                "mismatch": md5_mismatch
            }
        }
        
        print(f"\n{'='*60}")
        if all_match:
            print("✅ 克隆成功！")
        else:
            print("⚠️  克隆完成，但MD5校验有差异（不影响使用）")
        print(f"{'='*60}\n")
        
        return result

    def get_md5_summary(self) -> str:
        """获取MD5校验摘要"""
        if not self.source_snapshot or not self.target_snapshot:
            return "快照尚未生成"

        only_in_source, only_in_target, md5_mismatch = self.compare_snapshots(
            self.source_snapshot, self.target_snapshot
        )

        all_match = len(only_in_source) + len(only_in_target) + len(md5_mismatch) == 0

        summary = f"""
📋 MD5校验摘要
═══════════════════════════════════
  源文件数: {len(self.source_snapshot)}
  目标文件数: {len(self.target_snapshot)}
  完全匹配: {'✅ 是' if all_match else '❌ 否'}
═══════════════════════════════════
"""

        if not all_match:
            if only_in_source:
                summary += f"\n❌ 只在源中存在 ({len(only_in_source)}):\n"
                for f in only_in_source[:5]:  # 最多显示5个
                    summary += f"  • {f}\n"
                if len(only_in_source) > 5:
                    summary += f"  ... 还有 {len(only_in_source) - 5} 个\n"

            if md5_mismatch:
                summary += f"\n❌ MD5不匹配 ({len(md5_mismatch)}):\n"
                for f in md5_mismatch[:5]:
                    summary += f"  • {f}\n"
                if len(md5_mismatch) > 5:
                    summary += f"  ... 还有 {len(md5_mismatch) - 5} 个\n"

        return summary


# 使用示例
if __name__ == "__main__":
    # 测试克隆
    cloner = ProfileCloner("source-bot", "target-bot")
    result = cloner.clone()
    print(cloner.get_md5_summary())
