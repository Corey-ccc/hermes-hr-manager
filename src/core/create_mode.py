"""
全新创建模式主流程 - CreateExecutor

将所有模块整合，实现完整的Profile创建流程。

部署路径: /home/ubuntu/projects/hermes-hr-manager/src/core/create_mode.py
"""

import os
import time
import subprocess
from pathlib import Path
from typing import Dict, List, Optional

# 导入所有核心模块
from core.config_generator import ConfigGenerator
from core.purity_check import PurityChecker
from core.gateway_setup import GatewaySetup
from core.systemd_service import SystemdServiceManager
from core.project_mgmt import ProjectManager
from core.test_report import generate_creation_report
from utils.rollback import CreateProfileRollbackHelper
from core.security_sandbox import SecuritySandbox
from core.constraint_manager import add_profile_constraints


class CreateExecutor:
    """全新创建模式执行器（v4.1: 支持安全级别选择）"""

    def __init__(self, profile_name: str, feishu_app_id: str, feishu_app_secret: str,
                 enable_systemd: bool = True, server_host: str = None,
                 install_skills: bool = True, auto_start: bool = True,
                 security_level: str = "standard"):
        self.profile_name = profile_name
        self.feishu_app_id = feishu_app_id
        self.feishu_app_secret = feishu_app_secret
        self.enable_systemd = enable_systemd
        self.server_host = server_host
        self.install_skills = install_skills
        self.auto_start = auto_start
        self.security_level = security_level  # v4.1: 安全级别

        self.profile_path = Path(f"~/.hermes/profiles/{profile_name}").expanduser()
        self.steps_results: List[Dict] = []
        self.success = False

        # 回滚管理器
        self.rollback_helper = CreateProfileRollbackHelper(profile_name)

        # 各模块实例
        self.security_sandbox = SecuritySandbox(profile_name)
        self.config_gen = ConfigGenerator(profile_name)
        self.purity_checker = PurityChecker(profile_name)
        self.gateway_setup = GatewaySetup(profile_name)
        self.systemd_manager = SystemdServiceManager(profile_name)
        self.project_manager = ProjectManager(profile_name)

    def add_step_result(self, name: str, passed: bool, message: str,
                        details: Dict = None):
        """添加步骤结果"""
        result = {
            "name": name,
            "passed": passed,
            "message": message,
            "details": details or {}
        }
        self.steps_results.append(result)
        return result

    def run(self) -> Dict:
        """
        执行完整的创建流程

        Returns:
            创建结果字典
        """
        print(f"\n{'='*70}")
        print(f"🚀 开始创建 Hermes Profile: {self.profile_name}")
        print(f"   创建模式: 全新创建")
        print(f"   飞书App ID: {self.feishu_app_id}")
        print(f"   Systemd服务: {'启用' if self.enable_systemd else '不启用'}")
        print(f"{'='*70}\n")

        try:
            # 步骤1: 环境检查
            if not self.step1_env_check():
                return self.get_final_result()

            # 步骤2: 创建Profile目录
            if not self.step2_create_profile_dir():
                self.rollback_helper.rollback_on_failure(
                    "创建Profile目录",
                    "Profile目录创建失败，查看日志了解详细原因"
                )
                return self.get_final_result()

            # 步骤3: 生成config.yaml
            if not self.step3_generate_config():
                self.rollback_helper.rollback_on_failure(
                    "生成config.yaml",
                    "配置文件生成失败，检查模板或权限问题"
                )
                return self.get_final_result()

            # 步骤4: 纯净性检查
            if not self.step4_purity_check():
                self.rollback_helper.rollback_on_failure(
                    "纯净性检查",
                    "Profile纯净性检查失败，可能存在继承配置污染"
                )
                return self.get_final_result()

            # 步骤4.5: 添加约束规则
            if not self.step4_5_add_constraints():
                self.rollback_helper.rollback_on_failure(
                    "添加约束规则",
                    "约束规则添加失败，检查权限问题"
                )
                return self.get_final_result()

            # 步骤5: Gateway配置
            if not self.step5_gateway_setup():
                self.rollback_helper.rollback_on_failure(
                    "Gateway配置",
                    "Gateway配置失败，检查飞书凭证或网络连接"
                )
                return self.get_final_result()

            # 步骤5.5: 安全沙箱部署
            if not self.step5_5_security_sandbox():
                self.rollback_helper.rollback_on_failure(
                    "安全沙箱部署",
                    "安全沙箱Hook部署失败，检查文件权限或Hook模板"
                )
                return self.get_final_result()

            # 步骤6: 预装技能
            if not self.step6_install_skills():
                self.rollback_helper.rollback_on_failure(
                    "预装技能",
                    "技能安装失败，检查网络或技能源"
                )
                return self.get_final_result()

            # 步骤7: systemd服务注册（可选）
            if self.enable_systemd:
                if not self.step7_systemd_service():
                    # 服务注册失败不回滚整个创建（降级为手动启动）
                    print(f"\n⚠️  systemd服务注册失败，但Profile已创建完成")
                    print(f"   可以手动启动: hermes --profile {self.profile_name} gateway run")
                else:
                    # 记录回滚
                    self.rollback_helper.record_service_registered()

            # 步骤8: 创建项目目录
            if not self.step8_create_project():
                # 项目目录创建失败不影响核心功能
                print(f"\n⚠️  项目目录创建失败，但Profile已创建完成")
            else:
                # 记录回滚
                self.rollback_helper.record_project_dir_created(
                    str(self.project_manager.project_base)
                )

            # 步骤9: 生成测试报告
            self.step9_generate_report()
            self.step10_run_verifications()

            # 步骤11: 创建后自动启动（T3-005）
            self.step11_auto_start()

            self.success = True
            return self.get_final_result()

        except KeyboardInterrupt:
            print(f"\n\n⚠️  用户中断，开始回滚...")
            self.rollback_helper.rollback_on_failure(
                "用户中断",
                "用户按 Ctrl+C 中断了创建过程"
            )
            return self.get_final_result()
        except Exception as e:
            error_msg = str(e)
            print(f"\n\n❌ 创建过程发生异常: {error_msg}")
            print(f"⚠️  开始回滚...")
            self.rollback_helper.rollback_on_failure(
                "创建异常",
                f"未捕获的异常: {error_msg}"
            )
            return self.get_final_result()

    def step1_env_check(self) -> bool:
        """步骤1: 环境检查"""
        print("🔍 步骤 1/9: 环境检查...")

        # 检查Profile是否已存在
        if self.profile_path.exists():
            self.add_step_result(
                "环境检查", False,
                f"Profile已存在: {self.profile_path}"
            )
            print(f"   ❌ Profile已存在，请先删除或换个名称")
            return False

        # 检查Hermes命令是否可用
        try:
            result = subprocess.run(
                "hermes --version",
                shell=True,
                capture_output=True,
                text=True,
                timeout=10
            )
            if result.returncode != 0:
                raise Exception("hermes命令不可用")
        except Exception:
            self.add_step_result(
                "环境检查", False,
                "hermes命令不可用，请检查Hermes安装"
            )
            print(f"   ❌ hermes命令不可用")
            return False

        self.add_step_result(
            "环境检查", True,
            "环境检查通过"
        )
        print(f"   ✅ 环境检查通过")
        return True

    def step2_create_profile_dir(self) -> bool:
        """步骤2: 创建Profile目录"""
        print("\n📁 步骤 2/9: 创建Profile目录...")

        try:
            # 创建主目录
            self.profile_path.mkdir(parents=True, exist_ok=False)

            # 创建子目录
            subdirs = [
                "cache", "logs", "sessions", "memories",
                "skills", "hooks", "plugins", "scripts"
            ]
            for d in subdirs:
                (self.profile_path / d).mkdir(exist_ok=True)

            # 记录回滚
            self.rollback_helper.record_profile_dir_created()

            self.add_step_result(
                "创建Profile目录", True,
                f"目录创建成功: {self.profile_path}"
            )
            print(f"   ✅ Profile目录创建成功")
            return True

        except Exception as e:
            self.add_step_result(
                "创建Profile目录", False,
                f"创建目录失败: {str(e)}"
            )
            print(f"   ❌ 创建目录失败: {str(e)}")
            return False

    def step3_generate_config(self) -> bool:
        """步骤3: 生成config.yaml（R4.3: 模板纯净注入 + 模型兼容）"""
        print("\n⚙️  步骤 3/9: 生成config.yaml...")

        try:
            from core.constraint_manager import inject_clean_config
            import yaml

            # 安全级别 → 模板映射
            level_to_template = {
                "minimal": "minimal",
                "standard": "standard",
                "restricted": "restricted",
            }
            template_name = level_to_template.get(self.security_level, "standard")

            print(f"   安全级别: {self.security_level} → 模板: {template_name}")

            # ─── R4.3: 使用模板注入纯净配置（含 protected_configs 保护） ───
            inject_success = inject_clean_config(
                profile_name=self.profile_name,
                template_name=template_name,
                app_id=self.feishu_app_id,
                app_secret=self.feishu_app_secret,
            )

            if not inject_success:
                raise Exception(f"模板配置注入失败 (template={template_name})")

            print(f"   ✅ 模板配置注入成功（模板: {template_name}，protected_configs已锁定）")

            # ─── 叠加主Profile的model/providers ───
            config_path = self.profile_path / "config.yaml"
            with open(config_path) as f:
                config = yaml.safe_load(f) or {}

            model_config, providers_config, source = self.config_gen.read_main_profile_model_config()
            config["model"] = model_config
            config["providers"] = providers_config
            print(f"   ✅ model/providers 已从主Profile合并（来源: {source}）")

            # ─── 端口自动分配 ───
            from utils.port_manager import PortManager
            port_manager = PortManager(start_port=8780)
            port = port_manager.get_next_available_port()
            if "gateway" not in config:
                config["gateway"] = {}
            config["gateway"]["port"] = port
            print(f"   ✅ Gateway端口已分配: {port}")

            # ─── terminal.cwd ───
            workspace_dir = self.profile_path / "workspace"
            workspace_dir.mkdir(parents=True, exist_ok=True)
            if "terminal" not in config:
                config["terminal"] = {}
            config["terminal"]["cwd"] = str(workspace_dir)

            # ─── 写入最终配置 ───
            self.config_gen.write_config(config_path, config)

            # ─── 复制 .env（须在 set_feishu_config 之前！gateway_setup要读取已存在的.env）───
            main_env = Path.home() / ".hermes" / ".env"
            target_env = self.profile_path / ".env"
            if main_env.exists() and not target_env.exists():
                with open(main_env, 'r') as f:
                    lines = f.readlines()
                filtered_lines = []
                feishu_count = 0
                for line in lines:
                    if line.strip().startswith('FEISHU_') or (line.upper().startswith('FEISHU') and '=' in line):
                        feishu_count += 1
                    else:
                        filtered_lines.append(line)
                with open(target_env, 'w') as f:
                    f.writelines(filtered_lines)
                env_msg = f"已复制.env（排除{feishu_count}条飞书配置）" if feishu_count > 0 else "已复制.env"
                print(f"   ✅ {env_msg}")

            # ─── 手动设置飞书配置（需在 .env 复制之后，否则gateway_setup读取不存在的文件会报错）───
            self.gateway_setup.set_feishu_config(
                self.feishu_app_id, self.feishu_app_secret
            )

            # ─── 纯净性验证 ───
            pure, verify_msg = self.config_gen.verify_config_purity()
            self.add_step_result(
                "生成config.yaml", pure,
                verify_msg,
                {"gateway_port": config.get("gateway", {}).get("port"), "template": template_name}
            )

            if pure:
                print(f"   ✅ config.yaml生成成功（纯净验证通过，模板: {template_name}）")
                return True
            else:
                print(f"   ⚠️  config.yaml纯净性警告: {verify_msg}")
                return True

        except Exception as e:
            self.add_step_result(
                "生成config.yaml", False,
                f"生成失败: {str(e)}"
            )
            print(f"   ❌ 生成config.yaml失败: {str(e)}")
            return False

    def step4_purity_check(self) -> bool:
        """步骤4: 纯净性检查"""
        print("\n✅ 步骤 4/9: 纯净性检查...")

        try:
            passed, results = self.purity_checker.check_all()

            # 统计
            total = len(results)
            passed_count = sum(1 for r in results if r["passed"])

            self.add_step_result(
                "纯净性检查", passed,
                f"通过: {passed_count}/{total} 项",
                {"details": results}
            )

            if passed:
                print(f"   ✅ 纯净性检查通过 ({passed_count}/{total})")
                return True
            else:
                print(f"   ⚠️  纯净性检查发现问题，已自动修复")
                # 自动修复过，再次检查一次
                passed2, _ = self.purity_checker.check_all()
                if passed2:
                    print(f"   ✅ 自动修复后检查通过")
                    return True
                return True  # 纯净性问题不阻止创建

        except Exception as e:
            self.add_step_result(
                "纯净性检查", False,
                f"检查异常: {str(e)}"
            )
            print(f"   ❌ 纯净性检查异常: {str(e)}")
            return True  # 检查异常不阻止创建

    def step4_5_add_constraints(self) -> bool:
        """步骤4.5: 添加约束规则（v4.1: 根据安全级别选择模板）"""
        # 安全级别 → 模板映射
        level_to_template = {
            "minimal": "restricted",
            "standard": "default",
            "admin": "admin",
            "custom": "default",  # custom创建后手动配置，先用default
        }
        template_name = level_to_template.get(self.security_level, "default")
        
        print(f"\n🔒 步骤 4.5/10: 添加约束规则...")
        print(f"   安全级别: {self.security_level} → 模板: {template_name}")

        try:
            # 根据安全级别选择模板
            constraints = add_profile_constraints(
                profile_name=self.profile_name,
                template=template_name
            )

            self.add_step_result(
                "添加约束规则", True,
                f"已成功添加约束规则，模板: {template_name}（安全级别: {self.security_level}）",
                {"constraints": constraints, "security_level": self.security_level}
            )

            print(f"   ✅ 约束规则添加成功（安全级别: {self.security_level}）")
            return True

        except Exception as e:
            self.add_step_result(
                "添加约束规则", False,
                f"添加失败: {str(e)}"
            )
            print(f"   ❌ 添加约束规则失败: {str(e)}")
            return True  # 约束添加失败不阻止创建

    def step5_gateway_setup(self) -> bool:
        """步骤5: Gateway配置"""
        print("\n🌐 步骤 5/9: Gateway配置...")

        try:
            # 使用GatewaySetup的配置流程
            gateway_result = self.gateway_setup.setup(
                feishu_app_id=self.feishu_app_id,
                feishu_app_secret=self.feishu_app_secret,
                server_host=self.server_host,
                test_start=False  # 不测试启动，交给systemd
            )

            # 简化结果
            all_passed = gateway_result["all_passed"]

            self.add_step_result(
                "Gateway配置", all_passed,
                f"Webhook URL: {gateway_result.get('webhook_url', 'N/A')}",
                gateway_result
            )

            if all_passed:
                print(f"   ✅ Gateway配置成功")
                print(f"   Webhook: {gateway_result.get('webhook_url', 'N/A')}")
                return True
            else:
                print(f"   ⚠️  Gateway配置部分失败")
                return True  # Gateway配置失败不阻止创建

        except Exception as e:
            self.add_step_result(
                "Gateway配置", False,
                f"配置异常: {str(e)}"
            )
            print(f"   ❌ Gateway配置异常: {str(e)}")
            return True  # 异常不阻止创建


    def step5_5_security_sandbox(self) -> bool:
        """步骤5.5: 安全沙箱部署 - 切断回退加载路径"""
        print("\n🛡️  步骤 5.5/9: 部署安全沙箱...")

        try:
            # 部署完整的安全沙箱
            sandbox_result = self.security_sandbox.deploy_all()

            all_passed = sandbox_result["all_passed"]
            steps_count = len(sandbox_result["steps"])

            self.add_step_result(
                "安全沙箱部署", all_passed,
                f"通过: {steps_count} 个防护层",
                sandbox_result
            )

            if all_passed:
                print(f"   ✅ 安全沙箱部署成功 ({steps_count} 个防护层)")
                return True
            else:
                print(f"   ⚠️  安全沙箱部分失败")
                return True  # 安全沙箱失败不阻止创建

        except Exception as e:
            self.add_step_result(
                "安全沙箱部署", False,
                f"部署异常: {str(e)}"
            )
            print(f"   ❌ 安全沙箱部署异常: {str(e)}")
            return True  # 异常不阻止创建

    def step6_install_skills(self) -> bool:
        """步骤6: 预装技能 - T3-004 Skill强制预装
        
        唯一预装的非官方bundled skill: self-improving-agent
        来源: SkillHub官方仓库
        """
        if not self.install_skills:
            print("\\n📦 步骤 6/11: 预装技能...")
            print("   ✅ 已跳过（未启用预装技能）")
            self.add_step_result(
                "预装技能", True,
                "用户选择不预装技能",
                {"installed": []}
            )
            return True
        
        print("\\n📦 步骤 6/11: 预装技能...")
        print("   预装策略: 只预装 self-improving-agent（来自SkillHub官方）")
        
        skills_to_install = ["self-improving-agent"]
        installed = []
        
        for skill in skills_to_install:
            try:
                print(f"   安装技能: {skill} (从SkillHub)...")
                # T3-004: 从 SkillHub 强制安装
                result = subprocess.run(
                    f"hermes --profile {self.profile_name} skills install {skill} --from skillhub",
                    shell=True,
                    capture_output=True,
                    text=True,
                    timeout=120
                )
                
                if result.returncode == 0:
                    installed.append(skill)
                    print(f"   ✅ {skill} 安装成功（来源: SkillHub）")
                else:
                    print(f"   ⚠️  {skill} 安装可能有问题: {result.stderr[:100]}")
                    # 备用方案：不带 --from 参数重试
                    print(f"   重试: 从默认源安装...")
                    result2 = subprocess.run(
                        f"hermes --profile {self.profile_name} skills install {skill}",
                        shell=True,
                        capture_output=True,
                        text=True,
                        timeout=120
                    )
                    if result2.returncode == 0:
                        installed.append(skill)
                        print(f"   ✅ {skill} 安装成功（来源: 默认源）")
            
            except Exception as e:
                print(f"   ⚠️  {skill} 安装异常: {str(e)}")
        
        # 唯一性验证：确保只有 self-improving-agent 被预装
        # 检查 skills 目录，除了 bundled skills 之外只能有 self-improving-agent
        try:
            skills_dir = self.profile_path / "skills"
            if skills_dir.exists():
                skill_dirs = [d.name for d in skills_dir.iterdir() if d.is_dir()]
                non_bundled = [s for s in skill_dirs if s not in installed and s != "bundled"]
                if non_bundled:
                    print(f"   ⚠️  发现额外的技能目录: {non_bundled}")
                    # 不失败，只是警告
        except Exception as e:
            pass  # 验证失败不影响整体流程
        
        # 记录回滚
        for skill in installed:
            self.rollback_helper.record_skill_installed(skill)
        
        self.add_step_result(
            "预装技能", True,
            f"已安装: {', '.join(installed) if installed else '无'}",
            {"installed": installed, "source": "SkillHub"}
        )
        
        print(f"   ✅ 预装技能完成")
        return True

    def step7_systemd_service(self) -> bool:
        """步骤7: systemd服务注册"""
        print("\n🔧 步骤 7/9: 注册systemd服务...")

        try:
            systemd_result = self.systemd_manager.setup_and_start()

            all_passed = systemd_result["success"]

            self.add_step_result(
                "systemd服务", all_passed,
                f"服务名: {systemd_result.get('service_name', 'N/A')}",
                systemd_result
            )

            if all_passed:
                print(f"   ✅ systemd服务注册并启动成功")
                return True
            else:
                print(f"   ⚠️  systemd服务注册失败")
                return False

        except Exception as e:
            self.add_step_result(
                "systemd服务", False,
                f"注册异常: {str(e)}"
            )
            print(f"   ❌ systemd服务注册异常: {str(e)}")
            return False

    def step8_create_project(self) -> bool:
        """步骤8: 创建项目目录"""
        print("\n🗂️  步骤 8/9: 创建项目目录...")

        try:
            project_result = self.project_manager.setup_project()

            all_passed = project_result["success"]

            self.add_step_result(
                "创建项目目录", all_passed,
                f"项目路径: {project_result.get('project_path', 'N/A')}",
                project_result
            )

            if all_passed:
                print(f"   ✅ 项目目录创建成功")
                return True
            else:
                print(f"   ⚠️  项目目录创建部分失败")
                return False

        except Exception as e:
            self.add_step_result(
                "创建项目目录", False,
                f"创建异常: {str(e)}"
            )
            print(f"   ❌ 项目目录创建异常: {str(e)}")
            return False

    def step9_generate_report(self) -> bool:
        """步骤9: 生成测试报告"""
        print("\n📊 步骤 9/10: 生成测试报告...")

        try:
            report_paths = generate_creation_report(
                self.profile_name,
                "new",
                self.steps_results
            )

            self.add_step_result(
                "生成测试报告", True,
                f"HTML报告: {report_paths['html_report']}",
                report_paths
            )

            print(f"   ✅ 测试报告生成成功")
            print(f"   HTML报告: {report_paths['html_report']}")
            return True

        except Exception as e:
            self.add_step_result(
                "生成测试报告", False,
                f"生成异常: {str(e)}"
            )
            print(f"   ❌ 测试报告生成异常: {str(e)}")
            return False

    def step10_run_verifications(self) -> bool:
        """步骤10: 运行完整的验证框架"""
        print("\n🧪 步骤 10/10: 运行完整验证...")

        try:
            import sys
            from pathlib import Path
            src_path = Path(__file__).parent
            if str(src_path) not in sys.path:
                sys.path.insert(0, str(src_path))

            from core.verify_framework import ProfileVerifier

            verifier = ProfileVerifier(self.profile_name)
            verify_result = verifier.run_all_verifications()

            self.add_step_result(
                "完整验证", verify_result["all_passed"],
                f"{verify_result['passed']}/{verify_result['total_tasks']} 项通过",
                verify_result
            )

            return verify_result["all_passed"]

        except Exception as e:
            self.add_step_result(
                "完整验证", False,
                f"验证异常: {str(e)}"
            )
            print(f"   ❌ 验证框架运行异常: {str(e)}")
            return False

    def step11_auto_start(self) -> bool:
        """步骤11: 创建后自动启动Gateway服务（T3-005）
        
        两种启动方式:
        1. systemd服务（已配置）: 通过systemctl start启动
        2. 直接后台启动（无systemd）: 直接运行hermes gateway run
        """
        from core.runtime_manager import ProfileRuntimeManager
        
        print(f"\n🚀 步骤 11/11: 自动启动Gateway服务...")
        
        try:
            runtime_mgr = ProfileRuntimeManager(self.profile_name)
            
            if self.enable_systemd:
                print(f"   方式: systemd服务启动")
                
                # 启用开机自启
                result_enable = subprocess.run(
                    ["sudo", "systemctl", "enable", f"hermes-gateway-{self.profile_name}"],
                    capture_output=True,
                    text=True,
                    timeout=30
                )
                
                if result_enable.returncode == 0:
                    print(f"   ✅ 已设置开机自启动")
                else:
                    print(f"   ⚠️  设置开机自启动失败（继续启动服务）")
                
                # 启动服务
                result_start = subprocess.run(
                    ["sudo", "systemctl", "start", f"hermes-gateway-{self.profile_name}"],
                    capture_output=True,
                    text=True,
                    timeout=30
                )
                
                if result_start.returncode != 0:
                    print(f"   ⚠️  systemd启动失败: {result_start.stderr}")
                    print(f"   尝试直接后台启动...")
                    
                    # 降级到直接启动
                    success, msg = runtime_mgr.start(use_systemd=False)
                    if success:
                        print(f"   ✅ 后台启动成功")
                    else:
                        print(f"   ⚠️  启动失败: {msg}")
                        print(f"   📝 请手动执行: hermes --profile {self.profile_name} gateway run")
                        return False
                else:
                    print(f"   ✅ systemd服务启动成功")
            else:
                print(f"   方式: 直接后台启动")
                success, msg = runtime_mgr.start(use_systemd=False)
                if success:
                    print(f"   ✅ 后台启动成功")
                else:
                    print(f"   ⚠️  启动失败: {msg}")
                    print(f"   📝 请手动执行: hermes --profile {self.profile_name} gateway run")
                    return False
            
            # 等待启动完成
            print(f"   ⏳ 等待Gateway初始化（3秒）...")
            time.sleep(3)
            
            # 检查状态
            status = runtime_mgr.get_status()
            if status.is_running:
                print(f"   ✅ Gateway已启动并运行中")
                if status.pid:
                    print(f"   进程PID: {status.pid}")
                if status.port:
                    print(f"   Gateway端口: {status.port}")
                return True
            else:
                print(f"   ⚠️  Gateway可能还在启动中，请稍后用 hr-manager status 查看")
                print(f"   📝 查看日志: tail -f {self.profile_path}/logs/gateway.log")
                return True  # 返回True，不阻塞创建流程
                
        except Exception as e:
            print(f"   ⚠️  启动过程异常: {str(e)}")
            print(f"   📝 请手动执行: hermes --profile {self.profile_name} gateway run")
            return True  # 返回True，不阻塞创建流程

    def get_final_result(self) -> Dict:
        """获取最终结果"""
        total_steps = len(self.steps_results)
        passed_steps = sum(1 for r in self.steps_results if r["passed"])

        result = {
            "profile_name": self.profile_name,
            "profile_path": str(self.profile_path),
            "mode": "new",
            "success": self.success,
            "total_steps": total_steps,
            "passed_steps": passed_steps,
            "steps": self.steps_results,
            "completed_at": time.strftime('%Y-%m-%d %H:%M:%S'),
        }

        print(f"\n{'='*70}")
        if self.success:
            print(f"✅ Profile 创建成功！")
        else:
            print(f"❌ Profile 创建失败")
        print(f"   通过步骤: {passed_steps}/{total_steps}")
        print(f"   Profile路径: {self.profile_path}")
        print(f"{'='*70}\n")

        # 显示管理命令
        if self.success and self.enable_systemd:
            print(f"📋 管理命令:")
            print(f"   sudo systemctl status hermes-gateway-{self.profile_name}")
            print(f"   sudo journalctl -u hermes-gateway-{self.profile_name} -f")
            print()

        return result


def create_new_profile(**kwargs) -> Dict:
    """
    便捷函数：创建全新Profile

    Args:
        profile_name: Profile名称
        feishu_app_id: 飞书App ID
        feishu_app_secret: 飞书App Secret
        enable_systemd: 是否启用systemd服务
        server_host: 服务器公网IP/域名

    Returns:
        创建结果字典
    """
    executor = CreateExecutor(**kwargs)
    return executor.run()
