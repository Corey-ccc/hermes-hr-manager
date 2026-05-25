"""
安全的 .env 文件读写工具。

核心原则：
1. 只修改目标配置项，绝不破坏其他配置
2. 保持配置项顺序
3. 保留注释和空行

部署路径: src/core/env_writer.py
"""

import re
from pathlib import Path
from typing import List, Dict, Optional, Tuple


class EnvReader:
    """读取 .env 文件的工具"""
    
    def __init__(self, env_path: str):
        self.env_path = Path(env_path)
        self._content = ""
        self._parsed: Dict[str, str] = {}
        
        if self.env_path.exists():
            self._load()
    
    def _load(self):
        """加载并解析 .env 文件"""
        with open(self.env_path, "r") as f:
            self._content = f.read()
        
        # 解析 KEY=VALUE 格式
        pattern = r'^(\w+)\s*=\s*(.+?)\s*$'
        for line in self._content.split("\n"):
            line = line.strip()
            if not line or line.startswith("#"):
                continue
            
            match = re.match(pattern, line)
            if match:
                key, value = match.groups()
                # 去除引号
                value = value.strip('"').strip("'")
                self._parsed[key] = value
    
    def get(self, key: str, default: str = "") -> str:
        """获取配置项的值"""
        return self._parsed.get(key, default)
    
    def get_list(self, key: str, default: List[str] = None, separator: str = ",") -> List[str]:
        """
        读取逗号分隔的列表值。
        
        Args:
            key: 配置项键名
            default: 默认值
            separator: 分隔符，默认逗号
        
        Returns:
            分割后的列表
        """
        value = self.get(key, "")
        if not value:
            return default or []
        return [p.strip() for p in value.split(separator) if p.strip()]
    
    def get_all(self) -> Dict[str, str]:
        """获取所有已解析的配置项"""
        return self._parsed.copy()


class EnvWriter(EnvReader):
    """
    安全写入 .env 文件的工具。
    
    核心原则：只修改目标配置项，绝不破坏其他配置。
    """
    
    def __init__(self, env_path: str):
        super().__init__(env_path)
        self._modified = False
    
    def set(self, key: str, value: str, quote: bool = True) -> bool:
        """
        设置配置项的值。
        
        Args:
            key: 配置项键名
            value: 配置项值
            quote: 是否用双引号包裹值
        
        Returns:
            是否修改成功
        """
        # 构建新的行
        if quote:
            new_line = f'{key}="{value}"'
        else:
            new_line = f'{key}={value}'
        
        # 检查 KEY 是否已存在
        pattern = rf'^{re.escape(key)}\s*=\s*.+$'
        
        if re.search(pattern, self._content, re.MULTILINE):
            # 存在：替换该行
            self._content = re.sub(pattern, new_line, self._content, flags=re.MULTILINE)
        else:
            # 不存在：追加到文件末尾
            if self._content and not self._content.endswith("\n"):
                self._content += "\n"
            self._content += new_line + "\n"
        
        self._modified = True
        return True
    
    def set_list(self, key: str, values: List[str], separator: str = ",", quote: bool = True) -> bool:
        """
        设置列表值（分隔符分隔）。
        
        Args:
            key: 配置项键名
            values: 值列表
            separator: 分隔符，默认逗号
            quote: 是否用双引号包裹值
        
        Returns:
            是否修改成功
        """
        joined = separator.join(values)
        return self.set(key, joined, quote)
    
    def remove(self, key: str) -> bool:
        """
        删除配置项。
        
        Args:
            key: 配置项键名
        
        Returns:
            是否删除成功（如果不存在也返回 True）
        """
        pattern = rf'^{re.escape(key)}\s*=\s*.+$\n?'
        new_content = re.sub(pattern, "", self._content, flags=re.MULTILINE)
        
        if new_content != self._content:
            self._content = new_content
            self._modified = True
        
        return True
    
    def save(self) -> bool:
        """
        保存修改到文件。
        
        Returns:
            是否保存成功
        """
        if not self._modified:
            return True
        
        try:
            # 确保目录存在
            self.env_path.parent.mkdir(parents=True, exist_ok=True)
            
            with open(self.env_path, "w") as f:
                f.write(self._content)
            
            self._modified = False
            return True
        except Exception:
            return False
    
    def is_modified(self) -> bool:
        """检查是否有未保存的修改"""
        return self._modified
    
    def reload(self):
        """重新加载文件内容（丢弃未保存的修改）"""
        if self.env_path.exists():
            self._load()
        self._modified = False
