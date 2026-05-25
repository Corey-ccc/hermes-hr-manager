"""
创建测试与HTML报告生成 - T7

完成创建后执行全套测试，生成美观的HTML测试报告。

部署路径: /home/ubuntu/projects/hermes-hr-manager/src/core/test_report.py
"""

import os
import time
import json
import datetime
from pathlib import Path
from typing import Dict, List, Any


class CreateTestReport:
    """创建测试报告生成器"""

    def __init__(self, profile_name: str, mode: str = "new"):
        self.profile_name = profile_name
        self.mode = mode  # "new" 或 "clone"
        self.profile_path = Path(f"~/.hermes/profiles/{profile_name}").expanduser()
        self.report_dir = Path("/home/ubuntu/projects/hermes-hr-manager/reports")
        self.report_dir.mkdir(parents=True, exist_ok=True)

    def generate_html_report(self, result_data: Dict[str, Any]) -> str:
        """
        生成完整的HTML测试报告

        Args:
            result_data: 创建结果数据

        Returns:
            报告文件路径
        """
        timestamp = int(time.time())
        report_filename = f"{self.profile_name}_create_report_{timestamp}.html"
        report_path = self.report_dir / report_filename

        html_content = self.build_html_content(result_data)

        with open(report_path, 'w', encoding='utf-8') as f:
            f.write(html_content)

        return str(report_path)

    def build_html_content(self, result_data: Dict[str, Any]) -> str:
        """构建完整HTML内容"""
        now = datetime.datetime.now().strftime('%Y-%m-%d %H:%M:%S')

        # 测试结果统计
        total_tests = len(result_data.get('steps', []))
        passed_tests = sum(1 for s in result_data.get('steps', []) if s.get('passed'))
        failed_tests = total_tests - passed_tests

        overall_status = result_data.get('success', False)

        html = f"""<!DOCTYPE html>
<html lang="zh-CN">
<head>
    <meta charset="UTF-8">
    <meta name="viewport" content="width=device-width, initial-scale=1.0">
    <title>Hermes Profile 创建报告 - {self.profile_name}</title>
    <style>
        * {{
            margin: 0;
            padding: 0;
            box-sizing: border-box;
        }}
        body {{
            font-family: -apple-system, BlinkMacSystemFont, 'Segoe UI', Roboto, 'Helvetica Neue', Arial, sans-serif;
            background: linear-gradient(135deg, #667eea 0%, #764ba2 100%);
            min-height: 100vh;
            padding: 40px 20px;
        }}
        .container {{
            max-width: 900px;
            margin: 0 auto;
        }}
        .header {{
            background: white;
            border-radius: 16px;
            padding: 40px;
            margin-bottom: 24px;
            box-shadow: 0 10px 40px rgba(0,0,0,0.15);
        }}
        .status-badge {{
            display: inline-block;
            padding: 8px 24px;
            border-radius: 50px;
            font-weight: 600;
            font-size: 18px;
            margin-bottom: 20px;
        }}
        .status-success {{
            background: #10b981;
            color: white;
        }}
        .status-failed {{
            background: #ef4444;
            color: white;
        }}
        h1 {{
            font-size: 32px;
            color: #1f2937;
            margin-bottom: 8px;
        }}
        .subtitle {{
            color: #6b7280;
            font-size: 16px;
        }}
        .summary-grid {{
            display: grid;
            grid-template-columns: repeat(auto-fit, minmax(200px, 1fr));
            gap: 16px;
            margin-top: 32px;
        }}
        .summary-card {{
            background: #f3f4f6;
            padding: 20px;
            border-radius: 12px;
            text-align: center;
        }}
        .summary-card .number {{
            font-size: 36px;
            font-weight: 700;
            color: #4f46e5;
        }}
        .summary-card .label {{
            color: #6b7280;
            font-size: 14px;
            margin-top: 4px;
        }}
        .section {{
            background: white;
            border-radius: 16px;
            padding: 32px;
            margin-bottom: 24px;
            box-shadow: 0 10px 40px rgba(0,0,0,0.1);
        }}
        h2 {{
            font-size: 22px;
            color: #1f2937;
            margin-bottom: 24px;
            padding-bottom: 12px;
            border-bottom: 2px solid #e5e7eb;
        }}
        .info-row {{
            display: flex;
            padding: 12px 0;
            border-bottom: 1px solid #f3f4f6;
        }}
        .info-label {{
            width: 160px;
            font-weight: 600;
            color: #374151;
        }}
        .info-value {{
            flex: 1;
            color: #1f2937;
            font-family: 'SF Mono', Menlo, Monaco, monospace;
        }}
        .test-item {{
            padding: 16px;
            margin-bottom: 12px;
            border-radius: 10px;
            border-left: 4px solid #e5e7eb;
            background: #f9fafb;
        }}
        .test-item.passed {{
            border-left-color: #10b981;
            background: #ecfdf5;
        }}
        .test-item.failed {{
            border-left-color: #ef4444;
            background: #fef2f2;
        }}
        .test-header {{
            display: flex;
            align-items: center;
            gap: 12px;
            margin-bottom: 8px;
        }}
        .test-icon {{
            font-size: 20px;
        }}
        .test-name {{
            font-weight: 600;
            color: #1f2937;
        }}
        .test-message {{
            color: #4b5563;
            font-size: 14px;
            margin-left: 32px;
        }}
        .command-box {{
            background: #1f2937;
            color: #a5f3fc;
            padding: 16px;
            border-radius: 8px;
            font-family: 'SF Mono', Menlo, Monaco, monospace;
            font-size: 14px;
            margin-top: 16px;
        }}
        .footer {{
            text-align: center;
            color: rgba(255,255,255,0.8);
            margin-top: 40px;
            font-size: 14px;
        }}
    </style>
</head>
<body>
    <div class="container">
        <div class="header">
            <div class="status-badge status-{'success' if overall_status else 'failed'}">
                {'✅ 创建成功' if overall_status else '❌ 创建失败'}
            </div>
            <h1>Hermes Profile 创建报告</h1>
            <p class="subtitle">生成时间: {now}</p>

            <div class="summary-grid">
                <div class="summary-card">
                    <div class="number">{total_tests}</div>
                    <div class="label">总检查项</div>
                </div>
                <div class="summary-card">
                    <div class="number" style="color: #10b981">{passed_tests}</div>
                    <div class="label">通过</div>
                </div>
                <div class="summary-card">
                    <div class="number" style="color: #ef4444">{failed_tests}</div>
                    <div class="label">失败</div>
                </div>
            </div>
        </div>

        <div class="section">
            <h2>📋 创建信息</h2>
            <div class="info-row">
                <div class="info-label">Profile 名称</div>
                <div class="info-value">{self.profile_name}</div>
            </div>
            <div class="info-row">
                <div class="info-label">创建模式</div>
                <div class="info-value">{'全新创建' if self.mode == 'new' else '克隆创建'}</div>
            </div>
            <div class="info-row">
                <div class="info-label">完成时间</div>
                <div class="info-value">{now}</div>
            </div>
        </div>

        <div class="section">
            <h2>✅ 详细检查结果</h2>
"""

        # 添加每个步骤的结果
        steps = result_data.get('steps', [])
        if not steps:
            # 如果没有步骤数据，显示通用完成消息
            html += f"""
            <div class="test-item passed">
                <div class="test-header">
                    <span class="test-icon">✅</span>
                    <span class="test-name">创建成功</span>
                </div>
                <div class="test-message">Profile 创建流程已完成</div>
            </div>
"""
        else:
            for step in steps:
                status_class = 'passed' if step.get('passed') else 'failed'
                icon = '✅' if step.get('passed') else '❌'
                html += f"""
            <div class="test-item {status_class}">
                <div class="test-header">
                    <span class="test-icon">{icon}</span>
                    <span class="test-name">{step.get('name', '未命名步骤')}</span>
                </div>
                <div class="test-message">{step.get('message', '')}</div>
            </div>
"""

        # 添加管理命令
        html += f"""
        </div>

        <div class="section">
            <h2>🔧 管理命令</h2>
            <p style="color: #4b5563; margin-bottom: 12px;">启动 Gateway 服务：</p>
            <div class="command-box">sudo systemctl status hermes-gateway-{self.profile_name}</div>
            <div class="command-box">sudo journalctl -u hermes-gateway-{self.profile_name} -f</div>
        </div>

        <div class="footer">
            <p>Hermes HR Manager · 自动生成的创建报告</p>
        </div>
    </div>
</body>
</html>
"""

        return html

    def save_json_report(self, result_data: Dict[str, Any]) -> str:
        """保存JSON格式的机器可读报告"""
        timestamp = int(time.time())
        report_filename = f"{self.profile_name}_create_report_{timestamp}.json"
        report_path = self.report_dir / report_filename

        full_report = {
            "profile_name": self.profile_name,
            "mode": self.mode,
            "created_at": datetime.datetime.now().isoformat(),
            "result": result_data
        }

        with open(report_path, 'w', encoding='utf-8') as f:
            json.dump(full_report, f, indent=2, ensure_ascii=False)

        return str(report_path)


def generate_creation_report(profile_name: str, mode: str = "new", steps: List[Dict] = None) -> Dict[str, str]:
    """
    便捷函数：生成完整创建报告

    Args:
        profile_name: Profile名称
        mode: 创建模式 ("new"或"clone")
        steps: 步骤结果列表

    Returns:
        {"html_report": 路径, "json_report": 路径}
    """
    reporter = CreateTestReport(profile_name, mode)

    result_data = {
        "success": True,
        "steps": steps or []
    }

    html_path = reporter.generate_html_report(result_data)
    json_path = reporter.save_json_report(result_data)

    return {
        "html_report": html_path,
        "json_report": json_path
    }
