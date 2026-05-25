"""
PortManager - Profile 端口自动分配管理

从 8780 开始逐一递增，自动扫描已使用的端口。

部署路径: src/utils/port_manager.py
"""

import socket
from pathlib import Path
from typing import List, Set


class PortManager:
    """端口管理器"""

    def __init__(self, start_port: int = 8780, profiles_dir: str = None):
        """
        初始化端口管理器

        Args:
            start_port: 起始端口，默认 8780
            profiles_dir: Profile 目录，默认 ~/.hermes/profiles
        """
        self.start_port = start_port
        if profiles_dir:
            self.profiles_dir = Path(profiles_dir)
        else:
            self.profiles_dir = Path.home() / ".hermes" / "profiles"

    def _scan_used_ports_from_configs(self) -> Set[int]:
        """
        从所有 Profile 的 config.yaml 中扫描已配置的端口

        Returns:
            已使用的端口集合
        """
        used_ports = set()

        if not self.profiles_dir.exists():
            return used_ports

        for profile_dir in self.profiles_dir.iterdir():
            if not profile_dir.is_dir():
                continue

            config_file = profile_dir / "config.yaml"
            if not config_file.exists():
                continue

            try:
                import yaml
                with open(config_file, "r") as f:
                    config = yaml.safe_load(f) or {}

                port = config.get("gateway", {}).get("port")
                if port and isinstance(port, int):
                    used_ports.add(port)
            except Exception:
                # 如果解析失败，跳过
                continue

        return used_ports

    def _is_port_in_use(self, port: int) -> bool:
        """
        检查端口是否正在被监听

        Args:
            port: 端口号

        Returns:
            是否正在使用
        """
        try:
            with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as s:
                s.settimeout(0.1)
                result = s.connect_ex(("127.0.0.1", port))
                return result == 0
        except Exception:
            return False

    def get_used_ports(self) -> Set[int]:
        """
        获取所有已使用的端口（配置 + 实际监听）

        Returns:
            端口集合
        """
        used_ports = self._scan_used_ports_from_configs()

        # 额外检查从 start_port 开始的 100 个端口
        # 防止有配置文件没扫描到的情况
        for port in range(self.start_port, self.start_port + 100):
            if port in used_ports:
                continue
            if self._is_port_in_use(port):
                used_ports.add(port)

        return used_ports

    def get_next_available_port(self) -> int:
        """
        获取下一个可用的端口

        从 start_port 开始查找第一个：
        1. 不在任何 Profile 配置中的
        2. 没有被实际监听的

        Returns:
            可用端口号
        """
        used_ports = self.get_used_ports()

        # 从 start_port 开始查找
        for port in range(self.start_port, self.start_port + 1000):
            if port not in used_ports and not self._is_port_in_use(port):
                return port

        # 如果 1000 个端口都用完了，抛出异常
        raise RuntimeError(f"没有可用的端口！已从 {self.start_port} 查到 {self.start_port + 999}")

    def is_port_available(self, port: int) -> bool:
        """
        检查指定端口是否可用

        Args:
            port: 端口号

        Returns:
            是否可用
        """
        used_ports = self._scan_used_ports_from_configs()
        return port not in used_ports and not self._is_port_in_use(port)
