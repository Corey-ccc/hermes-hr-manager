"""
事务回滚机制 - T9

核心思想：任意步骤失败，自动撤销所有已执行的操作

部署路径: /home/ubuntu/projects/hermes-hr-manager/src/utils/rollback.py
"""

import shutil
import subprocess
import logging
import json
import time
from pathlib import Path
from typing import Callable, List, Tuple, Dict


class RollbackManager:
    """
    事务回滚管理器

    使用方法：
        rb = RollbackManager()

        # 执行操作前记录回滚函数
        rb.record("创建Profile目录", lambda: shutil.rmtree(profile_path))
        create_profile_dir()

        # 如果后续步骤失败，调用 rb.rollback_all()
        rb.rollback_all()
    """

    def __init__(self, profile_name: str = None):
        self.profile_name = profile_name
        self.rollback_stack: List[Tuple[str, Callable]] = []
        self.executed_operations: List[str] = []
        self.failure_log: Dict = {}  # 详细的失败日志
        self.logger = logging.getLogger("RollbackManager")
        
        # 如果还没有配置日志，添加一个文件日志
        if not self.logger.handlers:
            self.logger.setLevel(logging.INFO)
            log_dir = Path.home() / ".hermes" / "hr-manager-logs"
            log_dir.mkdir(parents=True, exist_ok=True)
            handler = logging.FileHandler(log_dir / f"rollback_{profile_name or 'global'}.log")
            handler.setFormatter(logging.Formatter(
                '%(asctime)s - %(name)s - %(levelname)s - %(message)s'
            ))
            self.logger.addHandler(handler)

    def record(self, operation_name: str, rollback_func: Callable):
        """
        记录一个可回滚的操作

        Args:
            operation_name: 操作名称（用于日志）
            rollback_func: 回滚函数（无参数，调用时执行撤销）
        """
        self.rollback_stack.append((operation_name, rollback_func))
        self.executed_operations.append(operation_name)
        self.logger.info(f"📝 已记录可回滚操作: {operation_name}")

    def rollback_all(self) -> Tuple[int, List[str], List[str]]:
        """
        按相反顺序执行所有回滚操作

        Returns:
            (成功回滚数量, 成功列表, 失败列表)
        """
        print("\n" + "=" * 60)
        print("⚠️  创建失败，开始事务回滚...")
        print("=" * 60)

        success_count = 0
        success_list = []
        failed_list = []

        # 逆序执行回滚
        for operation_name, rollback_func in reversed(self.rollback_stack):
            try:
                rollback_func()
                success_count += 1
                success_list.append(operation_name)
                print(f"   ✅ 已回滚: {operation_name}")
                self.logger.info(f"✅ 回滚成功: {operation_name}")
            except Exception as e:
                failed_list.append(f"{operation_name}: {str(e)}")
                print(f"   ⚠️  回滚失败 {operation_name}: {e}")
                self.logger.error(f"❌ 回滚失败 {operation_name}: {e}")

        print("=" * 60)
        print(f"✅ 回滚完成: {success_count}/{len(self.rollback_stack)} 项成功")
        print("=" * 60 + "\n")

        return success_count, success_list, failed_list

    def clear(self):
        """清空回滚栈（创建成功后调用，避免后续误操作）"""
        self.rollback_stack = []
        self.logger.info("🧹 回滚栈已清空（创建成功）")

    def get_executed_operations(self) -> List[str]:
        """获取所有已执行的操作列表"""
        return self.executed_operations

    def record_failure(self, step_name: str, error_message: str, error_details: Dict = None):
        """
        记录详细的失败信息（TASK-018）

        Args:
            step_name: 失败的步骤名称
            error_message: 错误消息
            error_details: 详细的错误信息字典
        """
        self.failure_log = {
            "profile_name": self.profile_name,
            "failed_step": step_name,
            "error_message": error_message,
            "error_details": error_details or {},
            "timestamp": time.strftime("%Y-%m-%d %H:%M:%S"),
            "executed_operations": self.executed_operations,
            "total_executed_steps": len(self.executed_operations)
        }

        # 写入持久化日志文件
        log_dir = Path.home() / ".hermes" / "hr-manager-logs"
        log_dir.mkdir(parents=True, exist_ok=True)
        log_file = log_dir / f"failure_{self.profile_name}_{int(time.time())}.json"

        with open(log_file, "w") as f:
            json.dump(self.failure_log, f, ensure_ascii=False, indent=2)

        self.logger.error(f"❌ 步骤失败已记录: {step_name} - {error_message}")
        self.logger.error(f"📝 失败日志已保存: {log_file}")

    def get_failure_log(self) -> Dict:
        """获取失败日志"""
        return self.failure_log

    def get_rollback_summary(self) -> Dict:
        """获取回滚摘要（用于报告）"""
        return {
            "profile_name": self.profile_name,
            "total_operations_recorded": len(self.executed_operations),
            "executed_operations": self.executed_operations,
            "failure_log": self.failure_log,
            "timestamp": time.strftime("%Y-%m-%d %H:%M:%S")
        }


