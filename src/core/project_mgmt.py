"""
项目管理集成 - T8

创建Profile时同步创建项目目录结构、更新全局项目索引。

部署路径: /home/ubuntu/projects/hermes-hr-manager/src/core/project_mgmt.py
"""

import json
import datetime
from pathlib import Path
from typing import Dict, List, Tuple, Optional


class ProjectManager:
    """项目管理器"""

    def __init__(self, project_name: str, project_type: str = "hermes-profile"):
        self.project_name = project_name
        self.project_type = project_type
        self.project_base = Path(f"/home/ubuntu/projects/{project_name}")
        self.global_index_path = Path("/home/ubuntu/projects/index.json")

    def create_directory_structure(self) -> Tuple[bool, str]:
        """
        创建标准项目目录结构

        Returns:
            (是否成功, 消息)
        """
        try:
            dirs_to_create = [
                "docs/requirements",
                "docs/design",
                "src",
                "tests",
                "data",
                "scripts",
                "logs",
            ]

            for dir_path in dirs_to_create:
                full_path = self.project_base / dir_path
                full_path.mkdir(parents=True, exist_ok=True)

            return True, f"目录结构创建成功: {self.project_base}"
        except Exception as e:
            return False, f"创建目录失败: {str(e)}"

    def create_readme(self, description: str = "") -> Tuple[bool, str]:
        """
        创建README.md项目说明文件

        Returns:
            (是否成功, 消息)
        """
        try:
            now = datetime.datetime.now().strftime('%Y-%m-%d %H:%M:%S')

            readme_content = f"""# {self.project_name}

## 项目类型
{self.project_type}

## 创建信息
- 创建时间: {now}
- 创建方式: Hermes HR Manager
- Hermes Profile: `{self.project_name}`

{description if description else ''}

## 目录结构
```
{self.project_name}/
├── docs/                    # 文档目录
│   ├── requirements/       # 需求文档
│   └── design/            # 设计文档
├── src/                     # 源代码
├── tests/                   # 测试代码
├── data/                    # 数据文件
├── scripts/                 # 脚本文件
└── logs/                    # 日志文件
```

## Hermes Profile 管理命令

```bash
# 查看 Gateway 状态
sudo systemctl status hermes-gateway-{self.project_name}

# 查看 Gateway 日志
sudo journalctl -u hermes-gateway-{self.project_name} -f

# 重启 Gateway
sudo systemctl restart hermes-gateway-{self.project_name}
```

---
*由 Hermes HR Manager 自动生成*
"""

            readme_path = self.project_base / "README.md"
            with open(readme_path, 'w', encoding='utf-8') as f:
                f.write(readme_content)

            return True, f"README.md 创建成功: {readme_path}"
        except Exception as e:
            return False, f"创建README失败: {str(e)}"

    def create_project_files(self) -> Dict:
        """
        创建所有项目文件（目录结构+README）

        Returns:
            结果字典
        """
        results = {
            "project_path": str(self.project_base),
            "steps": [],
            "success": False
        }

        # 步骤1: 创建目录结构
        success, msg = self.create_directory_structure()
        results["steps"].append({
            "name": "创建目录结构",
            "passed": success,
            "message": msg
        })

        if not success:
            return results

        # 步骤2: 创建README.md
        success, msg = self.create_readme()
        results["steps"].append({
            "name": "创建README.md",
            "passed": success,
            "message": msg
        })

        results["success"] = all(s["passed"] for s in results["steps"])
        return results

    def update_global_index(self) -> Tuple[bool, str]:
        """
        更新全局项目索引（index.json）

        Returns:
            (是否成功, 消息)
        """
        try:
            # 读取现有索引
            if self.global_index_path.exists():
                with open(self.global_index_path, 'r', encoding='utf-8') as f:
                    index = json.load(f)
            else:
                index = {
                    "index_version": "1.0",
                    "created_at": datetime.datetime.now().isoformat(),
                    "projects": []
                }

            # 检查项目是否已存在
            existing_idx = None
            for i, proj in enumerate(index.get("projects", [])):
                if proj.get("name") == self.project_name:
                    existing_idx = i
                    break

            # 新项目信息
            project_info = {
                "name": self.project_name,
                "type": self.project_type,
                "path": str(self.project_base),
                "created_at": datetime.datetime.now().isoformat(),
                "status": "active",
                "hermes_profile": self.project_name
            }

            if existing_idx is not None:
                # 更新现有项目
                index["projects"][existing_idx] = project_info
                message = f"已更新项目索引: {self.project_name}"
            else:
                # 添加新项目
                index.setdefault("projects", []).append(project_info)
                message = f"已添加项目到索引: {self.project_name}"

            # 更新索引的更新时间
            index["updated_at"] = datetime.datetime.now().isoformat()

            # 写回
            with open(self.global_index_path, 'w', encoding='utf-8') as f:
                json.dump(index, f, indent=2, ensure_ascii=False)

            return True, message

        except Exception as e:
            return False, f"更新全局索引失败: {str(e)}"

    def remove_from_index(self) -> Tuple[bool, str]:
        """
        从全局索引中移除项目（回滚用）

        Returns:
            (是否成功, 消息)
        """
        try:
            if not self.global_index_path.exists():
                return True, "索引文件不存在，无需移除"

            with open(self.global_index_path, 'r', encoding='utf-8') as f:
                index = json.load(f)

            # 过滤掉该项目
            projects = index.get("projects", [])
            new_projects = [p for p in projects if p.get("name") != self.project_name]

            if len(new_projects) == len(projects):
                return True, "项目不在索引中"

            index["projects"] = new_projects
            index["updated_at"] = datetime.datetime.now().isoformat()

            with open(self.global_index_path, 'w', encoding='utf-8') as f:
                json.dump(index, f, indent=2, ensure_ascii=False)

            return True, f"已从索引中移除项目: {self.project_name}"

        except Exception as e:
            return False, f"移除索引失败: {str(e)}"

    def delete_project_dir(self) -> Tuple[bool, str]:
        """
        删除项目目录（回滚用）

        Returns:
            (是否成功, 消息)
        """
        try:
            if not self.project_base.exists():
                return True, "项目目录不存在"

            import shutil
            shutil.rmtree(self.project_base)
            return True, f"已删除项目目录: {self.project_base}"
        except Exception as e:
            return False, f"删除项目目录失败: {str(e)}"

    def setup_project(self) -> Dict:
        """
        完整项目设置流程

        Returns:
            结果字典
        """
        results = {
            "project_name": self.project_name,
            "project_path": str(self.project_base),
            "steps": [],
            "success": False
        }

        # 步骤1: 创建目录结构和文件
        file_results = self.create_project_files()
        results["steps"].extend(file_results["steps"])

        if not file_results["success"]:
            return results

        # 步骤2: 更新全局索引
        success, msg = self.update_global_index()
        results["steps"].append({
            "name": "更新全局项目索引",
            "passed": success,
            "message": msg
        })

        results["success"] = all(s["passed"] for s in results["steps"])
        return results

    def get_project_summary(self) -> str:
        """获取项目摘要信息"""
        return f"""
📋 项目信息摘要
═══════════════════════════════════
  项目名称: {self.project_name}
  项目类型: {self.project_type}
  项目路径: {self.project_base}
  索引文件: {self.global_index_path}
═══════════════════════════════════
"""


def get_all_projects() -> List[Dict]:
    """获取所有项目列表"""
    index_path = Path("/home/ubuntu/projects/index.json")

    if not index_path.exists():
        return []

    try:
        with open(index_path, 'r', encoding='utf-8') as f:
            index = json.load(f)
        return index.get("projects", [])
    except Exception:
        return []


# 使用示例
if __name__ == "__main__":
    pm = ProjectManager("test-bot-project")
    result = pm.setup_project()
    print(pm.get_project_summary())
