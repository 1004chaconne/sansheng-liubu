#!/usr/bin/env node
/**
 * StaffDeck 派工单桥接（MCP stdio server，零依赖）
 *
 * 作用：让 WorkBuddy 能在不装任何额外依赖的情况下，读写主电脑上的派工单。
 *   - 同事电脑：list_my_tasks / accept_task / start_task / report_task
 *   - 老板电脑：create_task / review_task / list_all_tasks
 *
 * 身份由环境变量里的 API key 决定：每个同事一个 key，服务端按 key 认人。
 *
 * 环境变量：
 *   STAFFDECK_BASE_URL  主电脑地址，如 http://192.168.1.224:5173
 *   STAFFDECK_API_KEY   sd_live_... （在 StaffDeck 里为该同事签发）
 *   STAFFDECK_MACHINE   可选，本机名，回写时标记是哪台机器干的
 */
'use strict';

const BASE = (process.env.STAFFDECK_BASE_URL || 'http://127.0.0.1:5173').replace(/\/+$/, '');
const KEY = process.env.STAFFDECK_API_KEY || '';
const MACHINE = process.env.STAFFDECK_MACHINE || (require('os').hostname() || '');

const PROTOCOL_VERSION = '2024-11-05';
const TIMEOUT_MS = 30000;

// ---------- HTTP ----------

async function api(method, path, body) {
  if (!KEY) {
    throw new Error('缺少 STAFFDECK_API_KEY，请在 mcp.json 的 env 里配置');
  }
  const controller = new AbortController();
  const timer = setTimeout(() => controller.abort(), TIMEOUT_MS);
  try {
    const res = await fetch(`${BASE}/api/v1${path}`, {
      method,
      headers: {
        'Authorization': `Bearer ${KEY}`,
        'Content-Type': 'application/json',
      },
      body: body === undefined ? undefined : JSON.stringify(body),
      signal: controller.signal,
    });
    const text = await res.text();
    let data;
    try {
      data = text ? JSON.parse(text) : {};
    } catch {
      data = { raw: text };
    }
    if (!res.ok) {
      const detail = data.detail || data.title || res.statusText;
      const err = new Error(detail);
      err.httpStatus = res.status;
      err.apiCode = data.code || data.title || '';
      throw err;
    }
    return data;
  } catch (err) {
    if (err.httpStatus) {
      // 业务错误（403/404/409…）原样抛出，不要伪装成网络故障
      throw err;
    }
    if (err.name === 'AbortError') {
      throw new Error(`请求超时（${TIMEOUT_MS}ms）：${BASE}`);
    }
    throw new Error(`连不上主电脑 ${BASE}：${err.message}`);
  } finally {
    clearTimeout(timer);
  }
}

// ---------- 工具定义 ----------

