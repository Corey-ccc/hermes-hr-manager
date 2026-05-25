"""
ConfigEditor - config.yaml 增量修改工具

核心原则：只修改指定配置项，绝不覆盖整个文件。

部署路径: src/utils/config_editor.py
"""

import yaml
from pathlib import Path
from typing import Any, Dict, List, Optional


class ConfigEditor:
    """
    config.yaml 增量修改器

    核心设计：
    1. 读取完整的 config.yaml
    2. 只修改指定的键
    3. 写回文件，保留其他所有配置
    """

    def __init__(self, config_path: str):
        self.config_path = Path(config_path)
        self.config: Dict[str, Any] = {}
        self._modified = False
        self._load()

    def _load(self):
        """加载现有配置"""
        if self.config_path.exists():
            with open(self.config_path, "r") as f:
                self.config = yaml.safe_load(f) or {}

    def _deep_set(self, keys: List[str], value: Any):
        """
        深度设置嵌套字典的值

        例如：keys = ["gateway", "port"], value = 8781
        效果：config["gateway"]["port"] = 8781
        """
        current = self.config
        for i, key in enumerate(keys[:-1]):
            if key not in current or not isinstance(current[key], dict):
                current[key] = {}
            current = current[key]
        current[keys[-1]] = value

    def _deep_append(self, keys: List[str], value: Any, unique: bool = True):
        """
        深度追加到列表

        例如：keys = ["skills", "disabled"], value = "memory-vault"
        效果：config["skills"]["disabled"].append("memory-vault")
        """
        current = self.config
        for i, key in enumerate(keys[:-1]):
            if key not in current or not isinstance(current[key], dict):
                current[key] = {}
            current = current[key]

        last_key = keys[-1]
        if last_key not in current or not isinstance(current[last_key], list):
            current[last_key] = []

        if unique and value in current[last_key]:
            return

        current[last_key].append(value)

    def update_port(self, port: int) -> bool:
        """
        只修改 gateway.port

        Args:
            port: 端口号

        Returns:
            是否修改成功
        """
        self._deep_set(["gateway", "port"], port)
        self._modified = True
        return True

    def update_cwd(self, cwd: str, profile_name: str = None) -> bool:
        """
        只修改 terminal.cwd

        安全校验：CWD必须限制在Profile自己的目录或projects目录内。
        如果设置了profile_name，会验证CWD是否越界。

        Args:
            cwd: 工作目录
            profile_name: Profile名称（可选，用于边界校验）

        Returns:
            是否修改成功

        Raises:
            ValueError: 如果启用了边界校验且CWD越界
        """
        from pathlib import Path

        # 自动提取profile_name（如果未提供，从config_path推断）
        if profile_name is None:
            resolved = str(self.config_path.resolve())
            parts = resolved.split("/")
            for i, part in enumerate(parts):
                if part == "profiles" and i + 1 < len(parts):
                    candidate = parts[i + 1]
                    # 确保确实是profile的config.yaml路径
                    if candidate and not candidate.startswith("."):
                        profile_name = candidate
                    break

        # 边界校验
        if profile_name:
            home = str(Path.home())
            allowed_paths = [
                f"{home}/.hermes/profiles/{profile_name}",
                f"{home}/projects/{profile_name}",
            ]
            # 规范化路径
            cwd_resolved = str(Path(cwd).resolve())
            allowed = any(
                cwd_resolved == ap or cwd_resolved.startswith(ap.rstrip("/") + "/")
                for ap in allowed_paths
            )
            if not allowed:
                raise ValueError(
                    f"CWD越界: '{cwd}' 不在允许范围内。\n"
                    f"  允许的路径:\n"
                    f"    - {home}/.hermes/profiles/{profile_name}/\n"
                    f"    - {home}/projects/{profile_name}/\n"
                    f"  (如需设置其他路径，请修改约束配置文件)"
                )

        self._deep_set(["terminal", "cwd"], cwd)
        self._modified = True
        return True

    def append_disabled_skill(self, skill_name: str) -> bool:
        """
        追加一个技能到 skills.disabled

        Args:
            skill_name: 技能名称

        Returns:
            是否修改成功（如果已存在则返回 False，表示无需修改）
        """
        if "skills" not in self.config:
            self.config["skills"] = {}
        if "disabled" not in self.config["skills"]:
            self.config["skills"]["disabled"] = []

        if skill_name in self.config["skills"]["disabled"]:
            return False

        self.config["skills"]["disabled"].append(skill_name)
        self._modified = True
        return True

    def append_disabled_skills(self, skill_names: List[str]) -> int:
        """
        批量追加技能到 skills.disabled

        Args:
            skill_names: 技能名称列表

        Returns:
            实际新增的技能数量（跳过已存在的）
        """
        added_count = 0
        for skill_name in skill_names:
            if self.append_disabled_skill(skill_name):
                added_count += 1
        return added_count

    def remove_feishu_platform_config(self) -> bool:
        """
        删除 platforms.feishu 配置（不应该在 config.yaml 中）

        Returns:
            是否删除了配置
        """
        if "platforms" in self.config and "feishu" in self.config["platforms"]:
            del self.config["platforms"]["feishu"]
            if not self.config["platforms"]:  # 如果 platforms 为空了
                del self.config["platforms"]
            self._modified = True
            return True
        return False

    def set_value(self, key_path: str, value: Any) -> bool:
        """
        通用设置方法，用点号分隔路径

        Args:
            key_path: 配置路径，如 "gateway.port"
            value: 要设置的值

        Returns:
            是否修改成功
        """
        keys = key_path.split(".")
        self._deep_set(keys, value)
        self._modified = True
        return True

    def get_value(self, key_path: str, default: Any = None) -> Any:
        """
        通用获取方法，用点号分隔路径

        Args:
            key_path: 配置路径，如 "gateway.port"
            default: 默认值

        Returns:
            配置值
        """
        keys = key_path.split(".")
        current = self.config
        for key in keys:
            if isinstance(current, dict) and key in current:
                current = current[key]
            else:
                return default
        return current

    def save(self) -> bool:
        """
        保存修改到文件

        Returns:
            是否保存成功
        """
        if not self._modified:
            return True

        try:
            # 确保目录存在
            self.config_path.parent.mkdir(parents=True, exist_ok=True)

            # 使用 yaml.dump 保留格式，不排序键
            with open(self.config_path, "w") as f:
                yaml.dump(
                    self.config,
                    f,
                    default_flow_style=False,
                    allow_unicode=True,
                    sort_keys=False
                )

            self._modified = False
            return True
        except Exception:
            return False

    def is_modified(self) -> bool:
        """检查是否有未保存的修改"""
        return self._modified

    def reload(self):
        """重新加载配置（丢弃未保存的修改）"""
        self._load()
        self._modified = False