class ProfileRollbackActions:
    """Profile创建过程中的标准回滚操作"""

    @staticmethod
    def delete_profile_dir(profile_name: str) -> Callable:
        """删除整个Profile目录"""
        def _delete():
            profile_path = Path(f"~/.hermes/profiles/{profile_name}").expanduser()
            if profile_path.exists():
                shutil.rmtree(profile_path)
        return _delete

    @staticmethod
    def delete_project_dir(project_path: str) -> Callable:
        """删除项目目录"""
        def _delete():
            path = Path(project_path).expanduser()
            if path.exists():
                shutil.rmtree(path)
        return _delete

    @staticmethod
    def uninstall_skill(profile_name: str, skill_name: str) -> Callable:
        """卸载已安装的技能"""
        def _uninstall():
            try:
                cmd = f"hermes --profile {profile_name} skills uninstall {skill_name}"
                subprocess.run(cmd, shell=True, capture_output=True, timeout=60)
            except Exception:
                pass
        return _uninstall

    @staticmethod
    def stop_systemd_service(profile_name: str) -> Callable:
        """停止并禁用systemd服务"""
        def _stop():
            service_name = f"hermes-gateway-{profile_name}"
            try:
                # 停止服务
                subprocess.run(
                    f"sudo systemctl stop {service_name}",
                    shell=True, capture_output=True, timeout=30
                )
                # 禁用服务
                subprocess.run(
                    f"sudo systemctl disable {service_name}",
                    shell=True, capture_output=True, timeout=30
                )
                # 删除服务文件
                service_path = f"/etc/systemd/system/{service_name}.service"
                subprocess.run(
                    f"sudo rm -f {service_path}",
                    shell=True, capture_output=True, timeout=10
                )
                # 重载daemon
                subprocess.run(
                    "sudo systemctl daemon-reload",
                    shell=True, capture_output=True, timeout=30
                )
            except Exception:
                pass
        return _stop

    @staticmethod
    def kill_gateway_process(port: int) -> Callable:
        """杀掉Gateway进程"""
        def _kill():
            try:
                # 查找占用端口的进程
                result = subprocess.run(
                    f"lsof -ti:{port}",
                    shell=True, capture_output=True, text=True, timeout=10
                )
                pids = result.stdout.strip().split('\n')
                for pid in pids:
                    if pid:
                        subprocess.run(f"kill -9 {pid}", shell=True, capture_output=True)
            except Exception:
                pass
        return _kill


