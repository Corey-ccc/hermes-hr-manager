"""
systemd服务自动注册 - T6

自动创建 systemd 服务文件，实现开机自启动、崩溃自动重启。

部署路径: /home/ubuntu/projects/hermes-hr-manager/src/core/systemd_service.py
"""

import os
import subprocess
import time
from pathlib import Path
from typing import Dict, Tuple, Optional


class SystemdServiceManager:
    """systemd服务管理器"""

    def __init__(self, profile_name: str):
        self.profile_name = profile_name
        self.service_name = f"hermes-gateway-{profile_name}"
        self.service_path = Path(f"/etc/systemd/system/{self.service_name}.service")
        self.profile_path = Path(f"~/.hermes/profiles/{profile_name}").expanduser()

    def has_sudo(self) -> bool:
        """检查是否有sudo权限"""
        try:
            result = subprocess.run(
                "sudo -n true",
                shell=True,
                capture_output=True,
                timeout=5
            )
            return result.returncode == 0
        except Exception:
            return False

    def generate_service_content(self) -> str:
        """生成systemd服务文件内容"""
        # 获取hermes可执行文件路径
        hermes_path = self.get_hermes_path()

        # 获取工作目录
        working_dir = str(self.profile_path)

        service_content = f"""[Unit]
Description=Hermes Gateway Service for {self.profile_name}
After=network.target
Documentation=https://hermes-agent.dev

[Service]
Type=simple
User={os.getenv('USER', 'ubuntu')}
WorkingDirectory={working_dir}
ExecStart={hermes_path} --profile {self.profile_name} gateway run
Restart=always
RestartSec=10
StandardOutput=journal+console
StandardError=journal+console
Environment=HOME=/home/ubuntu
Environment=XDG_STATE_HOME=/home/ubuntu/.local/state
Environment=HERMES_GATEWAY_LOCK_DIR=/home/ubuntu/.local/state/hermes/gateway-locks
Environment=PYTHONUNBUFFERED=1

# 安全限制
NoNewPrivileges=true
PrivateTmp=true
ProtectSystem=full
ProtectHome=false
ReadWritePaths=/home/ubuntu/.hermes/profiles/{profile_name}
ReadWritePaths=/home/ubuntu/projects/{profile_name}

[Install]
WantedBy=multi-user.target
"""
        return service_content

    def get_hermes_path(self) -> str:
        """获取hermes可执行文件路径"""
        # 方法1: which查找
        try:
            result = subprocess.run(
                "which hermes",
                shell=True,
                capture_output=True,
                text=True,
                timeout=5
            )
            if result.returncode == 0 and result.stdout.strip():
                return result.stdout.strip()
        except Exception:
            pass

        # 方法2: 常见位置
        common_paths = [
            "/usr/local/bin/hermes",
            os.path.expanduser("~/.hermes/hermes"),
            os.path.expanduser("~/.local/bin/hermes"),
        ]

        for path in common_paths:
            if os.path.exists(path):
                return path

        # 方法3: 直接用命令名（让systemd找）
        return "hermes"

    def create_service_file(self) -> Tuple[bool, str]:
        """
        创建systemd服务文件

        Returns:
            (是否成功, 消息)
        """
        if not self.has_sudo():
            return False, "需要sudo权限才能创建systemd服务文件"

        try:
            # 生成内容
            content = self.generate_service_content()

            # 写入临时文件
            temp_path = f"/tmp/{self.service_name}.service"
            with open(temp_path, 'w') as f:
                f.write(content)

            # 移动到系统目录
            result = subprocess.run(
                f"sudo mv {temp_path} {self.service_path}",
                shell=True,
                capture_output=True,
                text=True,
                timeout=10
            )

            if result.returncode != 0:
                return False, f"移动服务文件失败: {result.stderr}"

            # 重载daemon
            result = subprocess.run(
                "sudo systemctl daemon-reload",
                shell=True,
                capture_output=True,
                text=True,
                timeout=30
            )

            if result.returncode != 0:
                return False, f"daemon-reload失败: {result.stderr}"

            return True, f"服务文件创建成功: {self.service_path}"

        except Exception as e:
            return False, f"创建服务文件异常: {str(e)}"

    def enable_service(self) -> Tuple[bool, str]:
        """
        启用服务（开机自启动）

        Returns:
            (是否成功, 消息)
        """
        if not self.has_sudo():
            return False, "需要sudo权限"

        try:
            result = subprocess.run(
                f"sudo systemctl enable {self.service_name}",
                shell=True,
                capture_output=True,
                text=True,
                timeout=30
            )

            if result.returncode != 0:
                return False, f"启用服务失败: {result.stderr}"

            return True, "服务已设置为开机自启动"
        except Exception as e:
            return False, f"启用服务异常: {str(e)}"

    def disable_service(self) -> Tuple[bool, str]:
        """
        禁用服务

        Returns:
            (是否成功, 消息)
        """
        if not self.has_sudo():
            return False, "需要sudo权限"

        try:
            result = subprocess.run(
                f"sudo systemctl disable {self.service_name}",
                shell=True,
                capture_output=True,
                text=True,
                timeout=30
            )

            if result.returncode != 0:
                return False, f"禁用服务失败: {result.stderr}"

            return True, "服务已禁用开机自启动"
        except Exception as e:
            return False, f"禁用服务异常: {str(e)}"

    def start_service(self) -> Tuple[bool, str]:
        """
        启动服务

        Returns:
            (是否成功, 消息)
        """
        if not self.has_sudo():
            return False, "需要sudo权限"

        try:
            result = subprocess.run(
                f"sudo systemctl start {self.service_name}",
                shell=True,
                capture_output=True,
                text=True,
                timeout=30
            )

            if result.returncode != 0:
                return False, f"启动服务失败: {result.stderr}"

            # 等待一下再检查状态
            time.sleep(2)

            status_ok, status_msg = self.get_service_status()
            if status_ok and "running" in status_msg.lower():
                return True, "服务已启动并正常运行"
            else:
                return False, f"服务启动但状态异常: {status_msg}"

        except Exception as e:
            return False, f"启动服务异常: {str(e)}"

    def stop_service(self) -> Tuple[bool, str]:
        """
        停止服务

        Returns:
            (是否成功, 消息)
        """
        if not self.has_sudo():
            return False, "需要sudo权限"

        try:
            result = subprocess.run(
                f"sudo systemctl stop {self.service_name}",
                shell=True,
                capture_output=True,
                text=True,
                timeout=30
            )

            if result.returncode != 0:
                return False, f"停止服务失败: {result.stderr}"

            return True, "服务已停止"
        except Exception as e:
            return False, f"停止服务异常: {str(e)}"

    def restart_service(self) -> Tuple[bool, str]:
        """重启服务"""
        ok1, msg1 = self.stop_service()
        time.sleep(1)
        ok2, msg2 = self.start_service()
        return (ok1 and ok2), f"{msg1}, {msg2}"

    def get_service_status(self) -> Tuple[bool, str]:
        """
        获取服务状态

        Returns:
            (是否成功, 状态信息)
        """
        if not self.has_sudo():
            return False, "需要sudo权限"

        try:
            result = subprocess.run(
                f"sudo systemctl status {self.service_name} --no-pager",
                shell=True,
                capture_output=True,
                text=True,
                timeout=10
            )

            # 即使服务不存在，也返回状态
            return True, result.stdout + result.stderr
        except Exception as e:
            return False, f"获取状态异常: {str(e)}"

    def service_exists(self) -> bool:
        """检查服务文件是否存在"""
        return self.service_path.exists()

    def remove_service_file(self) -> Tuple[bool, str]:
        """
        删除服务文件（回滚用）

        Returns:
            (是否成功, 消息)
        """
        if not self.has_sudo():
            return False, "需要sudo权限"

        try:
            # 先停止和禁用
            self.stop_service()
            self.disable_service()

            # 删除文件
            if self.service_path.exists():
                result = subprocess.run(
                    f"sudo rm -f {self.service_path}",
                    shell=True,
                    capture_output=True,
                    timeout=10
                )
                if result.returncode != 0:
                    return False, "删除服务文件失败"

            # 重载daemon
            subprocess.run(
                "sudo systemctl daemon-reload",
                shell=True,
                capture_output=True,
                timeout=30
            )

            return True, "服务文件已删除"
        except Exception as e:
            return False, f"删除服务文件异常: {str(e)}"

    def setup_and_start(self) -> Dict:
        """
        完整流程：创建→启用→启动

        Returns:
            结果字典
        """
        results = {
            "service_name": self.service_name,
            "service_path": str(self.service_path),
            "steps": [],
            "success": False,
            "start_commands": self.get_help_commands()
        }

        print(f"\n{'='*60}")
        print(f"🔧 配置 systemd 服务: {self.service_name}")
        print(f"{'='*60}\n")

        # 步骤1: 创建服务文件
        print("📝 步骤1: 创建服务文件...")
        success, msg = self.create_service_file()
        results["steps"].append({
            "name": "创建服务文件",
            "passed": success,
            "message": msg
        })
        print(f"   {'✅' if success else '❌'} {msg}")

        if not success:
            results["success"] = False
            return results

        # 步骤2: 启用服务
        print("\n🔌 步骤2: 启用开机自启动...")
        success, msg = self.enable_service()
        results["steps"].append({
            "name": "启用开机自启动",
            "passed": success,
            "message": msg
        })
        print(f"   {'✅' if success else '❌'} {msg}")

        # 步骤3: 启动服务
        print("\n🚀 步骤3: 启动服务...")
        success, msg = self.start_service()
        results["steps"].append({
            "name": "启动服务",
            "passed": success,
            "message": msg
        })
        print(f"   {'✅' if success else '❌'} {msg}")

        # 汇总
        results["success"] = all(s["passed"] for s in results["steps"])

        print(f"\n{'='*60}")
        if results["success"]:
            print("✅ systemd服务配置完成！")
        else:
            print("⚠️  systemd服务部分配置失败")
        print(f"{'='*60}\n")

        return results

    def get_help_commands(self) -> str:
        """获取常用管理命令"""
        return f"""
📋 常用管理命令:
  sudo systemctl status {self.service_name}    # 查看状态
  sudo systemctl start {self.service_name}     # 启动
  sudo systemctl stop {self.service_name}      # 停止
  sudo systemctl restart {self.service_name}   # 重启
  sudo journalctl -u {self.service_name} -f    # 查看实时日志
"""

    def get_status_summary(self) -> str:
        """获取服务状态摘要"""
        ok, status = self.get_service_status()

        if not ok:
            return f"❌ 无法获取服务状态: {status}"

        # 提取关键信息
        lines = status.strip().split('\n')
        summary_lines = []

        for line in lines[:10]:  # 只取前10行
            if 'Active:' in line or 'Loaded:' in line or 'Main PID:' in line:
                summary_lines.append(line.strip())

        if not summary_lines:
            return status[:200]

        return '\n'.join(summary_lines)


# 使用示例
if __name__ == "__main__":
    manager = SystemdServiceManager("test-bot")
    result = manager.setup_and_start()
    print(manager.get_status_summary())
