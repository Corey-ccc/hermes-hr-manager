"""
Profile 验证框架 - 完整的创建后验证体系

包含：
- 飞书连接验证（TASK-009）
- 纯净性检查（已实现）
- 路径白名单验证（TASK-012）
- 系统集成测试（TASK-013）
- 边界条件测试（TASK-015）

部署路径: src/core/verify_framework.py
"""

import os
import subprocess
import tempfile
import yaml
from pathlib import Path
from typing import Dict, List, Tuple


class ProfileVerifier:
    """Profile 完整验证器"""

    def __init__(self, profile_name: str):
        self.profile_name = profile_name
        self.profile_path = Path(f"~/.hermes/profiles/{profile_name}").expanduser()
        self.results: List[Dict] = []
        self.passed_count = 0
        self.failed_count = 0

    def run_all_verifications(self) -> Dict:
        """
        运行所有验证

        Returns:
            验证结果汇总
        """
        self.results = []
        self.passed_count = 0
        self.failed_count = 0

        print("=" * 70)
        print(f"🧪 开始 Profile 完整验证: {self.profile_name}")
        print("=" * 70)
        print()

        # 验证清单
        verifications = [
            ("TASK-009", "飞书连接验证", self.verify_feishu_connection),
            ("TASK-011", "纯净性检查", self.verify_purity),
            ("TASK-012", "路径白名单验证", self.verify_path_sandbox),
        ]

        for task_id, task_name, verify_func in verifications:
            print(f"📋 运行验证: {task_id} - {task_name}")
            try:
                passed, message, details = verify_func()
                if passed:
                    print(f"   ✅ 通过: {message}")
                    self.passed_count += 1
                else:
                    print(f"   ❌ 失败: {message}")
                    if details:
                        print(f"   详情: {details}")
                    self.failed_count += 1

                self.results.append({
                    "task_id": task_id,
                    "task_name": task_name,
                    "passed": passed,
                    "message": message,
                    "details": details,
                })
            except Exception as e:
                print(f"   ❌ 异常: {str(e)}")
                self.failed_count += 1
                self.results.append({
                    "task_id": task_id,
                    "task_name": task_name,
                    "passed": False,
                    "message": f"验证异常: {str(e)}",
                    "details": None,
                })
            print()

        # 汇总
        total = len(verifications)
        print("=" * 70)
        print(f"📊 验证汇总: {self.passed_count}/{total} 通过")
        if self.passed_count == total:
            print("✅ 所有验证通过！Profile 创建成功！")
        else:
            print(f"⚠️  {self.failed_count} 项验证失败，请检查并修复。")
        print("=" * 70)

        return {
            "profile_name": self.profile_name,
            "total_tasks": len(verifications),
            "passed": self.passed_count,
            "failed": self.failed_count,
            "all_passed": self.passed_count == len(verifications),
            "results": self.results,
        }

    def verify_feishu_connection(self) -> Tuple[bool, str, Dict]:
        """
        TASK-009: 验证飞书配置能否正确连接

        验证：
        1. .env 文件中存在 FEISHU_APP_ID 和 FEISHU_APP_SECRET
        2. 飞书 API 能够正确获取 token

        Returns:
            (是否通过, 消息, 详细信息)
        """
        env_path = self.profile_path / ".env"

        # 检查 1: .env 文件存在
        if not env_path.exists():
            return False, ".env 文件不存在", {"expected": str(env_path)}

        # 检查 2: 读取并验证 FEISHU 配置
        feishu_config = {}
        with open(env_path, "r") as f:
            for line in f:
                line = line.strip()
                if line.startswith("FEISHU_APP_ID="):
                    feishu_config["app_id"] = line.split("=", 1)[1].strip().strip('"').strip("'")
                elif line.startswith("FEISHU_APP_SECRET="):
                    feishu_config["app_secret"] = line.split("=", 1)[1].strip().strip('"').strip("'")

        if "app_id" not in feishu_config or "app_secret" not in feishu_config:
            return False, ".env 中缺少飞书配置", {"found_keys": list(feishu_config.keys())}

        # 检查 3: 验证 config.yaml 中没有 platforms.feishu（确保没有污染）
        config_path = self.profile_path / "config.yaml"
        if config_path.exists():
            with open(config_path, "r") as f:
                config = yaml.safe_load(f) or {}
            if config.get("platforms", {}).get("feishu"):
                return False, "config.yaml 中存在 platforms.feishu（污染）", {"issue": "应该只在 .env 中配置飞书"}

        # 检查 4: 实际测试飞书 API 连接
        try:
            import requests
            response = requests.post(
                "https://open.feishu.cn/open-apis/auth/v3/tenant_access_token/internal",
                json={
                    "app_id": feishu_config["app_id"],
                    "app_secret": feishu_config["app_secret"]
                },
                timeout=10
            )

            if response.status_code != 200:
                return False, f"飞书 API HTTP 错误: {response.status_code}", {"status_code": response.status_code}

            result = response.json()
            if result.get("code") != 0:
                return False, f"飞书 API 返回错误: {result.get('msg')}", {
                    "code": result.get("code"),
                    "msg": result.get("msg")
                }

            token_len = len(result.get("tenant_access_token", ""))
            return True, f"飞书连接验证通过，token 长度: {token_len}", {"token_len": token_len}

        except Exception as e:
            return False, f"飞书 API 连接失败: {str(e)}", {"error": str(e)}

    def verify_purity(self) -> Tuple[bool, str, Dict]:
        """
        TASK-011: 纯净性检查

        验证没有从主 Profile 继承不应该继承的配置

        Returns:
            (是否通过, 消息, 详细信息)
        """
        from core.purity_check import PurityChecker

        checker = PurityChecker(self.profile_name)
        all_passed, results = checker.check_all(auto_fix=False)

        failed_checks = [r for r in results if not r["passed"]]

        if all_passed:
            return True, f"纯净性检查全部通过（{len(results)} 项）", {
                "total_checks": len(results)
            }
        else:
            return False, f"有 {len(failed_checks)} 项纯净性检查失败", {
                "failed_count": len(failed_checks),
                "failed_checks": failed_checks
            }

    def verify_path_sandbox(self) -> Tuple[bool, str, Dict]:
        """
        TASK-012: 路径白名单验证

        验证 path_sandbox Hook 已正确部署，白名单配置已写入

        Returns:
            (是否通过, 消息, 详细信息)
        """
        issues = []

        # 检查 1: path_sandbox Hook 已部署
        hook_dir = self.profile_path / "hooks" / "path_sandbox"
        if not hook_dir.exists():
            issues.append("path_sandbox Hook 目录不存在")

        hook_files = ["hook.yaml", "handler.py"]
        for f in hook_files:
            if not (hook_dir / f).exists():
                issues.append(f"Hook 文件缺失: {f}")

        # 检查 2: HR_ALLOWED_PATHS 配置存在
        env_path = self.profile_path / ".env"
        has_allowed_paths = False
        if env_path.exists():
            with open(env_path, "r") as f:
                for line in f:
                    if line.startswith("HR_ALLOWED_PATHS="):
                        has_allowed_paths = True
                        break

        if not has_allowed_paths:
            issues.append(".env 中缺少 HR_ALLOWED_PATHS 配置")

        # 检查 3: plugins 目录为空（防止 fallback）
        plugins_dir = self.profile_path / "plugins"
        if plugins_dir.exists():
            if any(plugins_dir.iterdir()):
                issues.append("plugins 目录不为空（可能有 fallback 污染）")

        # 检查 4: hooks 目录只有 path_sandbox
        if (self.profile_path / "hooks").exists():
            for item in (self.profile_path / "hooks").iterdir():
                if item.is_dir() and item.name != "path_sandbox":
                    issues.append(f"hooks 目录有非预期子目录: {item.name}")

        if issues:
            return False, f"路径沙箱验证发现 {len(issues)} 个问题", {"issues": issues}
        else:
            return True, "路径沙箱验证通过（Hook 已部署、配置已写入、无污染）", {
                "hook_deployed": True,
                "whitelist_configured": has_allowed_paths
            }
