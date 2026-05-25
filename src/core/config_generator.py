"""
config.yaml 智能生成模块 - T4

核心原则：
  ❌ 严禁整个复制主Profile的config.yaml
  ✅ 唯一允许复制的只有 model 和 providers 两个字段
  ✅ 其他所有字段全部使用官方默认模板

部署路径: /home/ubuntu/projects/hermes-hr-manager/src/core/config_generator.py
"""

import yaml
from typing import Dict, Any, Tuple, List, Optional

# 新增导入
import sys
from pathlib import Path
sys.path.insert(0, str(Path(__file__).parent.parent))
from utils.port_manager import PortManager


class ConfigGenerator:
    """config.yaml 智能生成器"""

    def __init__(self, profile_name: str):
        self.profile_name = profile_name
        self.profile_path = Path(f"~/.hermes/profiles/{profile_name}").expanduser()

    def generate_new_config(self) -> Tuple[Dict[str, Any], str]:
        """
        生成全新Profile的config.yaml

        严格遵循：
        1. 从代码内置的默认配置模板开始
        2. 只从主Profile复制 model 和 providers 两个字段
        3. 其他所有字段全部使用官方默认值

        Returns:
            (配置字典, 生成说明)
        """
        # 1. 读取官方默认配置模板
        default_config, source1 = self.load_builtin_default_config()

        # 2. 从主Profile读取模型和provider配置
        main_model, main_providers, source2 = self.read_main_profile_model_config()

        # 3. 合并：只覆盖 model 和 providers
        new_config = dict(default_config)
        new_config["model"] = main_model
        new_config["providers"] = main_providers

        # 4. 自动分配Gateway端口（使用 PortManager）
        port_manager = PortManager(start_port=8780)
        port = port_manager.get_next_available_port()
        if "gateway" not in new_config:
            new_config["gateway"] = {}
        new_config["gateway"]["port"] = port

        # 5. 设置 terminal.cwd 为 Profile 的工作目录
        if "terminal" not in new_config:
            new_config["terminal"] = {}
        new_config["terminal"]["cwd"] = str(self.profile_path / "workspace")

        # 6. 设置独立缓存目录
        new_config["cache_dir"] = str(self.profile_path / "cache")

        # 7. 写入文件
        config_path = self.profile_path / "config.yaml"
        self.write_config(config_path, new_config)

        # 8. 创建 workspace 目录
        workspace_dir = self.profile_path / "workspace"
        workspace_dir.mkdir(parents=True, exist_ok=True)

        info = f"""
✅ config.yaml 生成完成
   ├── 基础配置来源: {source1}
   ├── 模型配置来源: {source2}
   ├── Provider配置来源: {source2}
   ├── Gateway端口: {port}
   ├── Terminal工作目录: {workspace_dir}
   └── 独立缓存目录: {new_config['cache_dir']}
        """

        # 复制 .env 文件（包含API密钥），但排除 FEISHU_* 配置（避免与主Hermes冲突）
        main_env = Path.home() / ".hermes" / ".env"
        target_env = self.profile_path / ".env"
        if main_env.exists() and not target_env.exists():
            # 读取并过滤掉飞书配置
            with open(main_env, 'r') as f:
                lines = f.readlines()
            
            filtered_lines = []
            feishu_count = 0
            for line in lines:
                # 排除飞书相关配置（避免与主Hermes的App ID冲突）
                if line.strip().startswith('FEISHU_') or (line.upper().startswith('FEISHU') and '=' in line):
                    feishu_count += 1
                else:
                    filtered_lines.append(line)
            
            # 写入过滤后的配置
            with open(target_env, 'w') as f:
                f.writelines(filtered_lines)
            
            info += f"\n        ✅ 已复制 .env 文件（包含API密钥）"
            if feishu_count > 0:
                info += f"\n        ✅ 已自动排除 {feishu_count} 条主Hermes飞书配置（避免冲突）"

        return new_config, info

    def load_builtin_default_config(self) -> Tuple[Dict[str, Any], str]:
        """
        从hermes-agent代码仓库读取官方默认配置模板

        不是读取主Profile的config.yaml！
        而是读取 hermes-agent/cli-config.yaml.example！

        Returns:
            (配置字典, 来源说明)
        """
        default_paths = [
            "/home/ubuntu/.hermes/hermes-agent/cli-config.yaml.example",
            "~/.hermes/hermes-agent/cli-config.yaml.example",
        ]

        for path_str in default_paths:
            path = Path(path_str).expanduser()
            if path.exists():
                try:
                    with open(path, 'r') as f:
                        config = yaml.safe_load(f) or {}
                    return config, f"官方模板 ({path})"
                except Exception:
                    continue

        # 如果找不到模板，使用内置最小配置
        return self.get_minimal_default_config(), "内置最小配置（未找到官方模板）"

    def get_minimal_default_config(self) -> Dict[str, Any]:
        """
        获取内置的最小默认配置
        （当找不到官方模板时使用）
        """
        return {
            "model": {},
            "providers": {},
            "gateway": {
                "enabled": True,
                "host": "0.0.0.0",
                "port": 8778,
            },
            "agent": {
                "max_turns": 60,
                "auto_memory": True,
            },
            "memory": {
                "enabled": True,
                "persist": True,
            },
            "tools": {
                "terminal": {"enabled": True},
                "browser": {"enabled": True},
                "files": {"enabled": True},
            },
            "cache_dir": str(self.profile_path / "cache"),
        }

    def read_main_profile_model_config(self) -> Tuple[Dict[str, Any], Dict[str, Any], str]:
        """
        从主Profile读取模型和provider配置

        只读取这两个字段，其他字段完全忽略！

        Returns:
            (model配置, providers配置, 来源说明)
        """
        main_config_paths = [
            "~/.hermes/profiles/default/config.yaml",
            "~/.hermes/config.yaml",
        ]

        for path_str in main_config_paths:
            path = Path(path_str).expanduser()
            if path.exists():
                try:
                    with open(path, 'r') as f:
                        main_config = yaml.safe_load(f) or {}

                    model = main_config.get("model", {})
                    providers = main_config.get("providers", {})

                    return model, providers, str(path)
                except Exception:
                    continue

        # 如果找不到主Profile配置，返回空
        return {}, {}, "未找到主Profile配置（使用空值）"

    def write_config(self, config_path: Path, config: Dict[str, Any]):
        """写入配置文件"""
        # 确保目录存在
        config_path.parent.mkdir(parents=True, exist_ok=True)

        with open(config_path, 'w') as f:
            yaml.dump(config, f, default_flow_style=False, allow_unicode=True, indent=2)

    def verify_config_purity(self, config_path: Path = None) -> Tuple[bool, str]:
        """
        验证生成的config.yaml是否纯净

        检查：除了model和providers，其他字段是否与官方默认一致

        Returns:
            (是否纯净, 检查说明)
        """
        if config_path is None:
            config_path = self.profile_path / "config.yaml"

        if not config_path.exists():
            return False, "config.yaml不存在"

        # 读取生成的配置
        with open(config_path, 'r') as f:
            generated = yaml.safe_load(f) or {}

        # 读取官方默认配置
        default, source = self.load_builtin_default_config()

        # 移除model和providers后比较
        gen_copy = dict(generated)
        gen_copy.pop("model", None)
        gen_copy.pop("providers", None)
        gen_copy.pop("gateway", None)  # port会不同

        def_copy = dict(default)
        def_copy.pop("model", None)
        def_copy.pop("providers", None)
        def_copy.pop("gateway", None)

        # 检查gateway端口是否存在
        gateway_ok = "gateway" in generated and "port" in generated["gateway"]

        # 检查其他字段
        other_ok = gen_copy == def_copy

        if gateway_ok and other_ok:
            return True, f"""
✅ config.yaml 纯净性验证通过
   ├── model字段: 已从主Profile复制
   ├── providers字段: 已从主Profile复制
   ├── gateway端口: 已自动分配
   └── 其他字段: 与官方默认模板完全一致
   参考模板: {source}
            """
        else:
            issues = []
            if not gateway_ok:
                issues.append("gateway配置缺失或端口未设置")
            if not other_ok:
                issues.append("发现非默认字段或字段值与默认不同")

            return False, f"❌ config.yaml 纯净性验证失败: {issues}"


if __name__ == "__main__":
    # 简单测试
    generator = ConfigGenerator("test-profile")
    config, info = generator.generate_new_config()
    print(info)

    # 验证纯净性
    is_pure, verify_info = generator.verify_config_purity()
    print(verify_info)
