"""
表单式交互界面 - 按照需求文档正确顺序实现

部署路径: /home/ubuntu/projects/hermes-hr-manager/src/cli/create_profile.py

正确顺序（需求文档第1.2节、1.4节）:
  1. 显示表单说明 + 飞书创建引导
  2. 输入App ID + App Token，立即验证有效性
  3. 选择创建方式：全新 或 克隆
  4. （克隆）显示现有Profile列表，选择克隆源
  5. 确认Hermes名称（默认：hermes-for- + AppID）
  6. 显示创建信息预览摘要
  7. 用户最终确认 → 开始执行创建
"""

import sys
import getpass
import requests
from typing import Dict, Any, Optional
from pathlib import Path


class CreateProfileCLI:
    """交互式Profile创建CLI - 按照需求文档正确顺序"""
    
    def __init__(self):
        self.answers = {
            "app_id": None,
            "app_secret": None,
            "create_mode": "new",  # new / clone
            "clone_source": None,
            "profile_name": None,
            "register_systemd": True,
        }
    
    def run(self) -> Optional[Dict[str, Any]]:
        """运行完整的交互式流程"""
        try:
            # ============================================
            # 第1步：显示表单说明 + 飞书创建引导
            # ============================================
            self._step1_show_intro()
            
            # ============================================
            # 第2步：输入App ID + App Token，立即验证
            # ============================================
            self._step2_input_feishu_config()
            
            # ============================================
            # 第3步：选择创建方式
            # ============================================
            self._step3_select_create_mode()
            
            # ============================================
            # 第4步：（克隆）选择克隆源
            # ============================================
            if self.answers["create_mode"] == "clone":
                self._step4_select_clone_source()
            
            # ============================================
            # 第5步：确认Hermes名称（默认：hermes-for- + AppID）
            # ============================================
            self._step5_confirm_profile_name()
            
            # ============================================
            # 第6步：显示创建信息预览摘要
            # ============================================
            self._step6_show_preview()
            
            # ============================================
            # 第7步：用户最终确认
            # ============================================
            if not self._step7_final_confirm():
                print("\n⚠️  用户取消创建")
                return None
            
            return self.answers
            
        except KeyboardInterrupt:
            print("\n\n⚠️  用户中断")
            return None
        except Exception as e:
            print(f"\n❌ 出错: {e}")
            import traceback
            traceback.print_exc()
            return None
    
    # ============================================
    # 第1步：显示表单说明 + 飞书创建引导
    # ============================================
    def _step1_show_intro(self):
        print("\n" + "="*70)
        print("📋 创建 Profile Hermes")
        print("="*70)
        print()
        print("💡 本创建方式仅适用于以Profile方式创建Hermes。")
        print("   如需以其他方式创建，请不要使用此创建工具。")
        print()
        print("📌 请先新建飞书机器人：")
        print("   1. 访问 https://open.feishu.cn/app")
        print("   2. 点击\"创建应用\" → 选择\"机器人\"")
        print("   3. 填写应用信息，提交创建")
        print("   4. 在\"凭证与基础信息\"中获取：App ID、App Secret")
        print("   5. 在\"权限管理\"中开通：im:message, im:chat 等必要权限")
        print("   6. 发布版本，等待管理员审核通过")
        print()
        input("   准备好了吗？按 Enter 继续...")
        print()
    
    # ============================================
    # 第2步：输入App ID + App Token，立即验证
    # ============================================
    def _step2_input_feishu_config(self):
        """输入飞书配置并立即验证"""
        
        step = "第 2 步 / 共 7 步"
        print("="*70)
        print(f"📝 {step}: 输入飞书配置信息")
        print("="*70)
        print()
        
        # 输入App ID
        while True:
            app_id = input("📌 请输入飞书 App ID: ").strip()
            if not app_id:
                print("   ❌ App ID 不能为空，请重新输入")
                continue
            if not app_id.startswith("cli_"):
                print(f"   ⚠️  App ID 应该以 cli_ 开头 (输入的是: {app_id})")
                confirm = input("   确定要继续吗？(y/N): ").strip().lower()
                if confirm != 'y':
                    continue
            break
        
        self.answers["app_id"] = app_id
        print(f"   ✅ App ID: {app_id}")
        print()
        
        # 输入App Secret
        while True:
            app_secret = getpass.getpass("📌 请输入飞书 App Secret: ").strip()
            if not app_secret:
                print("   ❌ App Secret 不能为空，请重新输入")
                continue
            break
        
        self.answers["app_secret"] = app_secret
        print("   ✅ App Secret 已输入")
        print()
        
        # 立即验证有效性
        print("🔍 正在验证飞书API连通性...")
        if self._validate_feishu_api(app_id, app_secret):
            print("   ✅ 飞书API验证通过！")
        else:
            print("   ⚠️  飞书API验证失败，但可以继续创建")
            confirm = input("   确定要继续吗？(y/N): ").strip().lower()
            if confirm != 'y':
                print("   已取消，请重新输入配置")
                self._step2_input_feishu_config()
                return
        
        print()
    
    def _validate_feishu_api(self, app_id: str, app_secret: str) -> bool:
        """验证飞书API有效性"""
        try:
            response = requests.post(
                "https://open.feishu.cn/open-apis/auth/v3/tenant_access_token/internal",
                json={"app_id": app_id, "app_secret": app_secret},
                timeout=10
            )
            if response.status_code == 200:
                data = response.json()
                return data.get("code") == 0
            return False
        except Exception:
            return False
    
    # ============================================
    # 第3步：选择创建方式
    # ============================================
    def _step3_select_create_mode(self):
        """选择创建方式：全新 或 克隆"""
        
        step = "第 3 步 / 共 7 步"
        print("="*70)
        print(f"🎯 {step}: 选择创建方式")
        print("="*70)
        print()
        print("   [1] 全新创建（纯净模式，不继承任何自定义配置）")
        print("   [2] 克隆创建（完美复制现有Profile的所有配置）")
        print()
        
        while True:
            choice = input("   请选择 (1/2，默认 1): ").strip() or "1"
            
            if choice == "1":
                self.answers["create_mode"] = "new"
                print("   ✅ 已选择：全新创建")
                break
            elif choice == "2":
                self.answers["create_mode"] = "clone"
                print("   ✅ 已选择：克隆创建")
                break
            else:
                print("   ❌ 无效选择，请输入 1 或 2")
        
        print()
    
    # ============================================
    # 第4步：（克隆）选择克隆源
    # ============================================
    def _step4_select_clone_source(self):
        """克隆模式：选择克隆源Profile"""
        
        step = "第 4 步 / 共 7 步"
        print("="*70)
        print(f"📋 {step}: 选择克隆源")
        print("="*70)
        print()
        
        # 获取现有Profile列表
        profiles_path = Path.home() / ".hermes" / "profiles"
        profiles = []
        for p in profiles_path.iterdir():
            if p.is_dir():
                profiles.append(p.name)
        
        if not profiles:
            print("   ⚠️  没有找到现有Profile，将切换为全新创建模式")
            self.answers["create_mode"] = "new"
            print()
            return
        
        print("   现有Profile列表:")
        for i, name in enumerate(profiles, 1):
            print(f"   [{i}] {name}")
        print()
        
        while True:
            choice = input("   请选择克隆源 (输入序号或名称): ").strip()
            
            # 尝试按序号选择
            if choice.isdigit():
                idx = int(choice) - 1
                if 0 <= idx < len(profiles):
                    self.answers["clone_source"] = profiles[idx]
                    print(f"   ✅ 已选择克隆源: {profiles[idx]}")
                    break
                else:
                    print(f"   ❌ 序号超出范围 (1-{len(profiles)})")
            # 尝试按名称选择
            elif choice in profiles:
                self.answers["clone_source"] = choice
                print(f"   ✅ 已选择克隆源: {choice}")
                break
            else:
                print(f"   ❌ 未找到Profile: {choice}")
        
        print()
    
    # ============================================
    # 第5步：确认Hermes名称（默认：hermes-for- + AppID）
    # ============================================
    def _step5_confirm_profile_name(self):
        """确认Profile名称，默认：hermes-for- + AppID"""
        
        step = "第 5 步 / 共 7 步"
        print("="*70)
        print(f"🏷️  {step}: 确认Profile名称")
        print("="*70)
        print()
        
        app_id = self.answers["app_id"]
        # 把 cli_xxxxx 变成 cli-xxxxx（去掉下划线，因为profile名不能有下划线）
        app_id_clean = app_id.replace("_", "-")
        default_name = f"hermes-for-{app_id_clean}"
        
        print(f"   💡 默认名称: {default_name}")
        print("   命名规则: hermes-for- + AppID（下划线转换为连字符）")
        print()
        
        name_input = input(f"   请输入Profile名称（按 Enter 使用默认值）: ").strip()
        
        if not name_input:
            self.answers["profile_name"] = default_name
            print(f"   ✅ 使用默认名称: {default_name}")
        else:
            # 验证名称合法性（只允许小写字母、数字、连字符）
            import re
            if not re.match(r'^[a-z0-9-]+$', name_input):
                print("   ⚠️  名称只能包含小写字母、数字和连字符(-)")
                confirm = input(f"   确定使用 '{name_input}' 吗？(y/N): ").strip().lower()
                if confirm != 'y':
                    self._step5_confirm_profile_name()
                    return
            
            self.answers["profile_name"] = name_input
            print(f"   ✅ 已设置名称: {name_input}")
        
        print()
    
    # ============================================
    # 第6步：显示创建信息预览摘要
    # ============================================
    def _step6_show_preview(self):
        """显示创建信息预览摘要"""
        
        step = "第 6 步 / 共 7 步"
        print("="*70)
        print(f"📋 {step}: 创建信息预览")
        print("="*70)
        print()
        
        mode_text = "全新创建（纯净模式）" if self.answers["create_mode"] == "new" else f"克隆创建（从 {self.answers['clone_source']}）"
        
        info = [
            ("创建模式", mode_text),
            ("Profile名称", self.answers["profile_name"]),
            ("飞书App ID", self.answers["app_id"]),
        ]
        
        if self.answers["create_mode"] == "clone":
            info.append(("克隆源", self.answers["clone_source"]))
        
        # 生成美观的表格
        col1_width = max(len(k) for k, _ in info) + 2
        
        for key, value in info:
            print(f"   {key:{col1_width}}: {value}")
        
        print()
    
    # ============================================
    # 第7步：用户最终确认
    # ============================================
    def _step7_final_confirm(self) -> bool:
        """用户最终确认"""
        
        step = "第 7 步 / 共 7 步"
        print("="*70)
        print(f"✅ {step}: 最终确认")
        print("="*70)
        print()
        
        print("   ⚠️  确认后将立即开始创建流程")
        print("   创建过程中如遇任何问题，将自动回滚已创建的资源")
        print()
        
        while True:
            choice = input("   确认创建？(Y/n): ").strip().lower()
            
            if choice in ("y", "yes", ""):
                print()
                print("🚀 开始创建...")
                return True
            elif choice in ("n", "no"):
                return False
            else:
                print("   请输入 Y 或 N")


def run_interactive_create() -> Optional[Dict[str, Any]]:
    """运行交互式Profile创建流程 - 入口函数"""
    cli = CreateProfileCLI()
    return cli.run()


if __name__ == "__main__":
    # 测试运行
    result = run_interactive_create()
    if result:
        print("\n✅ 收集到的配置:")
        for k, v in result.items():
            print(f"   {k}: {v}")
