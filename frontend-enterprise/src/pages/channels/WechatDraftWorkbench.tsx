import { useEffect, useMemo, useRef, useState } from 'react';
import { Copy, MessageCircle, Pin, RefreshCw, ShieldCheck, Sparkles } from 'lucide-react';

import AppHeader from '@/components/AppHeader';
import { notify } from '@/components/ui/app-toast';
import { cn } from '@/lib/utils';
import { copyTextToClipboard } from '@/lib/clipboard';
import { formatDateTime } from '@/lib/enterprise-ui';
import { loadEmployeeDirectory } from '@/api/employee-directory';
import {
  generateWechatDraft,
  getWechatDraftMessages,
  getWechatDraftSessions,
  type WechatDraftMessage,
  type WechatDraftSession,
} from '@/api/wechat-drafts';
import { ApiError, api, TENANT_ID } from '@/api/client';
import type { EnterpriseAuthUser } from '@/auth';
import type { AgentProfileRead, SkillRead } from '@/types';

const AUTO_SOP = '__auto__';
const MESSAGE_LIMIT = 30;
const FIELD_CLASS =
  'h-[36px] w-full rounded-[10px] border border-[var(--border)] bg-[var(--surface)] px-[12px] text-[13px] text-[var(--foreground)] outline-none focus:border-[var(--foreground)] disabled:cursor-not-allowed disabled:opacity-50';
const PANEL_CLASS =
  'flex min-h-0 min-w-0 flex-col overflow-hidden rounded-[14px] border border-[var(--border)] bg-[var(--surface)]';
const PRIMARY_BUTTON_CLASS =
  'h-[36px] rounded-[10px] bg-[var(--foreground)] px-[16px] text-[13px] font-medium text-[var(--surface)] transition-opacity hover:opacity-80 disabled:cursor-not-allowed disabled:opacity-40';
const OUTLINE_BUTTON_CLASS =
  'inline-flex h-[32px] shrink-0 items-center justify-center gap-[6px] rounded-[10px] border border-[var(--border)] bg-[var(--surface)] px-[12px] text-[12px] text-[var(--foreground)] transition-opacity hover:opacity-70 disabled:opacity-40';

function errorText(error: unknown, fallback: string): string {
  const message = error instanceof Error && error.message ? error.message : fallback;
  const code = error instanceof ApiError ? error.code : undefined;
  return code && /WECHATVIBE/i.test(code) ? `${message}（${code}）` : message;
}

function isAbort(error: unknown): boolean {
  return error instanceof DOMException && error.name === 'AbortError';
}

function formatWechatTime(value?: number | string | null): string {
  if (typeof value === 'number') {
    return formatDateTime(new Date(value < 10_000_000_000 ? value * 1000 : value).toISOString());
  }
  return formatDateTime(value || undefined);
}

function ErrorNotice({ message, onRetry }: { message: string; onRetry: () => void }) {
  return (
    <div role="alert" className="m-[16px] flex flex-col items-start gap-[10px] rounded-[10px] border border-[var(--border)] bg-[var(--surface-muted)] p-[14px] text-[13px] text-[var(--foreground)]">
      <span className="wrap-break-word">{message}</span>
      <button type="button" className={OUTLINE_BUTTON_CLASS} onClick={onRetry}>
        <RefreshCw className="size-[14px]" aria-hidden="true" />
        重试
      </button>
    </div>
  );
}

function EmptyState({ children }: { children: string }) {
  return <div className="flex flex-1 items-center justify-center p-[24px] text-center text-[13px] leading-[1.7] text-[var(--muted-foreground)]">{children}</div>;
}

