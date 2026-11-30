// @vitest-environment jsdom

import { act, cleanup, render, screen, waitFor, within } from '@testing-library/react';
import userEvent from '@testing-library/user-event';
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest';

import { I18nProvider } from '@/i18n';
import { notify } from '@/components/ui/app-toast';
import type { AgentProfileRead, SkillRead } from '@/types';
import type { WechatDraftSession } from '@/api/wechat-drafts';

import WechatDraftWorkbench from './WechatDraftWorkbench';

vi.mock('@/components/AppHeader', () => ({
  default: ({ title, onLogout }: { title: string; onLogout?: () => void }) => (
    <header><h1>{title}</h1><button onClick={onLogout}>退出登录</button></header>
  ),
}));
vi.mock('@/components/ui/app-toast', () => ({
  notify: { error: vi.fn(), success: vi.fn() },
}));

const agents: AgentProfileRead[] = [
  {
    id: 'agent-1', tenant_id: 'tenant_demo', name: '小艾', is_overall: false,
    status: 'active', metadata: {}, resources: [], created_at: '', updated_at: '',
  },
  {
    id: 'agent-2', tenant_id: 'tenant_demo', name: '小北', is_overall: false,
    status: 'active', metadata: {}, resources: [], created_at: '', updated_at: '',
  },
  {
    id: 'agent-overall', tenant_id: 'tenant_demo', name: '整体智能体', is_overall: true,
    status: 'active', metadata: {}, resources: [], created_at: '', updated_at: '',
  },
  {
    id: 'agent-archived', tenant_id: 'tenant_demo', name: '离职员工', is_overall: false,
    status: 'archived', metadata: {}, resources: [], created_at: '', updated_at: '',
  },
];

const sessions: WechatDraftSession[] = [
  { username: 'alice', name: 'Alice', preview: '你好', time: 1795159200000, unreadCount: 2, lastSender: 'Alice', isGroup: false, isOfficial: false, pinned: true },
  { username: 'bob', name: 'Bob', preview: '最近怎么样', time: '2026-11-20T11:00:00Z', unreadCount: 0, lastSender: 'Bob', isGroup: false, isOfficial: false, pinned: false },
  { username: 'group@chatroom', name: '项目群', preview: '群消息', time: '', unreadCount: 1, lastSender: '张三', isGroup: true, isOfficial: false, pinned: false },
  { username: 'official', name: '服务号', preview: '推送', time: '', unreadCount: 0, lastSender: '', isGroup: false, isOfficial: true, pinned: false },
];

function skill(id: string, name: string, status: SkillRead['status']): SkillRead {
  return {
    id, tenant_id: 'tenant_demo', skill_id: id, name, version: '1', status,
    content: {} as SkillRead['content'], call_count: 0, positive_feedback_count: 0, negative_feedback_count: 0,
    positive_rate: 0, negative_rate: 0, total_call_count: 0, total_positive_feedback_count: 0,
    total_negative_feedback_count: 0, total_positive_rate: 0, total_negative_rate: 0,
    recent_versions: [], recent_call_count: 0, recent_positive_feedback_count: 0,
    recent_negative_feedback_count: 0, recent_positive_rate: 0, recent_negative_rate: 0,
    created_at: '', updated_at: '',
  };
}

function jsonResponse(body: unknown, status = 200): Response {
  return {
    ok: status >= 200 && status < 300, status, statusText: status === 200 ? 'OK' : 'Error',
    text: async () => JSON.stringify(body),
  } as Response;
}

function deferred<T>() {
  let resolve!: (value: T) => void;
  let reject!: (reason?: unknown) => void;
  const promise = new Promise<T>((res, rej) => { resolve = res; reject = rej; });
  return { promise, resolve, reject };
}

type FetchHandler = (url: URL, init?: RequestInit) => Response | Promise<Response> | undefined;

function stubFetch(handler: FetchHandler) {
  const fetchMock = vi.fn(async (input: RequestInfo | URL, init?: RequestInit) => (
    await handler(new URL(String(input), window.location.origin), init) ?? jsonResponse({}, 404)
  ));
  vi.stubGlobal('fetch', fetchMock);
  return fetchMock;
}

