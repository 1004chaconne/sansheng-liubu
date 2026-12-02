#!/usr/bin/env node
/**
 * 把 staffdeck-tasks 合并进 WorkBuddy 的 mcp.json。
 *
 * 用法:
 *   node merge-mcp.js <mcp.json路径> <node.exe> <server.js> <base_url> <api_key> <machine>
 *
 * 原则:
 *   - 先备份（带时间戳），失败可回滚
 *   - 只增改 staffdeck-tasks 这一项，其它服务原样保留
 *   - JSON 解析失败就拒绝写入，绝不覆盖损坏的文件
 */
'use strict';

const fs = require('fs');
const path = require('path');

const [mcpPath, nodeExe, serverJsRaw, baseUrl, apiKey, machine] = process.argv.slice(2);

// 统一成单斜杠正斜杠路径：Node 在 Windows 上完全支持，且避免
// cmd 变量拼接产生的 "D://a//b" 或混合分隔符。
const normPath = (p) => String(p).replace(/\\/g, '/').replace(/\/{2,}/g, '/');
const serverJs = normPath(serverJsRaw);
const nodePath = normPath(nodeExe);

if (!mcpPath || !nodePath || !serverJs || !baseUrl || !apiKey) {
  console.error('  [ERROR] merge-mcp.js: 参数不完整');
  process.exit(1);
}

let raw;
try {
  raw = fs.readFileSync(mcpPath, 'utf8');
} catch (err) {
  console.error(`  [ERROR] 读不到 ${mcpPath}: ${err.message}`);
  process.exit(1);
}

let config;
try {
  config = JSON.parse(raw);
} catch (err) {
  console.error(`  [ERROR] mcp.json 不是合法 JSON，已停止（不覆盖）: ${err.message}`);
  process.exit(1);
}

if (!config.mcpServers || typeof config.mcpServers !== 'object') {
  config.mcpServers = {};
}

const stamp = new Date()
  .toISOString()
  .replace(/[-:T]/g, '')
  .slice(0, 14)
  .replace(/^(\d{8})(\d{6})$/, '$1-$2');
const backupPath = `${mcpPath}.bak-staffdeck-${stamp || Date.now()}`;
fs.copyFileSync(mcpPath, backupPath);
console.log(`  backup: ${path.basename(backupPath)}`);

config.mcpServers['staffdeck-tasks'] = {
  command: nodePath,
  args: [serverJs],
  env: {
    STAFFDECK_BASE_URL: baseUrl,
    STAFFDECK_API_KEY: apiKey,
    STAFFDECK_MACHINE: machine || '',
  },
};

fs.writeFileSync(mcpPath, JSON.stringify(config, null, 2), 'utf8');
const names = Object.keys(config.mcpServers);
console.log(`  updated: staffdeck-tasks  (total services: ${names.length})`);
process.exit(0);
