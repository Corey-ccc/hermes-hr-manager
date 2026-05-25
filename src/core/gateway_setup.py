"""
Gateway自动化配置 - T5

自动化配置飞书Gateway，包括端口、webhook、服务启动测试。

部署路径: /home/ubuntu/projects/hermes-hr-manager/src/core/gateway_setup.py
"""

import os
import time
import subprocess
from pathlib import Path
from typing import Dict, Tuple, List

import yaml
import requests


class GatewaySetup:
    """Gateway自动化配置器"""

    def __init__(self, profile_name: str):
        self.profile_name = profile_name
        self.profile_path = Path(f"~/.hermes/profiles/{profile_name}").expanduser()
        self.config_path = self.profile_path / "config.yaml"

    def set_feishu_config(self, app_id: str, app_secret: str, robot_name: str = None):
        """写入飞书配置到 .env 文件"""
        env_path = self.profile_path / ".env"
        
        # 读取现有 .env 文件
        with open(env_path, 'r') as f:
            lines = f.readlines()
        
        # 过滤掉所有 FEISHU_* 配置项
        filtered_lines = [
            line for line in lines 
            if not line.strip().startswith('FEISHU_')
        ]
        
        # 准备飞书配置
        feishu_config = f"""
FEISHU_APP_ID={app_id}
FEISHU_APP_SECRET={app_secret}
FEISHU_ROBOT_NAME={robot_name or self.profile_name}
FEISHU_CONNECTION_MODE=websocket
FEISHU_ALLOW_ALL_USERS=true
FEISHU_GROUP_POLICY=open
"""

        # 确保文件末尾有换行
        if filtered_lines and not filtered_lines[-1].endswith('\n'):
            filtered_lines.append('\n')

        # 写回文件
        with open(env_path, 'w') as f:
            f.writelines(filtered_lines)
            f.write(feishu_config)
        return True, "飞书配置已写入"

    def get_gateway_port(self) -> int:
        """获取Gateway端口"""
        if not self.config_path.exists():
            return 8778

        with open(self.config_path, 'r') as f:
            config = yaml.safe_load(f) or {}

        return config.get("gateway", {}).get("port", 8778)

    def test_feishu_api(self, app_id: str = None, app_secret: str = None) -> Tuple[bool, str]:
        """
        测试飞书API连通性
        return True, "飞书配置已写入"

        Args:
            app_id: 飞书应用ID（如不提供则从配置读取）
            app_secret: 飞书应用Secret（如不提供则从配置读取）

        Returns:
            (是否成功, 消息)
        """
        # 如果没有提供，则从 .env 文件读取
        if app_id is None or app_secret is None:
            env_path = self.profile_path / ".env"
            if not env_path.exists():
                return {"all_passed": False, "message": ".env 文件不存在且未提供 App ID/Secret", "steps": []}

            # 从 .env 文件读取 FEISHU_* 配置
            with open(env_path, 'r') as f:
                for line in f:
                    line = line.strip()
                    if line.startswith("FEISHU_APP_ID="):
                        app_id = line.split("=", 1)[1].strip().strip('"').strip("'")
                    elif line.startswith("FEISHU_APP_SECRET="):
                        app_secret = line.split("=", 1)[1].strip().strip('"').strip("'")

            if not app_id or not app_secret:
                return {"all_passed": False, "message": ".env 文件中缺少飞书 App ID 或 Secret", "steps": []}

        try:
            # 调用 tenant_access_token 接口
            response = requests.post(
                "https://open.feishu.cn/open-apis/auth/v3/tenant_access_token/internal",
                json={
                    "app_id": app_id,
                    "app_secret": app_secret
                },
                timeout=10
            )

            if response.status_code != 200:
                return False, f"HTTP错误: {response.status_code}"

            result = response.json()

            if result.get("code") == 0:
                token_preview = result.get("tenant_access_token", "")[:10] + "..."
                return True, f"飞书API连通性测试通过，token: {token_preview}"
            else:
                return False, f"飞书API返回错误: code={result.get('code')}, msg={result.get('msg')}"

        except requests.exceptions.Timeout:
            return {"all_passed": False, "message": "连接超时", "steps": []}
        except requests.exceptions.ConnectionError:
            return {"all_passed": False, "message": "无法连接到飞书服务器（检查网络）", "steps": []}
        except Exception as e:
            return False, f"测试异常: {str(e)}"

    def generate_webhook_url(self, server_host: str = None) -> str:
        """
        生成webhook回调地址

        Args:
            server_host: 服务器公网IP或域名（如不提供则尝试自动获取）

        Returns:
            Webhook URL
        """
        port = self.get_gateway_port()

        if server_host is None:
            # 尝试自动获取公网IP
            try:
                response = requests.get("https://api.ipify.org?format=json", timeout=5)
                server_host = response.json().get("ip", "YOUR_SERVER_IP")
            except Exception:
                server_host = "YOUR_SERVER_IP"

        return f"http://{server_host}:{port}/webhook/feishu"

    def test_gateway_start(self, timeout: int = 10) -> Tuple[bool, str, int]:
        """
        测试Gateway能否正常启动

        Args:
            timeout: 等待启动的超时时间（秒）

        Returns:
            (是否成功, 消息, 进程PID或0)
        """
        port = self.get_gateway_port()

        # 检查端口是否已被占用
        if self.is_port_in_use(port):
            return False, f"端口{port}已被占用，请先停止其他Gateway", 0

        # 启动Gateway
        cmd = f"hermes --profile {self.profile_name} gateway run"
        process = subprocess.Popen(
            cmd,
            shell=True,
            stdout=subprocess.PIPE,
            stderr=subprocess.PIPE,
            preexec_fn=os.setsid
        )

        pid = process.pid

        # 等待启动
        time.sleep(timeout)

        # 检查进程是否还在运行
        if process.poll() is None:
            # 进程还在运行
            # 再检查端口是否真的在监听
            if self.is_port_in_use(port):
                # 测试通过，杀掉进程
                try:
                    os.killpg(os.getpgid(pid), 15)  # SIGTERM
                    time.sleep(1)
                    if process.poll() is None:
                        os.killpg(os.getpgid(pid), 9)  # SIGKILL
                except Exception:
                    pass

                return True, f"Gateway启动测试通过，端口{port}监听正常", pid
            else:
                # 进程在但端口没监听
                try:
                    os.killpg(os.getpgid(pid), 9)
                except Exception:
                    pass
                return False, f"进程运行中但端口{port}未监听", pid
        else:
            # 进程已退出，获取错误输出
            stdout, stderr = process.communicate()
            error_msg = stderr.decode('utf-8', errors='ignore')[:500]
            return False, f"Gateway启动失败: {error_msg}", 0

    def is_port_in_use(self, port: int) -> bool:
        """检查端口是否被占用"""
        import socket
        with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as s:
            try:
                s.bind(("127.0.0.1", port))
                return False
            except OSError:
                return True

    def setup(self, feishu_app_id: str, feishu_app_secret: str,
              server_host: str = None, test_start: bool = True) -> Dict:
        """
        完整的Gateway配置流程

        Args:
            feishu_app_id: 飞书App ID
            feishu_app_secret: 飞书App Secret
            server_host: 服务器公网IP或域名
            test_start: 是否测试启动

        Returns:
            配置结果字典
        """
        results = {
            "profile_name": self.profile_name,
            "steps": [],
            "all_passed": False,
            "webhook_url": None,
            "gateway_port": self.get_gateway_port()
        }

        print(f"\n{'='*60}")
        print(f"🔧 配置 Gateway for {self.profile_name}")
        print(f"{'='*60}\n")

        # 步骤1: 写入飞书配置
        print("📝 步骤1: 写入飞书配置...")
        success, msg = self.set_feishu_config(feishu_app_id, feishu_app_secret)
        results["steps"].append({
            "name": "写入飞书配置",
            "passed": success,
            "message": msg
        })
        print(f"   {'✅' if success else '❌'} {msg}")

        # 步骤2: 测试飞书API
        print("\n🔌 步骤2: 测试飞书API连通性...")
        success, msg = self.test_feishu_api(feishu_app_id, feishu_app_secret)
        results["steps"].append({
            "name": "飞书API测试",
            "passed": success,
            "message": msg
        })
        print(f"   {'✅' if success else '❌'} {msg}")

        # 步骤3: 生成Webhook URL
        print("\n🌐 步骤3: 生成Webhook URL...")
        webhook_url = self.generate_webhook_url(server_host)
        results["webhook_url"] = webhook_url
        results["steps"].append({
            "name": "生成Webhook URL",
            "passed": True,
            "message": webhook_url
        })
        print(f"   ✅ Webhook地址: {webhook_url}")
        print(f"   ℹ️  请将此地址配置到飞书开放平台的事件订阅中")

        # 步骤4: 测试Gateway启动
        if test_start:
            print("\n🚀 步骤4: 测试Gateway启动...")
            success, msg, pid = self.test_gateway_start(timeout=8)
            results["steps"].append({
                "name": "Gateway启动测试",
                "passed": success,
                "message": msg
            })
            print(f"   {'✅' if success else '❌'} {msg}")

        # 汇总结果
        results["all_passed"] = all(s["passed"] for s in results["steps"])

        print(f"\n{'='*60}")
        if results["all_passed"]:
            print("✅ Gateway配置完成！所有测试通过")
        else:
            print("⚠️  Gateway配置完成，但部分测试未通过")
        print(f"{'='*60}\n")

        return results

    def get_config_summary(self) -> str:
        """获取当前Gateway配置摘要"""
        if not self.config_path.exists():
            return "config.yaml不存在"

        with open(self.config_path, 'r') as f:
            config = yaml.safe_load(f) or {}

        gateway = config.get("gateway", {})
        feishu = config.get("platforms", {}).get("feishu", {})

        summary = f"""
📋 Gateway配置摘要
═══════════════════════════════════
  Profile: {self.profile_name}
  Gateway端口: {gateway.get('port', '未设置')}
  Gateway主机: {gateway.get('host', '未设置')}
  Gateway启用: {'✅' if gateway.get('enabled') else '❌'}
  飞书App ID: {feishu.get('app_id', '未设置')}
  飞书配置启用: {'✅' if feishu.get('enabled') else '❌'}
═══════════════════════════════════
"""
        return summary


# 使用示例
if __name__ == "__main__":
    setup = GatewaySetup("test-bot")
    result = setup.setup(
        feishu_app_id="cli_xxxxxxxxxx",
        feishu_app_secret="xxxxxxxxxx",
        test_start=False
    )
    print(setup.get_config_summary())