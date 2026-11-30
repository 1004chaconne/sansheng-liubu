# 预置员工库（复刻自 QoderWake 货架的信息架构）

> 2026-11-30。8 张预置卡，对应 QoderWake「创建 Waker」页的 8 个预置角色。
> **复刻的是货架与格式，不是文案**——QoderWake 是闭源商业产品，内容全部自写并适配本工程场景。

## 取证结论（为什么只有 8 张卡没有正文）

对 QoderWake CN v1.2.27 做了三层取证：

| 层 | 结论 |
|---|---|
| 安装目录 `payload/resources/system-wakers/` | 只有小管家 wakey 的三件套，无预置业务角色 |
| 运行目录 `~/.qoderwake-cn/` | `data/employee-conf-templates` 为空（legacy-migration state=empty） |
| 守护进程数据库 `data/store/qoderwake.sqlite` | 219 张表，`waker_templates` **0 行** |

**预置员工的正文是登录后云端下发的，本机不存在。** 本地能拿到的是格式样板
（wakey 三件套：IDENTITY=职责与边界 / PERSONA=沟通方式 / BIBLE=fail-closed 准则）
和界面卡片的信息架构（名字 + 一句话简介 + 3 个能力标签）。

## 每张卡的结构

```
<slug>/
├── card.json     # 名字、简介、能力标签、适配场景（对应界面卡片）
└── IDENTITY.md   # 职责 / 核心目标 / 身份边界（对齐 wakey 三件套格式）
```

**PERSONA 与 BIBLE 刻意不预写。** BIBLE（工作准则）在 StaffDeck 里的对应物是
验收判据，它必须来自真实使用中的踩坑沉淀，预写就是编。哪张卡第一次真被使用，
就按那次任务写 PERSONA（说话风格）并把 BIBLE 落成判据——这是员工搭建器
（`skills/employee-builder`，方案见 `_design/数字员工搭建Skill-方案设计.md`）第③步的职责。

## 与现有资产的关系

| 预置卡 | 适配场景 | 备注 |
|---|---|---|
| 前端/后端/测试/产品 | 小傅自用开发（StaffDeck、鑫淼、副驾、视频网页） | |
| 数据分析师 | RCM+业务员分析、应收账龄复核 | 对接鑫淼只读接口 |
| UI 设计师 | 主题与报告版式 | 按需 |
| 内容运营专员 | 3D 打印玩具、B 站内容线 | 发布必须过人 |
| 个人分身 | —— | **已有对应物**：文选司采集规程 + 员工搭建器，不重复建 |

货代业务岗位（商务员/单证员/财务员/操作员）不走这套模板——它们由
`assets/wenxuansi/`（已验证资产）和员工搭建器从真实工作卡生成。