const TOOLS = [
  {
    name: 'list_my_tasks',
    description: '看我名下待办与进行中的派工单。开工前先调这个确认有哪些活。',
    inputSchema: {
      type: 'object',
      properties: {
        status: {
          type: 'string',
          enum: ['pending', 'accepted', 'doing', 'blocked', 'done'],
          description: '只看某个状态；不填则返回全部未完成与最近完成的',
        },
      },
    },
  },
  {
    name: 'accept_task',
    description: '认领一条派工单（状态从待办变为已接）。领了就该开始做了。',
    inputSchema: {
      type: 'object',
      properties: { task_id: { type: 'string', description: '派工单 id' } },
      required: ['task_id'],
    },
  },
  {
    name: 'start_task',
    description: '标记为进行中（已接 → 进行中）。',
    inputSchema: {
      type: 'object',
      properties: { task_id: { type: 'string' } },
      required: ['task_id'],
    },
  },
  {
    name: 'report_task',
    description:
      '交活：把结果、产物文件路径写回主电脑，任务进入已完成。result 放结构化结论（如单号/船名/日期），artifacts 放本机产物路径。',
    inputSchema: {
      type: 'object',
      properties: {
        task_id: { type: 'string' },
        result: { type: 'object', description: '结构化结果，如 {"so_no":"...","etd":"..."}' },
        artifacts: {
          type: 'array',
          items: { type: 'string' },
          description: '本机产物文件绝对路径列表',
        },
        note: { type: 'string', description: '给人看的一句话说明' },
      },
      required: ['task_id'],
    },
  },
  {
    name: 'get_task',
    description: '看一条派工单的完整信息（含上下文、结果、产物、审计流水摘要）。',
    inputSchema: {
      type: 'object',
      properties: { task_id: { type: 'string' } },
      required: ['task_id'],
    },
  },
  {
    name: 'create_task',
    description:
      '派活（仅管理员）：把一件业务活派给真人或数字员工。assignee_type=user 时 assignee_id 填用户名；=agent 时填数字员工 id。',
    inputSchema: {
      type: 'object',
      properties: {
        title: { type: 'string', description: '一句话标题' },
        description: { type: 'string', description: '完整背景：客户、航线、上次报价、卡在哪' },
        priority: { type: 'string', enum: ['low', 'normal', 'high', 'urgent'] },
        assignee_type: { type: 'string', enum: ['user', 'agent'] },
        assignee_id: { type: 'string', description: '用户名或数字员工 id；留空表示放公共池' },
        context: { type: 'object', description: '结构化上下文，如 {"bl_no":"...","carrier":"CMA"}' },
      },
      required: ['title'],
    },
  },
  {
    name: 'list_all_tasks',
    description:
      '任务总览：管理员看全部（谁在做什么、卡在哪）；非管理员只会看到与自己相关的。',
    inputSchema: {
      type: 'object',
      properties: {
        status: { type: 'string', description: '按状态过滤' },
      },
    },
  },
  {
    name: 'review_task',
    description: '验收（仅管理员）：approve 通过；reject 退回让同事重做。',
    inputSchema: {
      type: 'object',
      properties: {
        task_id: { type: 'string' },
        decision: { type: 'string', enum: ['approve', 'reject'] },
        comment: { type: 'string' },
      },
      required: ['task_id', 'decision'],
    },
  },
];

// ---------- 工具实现 ----------

function summarize(t) {
  return {
    id: t.id,
    title: t.title,
    status: t.status,
    priority: t.priority,
    assignee: t.assignee_id,
    context: t.context,
    result: t.result,
    artifacts: t.artifacts,
    created_at: t.created_at,
    finished_at: t.finished_at,
  };
}

const HANDLERS = {
  async list_my_tasks(args) {
    const qs = new URLSearchParams({ mine: '1' });
    if (args.status) qs.set('status', args.status);
    const data = await api('GET', `/tasks?${qs.toString()}`);
    const items = (data.items || []).map(summarize);
    if (items.length === 0) {
      return { text: '你名下目前没有派工单。', data: [] };
    }
    const lines = items.map(
      (t, i) => `${i + 1}. [${t.status}] ${t.title}（${t.priority}）id=${t.id}`
    );
    return { text: `你名下共 ${items.length} 条：\n${lines.join('\n')}`, data: items };
  },

  async accept_task(args) {
    const t = await api('POST', `/tasks/${encodeURIComponent(args.task_id)}/status`, {
      status: 'accepted',
    });
    return { text: `已认领：${t.title}（现在状态 ${t.status}）`, data: summarize(t) };
  },

  async start_task(args) {
    const t = await api('POST', `/tasks/${encodeURIComponent(args.task_id)}/status`, {
      status: 'doing',
    });
    return { text: `已开工：${t.title}（现在状态 ${t.status}）`, data: summarize(t) };
  },

  async report_task(args) {
    const t = await api('POST', `/tasks/${encodeURIComponent(args.task_id)}/report`, {
      result: args.result || {},
      artifacts: args.artifacts || [],
      note: args.note || null,
      source_machine: MACHINE,
    });
    return {
      text: `已交活：${t.title}，状态 ${t.status}。产物 ${t.artifacts.length} 项。`,
      data: summarize(t),
    };
  },

  async get_task(args) {
    const t = await api('GET', `/tasks/${encodeURIComponent(args.task_id)}`);
    const ev = await api('GET', `/tasks/${encodeURIComponent(args.task_id)}/events`);
    return {
      text: JSON.stringify({ task: summarize(t), events: ev.items || [] }, null, 2),
      data: { task: summarize(t), events: ev.items || [] },
    };
  },

  async create_task(args) {
    const t = await api('POST', '/tasks', {
      title: args.title,
      description: args.description || null,
      priority: args.priority || 'normal',
      assignee_type: args.assignee_type || 'user',
      assignee_id: args.assignee_id || null,
      context: args.context || {},
    });
    return {
      text: `已派活：${t.title} → ${t.assignee_id || '公共池'}（id=${t.id}）`,
      data: summarize(t),
    };
  },

  async list_all_tasks(args) {
    const qs = new URLSearchParams();
    if (args.status) qs.set('status', args.status);
    const data = await api('GET', `/tasks${qs.toString() ? '?' + qs : ''}`);
    const items = (data.items || []).map(summarize);
    const byStatus = items.reduce((acc, t) => {
      acc[t.status] = (acc[t.status] || 0) + 1;
      return acc;
    }, {});
    const lines = items.map((t) => `- [${t.status}] ${t.title} → ${t.assignee || '未指派'}`);
    return {
      text: `共 ${items.length} 条；状态分布 ${JSON.stringify(byStatus)}\n${lines.slice(0, 40).join('\n')}`,
      data: items,
    };
  },

  async review_task(args) {
    const t = await api('POST', `/tasks/${encodeURIComponent(args.task_id)}/review`, {
      decision: args.decision,
      comment: args.comment || null,
    });
    const word = args.decision === 'approve' ? '已通过' : '已退回重做';
    return { text: `${word}：${t.title}（现在状态 ${t.status}）`, data: summarize(t) };
  },
};

