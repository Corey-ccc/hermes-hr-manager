"""
Profile 运行时管理器 - 状态监控、启动/停止、配置更新

包含：
- TASK-019: Profile 状态监控
- TASK-020: Profile 启动/停止管理
- TASK-021: Profile 配置更新
- 审计日志查询
- 路径白名单动态更新

部署路径: src/core/runtime_manager.py
"""

import subprocess
from pathlib import Path
from typing import Dict, List, Optional, Tuple
from dataclasses import dataclass
from datetime import datetime
import json
import time

# psutil 是可选依赖，如果没有则降级功能
try:
    import psutil
    PSUTIL_AVAILABLE = True
except ImportError:
    psutil = None
    PSUTIL_AVAILABLE = False


@dataclass
class ProfileStatus:
    """Profile 运行状态"""
    name: str
    is_running: bool
    pid: Optional[int] = None
    port: Optional[int] = None
    memory_mb: Optional[float] = None
    cpu_percent: Optional[float] = None
    uptime_seconds: Optional[float] = None
    start_time: Optional[str] = None
    systemd_enabled: bool = False
    systemd_active: bool = False


class ProfileRuntimeManager:
    """Profile 运行时管理器"""

    def __init__(self, profile_name: str):
        self.profile_name = profile_name
        self.profile_path = Path.home() / ".hermes" / "profiles" / profile_name

    # ============================================
    # TASK-019: Profile 状态监控
    # ============================================

    def get_status(self) -> ProfileStatus:
        """
        获取 Profile 完整运行状态

        Returns:
            ProfileStatus 包含所有运行时信息
        """
        status = ProfileStatus(
            name=self.profile_name,
            is_running=False,
            systemd_enabled=self._is_systemd_enabled(),
            systemd_active=self._is_systemd_active()
        )

        # 检查进程状态（如果 psutil 可用）
        pid = self._find_profile_pid()
        if pid and PSUTIL_AVAILABLE:
            try:
                proc = psutil.Process(pid)
                if proc.is_running() and proc.status() != psutil.STATUS_ZOMBIE:
                    status.is_running = True
                    status.pid = pid
                    status.memory_mb = proc.memory_info().rss / 1024 / 1024
                    status.cpu_percent = proc.cpu_percent(interval=0.1)
                    status.start_time = datetime.fromtimestamp(
                        proc.create_time()
                    ).isoformat()
                    status.uptime_seconds = time.time() - proc.create_time()
            except (psutil.NoSuchProcess, psutil.AccessDenied):
                pass

        # 读取端口配置
        status.port = self._read_config_port()

        return status

    def _find_profile_pid(self) -> Optional[int]:
        """查找 Profile 进程的 PID"""
        if not PSUTIL_AVAILABLE:
            return None

        for proc in psutil.process_iter(["pid", "cmdline", "name"]):
            try:
                cmdline = proc.info["cmdline"]
                if not cmdline:
                    continue

                cmd_str = " ".join(cmdline)
                # 匹配 Hermes Gateway 进程
                if "hermes" in cmd_str and "gateway" in cmd_str and "run" in cmd_str:
                    # 检查是否是当前 Profile
                    if f"--profile {self.profile_name}" in cmd_str or \
                       f"--profile={self.profile_name}" in cmd_str:
                        return proc.info["pid"]
            except (psutil.NoSuchProcess, psutil.AccessDenied):
                continue
        return None
    def _read_config_port(self) -> Optional[int]:
        """从配置文件读取端口"""
        config_path = self.profile_path / "config.yaml"
        if not config_path.exists():
            return None

        try:
            import yaml
            with open(config_path, "r") as f:
                config = yaml.safe_load(f)
            return config.get("gateway", {}).get("port")
        except Exception:
            return None

    def _is_systemd_enabled(self) -> bool:
        """检查 systemd 服务是否启用"""
        service_name = f"hermes-profile-{self.profile_name}.service"
        try:
            result = subprocess.run(
                ["systemctl", "is-enabled", service_name],
                capture_output=True,
                text=True,
                timeout=5
            )
            return result.returncode == 0 and "enabled" in result.stdout
        except Exception:
            return False

    def _is_systemd_active(self) -> bool:
        """检查 systemd 服务是否正在运行"""
        service_name = f"hermes-profile-{self.profile_name}.service"
        try:
            result = subprocess.run(
                ["systemctl", "is-active", service_name],
                capture_output=True,
                text=True,
                timeout=5
            )
            return result.returncode == 0 and "active" in result.stdout
        except Exception:
            return False

    # ============================================
    # TASK-020: Profile 启动/停止管理
    # ============================================

    def start(self, use_systemd: bool = True) -> Tuple[bool, str]:
        """
        启动 Profile

        Args:
            use_systemd: 是否使用 systemd 启动（如果可用）

        Returns:
            (是否成功, 详细信息)
        """
        if not self.profile_path.exists():
            return False, f"Profile {self.profile_name} 不存在"

        # 检查是否已经在运行
        if self.get_status().is_running:
            return True, f"Profile {self.profile_name} 已经在运行"

        if use_systemd and self._is_systemd_enabled():
            # 使用 systemd 启动
            return self._start_via_systemd()
        else:
            # 直接启动（后台运行）
            return self._start_direct()

    def stop(self) -> Tuple[bool, str]:
        """
        停止 Profile

        Returns:
            (是否成功, 详细信息)
        """
        status = self.get_status()
        if not status.is_running:
            return True, f"Profile {self.profile_name} 未在运行"

        # 先尝试优雅停止
        if status.systemd_active:
            success, msg = self._stop_via_systemd()
            if success:
                return success, msg

        # 直接停止进程
        return self._stop_process(status.pid)

    def restart(self) -> Tuple[bool, str]:
        """重启 Profile"""
        success_stop, msg_stop = self.stop()
        if not success_stop:
            return False, f"停止失败: {msg_stop}"

        time.sleep(2)  # 等待进程完全退出

        success_start, msg_start = self.start()
        if not success_start:
            return False, f"启动失败: {msg_start}"

        return True, f"重启成功: {msg_stop}; {msg_start}"

    def _start_via_systemd(self) -> Tuple[bool, str]:
        """通过 systemd 启动"""
        service_name = f"hermes-profile-{self.profile_name}.service"
        try:
            result = subprocess.run(
                ["sudo", "systemctl", "start", service_name],
                capture_output=True,
                text=True,
                timeout=30
            )
            if result.returncode == 0:
                # 等待几秒后检查状态
                time.sleep(3)
                if self.get_status().is_running:
                    return True, f"通过 systemd 启动成功"
                return False, "服务启动后未检测到运行进程"
            return False, f"systemd 启动失败: {result.stderr}"
        except subprocess.TimeoutExpired:
            return False, "启动超时"
        except Exception as e:
            return False, f"启动异常: {str(e)}"

    def _start_direct(self) -> Tuple[bool, str]:
        """直接启动（后台运行）"""
        try:
            cmd = [
                "hermes",
                "--profile", self.profile_name,
                "gateway", "run"
            ]

            # 后台启动，输出重定向到日志
            log_path = self.profile_path / "logs" / "gateway.log"
            log_path.parent.mkdir(parents=True, exist_ok=True)

            with open(log_path, "a") as log_file:
                proc = subprocess.Popen(
                    cmd,
                    stdout=log_file,
                    stderr=log_file,
                    start_new_session=True
                )

            # 等待几秒后检查状态
            time.sleep(3)
            if self.get_status().is_running:
                return True, f"直接启动成功 (PID: {proc.pid})"
            return False, "进程启动后很快退出，请检查日志"
        except Exception as e:
            return False, f"启动异常: {str(e)}"

    def _stop_via_systemd(self) -> Tuple[bool, str]:
        """通过 systemd 停止"""
        service_name = f"hermes-profile-{self.profile_name}.service"
        try:
            result = subprocess.run(
                ["sudo", "systemctl", "stop", service_name],
                capture_output=True,
                text=True,
                timeout=30
            )
            if result.returncode == 0:
                time.sleep(2)
                if not self.get_status().is_running:
                    return True, "通过 systemd 停止成功"
                return False, "服务停止后进程仍在运行"
            return False, f"systemd 停止失败: {result.stderr}"
        except Exception as e:
            return False, f"停止异常: {str(e)}"

    def _stop_process(self, pid: int, graceful: bool = True) -> Tuple[bool, str]:
        """直接停止进程"""
        if not PSUTIL_AVAILABLE:
            # 没有 psutil，使用系统 kill 命令
            try:
                import os
                import signal
                os.kill(pid, signal.SIGTERM if graceful else signal.SIGKILL)
                return True, f"进程停止成功 (PID: {pid})"
            except ProcessLookupError:
                return True, f"进程不存在 (PID: {pid})"
            except Exception as e:
                return False, f"停止进程失败: {str(e)}"

        try:
            proc = psutil.Process(pid)
            if graceful:
                proc.terminate()
                # 等待最多 10 秒
                try:
                    proc.wait(timeout=10)
                    return True, f"进程优雅停止成功 (PID: {pid})"
                except psutil.TimeoutExpired:
                    pass

            # 强制杀死
            proc.kill()
            proc.wait(timeout=5)
            return True, f"进程强制停止成功 (PID: {pid})"
        except psutil.NoSuchProcess:
            return True, f"进程不存在 (PID: {pid})"
        except Exception as e:
            return False, f"停止进程失败: {str(e)}"

    # ============================================
    # TASK-021: Profile 配置更新
    # ============================================

    def update_port(self, new_port: int) -> Tuple[bool, str]:
        """
        更新 Profile 端口配置

        Args:
            new_port: 新的端口号

        Returns:
            (是否成功, 详细信息)
        """
        from utils.config_editor import ConfigEditor

        config_path = self.profile_path / "config.yaml"
        if not config_path.exists():
            return False, "配置文件不存在"

        try:
            editor = ConfigEditor(config_path)
            editor.set("gateway.port", new_port)
            editor.save()

            # 提示需要重启
            return True, f"端口已更新为 {new_port}，需要重启 Profile 生效"
        except Exception as e:
            return False, f"更新端口失败: {str(e)}"

    def add_allowed_path(self, path: str) -> Tuple[bool, str]:
        """
        动态添加路径白名单（立即生效，不需要重启）

        Args:
            path: 要添加的路径

        Returns:
            (是否成功, 详细信息)
        """
        from core.env_writer import EnvWriter

        env_path = self.profile_path / ".env"
        if not env_path.exists():
            return False, ".env 文件不存在"

        try:
            writer = EnvWriter(env_path)
            writer.add_allowed_path(path)
            writer.save()

            return True, f"路径白名单已添加: {path}（立即生效）"
        except Exception as e:
            return False, f"添加白名单失败: {str(e)}"

    def remove_allowed_path(self, path: str) -> Tuple[bool, str]:
        """
        动态移除路径白名单（立即生效，不需要重启）

        Args:
            path: 要移除的路径

        Returns:
            (是否成功, 详细信息)
        """
        from core.env_writer import EnvWriter

        env_path = self.profile_path / ".env"
        if not env_path.exists():
            return False, ".env 文件不存在"

        try:
            writer = EnvWriter(env_path)
            writer.remove_allowed_path(path)
            writer.save()

            return True, f"路径白名单已移除: {path}（立即生效）"
        except Exception as e:
            return False, f"移除白名单失败: {str(e)}"

    # ============================================
    # 审计日志查询
    # ============================================

    def get_audit_logs(self, limit: int = 100) -> List[Dict]:
        """
        获取路径沙箱审计日志

        Args:
            limit: 返回日志条数限制

        Returns:
            审计日志列表
        """
        audit_path = self.profile_path / "logs" / "path_sandbox.log"
        if not audit_path.exists():
            return []

        logs = []
        try:
            with open(audit_path, "r") as f:
                lines = f.readlines()

            for line in reversed(lines[-limit:]):
                try:
                    log_entry = json.loads(line.strip())
                    logs.append(log_entry)
                except json.JSONDecodeError:
                    continue

                if len(logs) >= limit:
                    break

            return logs
        except Exception:
            return []

    # ============================================
    # 辅助方法
    # ============================================

    @staticmethod
    def list_all_profiles() -> List[str]:
        """列出所有 Profile 名称"""
        profiles_dir = Path.home() / ".hermes" / "profiles"
        if not profiles_dir.exists():
            return []

        profiles = []
        for item in profiles_dir.iterdir():
            if item.is_dir():
                profiles.append(item.name)

        return sorted(profiles)

    @staticmethod
    def list_all_status() -> List[ProfileStatus]:
        """列出所有 Profile 的运行状态"""
        profiles = ProfileRuntimeManager.list_all_profiles()
        status_list = []
        for profile in profiles:
            manager = ProfileRuntimeManager(profile)
            status_list.append(manager.get_status())
        return status_list
