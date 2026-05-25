"""
Hermes人事经理 - 交互式表单引擎 v4.1
模块路径: src/core/form_engine.py

4步创建流程（v4.1）:
1. 飞书信息（验证App ID + App Secret）
2. Profile名称（默认：Profile-{APPID后8位}）
3. 安全限制级别（最小/标准/管理员/自定义）
4. 确认信息并创建

4步克隆流程（v4.1）:
1. 飞书信息
2. Profile名称（默认：Profile-{APPID后8位}）
3. Profile列表 + 详情展示
4. 确认并开始克隆

已移除功能（v4.1）:
- ❌ "创建模式选择" —— create/clone通过独立命令完成
- ❌ "Profile类型"选择 —— 不再需要
- ❌ "是否启用约束系统"询问 —— 强制启用
- ❌ "是否自动启动"询问 —— 默认自动启动
"""

import re
import json
import sys
from pathlib import Path
from typing import Dict, Tuple, Optional, List, Any
from dataclasses import dataclass, field

from .feishu_verifier import FeishuVerifier


@dataclass
class FormState:
    """表单状态数据类"""
    step: int = 0
    app_id: str = ""
    app_secret: str = ""
    profile_name: str = ""
    security_level: str = ""  # 创建模式: minimal/standard/admin/custom
    source_profile: str = ""  # 克隆模式: 克隆源Profile名称
    confirmed: bool = False
    errors: Dict[str, str] = field(default_factory=dict)

    def is_valid(self) -> bool:
        """检查当前步骤是否有效"""
        if self.step >= 1:
            if not self.app_id or not self.app_secret:
                return False
        if self.step >= 2:
            if not self.profile_name:
                return False
        if self.step >= 3:
            # 创建模式需要security_level，克隆模式需要source_profile
            pass  # 由具体流程验证
        return True


# 安全级别模板映射
SECURITY_LEVELS = {
    "minimal": {
        "name": "最小权限",
        "id": "minimal",
        "description": "仅允许访问白名单路径和Skill，最高安全性",
        "skill_whitelist": ["self-improving-agent"],
        "skill_blacklist": ["memory-vault", "token-optimize", "hermes-configure", "*"],
        "path_allowed": ["/tmp/**", "/home/*/.hermes/profiles/{profile_name}/**"],
        "path_denied": ["/**"],
    },
    "standard": {
        "name": "标准权限",
        "id": "standard",
        "description": "平衡安全与灵活性，推荐大多数场景使用",
        "skill_whitelist": [],
        "skill_blacklist": ["memory-vault", "token-optimize"],
        "path_allowed": [
            "/tmp/**",
            "/home/*/.hermes/profiles/{profile_name}/**",
            "/home/*/projects/{profile_name}/**",
        ],
        "path_denied": [
            "/home/*/.hermes/**",
            "/home/*/projects/hermes-hr-manager/**",
            "/etc/**",
            "/root/**",
        ],
    },
    "admin": {
        "name": "管理员权限",
        "id": "admin",
        "description": "无任何限制，仅可信Profile使用",
        "skill_whitelist": ["*"],
        "skill_blacklist": [],
        "path_allowed": ["/**"],
        "path_denied": [],
    },
    "custom": {
        "name": "自定义",
        "id": "custom",
        "description": "创建后手动配置约束规则，默认继承标准权限",
        "skill_whitelist": [],
        "skill_blacklist": ["memory-vault", "token-optimize"],
        "path_allowed": [
            "/tmp/**",
            "/home/*/.hermes/profiles/{profile_name}/**",
        ],
        "path_denied": [],
    },
}