export default function WechatDraftWorkbench({
  currentUser,
  onLogout,
}: {
  currentUser?: EnterpriseAuthUser;
  onLogout?: () => void;
} = {}) {
  const [account, setAccount] = useState('');
  const [sessions, setSessions] = useState<WechatDraftSession[]>([]);
  const [messagesReady, setMessagesReady] = useState(false);
  const [sessionsLoading, setSessionsLoading] = useState(true);
  const [sessionsError, setSessionsError] = useState('');
  const [selectedUsername, setSelectedUsername] = useState('');
  const [messages, setMessages] = useState<WechatDraftMessage[]>([]);
  const [messagesLoading, setMessagesLoading] = useState(false);
  const [messagesLoaded, setMessagesLoaded] = useState(false);
  const [messagesError, setMessagesError] = useState('');
  const [employees, setEmployees] = useState<AgentProfileRead[]>([]);
  const [employeesLoading, setEmployeesLoading] = useState(true);
  const [employeesError, setEmployeesError] = useState('');
  const [agentId, setAgentId] = useState('');
  const [skills, setSkills] = useState<SkillRead[]>([]);
  const [skillsLoading, setSkillsLoading] = useState(false);
  const [skillsError, setSkillsError] = useState('');
  const [sopId, setSopId] = useState(AUTO_SOP);
  const [guidance, setGuidance] = useState('');
  const [draft, setDraft] = useState('');
  const [generating, setGenerating] = useState(false);
  const [generateError, setGenerateError] = useState('');

  const mounted = useRef(true);
  const sessionRequest = useRef(0);
  const messageRequest = useRef(0);
  const employeeRequest = useRef(0);
  const skillsRequest = useRef(0);
  const draftRequest = useRef(0);
  const messageController = useRef<AbortController | null>(null);
  const skillsController = useRef<AbortController | null>(null);
  const draftController = useRef<AbortController | null>(null);

  useEffect(() => {
    mounted.current = true;
    void loadSessions();
    void loadEmployees();
    return () => {
      mounted.current = false;
      sessionRequest.current += 1;
      messageRequest.current += 1;
      employeeRequest.current += 1;
      skillsRequest.current += 1;
      draftRequest.current += 1;
      messageController.current?.abort();
      skillsController.current?.abort();
      draftController.current?.abort();
    };
    // Initial reads only; subsequent changes are handled by explicit selection handlers.
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, []);

  const visibleSessions = useMemo(
    () => sessions.filter((item) => !item.isGroup && !item.isOfficial),
    [sessions],
  );
  const unsupportedCount = sessions.length - visibleSessions.length;
  const selectedSession = visibleSessions.find((item) => item.username === selectedUsername);
  const publishedSkills = useMemo(
    () => skills.filter((item) => item.status === 'published'),
    [skills],
  );
  const canGenerate = Boolean(
    account && selectedSession && agentId && messagesReady && messagesLoaded
      && !messagesLoading && !messagesError && !generating,
  );
  const hasConfigurationError = [sessionsError, messagesError, skillsError, generateError]
    .some((message) => /WECHATVIBE/i.test(message));

  function clearDraft() {
    draftRequest.current += 1;
    draftController.current?.abort();
    setGenerating(false);
    setDraft('');
    setGenerateError('');
  }

  async function loadSessions() {
    const request = ++sessionRequest.current;
    setSessionsLoading(true);
    setSessionsError('');
    try {
      const result = await getWechatDraftSessions();
      if (!mounted.current || request !== sessionRequest.current) return;
      setAccount(result.account);
      setSessions(result.sessions);
      setMessagesReady(result.messagesReady);
      if (result.account !== account) {
        messageRequest.current += 1;
        messageController.current?.abort();
        clearDraft();
        setSelectedUsername('');
        setMessages([]);
        setMessagesLoaded(false);
        setMessagesLoading(false);
        setMessagesError('');
      }
    } catch (error) {
      if (!mounted.current || request !== sessionRequest.current || isAbort(error)) return;
      const message = errorText(error, '加载微信会话失败');
      setSessionsError(`微信草稿服务暂不可用：${message}`);
      notify.error(message);
    } finally {
      if (mounted.current && request === sessionRequest.current) setSessionsLoading(false);
    }
  }

  async function loadEmployees() {
    const request = ++employeeRequest.current;
    setEmployeesLoading(true);
    setEmployeesError('');
    try {
      const rows = await loadEmployeeDirectory();
      if (!mounted.current || request !== employeeRequest.current) return;
      setEmployees(rows.filter((item) => !item.is_overall && item.status !== 'archived'));
    } catch (error) {
      if (!mounted.current || request !== employeeRequest.current || isAbort(error)) return;
      const message = errorText(error, '加载数字员工失败');
      setEmployeesError(message);
      notify.error(message);
    } finally {
      if (mounted.current && request === employeeRequest.current) setEmployeesLoading(false);
    }
  }

  function selectSession(username: string, force = false) {
    if (username === selectedUsername && !force) return;
    const request = ++messageRequest.current;
    messageController.current?.abort();
    const controller = new AbortController();
    messageController.current = controller;
    clearDraft();
    setSelectedUsername(username);
    setMessages([]);
    setMessagesLoaded(false);
    setMessagesLoading(true);
    setMessagesError('');
    void getWechatDraftMessages(username, controller.signal, MESSAGE_LIMIT)
      .then((result) => {
        if (!mounted.current || request !== messageRequest.current || controller.signal.aborted) return;
        setMessages(result.messages);
        setMessagesLoaded(true);
      })
      .catch((error) => {
        if (!mounted.current || request !== messageRequest.current || controller.signal.aborted || isAbort(error)) return;
        const message = errorText(error, '加载会话消息失败');
        setMessagesError(message);
        notify.error(message);
      })
      .finally(() => {
        if (mounted.current && request === messageRequest.current && !controller.signal.aborted) {
          setMessagesLoading(false);
        }
      });
  }

  function retryMessages() {
    if (selectedUsername) selectSession(selectedUsername, true);
  }

  function selectEmployee(nextAgentId: string, force = false) {
    if (nextAgentId === agentId && !force) return;
    const request = ++skillsRequest.current;
    skillsController.current?.abort();
    const controller = new AbortController();
    skillsController.current = controller;
    clearDraft();
    setAgentId(nextAgentId);
    setSkills([]);
    setSkillsError('');
    setSopId(AUTO_SOP);
    if (!nextAgentId) {
      setSkillsLoading(false);
      return;
    }
    setSkillsLoading(true);
    void api.get<SkillRead[]>(
      `/api/enterprise/agents/${encodeURIComponent(nextAgentId)}/skills?tenant_id=${encodeURIComponent(TENANT_ID)}`,
      { signal: controller.signal },
    )
      .then((rows) => {
        if (!mounted.current || request !== skillsRequest.current || controller.signal.aborted) return;
        setSkills(rows);
      })
      .catch((error) => {
        if (!mounted.current || request !== skillsRequest.current || controller.signal.aborted || isAbort(error)) return;
        const message = errorText(error, '加载 SOP 失败');
        setSkillsError(message);
        notify.error(message);
      })
      .finally(() => {
        if (mounted.current && request === skillsRequest.current && !controller.signal.aborted) {
          setSkillsLoading(false);
        }
      });
  }

  function retrySkills() {
    if (agentId) selectEmployee(agentId, true);
  }

  async function handleGenerate() {
    if (!canGenerate || !selectedSession || !agentId) return;
    const request = ++draftRequest.current;
    draftController.current?.abort();
    const controller = new AbortController();
    draftController.current = controller;
    const scope = `${account}\u0000${selectedSession.username}\u0000${agentId}`;
    setGenerating(true);
    setGenerateError('');
    setDraft('');
    try {
      const result = await generateWechatDraft({
        account,
        user: selectedSession.username,
        agent_id: agentId,
        ...(sopId !== AUTO_SOP ? { sop_id: sopId } : {}),
        ...(guidance.trim() ? { guidance: guidance.trim() } : {}),
        message_limit: MESSAGE_LIMIT,
      }, controller.signal);
      if (!mounted.current || request !== draftRequest.current || controller.signal.aborted) return;
      if (`${result.account}\u0000${result.user}\u0000${result.agent_id}` !== scope) return;
      if (!result.read_only) throw new Error('草稿接口未返回只读预览');
      setDraft(result.draft);
    } catch (error) {
      if (!mounted.current || request !== draftRequest.current || controller.signal.aborted || isAbort(error)) return;
      const message = errorText(error, '生成草稿失败');
      setGenerateError(message);
      notify.error(message);
    } finally {
      if (mounted.current && request === draftRequest.current && !controller.signal.aborted) {
        setGenerating(false);
      }
    }
  }

  async function copyDraft() {
    if (!draft.trim()) return;
    try {
      await copyTextToClipboard(draft);
      notify.success('草稿已复制');
    } catch {
      notify.error('复制失败，请手动选择草稿内容复制');
    }
  }

  return (
    <div className="flex h-full min-h-0 flex-1 flex-col gap-[20px] p-[24px] max-[900px]:h-auto max-[900px]:min-h-full max-[900px]:p-[16px]">
      <AppHeader
        title="微信草稿"
        description="读取微信会话上下文，由数字员工生成可编辑的回复预览"
        userName={currentUser?.username}
        onLogout={onLogout}
      />
      <div className="flex shrink-0 items-start gap-[10px] rounded-[12px] border border-[var(--border)] bg-[var(--surface-muted)] px-[16px] py-[12px] text-[13px] leading-[1.6] text-[var(--foreground)]" role="note">
        <ShieldCheck className="mt-[2px] size-[16px] shrink-0" aria-hidden="true" />
        <div className="flex flex-wrap items-center gap-x-[12px] gap-y-[2px]">
          <strong>仅生成预览，不会发送</strong>
          <span className="text-[var(--muted-foreground)]">消息流只读，草稿需人工确认后自行使用。</span>
          {account && <span className="text-[var(--muted-foreground)]">当前账号：{account}</span>}
        </div>
      </div>
      {hasConfigurationError && (
        <div role="alert" className="shrink-0 rounded-[10px] border border-[var(--border)] bg-[var(--surface-muted)] px-[14px] py-[10px] text-[12px] leading-[1.6] text-[var(--foreground)]">
          微信副驾可能尚未配置。请检查 WECHATVIBE_* 配置；此问题不会阻塞其他页面。
        </div>
      )}

      <div className="grid min-h-0 flex-1 grid-cols-[280px_minmax(0,1fr)_360px] items-stretch gap-[16px] max-[1200px]:grid-cols-[240px_minmax(0,1fr)_320px] max-[900px]:grid-cols-1">
        <aside className={cn(PANEL_CLASS, 'min-h-0 max-[900px]:min-h-[360px]')} aria-label="会话列表">
          <div className="flex shrink-0 items-center justify-between border-b border-[var(--border)] px-[16px] py-[14px]">
            <h2 className="text-[14px] font-medium text-[var(--foreground)]">会话</h2>
            <button type="button" aria-label="刷新会话" title="刷新会话" className="text-[var(--muted-foreground)] transition-opacity hover:opacity-60" onClick={() => void loadSessions()} disabled={sessionsLoading}>
              <RefreshCw className={cn('size-[15px]', sessionsLoading && 'animate-spin')} />
            </button>
          </div>
          <p className="shrink-0 border-b border-[var(--border)] px-[16px] py-[10px] text-[11px] leading-[1.6] text-[var(--muted-foreground)]">
            默认仅显示个人会话
          </p>
          {unsupportedCount > 0 && (
            <p className="shrink-0 border-b border-[var(--border)] px-[16px] py-[10px] text-[11px] text-[var(--muted-foreground)]">
              群聊暂不支持，公众号会话已隐藏
            </p>
          )}
          {sessionsError ? <ErrorNotice message={sessionsError} onRetry={() => void loadSessions()} /> : sessionsLoading ? (
            <EmptyState>正在加载会话…</EmptyState>
          ) : visibleSessions.length === 0 ? (
            <EmptyState>暂无可用个人会话</EmptyState>
          ) : (
            <div className="min-h-0 flex-1 overflow-y-auto p-[8px]">
              {visibleSessions.map((session) => (
                <button
                  key={session.username}
                  type="button"
                  aria-pressed={selectedUsername === session.username}
                  onClick={() => selectSession(session.username)}
                  className={cn(
                    'flex w-full flex-col gap-[6px] rounded-[10px] px-[12px] py-[12px] text-left transition-colors hover:bg-[var(--surface-muted)]',
                    selectedUsername === session.username && 'bg-[var(--surface-muted)]',
                  )}
                >
                  <span className="flex w-full items-center gap-[6px]">
                    <span className="min-w-0 flex-1 truncate text-[13px] font-medium text-[var(--foreground)]">{session.name || session.username}</span>
                    {session.pinned && <Pin className="size-[12px] shrink-0 text-[var(--muted-foreground)]" aria-label="置顶" />}
                    {session.unreadCount > 0 && <span className="rounded-full bg-[var(--foreground)] px-[6px] text-[10px] leading-[18px] text-[var(--surface)]">{session.unreadCount}</span>}
                  </span>
                  <span className="w-full truncate text-[12px] text-[var(--muted-foreground)]">
                    {session.lastSender ? `${session.lastSender}：` : ''}{session.preview || '暂无消息'}
                  </span>
                  <span className="text-[10px] text-[var(--muted-foreground)]">{formatWechatTime(session.time)}</span>
                </button>
              ))}
            </div>
          )}
        </aside>

        <section className={cn(PANEL_CLASS, 'min-h-0 max-[900px]:min-h-[480px]')} aria-label="只读消息流">
          <div className="flex min-h-[61px] shrink-0 items-center gap-[8px] border-b border-[var(--border)] px-[16px] py-[12px]">
            <MessageCircle className="size-[16px] shrink-0 text-[var(--muted-foreground)]" aria-hidden="true" />
            <div className="min-w-0 flex-1">
              <h2 className="truncate text-[14px] font-medium text-[var(--foreground)]">{selectedSession?.name || '只读消息流'}</h2>
              {selectedSession && <p className="truncate text-[11px] text-[var(--muted-foreground)]">@{selectedSession.username}</p>}
            </div>
            <span className="rounded-full border border-[var(--border)] px-[8px] py-[3px] text-[10px] text-[var(--muted-foreground)]">只读</span>
          </div>
          {!messagesReady && !sessionsLoading && !sessionsError && <EmptyState>微信消息尚未就绪，请稍后刷新会话。</EmptyState>}
          {messagesReady && !selectedSession && <EmptyState>选择左侧会话，查看消息上下文并生成草稿。</EmptyState>}
          {messagesReady && selectedSession && messagesError && <ErrorNotice message={messagesError} onRetry={retryMessages} />}
          {messagesReady && selectedSession && messagesLoading && <EmptyState>正在加载消息…</EmptyState>}
          {messagesReady && selectedSession && messagesLoaded && !messagesLoading && !messagesError && (
            messages.length === 0 ? <EmptyState>该会话暂无消息</EmptyState> : (
              <div className="flex min-h-0 flex-1 flex-col gap-[16px] overflow-y-auto p-[16px]" aria-live="polite">
                {messages.map((message) => (
                  <article key={message.id} className={cn('flex flex-col gap-[5px]', message.side === 'self' ? 'items-end' : 'items-start')}>
                    <span className="text-[10px] text-[var(--muted-foreground)]">
                      {message.senderName || (message.side === 'self' ? '我' : message.senderId)} · {formatWechatTime(message.time)}
                    </span>
                    <div className={cn(
                      'max-w-[85%] whitespace-pre-wrap wrap-break-word rounded-[12px] border border-[var(--border)] px-[12px] py-[9px] text-[13px] leading-[1.7] text-[var(--foreground)]',
                      message.side === 'self' ? 'bg-[var(--surface-muted)]' : 'bg-[var(--surface)]',
                    )}>
                      {message.text || (message.kind !== 'text' ? `[${message.kind || message.type || '非文本消息'}]` : '')}
                      {Boolean(message.attaches?.length) && (
                        <span className="mt-[6px] block text-[11px] text-[var(--muted-foreground)]">{message.attaches!.length} 个附件（仅预览）</span>
                      )}
                    </div>
                  </article>
                ))}
              </div>
            )
          )}
        </section>

        <aside className={cn(PANEL_CLASS, 'min-h-0 overflow-y-auto max-[900px]:min-h-[480px]')} aria-label="草稿生成面板">
          <div className="shrink-0 border-b border-[var(--border)] px-[16px] py-[14px]">
            <h2 className="text-[14px] font-medium text-[var(--foreground)]">生成回复草稿</h2>
            <p className="mt-[4px] text-[11px] leading-[1.6] text-[var(--muted-foreground)]">基于最近 {MESSAGE_LIMIT} 条消息，结果可继续编辑。</p>
          </div>
          <div className="flex flex-col gap-[16px] p-[16px]">
            <label className="flex flex-col gap-[7px] text-[12px] text-[var(--foreground)]">
              数字员工
              <select className={FIELD_CLASS} value={agentId} disabled={employeesLoading} onChange={(event) => selectEmployee(event.target.value)}>
                <option value="">请选择数字员工</option>
                {employees.map((employee) => <option key={employee.id} value={employee.id}>{employee.name}</option>)}
              </select>
            </label>
            {employeesLoading && <span className="-mt-[10px] text-[11px] text-[var(--muted-foreground)]">正在加载员工…</span>}
            {employeesError && <ErrorNotice message={employeesError} onRetry={() => void loadEmployees()} />}
            {!employeesLoading && !employeesError && employees.length === 0 && <span className="-mt-[10px] text-[11px] text-[var(--muted-foreground)]">暂无可用员工</span>}

            <label className="flex flex-col gap-[7px] text-[12px] text-[var(--foreground)]">
              SOP
              <select className={FIELD_CLASS} value={sopId} disabled={!agentId || skillsLoading} onChange={(event) => setSopId(event.target.value)}>
                <option value={AUTO_SOP}>自动判断</option>
                {publishedSkills.map((item) => <option key={item.skill_id} value={item.skill_id}>{item.name}</option>)}
              </select>
              {skillsLoading && <span className="text-[11px] text-[var(--muted-foreground)]">正在加载已发布 SOP…</span>}
              {agentId && !skillsLoading && !skillsError && publishedSkills.length === 0 && <span className="text-[11px] text-[var(--muted-foreground)]">暂无已发布 SOP，将自动判断</span>}
            </label>
            {skillsError && <ErrorNotice message={skillsError} onRetry={retrySkills} />}

            <label className="flex flex-col gap-[7px] text-[12px] text-[var(--foreground)]">
              补充要求
              <textarea
                className="min-h-[92px] resize-y rounded-[10px] border border-[var(--border)] bg-[var(--surface)] px-[12px] py-[9px] text-[13px] leading-[1.6] text-[var(--foreground)] outline-none placeholder:text-[var(--muted-foreground)] focus:border-[var(--foreground)]"
                value={guidance}
                maxLength={2000}
                onChange={(event) => setGuidance(event.target.value)}
                placeholder="例如：语气温和，先确认问题，再给出处理步骤"
              />
            </label>

            <button type="button" className={PRIMARY_BUTTON_CLASS} disabled={!canGenerate} onClick={() => void handleGenerate()}>
              <Sparkles className="size-[14px]" aria-hidden="true" />
              {generating ? '正在生成预览…' : '生成草稿'}
            </button>
            {!selectedSession && <p className="-mt-[8px] text-[11px] leading-[1.6] text-[var(--muted-foreground)]">请先选择会话。</p>}
            {selectedSession && !messagesReady && <p className="-mt-[8px] text-[11px] leading-[1.6] text-[var(--muted-foreground)]">消息就绪后可生成。</p>}
            {generateError && <ErrorNotice message={generateError} onRetry={() => void handleGenerate()} />}

            <div className="flex flex-col gap-[8px] border-t border-[var(--border)] pt-[16px]">
              <div className="flex items-center justify-between gap-[8px]">
                <label htmlFor="wechat-draft-content" className="text-[12px] font-medium text-[var(--foreground)]">草稿内容</label>
                <button type="button" className={OUTLINE_BUTTON_CLASS} disabled={!draft.trim()} onClick={() => void copyDraft()}>
                  <Copy className="size-[13px]" aria-hidden="true" />
                  复制草稿
                </button>
              </div>
              <textarea
                id="wechat-draft-content"
                className="min-h-[220px] resize-y rounded-[10px] border border-[var(--border)] bg-[var(--surface)] px-[12px] py-[10px] text-[13px] leading-[1.8] text-[var(--foreground)] outline-none placeholder:text-[var(--muted-foreground)] focus:border-[var(--foreground)]"
                value={draft}
                disabled={generating}
                onChange={(event) => setDraft(event.target.value)}
                placeholder="生成的回复预览将显示在这里，可自由编辑。"
              />
              <p className="text-[11px] leading-[1.6] text-[var(--muted-foreground)]">仅供预览和复制，系统不会自动发送。</p>
            </div>
          </div>
        </aside>
      </div>
    </div>
  );
}
