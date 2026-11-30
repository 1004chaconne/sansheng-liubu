# ③ 身份三件套 → persona_prompt

## 关键事实（先读，别写错地方）

- StaffDeck **员工级**身份的唯一落点是 `AgentProfile.persona_prompt`（db/models.py:736）。
  没有"员工级 IDENTITY/PERSONA/BIBLE 三个字段"。
- 租户级 `/api/enterprise/persona` 是**全局** system_prompt（api/persona.py:14，需 tenant admin），
  影响全租户，**不要**用它承载单个员工的身份。
- `POST /agents` 不传 `persona_prompt` 时会**自动继承尚书令（overall）的 persona 并复制其作用域**（api/agents.py:205-216）。
  这是便利也是权限陷阱：要最小权限就显式传 persona_prompt 并评估作用域来源。

## 做法

1. 用 `templates/IDENTITY.md.tpl`、`PERSONA.md.tpl`、`BIBLE.md.tpl` 生成三份内容，
   依次合并成**一段** persona_prompt，结构固定为三节：
   ```
   # 职责与边界        ← IDENTITY
   # 沟通方式          ← PERSONA
   # 工作准则与红线     ← BIBLE
   ```
2. **展示合并后的全文给用户确认**，确认后写 API（create 或 update）。这是唯一的审阅点——没有本地草案文件。
3. 三件套的"魂"必须保住：
   - IDENTITY 必须写"**不是什么**"（边界），不只是"是什么"。
   - PERSONA 必须定义状态词四态（准备执行/已保存/运行中/验证成功/结果已送达）。
   - BIBLE 必须含 fail-closed 规则：目标不明前不请求授权、不写配置；跨员工查询不追加自身 ID。

## 写入规则

- 新建：`POST /agents` 带 `name / description / persona_prompt`；名字与现有员工重复会 409（后端提示"已存在同名数字员工"），先 `GET /agents` 查重。
- 更新在跑员工：`PUT /agents/{agent_id}` 改 `persona_prompt` 前，先 GET 回读当前值并展示 diff，确认后才写。
- 写入后用同 ID GET 回读，确认 persona_prompt 落库且内容完整。
- 不在 persona_prompt 里放秘密、真实客户数据或可外发的未脱敏内容。
