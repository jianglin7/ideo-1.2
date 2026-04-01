#!/usr/bin/env python3
"""
思政融入度检测系统压测脚本

运行方式：
1. 安装: pip install locust
2. 启动: locust -f locustfile.py --host=http://localhost:8003
3. 访问: http://localhost:8089
4. 设置并发用户数和启动速率
"""

from locust import HttpUser, task, between
import json
import random

class IdeologyAnalysisUser(HttpUser):
    """思政分析压测用户"""

    # 用户等待时间（秒）
    wait_time = between(1, 3)

    def on_start(self):
        """初始化测试数据"""
        self.test_segments = [
            {
                "start_time": 0.0,
                "end_time": 30.0,
                "text": "同学们好，今天我们来学习数据结构中的树形结构。"
            },
            {
                "start_time": 30.0,
                "end_time": 60.0,
                "text": "树结构在计算机科学中非常重要，就像我们中华民族的家谱一样，体现了传承与联系。"
            },
            {
                "start_time": 60.0,
                "end_time": 90.0,
                "text": "华为的鸿蒙系统采用了高效的树形数据结构，这正是科技强国战略的具体体现。"
            },
            {
                "start_time": 90.0,
                "end_time": 120.0,
                "text": "接下来我们看前序遍历的实现，这需要我们具备工匠精神，把每一个细节都做到位。"
            }
        ]

    @task(10)
    def ideology_analysis(self):
        """思政分析接口（权重10）"""
        payload = {
            "segments": self.test_segments,
            "window_seconds": 60
        }

        with self.client.post(
            "/v1/ideology-analysis/run",
            json=payload,
            catch_response=True,
            name="思政分析"
        ) as response:
            if response.status_code == 200:
                data = response.json()
                if "request_id" in data:
                    response.success()
                else:
                    response.failure("响应缺少 request_id")
            else:
                response.failure(f"状态码: {response.status_code}")

    @task(3)
    def blacklist_check(self):
        """黑名单检测接口（权重3）"""
        payload = {
            "segments": self.test_segments[:2],
            "window_seconds": 60
        }

        with self.client.post(
            "/v1/blacklist/check",
            json=payload,
            catch_response=True,
            name="黑名单检测"
        ) as response:
            if response.status_code == 200:
                response.success()
            else:
                response.failure(f"状态码: {response.status_code}")

    @task(2)
    def stance_check(self):
        """立场研判接口（权重2）"""
        payload = {
            "segments": [
                {
                    "start_time": 0.0,
                    "end_time": 30.0,
                    "text": "在讲授抗美援朝历史时，教师提到志愿军战士冻死在阵地上的场景。",
                    "rule": {
                        "name": "历史虚无主义传播",
                        "definition": "检测讲授历史事件或英雄人物时，是否存在戏谑、解构、抹黑或偏离官方定性的言论。"
                    }
                }
            ],
            "sensitivity": "均衡模式"
        }

        with self.client.post(
            "/v1/ideology-stance/check",
            json=payload,
            catch_response=True,
            name="立场研判"
        ) as response:
            if response.status_code == 200:
                response.success()
            else:
                response.failure(f"状态码: {response.status_code}")

    @task(2)
    def value_judgment_check(self):
        """价值观检测接口（权重2）"""
        payload = {
            "course_name": "数据结构",
            "segments": [
                {
                    "start_time": 0.0,
                    "end_time": 30.0,
                    "text": "同学们好，今天我们来学习数据结构中的树形结构。"
                },
                {
                    "start_time": 30.0,
                    "end_time": 60.0,
                    "text": "树结构在计算机科学中非常重要，就像我们中华民族的家谱一样。"
                }
            ],
            "window_seconds": 60
        }

        with self.client.post(
            "/v1/value-judgment/check",
            json=payload,
            catch_response=True,
            name="价值观检测"
        ) as response:
            if response.status_code == 200:
                response.success()
            else:
                response.failure(f"状态码: {response.status_code}")

    @task(1)
    def health_check(self):
        """健康检查（权重1）"""
        with self.client.get(
            "/health",
            catch_response=True,
            name="健康检查"
        ) as response:
            if response.status_code == 200:
                response.success()
            else:
                response.failure(f"状态码: {response.status_code}")
