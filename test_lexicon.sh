#!/bin/bash

# 词库管理接口测试脚本
BASE_URL="http://localhost:8003"

echo "========== 1. 获取完整词库 =========="
curl -X GET "$BASE_URL/v1/ideology-analysis/lexicon" | jq .

echo -e "\n========== 2. 添加一级分类 =========="
curl -X POST "$BASE_URL/v1/ideology-analysis/lexicon/categories/测试分类" | jq .

echo -e "\n========== 3. 在一级分类下添加二级分类和关键词 =========="
curl -X POST "$BASE_URL/v1/ideology-analysis/lexicon/categories/测试分类/children" \
  -H "Content-Type: application/json" \
  -d '{
    "name": "测试子分类",
    "keywords": ["测试关键词1", "测试关键词2", "测试关键词3"]
  }' | jq .

echo -e "\n========== 4. 向已有二级分类追加关键词 =========="
curl -X POST "$BASE_URL/v1/ideology-analysis/lexicon/categories/测试分类/children/测试子分类/keywords" \
  -H "Content-Type: application/json" \
  -d '{
    "keywords": ["新增关键词1", "新增关键词2"]
  }' | jq .

echo -e "\n========== 5. 查看更新后的词库 =========="
curl -X GET "$BASE_URL/v1/ideology-analysis/lexicon" | jq .

echo -e "\n========== 6. 删除指定关键词 =========="
curl -X DELETE "$BASE_URL/v1/ideology-analysis/lexicon/categories/测试分类/children/测试子分类/keywords" \
  -H "Content-Type: application/json" \
  -d '{
    "keywords": ["测试关键词1"]
  }' | jq .

echo -e "\n========== 7. 删除二级分类 =========="
curl -X DELETE "$BASE_URL/v1/ideology-analysis/lexicon/categories/测试分类/children/测试子分类" | jq .

echo -e "\n========== 8. 删除一级分类 =========="
curl -X DELETE "$BASE_URL/v1/ideology-analysis/lexicon/categories/测试分类" | jq .

echo -e "\n========== 9. 全量替换词库 =========="
curl -X PUT "$BASE_URL/v1/ideology-analysis/lexicon" \
  -H "Content-Type: application/json" \
  -d '{
    "categories": [
      {
        "name": "新词库分类",
        "children": [
          {
            "name": "新子分类",
            "keywords": ["新关键词1", "新关键词2"]
          }
        ]
      }
    ]
  }' | jq .

echo -e "\n========== 10. 重新加载词库（从远端或本地） =========="
curl -X POST "$BASE_URL/v1/ideology-analysis/lexicon/webhook/reload" | jq .

echo -e "\n========== 测试完成 =========="
