import { api } from './client';

export type WechatDraftSession = {
  username: string;
  name: string;
  preview: string;
  time: number | string | null;
  unreadCount: number;
  lastSender: string;
  isGroup: boolean;
  isOfficial: boolean;
  pinned?: boolean | null;
};

export type WechatDraftAttachment = {
  id?: string;
  name?: string;
  filename?: string;
  kind?: string;
  type?: string;
  url?: string;
  mime_type?: string;
  size?: number;
  [key: string]: unknown;
};

export type WechatDraftMessage = {
  id: string;
  side: 'self' | 'other';
  text: string;
  kind: string;
  time: number | string | null;
  type: string;
  senderId: string;
  senderName: string;
  attaches?: WechatDraftAttachment[];
};

export type WechatDraftSessionsResponse = {
  account: string;
  self?: unknown;
  sessions: WechatDraftSession[];
  messagesReady: boolean;
};

export type WechatDraftMessagesResponse = {
  account: string;
  user: string;
  messages: WechatDraftMessage[];
  total?: number;
  hasMoreBefore?: boolean;
};

export type GenerateWechatDraftParams = {
  account: string;
  user: string;
  agent_id: string;
  sop_id?: string;
  guidance?: string;
  message_limit?: number;
};

export type WechatDraftGenerateResponse = {
  draft: string;
  session_id: string;
  agent_id: string;
  account: string;
  user: string;
  source_message_ids: string[];
  read_only: true;
};

const MESSAGE_LIMIT = 30;

export function getWechatDraftSessions(signal?: AbortSignal) {
  return api.get<WechatDraftSessionsResponse>('/api/wechat-drafts/sessions', { signal });
}

export function getWechatDraftMessages(user: string, signal?: AbortSignal, limit = MESSAGE_LIMIT) {
  return api.get<WechatDraftMessagesResponse>(
    `/api/wechat-drafts/messages?user=${encodeURIComponent(user)}&limit=${limit}`,
    { signal },
  );
}

export function generateWechatDraft(params: GenerateWechatDraftParams, signal?: AbortSignal) {
  return api.postWithSignal<WechatDraftGenerateResponse>('/api/wechat-drafts/generate', params, signal);
}
