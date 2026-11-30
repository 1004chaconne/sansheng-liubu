# 文选司资产包（内部同步版）

> ⚠️ **未脱敏**：本目录含真实客户名与业务员名，仅限公司内部私有仓库使用，**不得外发**。
> 给朋友/外部的版本请用脱敏导出：`python scripts/export_wenxuansi_assets.py 输出目录`（不带 `--raw`）。

## 内容

4 个员工（单证员/商务员/财务员/尚书令）、3 条 SOP、9 个技能、7 个知识库
（258 个概念页 + 418 个分片）、18 个工具定义。结构化全量在 `bundle.json`。

注意：「单证知识（货代）」父库已改名归档，不在包内；真正的内容在
`舱单与申报 / 报关与清关 / 电放与提单 / 其他单证 / 流程专题校验` 五个专题库里。

## 公司电脑怎么导入

```bash
# 1. 启动过一次平台（数据库存在）
# 2. 导入（自动先备份，可重复运行，同名冲突自动改名不覆盖）
python scripts/import_wenxuansi_assets.py
# 3. 重启平台
```

## 导入后必须手工做的三件事

1. **补凭据**：工具与 MCP 服务器（wv-quote / xinmiao-rates / xinmiao-receivables / local-price-table）
   的接口地址、API Key 在导出时已清空，需在界面上按本机配置补填。
2. **查挂载**：打开员工卡片，确认单证员挂着五个专题知识库、商务员挂着报价口径与运价工具。
3. **重启生效**。

## 重新导出（本机更新资产后）

```bash
python scripts/export_wenxuansi_assets.py --raw   # 覆盖 assets/wenxuansi/，然后 git 提交
```
