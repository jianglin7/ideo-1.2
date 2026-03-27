#!/usr/bin/env python3
"""模拟远程词库服务器"""

from flask import Flask, jsonify

app = Flask(__name__)

# 模拟词库数据
LEXICON_DATA = {
    "categories": [
        {
            "name": "家国情怀",
            "children": [
                {
                    "name": "大国重器",
                    "keywords": ["北斗", "自主研发", "大国重器", "核心技术", "科技自立"]
                },
                {
                    "name": "民族自信",
                    "keywords": ["文化自信", "制度优势", "中国特色", "民族复兴"]
                }
            ]
        },
        {
            "name": "职业素养",
            "children": [
                {
                    "name": "敬业精神",
                    "keywords": ["工匠精神", "精益求精", "专业态度", "责任心"]
                },
                {
                    "name": "团队协作",
                    "keywords": ["团队合作", "协同配合", "集体荣誉"]
                }
            ]
        },
        {
            "name": "科技创新",
            "children": [
                {
                    "name": "创新意识",
                    "keywords": ["创新", "突破", "改进", "优化"]
                },
                {
                    "name": "科学精神",
                    "keywords": ["实事求是", "严谨", "求真", "探索"]
                }
            ]
        }
    ]
}


@app.route('/api/lexicon', methods=['GET'])
def get_lexicon():
    """返回词库数据"""
    return jsonify(LEXICON_DATA)


if __name__ == '__main__':
    print("启动模拟词库服务器...")
    print("词库接口: http://localhost:5000/api/lexicon")
    app.run(host='0.0.0.0', port=5000, debug=True)
