# Hermes HR Manager v4.7.1 中文说明

Hermes Agent Profile 全生命周期管理工具 + 主 Hermes 集中约束系统。

## ✨ 核心特性

| 特性 | 说明 |
|------|------|
| 📋 **表单引导创建** | 交互式创建，分步引导，新手友好 |
| 🆕 **全新创建模式** | 100% 纯净 Profile 创建 |
| 📋 **克隆创建模式** | 100% 一致复制，端口自动重分配 |
| 🚀 **一键部署** | `hermes-hr deploy` 将约束系统部署到主 Hermes |
| 🛡️ **中心化约束** | 主 Hermes 层面拦截所有 Profile 的 Skill 可见性和路径访问 |
| 📝 **完整验证框架** | 自动验证 Profile 纯净性 |
| 🔄 **事务回滚机制** | 创建失败自动清理 |
| 🔥 **热更新** | 修改约束配置立即生效 |
| 📦 **pip 可安装** | `pip install hermes-hr-manager` 一键安装 |

---

## 🚀 安装

### 方式1: 源码安装（推荐开发环境）

```bash
# 克隆项目
git clone <repo-url> /path/to/hermes-hr-manager

# pip 安装（开发者模式）
cd /path/to/hermes-hr-manager
pip install -e .

# 验证安装
hermes-hr version
```

### 方式2: 直接使用（已有项目）

```bash
# 直接使用 bin/hermes-hr
/path/to/hermes-hr-manager/bin/hermes-hr version

# 或创建软链接
sudo ln -s /path/to/hermes-hr-manager/bin/hermes-hr /usr/local/bin/hermes-hr
```

---

## 🚀 快速开始

### 1. 部署约束系统

```bash
# 一键部署所有约束组件到 ~/.hermes/
hermes-hr deploy

# 查看部署状态
hermes-hr deploy status
```

部署内容包括：
- 约束 Hook → `~/.hermes/hooks/hr-constraint-hook/`
- 路径约束 Plugin → `~/.hermes/plugins/hr-path-constraint/`
- Skill 约束 Plugin → `~/.hermes/plugins/hr-skill-constraint/`
- 全局配置 → `~/.hermes/constraints/`

部署完成后，**重启 Gateway** 使约束生效：
```bash
# 重启指定 Profile 的 Gateway
hermes my-bot gateway restart
```

### 2. 创建新 Profile（100% 纯净）

```bash
hermes-hr create
# 交互式引导：输入 App ID / App Secret，自动完成全部配置
```

### 3. 克隆现有 Profile

```bash
hermes-hr clone
# 选择源 Profile，输入新凭证，自动复制并启动
```

### 4. 运行时管理

```bash
# 查看所有 Profile
hermes-hr list

# 查看 Profile 状态
hermes-hr status --name my-bot

# 检查 Profile 纯净性
hermes-hr check --name my-bot

# 约束系统管理
hermes-hr constraints list      # 列出所有约束配置
hermes-hr constraints verify    # 验证约束系统
hermes-hr constraints enable    # 启用约束
hermes-hr constraints disable   # 禁用约束
hermes-hr constraints apply    # 为 Profile 应用约束
```

---

## 📋 迁移指南

### 从 v3.x (`hr-manager`) 迁移到 v4.x (`hermes-hr`)

| 旧命令 | 新命令 | 说明 |
|--------|--------|------|
| `hr-manager create` | `hermes-hr create` | 无变化 |
| `hr-manager clone` | `hermes-hr clone` | 无变化 |
| `hr-manager list` | `hermes-hr list` | 无变化 |
| `hr-manager check <name>` | `hermes-hr check --name <name>` | 参数语法变更 |
| `hr-manager start <name>` | `hermes-hr start --name <name>` | 参数语法变更 |
| `hr-manager stop <name>` | `hermes-hr stop --name <name>` | 参数语法变更 |
| `hr-manager status <name>` | `hermes-hr status --name <name>` | 参数语法变更 |
| `hr-manager paths` | 移除 | 改为约束系统集中管理 |
| — | `hermes-hr deploy` | **新增**：部署约束系统 |
| — | `hermes-hr constraints` | **新增**：约束系统管理 |

### 关键变更

1. **命令名变更**: `hr-manager` → `hermes-hr`
2. **约束架构变更**: Profile 层面沙箱 → 主 Hermes 集中约束
3. **新增 deploy 命令**: 一键部署约束系统
4. **路径管理迁移**: 通过 `hermes-hr constraints path-add/path-remove` 管理（系统范围），替代 `hr-manager paths`（Profile 级别）

---

## 📚 文档

| 文档 | 说明 |
|------|------|
| [用户使用指南 v4.0](./docs/用户使用指南-v4.0.md) | 完整操作指南 |
| [第四阶段项目需求](./docs/第四阶段-主hermes约束-项目需求.md) | 架构设计、需求规格 |
| [v3.2 架构设计](./docs/v3.2-architecture.md) | 历史架构参考 |

---

## 🏗️ 项目架构

```
hermes-hr-manager/           # 项目根目录
├── bin/
│   └── hermes-hr            # CLI 入口脚本
├── src/                     # 核心代码
│   ├── main.py              # CLI 主入口（argparse）
│   ├── cli/                 # 子命令模块
│   │   ├── constraints_cli.py  # 约束系统管理（Click）
│   │   ├── paths_cli.py        # 白名单管理
│   │   └── deploy_cli.py       # deploy 命令 **新增**
│   ├── core/                 # 核心模块
│   │   ├── create_mode.py    # 全新创建
│   │   ├── clone_mode.py     # 克隆创建
│   │   ├── constraint_manager.py  # 约束管理器 **新增**
│   │   └── ...
│   └── utils/
│       ├── template_resolver.py  # 模板路径解析 **新增**
│       └── ...
├── templates/                # 部署模板
│   └── constraints/          # 约束系统模板
│       ├── hooks/hr-constraint-hook/
│       ├── plugins/{path,skill}-constraint/
│       └── config/
├── pyproject.toml            # pip 安装配置 **新增**
├── docs/                     # 文档
│   ├── README.md             # 文档索引
│   └── 第四阶段-主hermes约束-项目需求.md
└── 构建进度.json              # 项目进度
```

---

## 🔧 部署路径

| 组件 | 源文件 | 部署到 |
|------|--------|--------|
| 约束 Hook | `templates/constraints/hooks/hr-constraint-hook/` | `~/.hermes/hooks/hr-constraint-hook/` |
| 路径约束 Plugin | `templates/constraints/plugins/path-constraint/` | `~/.hermes/plugins/hr-path-constraint/` |
| Skill 约束 Plugin | `templates/constraints/plugins/skill-constraint/` | `~/.hermes/plugins/hr-skill-constraint/` |
| 全局配置 | `templates/constraints/config/config.yaml` | `~/.hermes/constraints/config/config.yaml` |
| CLI 软链接 | `bin/hermes-hr` | `/usr/local/bin/hermes-hr` |

---

## 📊 项目阶段

| 阶段 | 状态 | 说明 |
|------|------|------|
| 第一阶段 - 基础功能 | ✅ 已完成 | Profile 创建、克隆、检查 |
| 第二阶段 - 全面检查 | ✅ 已完成 | 安全沙箱、验证框架、回滚 |
| 第三阶段 - CLI 优化 | ✅ 已完成 | 表单引导、新建/克隆分离 |
| 第四阶段 - 主 Hermes 集中约束 | ✅ 已完成 | 约束系统、自动部署、pip 安装 |

---

**版本**: v4.7.1
**最后更新**: 2026-05-25
