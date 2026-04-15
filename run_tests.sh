#!/bin/bash
# 测试运行脚本

set -e

echo "========================================="
echo "运行项目测试套件"
echo "========================================="

# 安装测试依赖
echo "📦 安装测试依赖..."
pip install -q -r requirements-test.txt

# 运行所有测试
echo ""
echo "🧪 运行所有测试..."
pytest tests/ -v --tb=short

# 运行测试并生成覆盖率报告
echo ""
echo "📊 生成覆盖率报告..."
pytest tests/ --cov=app --cov-report=term-missing --cov-report=html

echo ""
echo "✅ 测试完成！覆盖率报告已生成到 htmlcov/ 目录"
echo "   使用浏览器打开 htmlcov/index.html 查看详细报告"
