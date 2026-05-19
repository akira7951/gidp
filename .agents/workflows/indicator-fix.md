---
description: 修正或新增 ua-gidp 計算指標時的標準流程（必須先讀取 SKILL 文件）
---

# 指標修正/新增工作流程

> ⚠️ **強制規則：任何涉及修改或新增計算指標的操作，都必須先執行 Step 1 讀取 SKILL 文件。不可跳過。**

## Step 1: 讀取 SKILL 文件

// turbo
使用 `view_file` 讀取以下 SKILL 文件，了解翻寫 SOP、程式碼架構、注意事項：

```
/Users/yoyo/ua-gidp/.agents/skills/indicator_migration/SKILL.md
```

如果是審核/盤點任務，也讀取：
```
/Users/yoyo/ua-gidp/.agents/skills/indicator_audit/SKILL.md
```

## Step 2: 查找 PHP 原始邏輯

在 PHP 原始碼中查找指標的 `source_accounts` 和計算邏輯：

```bash
# 找 source_accounts (account_original 函式)
grep -n "case '指標名稱'" /Users/yoyo/Downloads/dynamoData.php

# 找計算邏輯 (account_data 函式，行號 19114+)
grep -n "case '指標名稱'" /Users/yoyo/Downloads/dynamoData.php | grep -v "17[0-9][0-9][0-9]"
```

讀取對應行號的 PHP 原始碼，確認公式。

## Step 3: 查看 ua-gidp 現有實作

```bash
# 查看 config 中的 metrics 定義
grep -n "指標_key" /Users/yoyo/ua-gidp/app/api/services/sp_financials_config.py

# 查看 service 中的計算邏輯
grep -n "指標_key\|CUSTOM_KEY" /Users/yoyo/ua-gidp/app/api/services/sp_financials_service.py
```

## Step 4: 修改程式碼

按照 SKILL 中的規範修改：
- **只新增，不修改現有程式碼**
- 使用 `_to_f()` 和 `_safe_div()` 工具函式
- 按 ua-gidp 現有的 `_calc_xxx` 風格實作
- 用 CY/CQ（曆年/曆季），不是 FY/FQ

## Step 5: 重建 Docker 容器

// turbo
```bash
cd /Users/yoyo/ua-gidp && docker compose up -d --build
```

## Step 6: 驗證

```bash
# 查看 logs 確認無報錯
docker compose logs --tail=50 app

# API 測試
curl "http://localhost:9080/api/sp/financials/AAPL/endpoint-name?metrics=metric_key&currency=USD"
```

## Step 7: 跑比對測試

```bash
cd /Users/yoyo/ua-gidp-test && docker compose build
docker compose run --rm -e ENDPOINT_FILTER=endpoint-name compare
cat output/report_endpoint-name.csv
```