function defaultHandler(overrides: Partial<Record<'sessions' | 'messages' | 'skills' | 'generate', FetchHandler>> = {}): FetchHandler {
  return (url, init) => {
    const method = (init?.method || 'GET').toUpperCase();
    if (url.pathname === '/api/wechat-drafts/sessions') return overrides.sessions?.(url, init) ?? jsonResponse({ account: 'wx-account', self: { name: '我' }, sessions, messagesReady: true });
    if (url.pathname === '/api/wechat-drafts/messages') return overrides.messages?.(url, init) ?? jsonResponse({ account: 'wx-account', user: url.searchParams.get('user'), messages: [{ id: `msg-${url.searchParams.get('user')}`, side: 'other', text: `${url.searchParams.get('user')} 的消息`, kind: 'text', time: '2026-11-20T10:00:00Z', type: 'text', senderId: url.searchParams.get('user'), senderName: '对方', attaches: [] }], total: 1 });
    if (/^\/api\/enterprise\/agents\/[^/]+\/skills$/.test(url.pathname)) return overrides.skills?.(url, init) ?? jsonResponse([
      skill('sop-1', '售后回复 SOP', 'published'), skill('sop-draft', '未发布 SOP', 'draft'),
    ]);
    if (url.pathname === '/api/enterprise/agents') return jsonResponse(agents);
    if (url.pathname === '/api/wechat-drafts/generate' && method === 'POST') return overrides.generate?.(url, init) ?? jsonResponse({ draft: '您好，建议按以下步骤处理…', session_id: 'draft-session', agent_id: 'agent-1', account: 'wx-account', user: 'alice', source_message_ids: ['msg-alice'], read_only: true });
    return jsonResponse({}, 404);
  };
}

function renderPage() {
  return render(<I18nProvider><WechatDraftWorkbench currentUser={{ id: 'user-1', tenant_id: 'tenant_demo', username: 'admin', role: 'admin' }} /></I18nProvider>);
}

async function selectConversation(user: ReturnType<typeof userEvent.setup>, name = 'Alice') {
  await user.click(await screen.findByRole('button', { name: new RegExp(name) }));
  await screen.findByText(`${name === 'Alice' ? 'alice' : name.toLowerCase()} 的消息`);
}

async function selectEmployee(user: ReturnType<typeof userEvent.setup>, name = '小艾') {
  await user.selectOptions(await screen.findByLabelText('数字员工'), name === '小艾' ? 'agent-1' : 'agent-2');
  await screen.findByRole('option', { name: '售后回复 SOP' });
}

function expectNoSendRequests(fetchMock: ReturnType<typeof stubFetch>) {
  expect(fetchMock.mock.calls.some(([url]) => String(url).includes('/wechat-send'))).toBe(false);
}

beforeEach(() => {
  window.localStorage.clear();
  window.localStorage.setItem('ultrarag_auth', JSON.stringify({ token: 'test-token', user: { id: 'user-1', username: 'admin' } }));
  vi.clearAllMocks();
});
afterEach(() => {
  cleanup();
  vi.unstubAllGlobals();
});

