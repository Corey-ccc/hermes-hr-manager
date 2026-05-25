"""
Hermes人事经理 - 飞书凭证验证器
模块路径: src/core/feishu_verifier.py
版本: v3.3
功能: 实时验证飞书App ID和App Secret的有效性
"""

import subprocess
from typing import Tuple, Optional, Dict, Any
from pathlib import Path


class FeishuVerifier:
    """飞书凭证验证器
    
    验证方法：
    1. 通过hermes gateway的配置验证接口
    2. 或者直接调用飞书开放平台API
    """
    
    def __init__(self, timeout: int = 10):
        self.timeout = timeout
    
    def verify(
        self,
        app_id: str,
        app_secret: str,
    ) -> Tuple[bool, Dict[str, Any] | str]:
        """验证飞书凭证有效性
        
        返回: (是否成功, 结果字典或错误信息)
        """
        # 方法1: 使用curl直接调用飞书tenant_access_token接口
        # 这是最直接可靠的验证方法
        
        try:
            cmd = [
                "curl", "-s", "-X", "POST",
                "https://open.feishu.cn/open-apis/auth/v3/tenant_access_token/internal",
                "-H", "Content-Type: application/json",
                "-d", f'{{"app_id": "{app_id}", "app_secret": "{app_secret}"}}'
            ]
            
            result = subprocess.run(
                cmd,
                capture_output=True,
                text=True,
                timeout=self.timeout,
            )
            
            if result.returncode != 0:
                return False, f"网络请求失败: {result.stderr}"
            
            import json
            try:
                response = json.loads(result.stdout)
            except json.JSONDecodeError:
                return False, f"API返回格式错误: {result.stdout[:100]}"
            
            # 检查飞书API返回码
            code = response.get("code", -1)
            msg = response.get("msg", "Unknown error")
            
            if code == 0:
                # 验证成功
                return True, {
                    "app_id": app_id,
                    "app_name": "飞书机器人",  # tenant_access_token接口不返回app_name
                    "app_type": "Bot",
                    "tenant_access_token": response.get("tenant_access_token", ""),
                    "expire": response.get("expire", 0),
                }
            else:
                # 验证失败
                error_map = {
                    99991663: "无效的App ID",
                    99991664: "无效的App Secret",
                    10003: "App ID或App Secret不正确",
                    10013: "应用已被禁用或删除",
                }
                error_msg = error_map.get(code, f"错误码: {code}, 信息: {msg}")
                return False, error_msg
        
        except subprocess.TimeoutExpired:
            return False, "请求超时，请检查网络连接"
        except Exception as e:
            return False, f"验证异常: {str(e)}"
    
    def verify_cli(
        self,
        app_id: str,
        app_secret: str,
        profile_name: Optional[str] = None,
    ) -> Tuple[bool, str]:
        """使用hermes cli验证（备选方法）
        
        注意：这个方法需要hermes已正确安装且配置可用
        """
        try:
            # 创建临时.env文件
            import tempfile
            with tempfile.NamedTemporaryFile(mode='w', suffix='.env', delete=False) as f:
                f.write(f"FEISHU_APP_ID={app_id}\n")
                f.write(f"FEISHU_APP_SECRET={app_secret}\n")
                env_path = f.name
            
            # 使用hermes gateway的健康检查或配置检查
            cmd = [
                "hermes",
                "--env", env_path,
                "gateway",
                "check-config",
            ]
            
            result = subprocess.run(
                cmd,
                capture_output=True,
                text=True,
                timeout=self.timeout,
            )
            
            # 清理临时文件
            Path(env_path).unlink(missing_ok=True)
            
            if result.returncode == 0:
                return True, "配置验证通过"
            else:
                return False, f"配置验证失败: {result.stderr or result.stdout}"
        
        except Exception as e:
            return False, f"验证异常: {str(e)}"


# 便捷函数
def verify_feishu_credentials(
    app_id: str,
    app_secret: str,
) -> Tuple[bool, Dict[str, Any] | str]:
    """验证飞书凭证的便捷函数"""
    verifier = FeishuVerifier()
    return verifier.verify(app_id, app_secret)


if __name__ == "__main__":
    import sys
    
    if len(sys.argv) < 3:
        print("用法: python feishu_verifier.py <app_id> <app_secret>")
        sys.exit(1)
    
    app_id = sys.argv[1]
    app_secret = sys.argv[2]
    
    print(f"正在验证飞书凭证...")
    print(f"App ID: {app_id}")
    
    success, result = verify_feishu_credentials(app_id, app_secret)
    
    if success:
        print("✅ 验证成功!")
        if isinstance(result, dict):
            for k, v in result.items():
                if k != "tenant_access_token":  # 不显示敏感信息
                    print(f"  {k}: {v}")
    else:
        print(f"❌ 验证失败: {result}")