class CreateProfileRollbackHelper:
    """Profile创建的回滚助手 - 方便快速记录标准操作"""

    def __init__(self, profile_name: str):
        self.profile_name = profile_name
        self.rollback = RollbackManager(profile_name)
        self.actions = ProfileRollbackActions()

    def record_profile_dir_created(self):
        """记录：Profile目录已创建"""
        self.rollback.record(
            "删除Profile目录",
            self.actions.delete_profile_dir(self.profile_name)
        )

    def record_project_dir_created(self, project_path: str):
        """记录：项目目录已创建"""
        self.rollback.record(
            "删除项目目录",
            self.actions.delete_project_dir(project_path)
        )

    def record_skill_installed(self, skill_name: str):
        """记录：技能已安装"""
        self.rollback.record(
            f"卸载技能 {skill_name}",
            self.actions.uninstall_skill(self.profile_name, skill_name)
        )

    def record_service_registered(self):
        """记录：systemd服务已注册"""
        self.rollback.record(
            "停止并删除systemd服务",
            self.actions.stop_systemd_service(self.profile_name)
        )

    def record_gateway_started(self, port: int):
        """记录：Gateway已启动"""
        self.rollback.record(
            f"杀掉Gateway进程 (端口{port})",
            self.actions.kill_gateway_process(port)
        )

    def rollback_on_failure(self, step_name: str = None, error_message: str = None):
        """
        失败时回滚，并记录详细失败日志（TASK-017）

        Args:
            step_name: 失败的步骤名称
            error_message: 错误消息
        """
        # 记录失败日志
        if step_name and error_message:
            self.record_failure(step_name, error_message)

        # 执行回滚
        result = self.rollback.rollback_all()

        # 打印失败摘要
        self.print_failure_summary()

        return result

    def record_failure(self, step_name: str, error_message: str):
        """记录详细失败日志"""
        self.rollback.record_failure(step_name, error_message)

    def success_clear(self):
        """成功时清空回滚栈"""
        self.rollback.clear()

    def get_summary(self) -> str:
        """获取回滚摘要"""
        operations = self.rollback.get_executed_operations()
        return f"""
📋 事务回滚摘要
═══════════════════════════════════
  已记录操作: {len(operations)} 项
  {chr(10).join('  • ' + op for op in operations)}
═══════════════════════════════════
"""

    def print_failure_summary(self):
        """打印失败摘要（用于显示给用户）"""
        failure_log = self.rollback.get_failure_log()
        if not failure_log:
            return

        print("\n" + "=" * 70)
        print("❌ 失败详情记录")
        print("=" * 70)
        print(f"  Profile名称: {failure_log.get('profile_name', 'N/A')}")
        print(f"  失败步骤: {failure_log.get('failed_step', 'N/A')}")
        print(f"  错误信息: {failure_log.get('error_message', 'N/A')}")
        print(f"  时间戳: {failure_log.get('timestamp', 'N/A')}")
        print(f"  已执行步骤数: {failure_log.get('total_executed_steps', 0)}")
        print()
        print("  📝 失败日志已保存到:")
        log_dir = Path.home() / ".hermes" / "hr-manager-logs"
        print(f"     {log_dir}/failure_{failure_log.get('profile_name', 'unknown')}_*.json")
        print("=" * 70 + "\n")

    def get_rollback_report(self) -> Dict:
        """获取完整的回滚报告（用于测试报告）"""
        return self.rollback.get_rollback_summary()


# 使用示例
if __name__ == "__main__":
    # 创建助手
    helper = CreateProfileRollbackHelper("test-bot")

    # 模拟创建过程
    print("模拟创建Profile...")

    # 1. 创建目录后记录
    helper.record_profile_dir_created()
    print("✅ Profile目录已创建（已记录回滚）")

    # 2. 安装技能后记录
    helper.record_skill_installed("self-improving-agent")
    print("✅ 技能已安装（已记录回滚）")

    # 3. 注册服务后记录
    helper.record_service_registered()
    print("✅ systemd服务已注册（已记录回滚）")

    # 显示回滚摘要
    print(helper.get_summary())

    # 模拟失败，触发回滚
    print("\n⚠️  模拟失败，触发回滚...")
    helper.rollback_on_failure()
