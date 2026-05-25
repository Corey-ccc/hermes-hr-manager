#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
Plugin 安装脚本 - 将项目中的 Plugin 安装到用户的 ~/.hermes/plugins/ 目录
"""

import shutil
import subprocess
from pathlib import Path


def install_path_sandbox():
    """安装 path-sandbox Plugin"""
    plugin_name = "path-sandbox"
    
    # 源目录
    src_dir = Path(__file__).parent / plugin_name
    
    # 目标目录
    dest_dir = Path.home() / ".hermes" / "plugins" / plugin_name
    dest_dir.mkdir(parents=True, exist_ok=True)
    
    # 复制文件
    files_to_copy = ["plugin.yaml", "__init__.py"]
    for f in files_to_copy:
        src = src_dir / f
        dest = dest_dir / f
        if src.exists():
            shutil.copy2(src, dest)
            print(f"✅ 已复制: {f}")
    
    # 启用 Plugin
    print(f"🔧 启用 {plugin_name} Plugin...")
    result = subprocess.run(
        ["hermes", "plugins", "enable", plugin_name],
        capture_output=True,
        text=True
    )
    if result.returncode == 0:
        print(f"✅ {plugin_name} Plugin 已启用")
    else:
        print(f"⚠️  启用失败: {result.stderr}")
    
    print()
    print(f"✅ {plugin_name} Plugin 安装完成！")
    print(f"   位置: {dest_dir}")
    print()


def install_all():
    """安装所有 Plugin"""
    print("=" * 70)
    print("📦 安装 Hermes HR Manager Plugins")
    print("=" * 70)
    print()
    
    install_path_sandbox()
    
    print("=" * 70)
    print("✅ 所有 Plugin 安装完成！")
    print("=" * 70)


if __name__ == "__main__":
    install_all()