// ---------- MCP stdio 协议 ----------

function send(msg) {
  process.stdout.write(JSON.stringify(msg) + '\n');
}

async function handle(msg) {
  const { id, method, params } = msg;

  if (method === 'initialize') {
    return send({
      jsonrpc: '2.0',
      id,
      result: {
        protocolVersion: PROTOCOL_VERSION,
        capabilities: { tools: {} },
        serverInfo: { name: 'staffdeck-tasks', version: '1.0.0' },
      },
    });
  }

  if (method === 'notifications/initialized') return;

  if (method === 'tools/list') {
    return send({ jsonrpc: '2.0', id, result: { tools: TOOLS } });
  }

  if (method === 'tools/call') {
    const name = params && params.name;
    const args = (params && params.arguments) || {};
    const handler = HANDLERS[name];
    if (!handler) {
      return send({
        jsonrpc: '2.0',
        id,
        result: {
          content: [{ type: 'text', text: `未知工具：${name}` }],
          isError: true,
        },
      });
    }
    try {
      const out = await handler(args);
      return send({
        jsonrpc: '2.0',
        id,
        result: {
          content: [{ type: 'text', text: out.text }],
          structuredContent: out.data,
          isError: false,
        },
      });
    } catch (err) {
      const hint =
        err.httpStatus === 403
          ? '（权限不足：这个动作只有管理员能做）'
          : err.httpStatus === 404
            ? '（任务不存在，或不属于你）'
            : err.httpStatus === 409
              ? '（状态不允许，先看当前状态）'
              : '';
      return send({
        jsonrpc: '2.0',
        id,
        result: {
          content: [{ type: 'text', text: `调用失败：${err.message}${hint}` }],
          isError: true,
        },
      });
    }
  }

  // 未知方法：若带 id 要回错误，否则忽略
  if (id !== undefined) {
    send({ jsonrpc: '2.0', id, error: { code: -32601, message: `Method not found: ${method}` } });
  }
}

let buffer = '';
process.stdin.setEncoding('utf8');
process.stdin.on('data', (chunk) => {
  buffer += chunk;
  let idx;
  while ((idx = buffer.indexOf('\n')) >= 0) {
    const line = buffer.slice(0, idx).trim();
    buffer = buffer.slice(idx + 1);
    if (!line) continue;
    let msg;
    try {
      msg = JSON.parse(line);
    } catch {
      continue;
    }
    handle(msg).catch((err) => {
      if (msg && msg.id !== undefined) {
        send({ jsonrpc: '2.0', id: msg.id, error: { code: -32603, message: String(err) } });
      }
    });
  }
});

process.stdin.on('end', () => process.exit(0));
process.stderr.write(`[staffdeck-bridge] base=${BASE} key=${KEY ? 'set' : 'MISSING'} machine=${MACHINE}\n`);