class FormEngine:
    """
    交互式表单引擎 v4.1

    支持两套独立流程：
    - create: 全新创建Profile（4步，含安全级别选择）
    - clone: 克隆Profile（4步，含Profile列表展示）
    """

    # 创建流程步骤标题
    CREATE_STEP_TITLES = {
        0: "飞书机器人配置",
        1: "Profile名称设置",
        2: "安全限制级别",
        3: "创建信息预览确认",
    }

    # 克隆流程步骤标题
    CLONE_STEP_TITLES = {
        0: "飞书机器人配置",
        1: "Profile名称设置",
        2: "选择克隆源",
        3: "克隆信息预览确认",
    }

    def __init__(self, hr_home: Optional[Path] = None):
        self.hr_home = hr_home or Path.home() / ".hermes-hr-manager"
        self.state = FormState()
        self.verifier = FeishuVerifier()
        self.profiles_dir = Path.home() / ".hermes" / "profiles"

    def print_header(self, step: int, titles: dict):
        """打印步骤标题"""
        title = titles.get(step, f"步骤 {step + 1}")
        print()
        print("=" * 70)
        print(f"  步骤 {step + 1}/4: {title}")
        print("=" * 70)
        print()

    def input_with_default(
        self,
        prompt: str,
        default: str = "",
        required: bool = True,
        validator: Optional[callable] = None,
        is_password: bool = False,
    ) -> Tuple[bool, str, str]:
        """带默认值和验证的输入"""
        if default:
            prompt = f"{prompt} [默认: {default}] "

        while True:
            try:
                value = input(f"{prompt} > ").strip()
            except (EOFError, KeyboardInterrupt):
                return False, "", "用户取消输入"

            if not value and default:
                value = default

            if required and not value:
                print("  ❌ 此项不能为空，请输入")
                continue

            if validator:
                valid, msg = validator(value)
                if not valid:
                    print(f"  ❌ {msg}")
                    retry = input("  重新输入？[Y/n] ").strip().lower()
                    if retry in ("n", "no"):
                        return False, value, msg
                    continue

            return True, value, ""

    def validate_app_id(self, app_id: str) -> Tuple[bool, str]:
        """验证App ID格式"""
        if not re.match(r'^cli_[a-f0-9]{16}$', app_id):
            return False, "App ID格式不正确，应为 cli_ 开头 + 16位十六进制字符"
        return True, "格式正确"

    def get_existing_profiles(self) -> List[str]:
        """获取已存在的Profile列表"""
        if not self.profiles_dir.exists():
            return []
        profiles = []
        for p in self.profiles_dir.iterdir():
            if p.is_dir() and (p / "config.yaml").exists():
                profiles.append(p.name)
        return sorted(profiles)

    def generate_default_profile_name(self) -> str:
        """生成默认的Profile名称（v4.1: Profile-{APPID后8位}）"""
        if self.state.app_id:
            suffix = self.state.app_id[-8:]
            return f"profile-{suffix}"
        return "my-profile"

    # ============================================
    # 步骤 1（通用）: 飞书机器人配置
    # ============================================

    def step_feishu_config(self) -> bool:
        """步骤1: 飞书机器人配置（创建/克隆共用）"""
        self.print_header(0, self.CREATE_STEP_TITLES)

        print("  📋 请输入飞书机器人的配置信息")
        print()
        print("  提示：")
        print("    1. 访问 https://open.feishu.cn/app")
        print("    2. 进入您的机器人应用")
        print("    3. 在『凭证与基础信息』中复制 App ID 和 App Secret")
        print("    4. 确保机器人已『发布版本』并开通权限")
        print()

        # 输入 App ID
        valid, app_id, msg = self.input_with_default(
            "  App ID",
            default=self.state.app_id,
            required=True,
            validator=self.validate_app_id,
        )
        if not valid:
            return False
        self.state.app_id = app_id

        print()

        # 输入 App Secret
        valid, app_secret, msg = self.input_with_default(
            "  App Secret",
            default=self.state.app_secret,
            required=True,
            is_password=True,
        )
        if not valid:
            return False
        self.state.app_secret = app_secret

        print()
        print("  🔍 正在验证飞书凭证有效性...")

        # 实时验证飞书凭证
        success, result = self.verifier.verify(self.state.app_id, self.state.app_secret)

        if not success:
            print(f"  ❌ 飞书验证失败：{result}")
            print()
            print("  可能的原因：")
            print("    1. App ID 或 App Secret 输入错误")
            print("    2. 机器人应用尚未创建或已删除")
            print("    3. 网络连接问题")
            print()
            retry = input("  重新输入？[Y/n] ").strip().lower()
            if retry in ("n", "no"):
                return False
            return self.step_feishu_config()

        # 验证成功，显示机器人信息
        print(f"  ✅ 飞书验证成功！")
        if isinstance(result, dict):
            if app_name := result.get("app_name"):
                print(f"     机器人名称: {app_name}")
            if app_type := result.get("app_type"):
                print(f"     应用类型: {app_type}")
        print()

        self.state.step = 1
        return True

    # ============================================
    # 步骤 2（通用）: Profile名称设置
    # ============================================

    def step_profile_name(self) -> bool:
        """步骤2: Profile名称设置"""
        # 使用创建流程的标题（名称一样）
        self.print_header(1, self.CREATE_STEP_TITLES)

        default_name = self.generate_default_profile_name()

        print("  📋 请设置Profile名称")
        print()
        print(f"  Profile将保存在：~/.hermes/profiles/<名称>/")
        print(f"  默认名称基于 App ID 后8位生成")
        print()

        valid, profile_name, msg = self.input_with_default(
            "  Profile名称",
            default=default_name,
            required=True,
        )
        if not valid:
            return False

        # 检查是否已存在
        profile_path = self.profiles_dir / profile_name
        if profile_path.exists():
            print(f"  ⚠️  警告：Profile '{profile_name}' 已存在")
            overwrite = input("  是否覆盖？[y/N] ").strip().lower()
            if overwrite not in ("y", "yes"):
                print("  请重新选择Profile名称")
                return self.step_profile_name()

        self.state.profile_name = profile_name
        print(f"  ✅ Profile名称：{self.state.profile_name}")

        self.state.step = 2
        return True

    # ============================================
    # 步骤 3（创建）: 安全限制级别
    # ============================================

    def step_security_level(self) -> bool:
        """步骤3: 安全限制级别选择（仅创建模式）"""
        self.print_header(2, self.CREATE_STEP_TITLES)

        print("  📋 请选择安全限制级别")
        print()

        levels = list(SECURITY_LEVELS.keys())
        for i, level_id in enumerate(levels, 1):
            level = SECURITY_LEVELS[level_id]
            print(f"    [{i}] {level['name']}")
            print(f"        {level['description']}")
            # 显示白名单摘要
            if level["skill_whitelist"]:
                ws = ", ".join(level["skill_whitelist"])
                print(f"        Skill白名单: {ws}")
            if level["skill_blacklist"]:
                bs = ", ".join(level["skill_blacklist"])
                print(f"        Skill黑名单: {bs}")
            if level["path_allowed"]:
                pas = "; ".join(level["path_allowed"])
                print(f"        允许路径: {pas}")
            print()

        while True:
            choice = input("  请选择编号 [1-4] > ").strip()
            try:
                idx = int(choice) - 1
                if 0 <= idx < len(levels):
                    self.state.security_level = levels[idx]
                    level = SECURITY_LEVELS[levels[idx]]
                    print(f"  ✅ 已选择：{level['name']} — {level['description']}")
                    self.state.step = 3
                    return True
                else:
                    print(f"  ❌ 编号超出范围，请输入 1~{len(levels)}")
            except ValueError:
                print("  ❌ 请输入有效数字")

    # ============================================
    # 步骤 3（克隆）: 选择克隆源 + 展示详情
    # ============================================

    def step_clone_source_list(self) -> bool:
        """步骤3: 展示Profile列表 + 每项详情（仅克隆模式）"""
        self.print_header(2, self.CLONE_STEP_TITLES)

        existing = self.get_existing_profiles()

        if not existing:
            print("  ❌ 未找到任何已存在的Profile")
            print()
            print("  可能的原因：")
            print("    1. 还没有创建过任何Profile")
            print("    2. Profile目录不在默认位置")
            print()
            retry = input("  重新检查？[Y/n] ").strip().lower()
            if retry in ("n", "no"):
                return False
            return self.step_clone_source_list()

        print("  📋 可选克隆源Profile：")
        print()

        for i, name in enumerate(existing, 1):
            print(f"    [{i}] {name}")
            profile_path = self.profiles_dir / name
            config_file = profile_path / "config.yaml"
            gateway_log = profile_path / "gateway.log"
            systemd_service = f"hermes-{name}.service"

            # 获取详情
            status = "❌ 未知"
            import os as _os
            if systemd_result := _os.popen(f"systemctl is-active {systemd_service} 2>/dev/null").read().strip():
                status = systemd_result

            created = "?"
            if config_file.exists():
                import datetime
                mtime = _os.path.getmtime(config_file)
                created = datetime.datetime.fromtimestamp(mtime).strftime("%m-%d %H:%M")

            print(f"         状态: {status}")
            print(f"         创建时间: {created}")
            # 读取约束状态
            constraints_active = "✅ 已启用" if _os.path.exists(str(profile_path / "constraints")) else "⚠️ 未配置"
            print(f"         约束状态: {constraints_active}")
            print()

        while True:
            choice = input("  请选择编号 > ").strip()
            try:
                idx = int(choice) - 1
                if 0 <= idx < len(existing):
                    self.state.source_profile = existing[idx]
                    print(f"  ✅ 已选择克隆源：{self.state.source_profile}")
                    self.state.step = 3
                    return True
                else:
                    print(f"  ❌ 编号超出范围，请输入 1~{len(existing)}")
            except ValueError:
                print("  ❌ 请输入有效数字")

    # ============================================
    # 步骤 4（创建）: 创建信息预览确认
    # ============================================

    def step_preview_confirm_create(self) -> bool:
        """步骤4: 创建信息预览确认"""
        self.print_header(3, self.CREATE_STEP_TITLES)

        level = SECURITY_LEVELS.get(self.state.security_level, {})
        level_name = level.get("name", self.state.security_level) if level else self.state.security_level

        profile_path = self.profiles_dir / self.state.profile_name

        print("  📋 创建信息预览：")
        print()
        print(f"    App ID:     {self.state.app_id}")
        print(f"    Profile名:  {self.state.profile_name}")
        print(f"    保存路径:   {profile_path}")
        print(f"    安全级别:   {level_name}")
        print()
        print(f"  安全特性（自动启用，无需额外操作）:")
        print(f"    ✅ Skill约束 — 自动限制可用Skill")
        print(f"    ✅ 路径约束 — 文件访问白名单")
        print(f"    ✅ systemd自动启动 — 开机自启")
        print(f"    ✅ 系统自检 — 创建后自动验证")
        print()
        print(f"  ⚠️  确认前请注意：")
        print(f"    1. 确认飞书凭证正确无误")
        print(f"    2. 确认Profile名称正确")
        print(f"    3. 如有同名Profile已存在，将被覆盖")
        print(f"    4. 安全级别创建后可通过 `hermes-hr constraints` 修改")
        print()

        confirm = input("  确认以上信息，开始创建？[Y/n] > ").strip().lower()
        if confirm in ("n", "no"):
            print()
            modify = input("  需要修改哪一步？(1=飞书 2=名称 3=安全级别 n=取消) > ").strip()
            if modify == "1":
                self.state.step = 0
                return self.step_feishu_config()
            elif modify == "2":
                self.state.step = 1
                return self.step_profile_name()
            elif modify == "3":
                self.state.step = 2
                return self.step_security_level()
            else:
                print("  用户取消创建")
                return False

        self.state.confirmed = True
        return True

    # ============================================
    # 步骤 4（克隆）: 克隆信息预览确认
    # ============================================

    def step_preview_confirm_clone(self) -> bool:
        """步骤4: 克隆信息预览确认"""
        self.print_header(3, self.CLONE_STEP_TITLES)

        profile_path = self.profiles_dir / self.state.profile_name

        print("  📋 克隆信息预览：")
        print()
        print(f"    App ID:     {self.state.app_id}")
        print(f"    Profile名:  {self.state.profile_name}")
        print(f"    克隆源:     {self.state.source_profile}")
        print(f"    保存路径:   {profile_path}")
        print()
        print("  克隆特性：")
        print("    ✅ 配置完整复制（排除飞书凭证）")
        print("    ✅ 端口自动重新分配")
        print("    ✅ systemd自动启动")
        print("    ✅ 创建后自动启动")
        print()
        print("  ⚠️  克隆不包括项目目录（projects/），请手动复制")
        print()

        confirm = input("  确认以上信息，开始克隆？[Y/n] > ").strip().lower()
        if confirm in ("n", "no"):
            print()
            modify = input("  需要修改哪一步？(1=飞书 2=名称 3=克隆源 n=取消) > ").strip()
            if modify == "1":
                self.state.step = 0
                return self.step_feishu_config()
            elif modify == "2":
                self.state.step = 1
                return self.step_profile_name()
            elif modify == "3":
                self.state.step = 2
                return self.step_clone_source_list()
            else:
                print("  用户取消克隆")
                return False

        self.state.confirmed = True
        return True

    # ============================================
    # 运行流程
    # ============================================

    def run_create(self) -> Tuple[bool, 'FormState']:
        """运行创建表单流程（4步）"""
        print()
        print("╔" + "═" * 68 + "╗")
        print("║" + " " * 15 + "Hermes人事经理 v4.1" + " " * 30 + "║")
        print("║" + " " * 15 + "Profile 创建向导" + " " * 31 + "║")
        print("╚" + "═" * 68 + "╝")
        print()
        print("  🎉 本工具将引导您创建一个独立的 Hermes Agent Profile：")
        print()
        print("    ✅ 100% 纯净隔离，不继承主Hermes的配置污染")
        print("    ✅ 飞书机器人独立配置，互斥锁隔离")
        print("    ✅ 安全级别选择，自动应用约束")
        print("    ✅ 自动部署systemd服务，开机自启动")
        print("    ✅ 创建后自动启动，立即可用")
        print()

        create_steps = [
            (0, self.step_feishu_config),
            (1, self.step_profile_name),
            (2, self.step_security_level),
            (3, self.step_preview_confirm_create),
        ]

        for step_num, step_func in create_steps:
            if step_num < self.state.step:
                continue

            if not step_func():
                print()
                print("=" * 70)
                print("  ❌ 创建流程已取消")
                print("=" * 70)
                return False, self.state

        # 所有步骤完成
        print()
        print("=" * 70)
        print("  ✅ 表单填写完成，开始创建Profile...")
        print("=" * 70)
        print()

        return True, self.state

    def run_clone(self) -> Tuple[bool, 'FormState']:
        """运行克隆表单流程（4步）"""
        print()
        print("╔" + "═" * 68 + "╗")
        print("║" + " " * 15 + "Hermes人事经理 v4.1" + " " * 30 + "║")
        print("║" + " " * 15 + "Profile 克隆向导" + " " * 31 + "║")
        print("╚" + "═" * 68 + "╝")
        print()
        print("  🎉 本工具将引导您克隆一个现有的 Profile：")
        print()
        print("    ✅ 100% 一致复制，包含配置、技能")
        print("    ✅ 自动排除飞书配置，重新分配端口")
        print("    ✅ 创建后自动启动，立即可用")
        print()

        clone_steps = [
            (0, self.step_feishu_config),
            (1, self.step_profile_name),
            (2, self.step_clone_source_list),
            (3, self.step_preview_confirm_clone),
        ]

        for step_num, step_func in clone_steps:
            if step_num < self.state.step:
                continue

            if not step_func():
                print()
                print("=" * 70)
                print("  ❌ 克隆流程已取消")
                print("=" * 70)
                return False, self.state

        # 所有步骤完成
        print()
        print("=" * 70)
        print("  ✅ 表单填写完成，开始克隆Profile...")
        print("=" * 70)
        print()

        return True, self.state

    # ============================================
    # 向导模式（Agent友好，无input()）
    # ============================================

    # ---- 创建向导 ----

    def guide_schema_create(self) -> Dict:
        """返回创建表单的字段Schema（Agent友好）

        4个字段：app_id, app_secret, profile_name, security_level
        """
        default_name = self.generate_default_profile_name()

        schema = {
            "schema_version": "2.0",
            "mode": "guide_create",
            "description": "Hermes HR Manager Profile 创建向导（v4.1 4步流程）",
            "steps": [
                {
                    "step": 1,
                    "title": "飞书App ID",
                    "field": "app_id",
                    "prompt": "请输入飞书机器人的 App ID",
                    "validation": r"regex:^cli_[a-f0-9]{16}$",
                    "default": "",
                    "note": "格式: cli_ 开头 + 16位十六进制字符，如 cli_a7f3b2abcd123456"
                },
                {
                    "step": 2,
                    "title": "飞书App Secret",
                    "field": "app_secret",
                    "prompt": "请输入飞书机器人的 App Secret",
                    "validation": "required",
                    "default": "",
                    "note": "可在飞书开放平台「凭证与基础信息」中查看"
                },
                {
                    "step": 3,
                    "title": "Profile名称",
                    "field": "profile_name",
                    "prompt": "请输入Profile名称（小写字母/数字/连字符/下划线）",
                    "validation": r"regex:^[a-z0-9][a-z0-9_-]{0,63}$",
                    "default": default_name,
                    "note": "名称必须全小写，否则Hermes无法识别；默认基于App ID后8位"
                },
                {
                    "step": 4,
                    "title": "安全限制级别",
                    "field": "security_level",
                    "prompt": "请选择安全级别：minimal（最小）/ standard（标准）/ admin（管理员）/ custom（自定义）",
                    "validation": "enum:minimal,standard,admin,custom",
                    "default": "standard",
                    "note": "minimal=最高安全; standard=推荐; admin=全开放; custom=创建后配置"
                },
            ],
            "security_levels": {
                level_id: {
                    "name": info["name"],
                    "description": info["description"],
                    "skill_whitelist": info["skill_whitelist"],
                    "skill_blacklist": info["skill_blacklist"],
                    "path_allowed": info["path_allowed"],
                    "path_denied": info["path_denied"],
                }
                for level_id, info in SECURITY_LEVELS.items()
            },
        }

        return schema

    def guide_execute_create(self, answers: Dict) -> Tuple[bool, Dict]:
        """执行创建向导模式（无input()）

        Args:
            answers: {
                "app_id": "cli_...",
                "app_secret": "...",
                "profile_name": "profile-xxx",
                "security_level": "standard"
            }

        Returns:
            (成功, 结果字典)
        """
        # 1. 验证app_id
        app_id = answers.get("app_id", "").strip()
        if not app_id:
            return False, {"error": "App ID不能为空"}
        valid, msg = self.validate_app_id(app_id)
        if not valid:
            return False, {"error": f"App ID验证失败: {msg}"}

        # 2. 验证app_secret
        app_secret = answers.get("app_secret", "").strip()
        if not app_secret:
            return False, {"error": "App Secret不能为空"}

        # 3. 验证profile_name
        profile_name = answers.get("profile_name", "").strip()
        if not profile_name:
            return False, {"error": "Profile名称不能为空"}
        if not re.match(r'^[a-z0-9][a-z0-9_-]{0,63}$', profile_name):
            return False, {"error": f"Profile名称格式无效: {profile_name}。要求：小写字母/数字/连字符/下划线，最长64字符"}

        # 4. 验证security_level
        security_level = answers.get("security_level", "standard").strip()
        if security_level not in SECURITY_LEVELS:
            return False, {"error": f"无效的安全级别: {security_level}。可选: {', '.join(SECURITY_LEVELS.keys())}"}

        # 5. 输出创建摘要
        level = SECURITY_LEVELS[security_level]
        print("=" * 70)
        print("  📋 创建信息预览")
        print("=" * 70)
        print(f"    Profile名:  {profile_name}")
        print(f"    App ID:     {app_id}")
        print(f"    安全级别:   {level['name']} — {level['description']}")
        print()

        # 6. 设置状态
        self.state = FormState(
            step=3,
            app_id=app_id,
            app_secret=app_secret,
            profile_name=profile_name,
            security_level=security_level,
            confirmed=True,
        )

        return True, {
            "profile_name": profile_name,
            "app_id": app_id,
            "app_secret": app_secret,
            "security_level": security_level,
        }

    # ---- 克隆向导 ----

    def guide_schema_clone(self) -> Dict:
        """返回克隆表单的字段Schema（Agent友好）

        4个字段：app_id, app_secret, profile_name, source_profile
        """
        existing_profiles = self.get_existing_profiles()
        default_name = self.generate_default_profile_name()

        schema = {
            "schema_version": "2.0",
            "mode": "guide_clone",
            "description": "Hermes HR Manager Profile 克隆向导（v4.1 4步流程）",
            "available_profiles": existing_profiles,
            "steps": [
                {
                    "step": 1,
                    "title": "飞书App ID",
                    "field": "app_id",
                    "prompt": "请输入飞书机器人的 App ID",
                    "validation": r"regex:^cli_[a-f0-9]{16}$",
                    "default": "",
                    "note": "格式: cli_ 开头 + 16位十六进制字符"
                },
                {
                    "step": 2,
                    "title": "飞书App Secret",
                    "field": "app_secret",
                    "prompt": "请输入飞书机器人的 App Secret",
                    "validation": "required",
                    "default": "",
                    "note": "可在飞书开放平台「凭证与基础信息」中查看"
                },
                {
                    "step": 3,
                    "title": "Profile名称",
                    "field": "profile_name",
                    "prompt": "请输入新Profile名称（小写字母/数字/连字符/下划线）",
                    "validation": r"regex:^[a-z0-9][a-z0-9_-]{0,63}$",
                    "default": default_name,
                    "note": "克隆目标名称，不能与已有Profile重名（除非要覆盖）"
                },
                {
                    "step": 4,
                    "title": "克隆源选择",
                    "field": "source_profile",
                    "prompt": "请选择要克隆的源Profile",
                    "validation": f"enum:{','.join(existing_profiles)}" if existing_profiles else "required",
                    "default": existing_profiles[0] if existing_profiles else "",
                    "note": f"可用源Profile: {', '.join(existing_profiles) if existing_profiles else '(无可用Profile)'}"
                },
            ],
        }

        return schema

    def guide_execute_clone(self, answers: Dict) -> Tuple[bool, Dict]:
        """执行克隆向导模式（无input()）

        Args:
            answers: {
                "app_id": "cli_...",
                "app_secret": "...",
                "profile_name": "profile-xxx",
                "source_profile": "existing-profile-name"
            }

        Returns:
            (成功, 结果字典)
        """
        # 1. 验证app_id
        app_id = answers.get("app_id", "").strip()
        if not app_id:
            return False, {"error": "App ID不能为空"}
        valid, msg = self.validate_app_id(app_id)
        if not valid:
            return False, {"error": f"App ID验证失败: {msg}"}

        # 2. 验证app_secret
        app_secret = answers.get("app_secret", "").strip()
        if not app_secret:
            return False, {"error": "App Secret不能为空"}

        # 3. 验证profile_name
        profile_name = answers.get("profile_name", "").strip()
        if not profile_name:
            return False, {"error": "Profile名称不能为空"}
        if not re.match(r'^[a-z0-9][a-z0-9_-]{0,63}$', profile_name):
            return False, {"error": f"Profile名称格式无效: {profile_name}。要求：小写字母/数字/连字符/下划线，最长64字符"}

        # 4. 验证source_profile
        source_profile = answers.get("source_profile", "").strip()
        if not source_profile:
            return False, {"error": "克隆源不能为空"}
        source_path = self.profiles_dir / source_profile
        if not source_path.is_dir():
            existing = self.get_existing_profiles()
            return False, {"error": f"克隆源 '{source_profile}' 不存在。可用Profile: {', '.join(existing) if existing else '(无)'}"}

        # 5. 输出克隆摘要
        print("=" * 70)
        print("  📋 克隆信息预览")
        print("=" * 70)
        print(f"    Profile名:  {profile_name}")
        print(f"    App ID:     {app_id}")
        print(f"    克隆源:     {source_profile}")
        print()

        # 6. 设置状态
        self.state = FormState(
            step=3,
            app_id=app_id,
            app_secret=app_secret,
            profile_name=profile_name,
            source_profile=source_profile,
            confirmed=True,
        )

        return True, {
            "profile_name": profile_name,
            "app_id": app_id,
            "app_secret": app_secret,
            "source_profile": source_profile,
        }


# ============================================
# 便捷函数
# ============================================

def run_create_form() -> Tuple[bool, Optional[FormState]]:
    """运行创建表单的便捷函数"""
    engine = FormEngine()
    return engine.run_create()


def run_clone_form() -> Tuple[bool, Optional[FormState]]:
    """运行克隆表单的便捷函数"""
    engine = FormEngine()
    return engine.run_clone()


if __name__ == "__main__":
    # 测试创建表单引擎
    success, state = run_create_form()
    if success:
        print()
        print("最终状态:")
        print(json.dumps(state.__dict__, indent=2, default=str))