describe('WechatDraftWorkbench', () => {
  it('loads sessions with Bearer auth, filters unsupported chats, and loads selected messages read-only', async () => {
    const user = userEvent.setup();
    const fetchMock = stubFetch(defaultHandler());
    renderPage();

    expect(screen.getByText('仅生成预览，不会发送')).toBeTruthy();
    expect(await screen.findByRole('button', { name: /Alice/ })).toBeTruthy();
    expect(screen.getByRole('button', { name: /Bob/ })).toBeTruthy();
    expect(screen.queryByRole('button', { name: /项目群/ })).toBeNull();
    expect(screen.queryByRole('button', { name: /服务号/ })).toBeNull();
    expect(screen.getByText('群聊暂不支持，公众号会话已隐藏')).toBeTruthy();
    const employees = await screen.findByLabelText('数字员工') as HTMLSelectElement;
    expect(within(employees).getAllByRole('option').map((option) => option.textContent)).toEqual(['请选择数字员工', '小艾', '小北']);

    await selectConversation(user);
    const messageCall = fetchMock.mock.calls.find(([url]) => String(url).includes('/api/wechat-drafts/messages'));
    expect(String(messageCall?.[0])).toContain('user=alice');
    expect(String(messageCall?.[0])).toContain('limit=30');
    expect(new Headers(messageCall?.[1]?.headers).get('Authorization')).toBe('Bearer test-token');
    expect(screen.queryByRole('textbox', { name: /输入消息|发送内容/ })).toBeNull();
    expect(screen.queryByRole('button', { name: '发送' })).toBeNull();
    expectNoSendRequests(fetchMock);
  });

  it('loads published SOPs and generates, edits, and copies an editable preview', async () => {
    const user = userEvent.setup();
    const clipboard = { writeText: vi.fn().mockResolvedValue(undefined) };
    Object.defineProperty(navigator, 'clipboard', { configurable: true, value: clipboard });
    const fetchMock = stubFetch(defaultHandler());
    renderPage();
    await selectConversation(user);
    await selectEmployee(user);

    const sop = await screen.findByLabelText('SOP') as HTMLSelectElement;
    expect(within(sop).getByRole('option', { name: '自动判断' })).toBeTruthy();
    expect(within(sop).queryByRole('option', { name: '未发布 SOP' })).toBeNull();
    await user.selectOptions(sop, 'sop-1');
    await user.type(screen.getByLabelText('补充要求'), '语气温和');
    await user.click(screen.getByRole('button', { name: '生成草稿' }));

    const draft = await screen.findByLabelText('草稿内容') as HTMLTextAreaElement;
    expect(draft.value).toBe('您好，建议按以下步骤处理…');
    expect(draft.disabled).toBe(false);
    const generateCall = fetchMock.mock.calls.find(([url, init]) => init?.method === 'POST' && String(url).endsWith('/api/wechat-drafts/generate'));
    expect(JSON.parse(String(generateCall?.[1]?.body))).toEqual({ account: 'wx-account', user: 'alice', agent_id: 'agent-1', sop_id: 'sop-1', guidance: '语气温和', message_limit: 30 });
    await user.clear(draft);
    await user.type(draft, '人工修改后的草稿');
    await user.click(screen.getByRole('button', { name: '复制草稿' }));
    expect(clipboard.writeText).toHaveBeenCalledWith('人工修改后的草稿');
    expectNoSendRequests(fetchMock);
  });

  it('disables generation while a draft is being generated', async () => {
    const user = userEvent.setup();
    const pending = deferred<Response>();
    stubFetch(defaultHandler({ generate: () => pending.promise }));
    renderPage();
    await selectConversation(user);
    await selectEmployee(user);
    const generate = screen.getByRole('button', { name: '生成草稿' });
    await user.click(generate);
    expect((generate as HTMLButtonElement).disabled).toBe(true);
    expect(screen.getByText('正在生成预览…')).toBeTruthy();
    await act(async () => pending.resolve(jsonResponse({ draft: '完成', session_id: 'draft-session', agent_id: 'agent-1', account: 'wx-account', user: 'alice', source_message_ids: [], read_only: true })));
    await waitFor(() => expect((generate as HTMLButtonElement).disabled).toBe(false));
  });

  it('discards stale messages and errors when switching conversations quickly', async () => {
    const user = userEvent.setup();
    const alice = deferred<Response>();
    stubFetch(defaultHandler({ messages: (url) => url.searchParams.get('user') === 'alice' ? alice.promise : undefined }));
    renderPage();
    await user.click(await screen.findByRole('button', { name: /Alice/ }));
    await waitFor(() => expect(vi.mocked(fetch).mock.calls.some(([url]) => String(url).includes('user=alice'))).toBe(true));
    await selectConversation(user, 'Bob');
    await act(async () => alice.reject(new Error('Alice 的陈旧错误')));
    expect(screen.getByText('bob 的消息')).toBeTruthy();
    expect(screen.queryByText('alice 的消息')).toBeNull();
    expect(notify.error).not.toHaveBeenCalled();
  });

  it('discards stale SOP responses and generated drafts when switching employees', async () => {
    const user = userEvent.setup();
    const firstSkills = deferred<Response>();
    const firstDraft = deferred<Response>();
    let draftCount = 0;
    stubFetch(defaultHandler({
      skills: (url) => url.pathname.includes('/agent-1/') ? firstSkills.promise : undefined,
      generate: () => ++draftCount === 1 ? firstDraft.promise : jsonResponse({ draft: '小北的新草稿', session_id: 'draft-2', agent_id: 'agent-2', account: 'wx-account', user: 'alice', source_message_ids: [], read_only: true }),
    }));
    renderPage();
    await selectConversation(user);
    const employee = await screen.findByLabelText('数字员工');
    await user.selectOptions(employee, 'agent-1');
    await waitFor(() => expect(vi.mocked(fetch).mock.calls.some(([url]) => String(url).includes('/agent-1/skills'))).toBe(true));
    await user.selectOptions(employee, 'agent-2');
    await screen.findByRole('option', { name: '售后回复 SOP' });
    await act(async () => firstSkills.resolve(jsonResponse([skill('stale-sop', '陈旧 SOP', 'published')])));
    expect(screen.queryByRole('option', { name: '陈旧 SOP' })).toBeNull();

    await user.selectOptions(employee, 'agent-1');
    await user.click(screen.getByRole('button', { name: '生成草稿' }));
    await user.selectOptions(employee, 'agent-2');
    await user.click(screen.getByRole('button', { name: '生成草稿' }));
    await waitFor(() => expect((screen.getByLabelText('草稿内容') as HTMLTextAreaElement).value).toBe('小北的新草稿'));
    await act(async () => firstDraft.resolve(jsonResponse({ draft: '小艾的陈旧草稿', session_id: 'draft-1', agent_id: 'agent-1', account: 'wx-account', user: 'alice', source_message_ids: [], read_only: true })));
    expect((screen.getByLabelText('草稿内容') as HTMLTextAreaElement).value).toBe('小北的新草稿');
    expect(screen.queryByDisplayValue('小艾的陈旧草稿')).toBeNull();
  });

  it('retries failed message and SOP reads without changing the selection', async () => {
    const user = userEvent.setup();
    let messageAttempts = 0;
    let skillAttempts = 0;
    const fetchMock = stubFetch(defaultHandler({
      messages: (url) => {
        if (url.searchParams.get('user') !== 'alice') return undefined;
        messageAttempts += 1;
        return messageAttempts === 1 ? jsonResponse({ detail: '消息暂时不可用' }, 503) : undefined;
      },
      skills: (url) => {
        if (!url.pathname.includes('/agent-1/')) return undefined;
        skillAttempts += 1;
        return skillAttempts === 1 ? jsonResponse({ detail: 'SOP 暂时不可用' }, 503) : undefined;
      },
    }));
    renderPage();
    await user.click(await screen.findByRole('button', { name: /Alice/ }));
    const messageError = await screen.findByText('消息暂时不可用');
    await user.click(within(messageError.closest('[role="alert"]') as HTMLElement).getByRole('button', { name: '重试' }));
    await screen.findByText('alice 的消息');

    await user.selectOptions(await screen.findByLabelText('数字员工'), 'agent-1');
    const skillError = await screen.findByText('SOP 暂时不可用');
    await user.click(within(skillError.closest('[role="alert"]') as HTMLElement).getByRole('button', { name: '重试' }));
    await screen.findByRole('option', { name: '售后回复 SOP' });
    expect(messageAttempts).toBe(2);
    expect(skillAttempts).toBe(2);
    expectNoSendRequests(fetchMock);
  });

  it('reports load and generation errors and gives actionable configuration guidance', async () => {
    const user = userEvent.setup();
    stubFetch(defaultHandler({
      sessions: () => jsonResponse({ detail: 'WECHATVIBE_EXECUTABLE_NOT_FOUND' }, 503),
    }));
    renderPage();
    expect(await screen.findByText(/微信草稿服务暂不可用/)).toBeTruthy();
    expect(screen.getByText(/检查 WECHATVIBE_\* 配置/)).toBeTruthy();
    expect(notify.error).toHaveBeenCalled();
    cleanup();

    vi.clearAllMocks();
    stubFetch(defaultHandler({
      messages: (url) => url.searchParams.get('user') === 'alice' ? jsonResponse({ detail: '消息读取失败' }, 500) : undefined,
      generate: () => jsonResponse({ detail: '未配置 WECHATVIBE_API_KEY，请检查 WECHATVIBE_* 配置' }, 503),
    }));
    renderPage();
    await user.click(await screen.findByRole('button', { name: /Alice/ }));
    await waitFor(() => expect(notify.error).toHaveBeenCalledWith('消息读取失败'));
    await selectConversation(user, 'Bob');
    await selectEmployee(user);
    await user.click(screen.getByRole('button', { name: '生成草稿' }));
    await waitFor(() => expect(notify.error).toHaveBeenCalledWith(expect.stringContaining('WECHATVIBE_API_KEY')));
    expect(screen.getAllByText(/检查 WECHATVIBE_\* 配置/).length).toBeGreaterThan(0);
    expectNoSendRequests(vi.mocked(fetch));
  });
});
