import { useMemo, useState } from 'react';
import {
  Badge,
  DropdownMenu,
  DropdownMenuContent,
  DropdownMenuItem,
  DropdownMenuLabel,
  DropdownMenuTrigger,
} from '@/components/ui';
import {
  Sidebar,
  SidebarContent,
  SidebarFooter,
  SidebarHeader,
  SidebarMenu,
  SidebarMenuButton,
  SidebarMenuItem,
  useSidebar,
} from '@/components/ui/sidebar';
import { Tooltip, TooltipContent, TooltipTrigger } from '@/components/ui/tooltip';
import type { ComponentType, SVGProps } from 'react';
import { cn } from '@/lib/utils';
import { FRAMEWORK_MANAGEMENT_INCLUDED } from '@/lib/productFeatures';
import { teamIdFromScope, toTeamScope } from '@/lib/agent-scope-storage';
import { groupSessionsByEmployee, type SessionGroup } from '@/lib/sessionGroups';
import EmployeeAvatar from './EmployeeAvatar';
import BrandLogo from './BrandLogo';
import StaffdeckIcon from './StaffdeckIcon';
import { employeeDisplayName, employeeDisplayNameWithCreator, employeeProfile, staffdeckDisplayText } from '../employee';
import { EnterpriseRoute } from '../enums/routes';
import type { AgentProfileRead, ChatSession, TeamRead } from '../types';
import IconPlatform from '../assets/icons/nav-platform.svg?react';
import IconCourt from '../assets/icons/nav-court.svg?react';
import IconAgents from '../assets/icons/nav-agents.svg?react';
import IconTeams from '../assets/icons/nav-teams.svg?react';
import IconFile from '../assets/icons/profile-file.svg?react';
import IconAlarm from '../assets/icons/profile-alarm.svg?react';
import IconHistory from '../assets/icons/profile-history.svg?react';
import IconCalendar from '../assets/icons/profile-calendar.svg?react';
import IconFolder from '../assets/icons/cap-folder.svg?react';
import IconMagicWand from '../assets/icons/cap-magicwand.svg?react';
import IconClipboard from '../assets/icons/cap-clipboard.svg?react';
import IconBriefcase from '../assets/icons/cap-briefcase.svg?react';
import IconChat from '../assets/icons/action-chat.svg?react';
import { useNavigate } from 'react-router-dom';

import IconToggle from '../assets/icons/action-toggle.svg?react';
import IconHeaderCollapse from '../assets/icons/header-collapse.svg?react';
import IconAccounts from '../assets/icons/sys-accounts.svg?react';
import IconModels from '../assets/icons/sys-models.svg?react';
import IconSettings from '../assets/icons/action-toggle.svg?react';
import IconAdmin from '../assets/icons/nav-agents.svg?react';
import IconChevronDown from '../assets/icons/chevron-down.svg?react';
import IconAdd from '../assets/icons/add.svg?react';
import IconSort from '../assets/icons/sort.svg?react';
import IconGlobe from '../assets/icons/globe.svg?react';
import IconViewMasonry from '../assets/icons/view-masonry.svg?react';
import IconChatBubble from '../assets/icons/chat.svg?react';
import IconEdit from '../assets/icons/edit.svg?react';
import IconTrash from '../assets/icons/trash.svg?react';

type IconComponent = ComponentType<SVGProps<SVGSVGElement>>;

type NavItem = {
  route: EnterpriseRoute;
  label: string;
  Icon: IconComponent;
};

const PRIMARY_NAV: NavItem[] = [
  { route: EnterpriseRoute.Court, label: '政事堂', Icon: IconCourt },
  { route: EnterpriseRoute.Platform, label: '开放广场平台', Icon: IconPlatform },
  { route: EnterpriseRoute.Agents, label: '我的数字员工', Icon: IconAgents },
  { route: EnterpriseRoute.Teams, label: '我的团队', Icon: IconTeams },
  { route: EnterpriseRoute.Channels, label: '渠道接入', Icon: IconGlobe },
  { route: EnterpriseRoute.WechatDrafts, label: '微信草稿', Icon: IconChatBubble },
];

const PROFILE_NAV: NavItem[] = [
  { route: EnterpriseRoute.Dashboard, label: '员工档案', Icon: IconFile },
  { route: EnterpriseRoute.ScheduledTasks, label: '定时任务', Icon: IconAlarm },
  { route: EnterpriseRoute.Memories, label: '记忆', Icon: IconHistory },
  { route: EnterpriseRoute.Feedback, label: '对话日志', Icon: IconCalendar },
  { route: EnterpriseRoute.Handbook, label: '使用手册', Icon: IconFile },
];

const CAPABILITY_NAV: NavItem[] = [
  { route: EnterpriseRoute.Knowledge, label: '知识库', Icon: IconFolder },
  { route: EnterpriseRoute.GeneralSkills, label: '技能', Icon: IconMagicWand },
  { route: EnterpriseRoute.Skills, label: 'SOP', Icon: IconClipboard },
  { route: EnterpriseRoute.Tools, label: '工具', Icon: IconBriefcase },
];

const SYSTEM_NAV: NavItem[] = [
  { route: EnterpriseRoute.Accounts, label: '账号管理', Icon: IconAccounts },
  { route: EnterpriseRoute.Models, label: '模型配置', Icon: IconModels },
  { route: EnterpriseRoute.RuntimeSettings, label: '运行设置', Icon: IconSettings },
  { route: EnterpriseRoute.Admin, label: '管理后台', Icon: IconAdmin },
];

function primaryNavItems(isAdmin: boolean): NavItem[] {
  const system = SYSTEM_NAV.filter((item) => FRAMEWORK_MANAGEMENT_INCLUDED || item.route !== EnterpriseRoute.Admin);
  return isAdmin ? [...PRIMARY_NAV, ...system] : PRIMARY_NAV;
}

export type AppSidebarManagementProps = {
  variant?: 'management';
  selected: string;
  onNavigate: (route: string) => void;
  isAdmin: boolean;
  sidebarAgent?: AgentProfileRead;
  scopeAgents: AgentProfileRead[];
  scopeTeams?: TeamRead[];
  selectedAgentId: string;
  onSelectAgent: (agentId: string) => void;
  onOpenChat: () => void;
  modelSetupAttention?: boolean;
};

export type ChatSessionFilterOption = { value: string; label: string };

export type AppSidebarChatProps = {
  variant: 'chat';
  /** Sessions already filtered for the sidebar list. */
  sessions: ChatSession[];
  /** Whether the initial session list is still loading. */
  sessionsLoading?: boolean;
  /** Full agent roster, used to resolve per-session avatars/roles. */
  agents: AgentProfileRead[];
  /** Team roster, used to mark the team leader (TL) in team session rows. */
  scopeTeams?: TeamRead[];
  activeSessionId?: string;
  sessionFilter: string;
  onSessionFilterChange: (value: string) => void;
  sessionFilterOptions: ChatSessionFilterOption[];
  isSessionUnread: (session: ChatSession) => boolean;
  onOpenSession: (id: string) => void;
  /** Open a fresh 档 for a specific employee without leaving this one. */
  onNewSessionForAgent?: (agentId: string) => void;
  /** Hide older 档 of one employee (archive, never delete). */
  onArchiveHistory?: (agentId: string, agentName: string, count: number) => void;
  onNewConversation?: () => void;
  onOpenGallery: () => void;
  /** Highlights the 数字员工广场 entry as the active menu (chat gallery route). */
  galleryActive?: boolean;
  handoffCount?: number;
  onOpenHandoffs?: () => void;
  onRenameSession: (session: ChatSession) => void;
  onDeleteSession: (session: ChatSession) => void;
  onOpenAdmin: () => void;
};

export type AppSidebarProps = AppSidebarManagementProps | AppSidebarChatProps;

// Shared shell classes so the management + chat sidebars share the same chrome.
const SIDEBAR_SHELL_CLASS =
  'overflow-hidden border-r border-sidebar-border bg-sidebar backdrop-blur-[9.5px] **:data-[slot=sidebar-inner]:bg-sidebar';

function PrimaryNavButton({
  item,
  selected,
  onNavigate,
  attention,
}: {
  item: NavItem;
  selected: string;
  onNavigate: (route: string) => void;
  attention?: boolean;
}) {
  return (
    <SidebarMenuItem>
      <SidebarMenuButton
        data-guide-target={`route-${item.route}`}
        tooltip={item.label}
        isActive={selected === item.route}
        onClick={() => onNavigate(item.route)}
        className={cn(
          'h-[40px] gap-[10px] rounded-[14px] px-[20px] py-[10px] text-[14px] text-sidebar-foreground',
          'hover:bg-sidebar-accent hover:text-sidebar-accent-foreground',
          'data-active:bg-sidebar-accent data-active:text-sidebar-accent-foreground data-active:font-normal',
          attention && selected !== item.route && 'bg-[#fff7e8] text-[#8a4b00] ring-1 ring-[#ffd58a]',
          'group-data-[collapsible=icon]:px-0!',
        )}
      >
        <item.Icon className="size-[16px]!" />
        <span className="text-[14px]">{item.label}</span>
        {attention && (
          <span className="ml-auto size-[6px] rounded-full bg-[#f59e0b] group-data-[collapsible=icon]:hidden" />
        )}
      </SidebarMenuButton>
    </SidebarMenuItem>
  );
}

function CardNavButton({
  item,
  selected,
  onNavigate,
}: {
  item: NavItem;
  selected: string;
  onNavigate: (route: string) => void;
}) {
  return (
    <SidebarMenuItem>
      <SidebarMenuButton
        data-guide-target={`route-${item.route}`}
        tooltip={item.label}
        isActive={selected === item.route}
        onClick={() => onNavigate(item.route)}
        className={cn(
          'h-[36px] gap-[8px] rounded-[12px] px-[12px] py-[4px] text-[12px] text-sidebar-foreground',
          'hover:bg-sidebar-accent hover:text-sidebar-accent-foreground',
          'data-active:bg-sidebar-accent data-active:text-sidebar-accent-foreground data-active:font-normal',
          'group-data-[collapsible=icon]:px-0!',
        )}
      >
        <item.Icon className="size-[14px]!" />
        <span>{item.label}</span>
      </SidebarMenuButton>
    </SidebarMenuItem>
  );
}

function GroupLabel({ children }: { children: string }) {
  return (
    <span className="px-[8px] pt-[6px] pb-[2px] text-[10px] leading-none text-[var(--muted-foreground)] group-data-[collapsible=icon]:hidden">
      {children}
    </span>
  );
}

function TeamScopeItems({
  scopeTeams,
  selectedAgentId,
  onSelectAgent,
}: Pick<AppSidebarManagementProps, 'selectedAgentId' | 'onSelectAgent'> & { scopeTeams: TeamRead[] }) {
  if (scopeTeams.length === 0) return null;
  return (
    <>
      <DropdownMenuLabel className="px-[8px] pt-[6px] pb-[2px] text-[10px] leading-none text-[var(--muted-foreground)]">
        团队
      </DropdownMenuLabel>
      {scopeTeams.map((team) => (
        <DropdownMenuItem
          key={team.id}
          data-active={toTeamScope(team.id) === selectedAgentId}
          onSelect={() => onSelectAgent(toTeamScope(team.id))}
          className="shrink-0 gap-2 rounded-[14px] cursor-pointer focus:bg-[var(--surface-muted)] focus:[&_strong]:text-foreground! data-[active=true]:bg-[var(--surface-muted)] data-[active=true]:[&_strong]:text-foreground!"
        >
          <span className="grid size-[28px] shrink-0 place-items-center rounded-[8px] border-[0.5px] border-[var(--border)] bg-[var(--surface)] text-sidebar-foreground">
            <IconTeams className="size-[16px]" />
          </span>
          <span className="flex min-w-0 flex-1 flex-col">
            <strong className="truncate text-[12px] font-medium">{team.name}</strong>
          </span>
          <Badge
            variant="secondary"
            className="ml-auto shrink-0 rounded-full bg-[#e8f0ff] text-[10px] font-normal text-[#1a71ff]"
          >
            团队
          </Badge>
        </DropdownMenuItem>
      ))}
    </>
  );
}

function AgentSwitcher({
  sidebarAgent,
  scopeAgents,
  scopeTeams = [],
  selectedAgentId,
  onSelectAgent,
}: Pick<AppSidebarManagementProps, 'sidebarAgent' | 'scopeAgents' | 'scopeTeams' | 'selectedAgentId' | 'onSelectAgent'>) {
  const employeeAgents = scopeAgents.filter((agent) => !agent.is_overall);
  const currentAgent = sidebarAgent && !sidebarAgent.is_overall ? sidebarAgent : undefined;
  const selectedTeamId = teamIdFromScope(selectedAgentId);
  const currentTeam = selectedTeamId
    ? scopeTeams.find((team) => team.id === selectedTeamId)
    : undefined;
  const caption = selectedTeamId ? '当前团队' : currentAgent ? '当前员工' : '未选择';
  const nameLabel = selectedTeamId
    ? currentTeam?.name || '团队'
    : currentAgent
      ? employeeDisplayNameWithCreator(currentAgent)
      : '-';

  return (
    <DropdownMenu>
      <DropdownMenuTrigger asChild>
        <div
          aria-label="切换当前员工"
          className={cn(
            'flex w-full items-center gap-[12px] rounded-[18px] px-[8px] pt-[8px] pb-[4px] text-left transition-colors',
            'group-data-[collapsible=icon]:justify-center group-data-[collapsible=icon]:px-0 group-data-[collapsible=icon]:py-0',
          )}
        >
          {currentAgent ? (
            <div className="w-[60px] h-[30px] relative">
              <div className="absolute inset-0 flex items-end justify-center">
                <EmployeeAvatar agent={currentAgent} width={60} height={71} />
              </div>
            </div>
          ) : (
            <div className="w-[60px] h-[30px] relative">
              <div className="absolute inset-0 flex items-end justify-center">
                <span className="flex w-[60px] h-[71px] items-center justify-center rounded-[10px] border-[0.5px] border-[var(--border)] bg-[var(--surface)] text-sidebar-foreground">
                  {selectedTeamId ? <IconTeams className="size-[20px]" /> : <IconAdd className="size-[20px]" />}
                </span>
              </div>
            </div>
          )}
          <span className="flex min-w-0 flex-1 flex-col gap-[4px] group-data-[collapsible=icon]:hidden">
            <span className="text-[10px] leading-none text-muted-foreground">{caption}</span>
            <span className="block truncate text-[12px] font-medium leading-none text-[var(--muted-foreground)]">
              {nameLabel}
            </span>
          </span>
          <IconChevronDown className="size-[14px] shrink-0 text-sidebar-foreground group-data-[collapsible=icon]:hidden" />
        </div>
      </DropdownMenuTrigger>
      <DropdownMenuContent
        align="start"
        className="flex max-h-[320px] w-(--radix-dropdown-menu-trigger-width) flex-col gap-[4px] overflow-y-auto"
      >
        {employeeAgents.map((agent) => (
          <DropdownMenuItem
            key={agent.id}
            data-active={agent.id === selectedAgentId}
            onSelect={() => onSelectAgent(agent.id)}
            className="shrink-0 gap-2 rounded-[14px] cursor-pointer focus:bg-[var(--surface-muted)] focus:[&_strong]:text-foreground! focus:[&_small]:text-muted-foreground! data-[active=true]:bg-[var(--surface-muted)] data-[active=true]:[&_strong]:text-foreground!"
          >
            <EmployeeAvatar agent={agent} size={28} />
            <span className="flex min-w-0 flex-col">
              <strong className="truncate text-[12px] font-medium">
                {employeeDisplayNameWithCreator(agent)}
              </strong>
              <small className="truncate text-[10px] text-muted-foreground">
                {employeeProfile(agent).roleName}
              </small>
            </span>
          </DropdownMenuItem>
        ))}
        <TeamScopeItems
          scopeTeams={scopeTeams}
          selectedAgentId={selectedAgentId}
          onSelectAgent={onSelectAgent}
        />
      </DropdownMenuContent>
    </DropdownMenu>
  );
}

function SidebarFooterActions({ onOpenChat }: { onOpenChat: () => void }) {
  return (
    <div
      className={cn(
        'flex items-center justify-center gap-[10px]',
        'group-data-[collapsible=icon]:flex-col',
      )}
    >
      <button
        type="button"
        data-guide-target="open-chat"
        onClick={onOpenChat}
        title="对话端"
        className={cn(
          'flex h-[40px] w-[130px] items-center justify-center gap-[6px] rounded-[10px] border-[0.5px] border-[var(--border)] bg-[var(--surface-muted)] px-[20px] py-[4px] text-[14px] text-sidebar-accent-foreground transition-opacity hover:opacity-70',
          'group-data-[collapsible=icon]:size-[40px] group-data-[collapsible=icon]:w-[40px] group-data-[collapsible=icon]:px-0',
        )}
      >
        <IconChat className="size-[16px]!" />
        <span className="group-data-[collapsible=icon]:hidden">对话端</span>
      </button>
      <button
        type="button"
        onClick={onOpenChat}
        title="切换到对话端"
        aria-label="切换到对话端"
        className="flex size-[32px] shrink-0 items-center justify-center rounded-[8px] rotate-90 text-sidebar-foreground transition-colors hover:bg-sidebar-accent hover:text-sidebar-accent-foreground"
      >
        <IconToggle className="size-[16px]!" />
      </button>
    </div>
  );
}

function CollapsedGroupLabel({ children }: { children: string }) {
  return (
    <span className="text-[10px] leading-none text-[var(--muted-foreground)]">
      {children}
    </span>
  );
}

function CollapsedNavButton({
  item,
  selected,
  onNavigate,
  radius,
  iconSize,
  attention,
}: {
  item: NavItem;
  selected: string;
  onNavigate: (route: string) => void;
  radius: number;
  iconSize: number;
  attention?: boolean;
}) {
  const active = selected === item.route;
  return (
    <Tooltip>
      <TooltipTrigger asChild>
        <button
          type="button"
          aria-label={item.label}
          onClick={() => onNavigate(item.route)}
          className={cn(
            'relative flex size-[32px] shrink-0 items-center justify-center text-sidebar-foreground transition-colors',
            'hover:bg-sidebar-accent hover:text-sidebar-accent-foreground',
            active && 'bg-sidebar-accent text-sidebar-accent-foreground',
            attention && !active && 'bg-[#fff7e8] text-[#8a4b00] ring-1 ring-[#ffd58a]',
          )}
          style={{ borderRadius: radius }}
        >
          <item.Icon style={{ width: iconSize, height: iconSize }} />
          {attention && (
            <span className="absolute mt-[-22px] ml-[22px] size-[6px] rounded-full bg-[#f59e0b]" />
          )}
        </button>
      </TooltipTrigger>
      <TooltipContent side="right" align="center">
        {item.label}
      </TooltipContent>
    </Tooltip>
  );
}

function CollapsedAgentSwitcher({
  sidebarAgent,
  scopeAgents,
  scopeTeams = [],
  selectedAgentId,
  onSelectAgent,
  nameLabel,
}: Pick<AppSidebarManagementProps, 'sidebarAgent' | 'scopeAgents' | 'scopeTeams' | 'selectedAgentId' | 'onSelectAgent'> & {
  nameLabel: string;
}) {
  const employeeAgents = scopeAgents.filter((agent) => !agent.is_overall);
  const currentAgent = sidebarAgent && !sidebarAgent.is_overall ? sidebarAgent : undefined;
  const selectedTeamId = teamIdFromScope(selectedAgentId);
  return (
    <DropdownMenu>
      <DropdownMenuTrigger asChild>
        <button
          type="button"
          aria-label="切换当前员工"
          className="flex flex-col items-center gap-[2px] pt-[8px]"
        >
          {currentAgent ? (
            <EmployeeAvatar agent={currentAgent} width={32} height={38} radius={8} />
          ) : (
            <span className="flex h-[38px] w-[32px] items-center justify-center rounded-[8px] border-[0.5px] border-[var(--border)] bg-[var(--surface)] text-sidebar-foreground">
              {selectedTeamId ? <IconTeams className="size-[16px]" /> : <IconAdd className="size-[16px]" />}
            </span>
          )}
          <span className="w-[34px] text-center text-[10px] font-medium leading-tight wrap-break-word text-[var(--foreground)]">
            {nameLabel}
          </span>
        </button>
      </DropdownMenuTrigger>
      <DropdownMenuContent align="start" className="flex max-h-[320px] min-w-[180px] flex-col gap-[4px] overflow-y-auto">
        {employeeAgents.map((agent) => (
          <DropdownMenuItem
            key={agent.id}
            data-active={agent.id === selectedAgentId}
            onSelect={() => onSelectAgent(agent.id)}
            className="shrink-0 gap-2 rounded-[14px] cursor-pointer focus:bg-[var(--surface-muted)] focus:[&_strong]:text-foreground! focus:[&_small]:text-muted-foreground! data-[active=true]:bg-[var(--surface-muted)] data-[active=true]:[&_strong]:text-foreground!"
          >
            <EmployeeAvatar agent={agent} size={28} />
            <span className="flex min-w-0 flex-col">
              <strong className="truncate text-[12px] font-medium">
                {employeeDisplayNameWithCreator(agent)}
              </strong>
              <small className="truncate text-[10px] text-muted-foreground">
                {employeeProfile(agent).roleName}
              </small>
            </span>
          </DropdownMenuItem>
        ))}
        <TeamScopeItems
          scopeTeams={scopeTeams}
          selectedAgentId={selectedAgentId}
          onSelectAgent={onSelectAgent}
        />
      </DropdownMenuContent>
    </DropdownMenu>
  );
}

function CollapsedSidebar({
  selected,
  onNavigate,
  isAdmin,
  sidebarAgent,
  scopeAgents,
  scopeTeams = [],
  selectedAgentId,
  onSelectAgent,
  onOpenChat,
  onToggle,
  modelSetupAttention,
}: Pick<
  AppSidebarManagementProps,
  'selected' | 'onNavigate' | 'isAdmin' | 'sidebarAgent' | 'scopeAgents' | 'scopeTeams' | 'selectedAgentId' | 'onSelectAgent' | 'onOpenChat' | 'modelSetupAttention'
> & { onToggle: () => void }) {
  const selectedTeamId = teamIdFromScope(selectedAgentId);
  const selectedTeam = selectedTeamId
    ? scopeTeams.find((team) => team.id === selectedTeamId)
    : undefined;
  const nameLabel = selectedTeamId
    ? selectedTeam?.name || '团队'
    : sidebarAgent
      ? sidebarAgent.is_overall
        ? '未选择'
        : employeeDisplayNameWithCreator(sidebarAgent)
      : '未选择';
  const primaryItems = primaryNavItems(isAdmin);

  return (
    <div className="flex h-full w-(--sidebar-width-icon) shrink-0 flex-col items-center gap-[32px] px-[16px] pt-[42px] pb-[10px]">
      <div className="flex w-full flex-col items-center gap-[10px]">
        <button type="button" title="三省六部" className="flex items-center justify-center p-[10px]">
          <BrandLogo markOnly />
        </button>
        <Tooltip>
          <TooltipTrigger asChild>
            <button
              type="button"
              onClick={onToggle}
              aria-label="展开边栏"
              className="flex size-[16px] items-center justify-center text-sidebar-foreground transition-colors hover:text-sidebar-accent-foreground"
            >
              <IconHeaderCollapse className="size-[16px]! -rotate-90" />
            </button>
          </TooltipTrigger>
          <TooltipContent side="right" align="center">
            展开边栏
          </TooltipContent>
        </Tooltip>
      </div>

      <div className="flex w-full flex-col items-center gap-[12px]">
        {primaryItems.map((item) => (
          <CollapsedNavButton
            key={item.route}
            item={item}
            selected={selected}
            onNavigate={onNavigate}
            radius={10}
            iconSize={16}
            attention={modelSetupAttention && item.route === EnterpriseRoute.Models}
          />
        ))}
        <div className="h-px w-full bg-sidebar-border" />
      </div>

      <div className="flex min-h-0 w-full flex-1 flex-col items-center justify-between">
        <div className="flex w-[38px] flex-col items-center gap-[8px] rounded-[10px] border-[0.5px] border-[var(--border)] bg-[var(--surface)] px-[2px] pt-[6px] pb-[8px]">
          <CollapsedAgentSwitcher
            sidebarAgent={sidebarAgent}
            scopeAgents={scopeAgents}
            scopeTeams={scopeTeams}
            selectedAgentId={selectedAgentId}
            onSelectAgent={onSelectAgent}
            nameLabel={nameLabel}
          />

          <div className="h-px w-[28px] bg-sidebar-border" />

          <div className="flex flex-col items-center gap-[4px]">
            <CollapsedGroupLabel>案卷</CollapsedGroupLabel>
            {PROFILE_NAV.map((item) => (
              <CollapsedNavButton
                key={item.route}
                item={item}
                selected={selected}
                onNavigate={onNavigate}
                radius={10}
                iconSize={14}
              />
            ))}

            <CollapsedGroupLabel>职掌</CollapsedGroupLabel>
            {CAPABILITY_NAV.map((item) => (
              <CollapsedNavButton
                key={item.route}
                item={item}
                selected={selected}
                onNavigate={onNavigate}
                radius={10}
                iconSize={14}
              />
            ))}
          </div>
        </div>

        <div className="flex items-center justify-center pb-[20px]">
          <Tooltip>
            <TooltipTrigger asChild>
              <button
                type="button"
                onClick={onOpenChat}
                aria-label="切换到对话端"
                className="flex size-[32px] shrink-0 items-center justify-center rounded-[10px] border-[0.5px] border-[var(--border)] bg-[var(--surface-muted)] text-sidebar-accent-foreground transition-opacity hover:opacity-70"
              >
                <IconChat className="size-[16px]!" />
              </button>
            </TooltipTrigger>
            <TooltipContent side="right" align="center">
              切换到对话端
            </TooltipContent>
          </Tooltip>
        </div>
      </div>
    </div>
  );
}

function ManagementSidebar({
  selected,
  onNavigate,
  isAdmin,
  sidebarAgent,
  scopeAgents,
  scopeTeams = [],
  selectedAgentId,
  onSelectAgent,
  onOpenChat,
  modelSetupAttention,
}: AppSidebarManagementProps) {
  const { toggleSidebar, state } = useSidebar();
  const brandCollapsed = useMemo(() => state === 'collapsed', [state]);
  const primaryItems = useMemo(() => primaryNavItems(isAdmin), [isAdmin]);

  if (brandCollapsed) {
    return (
      <Sidebar collapsible="icon" className={SIDEBAR_SHELL_CLASS}>
        <CollapsedSidebar
          selected={selected}
          onNavigate={onNavigate}
          isAdmin={isAdmin}
          sidebarAgent={sidebarAgent}
          scopeAgents={scopeAgents}
          scopeTeams={scopeTeams}
          selectedAgentId={selectedAgentId}
          onSelectAgent={onSelectAgent}
          onOpenChat={onOpenChat}
          onToggle={toggleSidebar}
          modelSetupAttention={modelSetupAttention}
        />
      </Sidebar>
    );
  }

  return (
    <Sidebar collapsible="icon" className={SIDEBAR_SHELL_CLASS}>
      <div className="flex h-full w-(--sidebar-width) shrink-0 flex-col">
      <SidebarHeader className="gap-[24px] px-[20px] pt-[42px] group-data-[collapsible=icon]:px-[20px]">
        <div className="flex items-center justify-between">
          <button type="button" title="三省六部">
            <BrandLogo wordmarkClassName="group-data-[collapsible=icon]:hidden" />
          </button>
          {!brandCollapsed && (
            <button
              type="button"
              onClick={toggleSidebar}
              title="收起边栏"
              aria-label="收起边栏"
              className="flex size-[28px] shrink-0 items-center justify-center rounded-[8px] text-sidebar-foreground transition-colors hover:bg-sidebar-accent hover:text-sidebar-accent-foreground"
            >
              <IconHeaderCollapse className="size-[14px]! -rotate-90" />
            </button>
          )}
        </div>

        <div className="flex flex-col gap-[18px]">
          <SidebarMenu className="gap-[10px]">
            {primaryItems.map((item) => (
              <PrimaryNavButton
                key={item.route}
                item={item}
                selected={selected}
                onNavigate={onNavigate}
                attention={modelSetupAttention && item.route === EnterpriseRoute.Models}
              />
            ))}
          </SidebarMenu>
          <div className="h-px w-full bg-sidebar-border group-data-[collapsible=icon]:hidden" />
        </div>
      </SidebarHeader>

      <SidebarContent className="px-[20px] group-data-[collapsible=icon]:px-[20px]">
        <div
          className={cn(
            'mt-[36px] mb-[24px] flex flex-col gap-[8px] rounded-[20px] border-[0.5px] border-[var(--border)] bg-sidebar px-[4px] pt-[6px] pb-[8px]',
            'group-data-[collapsible=icon]:mt-[24px] group-data-[collapsible=icon]:border-transparent group-data-[collapsible=icon]:bg-transparent group-data-[collapsible=icon]:p-0 group-data-[collapsible=icon]:shadow-none',
          )}
        >
          <AgentSwitcher
            sidebarAgent={sidebarAgent}
            scopeAgents={scopeAgents}
            scopeTeams={scopeTeams}
            selectedAgentId={selectedAgentId}
            onSelectAgent={onSelectAgent}
          />
          <div className="mx-[8px] h-px bg-sidebar-border group-data-[collapsible=icon]:hidden" />

          <div className="flex flex-col gap-[2px] px-[10px] group-data-[collapsible=icon]:px-0">
            <GroupLabel>案卷</GroupLabel>
            <SidebarMenu className="gap-[2px]">
              {PROFILE_NAV.map((item) => (
                <CardNavButton key={item.route} item={item} selected={selected} onNavigate={onNavigate} />
              ))}
            </SidebarMenu>

            <GroupLabel>职掌</GroupLabel>
            <SidebarMenu className="gap-[2px]">
              {CAPABILITY_NAV.map((item) => (
                <CardNavButton key={item.route} item={item} selected={selected} onNavigate={onNavigate} />
              ))}
            </SidebarMenu>
          </div>
        </div>
      </SidebarContent>

      <SidebarFooter className="px-[20px] pb-[20px] group-data-[collapsible=icon]:px-[20px]">
        <SidebarFooterActions onOpenChat={onOpenChat} />
      </SidebarFooter>
      </div>
    </Sidebar>
  );
}

// ---------------------------------------------------------------------------
// Chat variant (Figma node 38:5767) — reuses the sidebar shell + brand chrome
// while swapping the body for the "员工会话" session list.
// ---------------------------------------------------------------------------

function sessionTitleFor(session: ChatSession): string {
  if (session.title) return staffdeckDisplayText(session.title);
  return session.id || '新对话';
}

function TeamGroupAvatar({
  team,
  agents,
  size = 42,
}: {
  team: TeamRead | null;
  agents: AgentProfileRead[];
  size?: number;
}) {
  const members = (team?.members || []).slice(0, 4);
  const avatarSize = size >= 40 ? 17 : 14;
  const radius = size >= 40 ? 5 : 4;

  return (
    <span
      className="grid shrink-0 grid-cols-2 place-content-center gap-[2px] overflow-hidden rounded-[12px] border-[0.5px] border-[#dfe3ea] bg-[#eef0f4] p-[3px]"
      style={{ width: size, height: size }}
    >
      {members.length > 0 ? members.map((member) => (
        <EmployeeAvatar
          key={member.id}
          agent={agents.find((agent) => agent.id === member.agent_id)}
          size={avatarSize}
          radius={radius}
        />
      )) : (
        <IconTeams className="col-span-2 m-auto size-[18px]! text-[#646b7c]" />
      )}
    </span>
  );
}

function ChatSessionFilter({
  sessionFilter,
  sessionFilterOptions,
  onSessionFilterChange,
  collapsed = false,
}: Pick<AppSidebarChatProps, 'sessionFilter' | 'sessionFilterOptions' | 'onSessionFilterChange'> & {
  collapsed?: boolean;
}) {
  const current = sessionFilterOptions.find((option) => option.value === sessionFilter) || sessionFilterOptions[0];
  const [namePart, countPart] = current
    ? current.label.split('·').map((part) => part.trim())
    : ['全部员工', ''];

  return (
    <DropdownMenu>
      <DropdownMenuTrigger asChild>
        {collapsed ? (
          <button
            type="button"
            aria-label="筛选会话"
            className="flex h-[32px] w-full items-center justify-center rounded-[10px] border-[0.5px] border-[var(--border)] bg-[#f6f6f6] transition-colors hover:border-[#c9d2e4]"
          >
            <IconSort className="size-[14px]! shrink-0 text-muted-foreground/80" />
          </button>
        ) : (
          <button
            type="button"
            aria-label="筛选会话"
            className="flex h-[40px] w-full items-center justify-between rounded-[14px] border-[0.5px] border-[var(--border)] bg-[#f6f6f6] px-[20px] py-[10px] text-left transition-colors hover:border-[#c9d2e4]"
          >
            <span className="flex min-w-0 items-center gap-[6px]">
              <span className="truncate text-[14px] text-[var(--muted-foreground)]">{namePart}</span>
              {countPart && (
                <span className="inline-flex h-[18px] min-w-[30px] items-center justify-center rounded-full bg-[var(--surface)] px-[4px] text-[12px] text-muted-foreground">
                  {countPart}
                </span>
              )}
            </span>
            <IconSort className="size-[14px]! shrink-0 text-muted-foreground/80" />
          </button>
        )}
      </DropdownMenuTrigger>
      <DropdownMenuContent
        align={collapsed ? 'center' : 'start'}
        side={collapsed ? 'right' : 'bottom'}
        className={cn(
          'flex max-h-[320px] flex-col gap-[6px] overflow-y-auto rounded-[14px] bg-[var(--surface)] p-[6px] shadow-[0px_16px_15px_rgba(0,0,0,0.1)] ring-0',
          collapsed ? 'min-w-[160px]' : 'w-(--radix-dropdown-menu-trigger-width)',
        )}
      >
        {sessionFilterOptions.map((option) => {
          const [optionName, optionCount] = option.label.split('·').map((part) => part.trim());
          const active = option.value === sessionFilter;
          return (
            <DropdownMenuItem
              key={option.value}
              data-active={active}
              onSelect={() => onSessionFilterChange(option.value)}
              className={cn(
                'group/filter flex h-[32px] shrink-0 cursor-pointer items-center gap-[4px] rounded-[14px] px-[12px] py-[4px] transition-colors focus:bg-[#f6f6f6]',
                active ? 'bg-[#f6f6f6]' : 'bg-transparent',
              )}
            >
              <span
                className={cn(
                  'truncate text-[12px] leading-none',
                  active
                    ? 'text-[var(--foreground)]!'
                    : 'text-muted-foreground/80!',
                )}
              >
                {optionName}
              </span>
              {optionCount && (
                <span
                  className={cn(
                    'inline-flex h-[14px] items-center justify-center rounded-full px-[8px] text-[10px] leading-none text-muted-foreground! capitalize',
                    active
                      ? 'bg-[var(--surface)]'
                      : 'bg-[#f6f6f6] group-focus/filter:bg-[var(--surface)]',
                  )}
                >
                  {optionCount}
                </span>
              )}
            </DropdownMenuItem>
          );
        })}
      </DropdownMenuContent>
    </DropdownMenu>
  );
}

function ChatHandoffButton({
  count = 0,
  onOpen,
  collapsed = false,
}: {
  count?: number;
  onOpen?: () => void;
  collapsed?: boolean;
}) {
  if (!onOpen) return null;
  const badge = count > 99 ? '99+' : String(count);

  if (collapsed) {
    return (
      <Tooltip>
        <TooltipTrigger asChild>
          <button
            type="button"
            onClick={onOpen}
            aria-label="待回答"
            className="relative flex h-[32px] w-full items-center justify-center rounded-[8px] text-sidebar-foreground transition-colors hover:bg-sidebar-accent hover:text-sidebar-accent-foreground"
          >
            <IconChatBubble className="size-[16px]!" />
            {count > 0 && (
              <span className="absolute -right-[3px] -top-[4px] inline-flex h-[16px] min-w-[16px] items-center justify-center rounded-full bg-[#f5483b] px-[4px] text-[9px] leading-none text-white ring-[2px] ring-sidebar">
                {badge}
              </span>
            )}
          </button>
        </TooltipTrigger>
        <TooltipContent side="right" align="center">
          {count > 0 ? `待回答 ${badge}` : '待回答'}
        </TooltipContent>
      </Tooltip>
    );
  }

  return (
    <button
      type="button"
      onClick={onOpen}
      className="flex items-center justify-between gap-[12px] rounded-[8px] px-[20px] py-[10px] text-left text-[14px] text-muted-foreground/80 transition-colors hover:bg-sidebar-accent hover:text-sidebar-accent-foreground"
    >
      <span className="flex min-w-0 items-center gap-[12px]">
        <IconChatBubble className="size-[16px]! shrink-0" />
        <span className="truncate">待回答</span>
      </span>
      {count > 0 && (
        <span className="inline-flex h-[18px] min-w-[18px] items-center justify-center rounded-full bg-[var(--surface)] px-[6px] text-[11px] leading-none text-[#f5483b] shadow-[0_0_0_0.5px_rgba(245,72,59,0.18)]">
          {badge}
        </span>
      )}
    </button>
  );
}

/** How many 档 of one employee are previewed before the "显示全部" affordance. */
const SESSION_PREVIEW_LIMIT = 8;

/** Native tooltips should carry a readable hint, not a full pasted message. */
function shortHint(value: string, limit = 60): string {
  const text = value.trim();
  return text.length > limit ? `${text.slice(0, limit)}…` : text;
}

function sessionDayLabel(value?: string): string {
  const ms = Date.parse(value || '');
  if (!Number.isFinite(ms)) return '';
  const date = new Date(ms);
  const month = String(date.getMonth() + 1).padStart(2, '0');
  const day = String(date.getDate()).padStart(2, '0');
  return date.getFullYear() === new Date().getFullYear()
    ? `${month}-${day}`
    : `${date.getFullYear()}-${month}-${day}`;
}

function SessionLeafRow({
  session,
  active,
  unread,
  onOpenSession,
  onRenameSession,
  onDeleteSession,
}: {
  session: ChatSession;
  active: boolean;
  unread: boolean;
  onOpenSession: (id: string) => void;
  onRenameSession: (session: ChatSession) => void;
  onDeleteSession: (session: ChatSession) => void;
}) {
  const label = sessionTitleFor(session);
  const day = sessionDayLabel(session.updated_at);

  return (
    <div
      role="button"
      tabIndex={0}
      onClick={() => onOpenSession(session.id)}
      onKeyDown={(event) => {
        if (event.key === 'Enter' || event.key === ' ') {
          event.preventDefault();
          onOpenSession(session.id);
        }
      }}
      className={cn(
        'group/leaf flex w-full cursor-pointer items-center gap-[6px] rounded-[10px] py-[5px] pl-[46px] pr-[8px] text-left transition-colors',
        active ? 'bg-[var(--surface)] text-[var(--foreground)]' : 'text-muted-foreground hover:bg-[#f4f5f7]',
      )}
    >
      <span className="min-w-0 flex-1 truncate text-[12.5px] leading-none" title={shortHint(label)}>
        {label}
      </span>
      {unread && <span className="size-[6px] shrink-0 rounded-full bg-[#f5483b]" aria-label="未读回复" />}
      <span className="shrink-0 text-[11px] leading-none text-muted-foreground/60 group-hover/leaf:hidden">{day}</span>
      <span className="hidden shrink-0 items-center gap-[2px] group-hover/leaf:flex">
        <button
          type="button"
          aria-label="重命名会话"
          onClick={(event) => {
            event.stopPropagation();
            onRenameSession(session);
          }}
          className="inline-grid size-[20px] place-items-center rounded-[6px] text-muted-foreground/80 transition-colors hover:bg-[var(--border)] hover:text-[var(--foreground)]"
        >
          <IconEdit className="size-[12px]!" />
        </button>
        <button
          type="button"
          aria-label="删除会话"
          onClick={(event) => {
            event.stopPropagation();
            onDeleteSession(session);
          }}
          className="inline-grid size-[20px] place-items-center rounded-[6px] text-muted-foreground/80 transition-colors hover:bg-[#fce7e7] hover:text-[#f5483b]"
        >
          <IconTrash className="size-[12px]!" />
        </button>
      </span>
    </div>
  );
}

/**
 * One row per employee (or per team): avatar + name + latest question.
 * Clicking opens the newest 档; the chevron unfolds the older 档 of the same person.
 */
function EmployeeSessionGroupRow({
  group,
  agent,
  team,
  agents,
  activeSessionId,
  isSessionUnread,
  expanded,
  onToggleExpanded,
  onOpenSession,
  onRenameSession,
  onDeleteSession,
  onNewSessionForAgent,
  showAllSessions = false,
  onShowAllSessions,
  onArchiveHistory,
}: {
  group: SessionGroup;
  agent: AgentProfileRead | null;
  team: TeamRead | null;
  agents: AgentProfileRead[];
  activeSessionId?: string;
  isSessionUnread: (session: ChatSession) => boolean;
  expanded: boolean;
  onToggleExpanded: () => void;
  onOpenSession: (id: string) => void;
  onRenameSession: (session: ChatSession) => void;
  onDeleteSession: (session: ChatSession) => void;
  onNewSessionForAgent?: (agentId: string) => void;
  showAllSessions?: boolean;
  onShowAllSessions?: () => void;
  onArchiveHistory?: (agentId: string, agentName: string, count: number) => void;
}) {
  const isTeamGroup = Boolean(group.teamId);
  const teamTitleFromSession = (group.latest.title || '')
    .replace(/^团队\s*/, '')
    .replace(/\s*·\s*TL 对话$/, '');
  const title = isTeamGroup
    ? team?.name || group.latest.team_name || teamTitleFromSession || '团队群聊'
    : agent
      ? employeeDisplayName(agent)
      : '未分配员工';
  const subtitle = isTeamGroup
    ? team ? `${team.members.length} 位成员 · 团队群聊` : '团队群聊'
    : group.latest.title
      ? staffdeckDisplayText(group.latest.title)
      : '新对话';
  const active = group.sessions.some((session) => session.id === activeSessionId);
  const unread = group.unreadCount > 0;
  const canExpand = group.count > 1;

  return (
    <div className="flex flex-col">
      <div
        role="button"
        tabIndex={0}
        onClick={() => onOpenSession(group.latest.id)}
        onKeyDown={(event) => {
          if (event.key === 'Enter' || event.key === ' ') {
            event.preventDefault();
            onOpenSession(group.latest.id);
          }
        }}
        className={cn(
          'group/employee relative flex w-full cursor-pointer items-center gap-[6px] rounded-[14px] py-[6px] pl-[8px] pr-[8px] text-left transition-colors',
          active
            ? 'border-[0.5px] border-[var(--border)] bg-[var(--surface)] shadow-[0px_0px_5px_rgba(0,0,0,0.05)]'
            : 'border-[0.5px] border-transparent hover:bg-[#f4f5f7]',
        )}
      >
        <span className="relative inline-grid size-[42px] shrink-0 place-items-center overflow-hidden rounded-[12px] bg-[#f1f2f5] text-[var(--muted-foreground)]">
          {isTeamGroup ? (
            <TeamGroupAvatar team={team} agents={agents} />
          ) : agent ? (
            <EmployeeAvatar agent={agent} size={42} radius={12} />
          ) : (
            <IconChatBubble className="size-[20px]!" />
          )}
        </span>
        <span className="flex min-w-0 flex-1 flex-col justify-between self-stretch py-[3px]">
          <span className="flex min-w-0 items-center gap-[4px]">
            <span className="truncate text-[14px] leading-none text-[var(--muted-foreground)]" title={title}>
              {title}
            </span>
            {canExpand && (
              <span className="shrink-0 text-[10px] leading-none text-[#b3b9c6]">{group.count} 档</span>
            )}
          </span>
          <span className="flex min-w-0 items-center gap-[4px]">
            <span className="truncate text-[12px] leading-none text-muted-foreground" title={shortHint(subtitle, 80)}>
              {subtitle}
            </span>
          </span>
        </span>
        {unread && (
          <span className="size-[7px] shrink-0 rounded-full bg-[#f5483b]" aria-label="未读回复" />
        )}
        {canExpand ? (
          <button
            type="button"
            aria-label={expanded ? '收起历史档' : `展开 ${group.count} 档历史`}
            aria-expanded={expanded}
            onClick={(event) => {
              event.stopPropagation();
              onToggleExpanded();
            }}
            className={cn(
              'inline-grid size-[20px] shrink-0 place-items-center rounded-[6px] transition-colors',
              expanded
                ? 'text-muted-foreground/80 hover:bg-[var(--border)] hover:text-[var(--foreground)]'
                : 'text-[#c8ccd6] hover:bg-[var(--border)] hover:text-muted-foreground/80',
            )}
          >
            <IconChevronDown className={cn('size-[12px]! transition-transform', expanded && 'rotate-180')} />
          </button>
        ) : !isTeamGroup && onNewSessionForAgent && agent ? (
          <button
            type="button"
            aria-label={`给 ${title} 另起一档`}
            onClick={(event) => {
              event.stopPropagation();
              onNewSessionForAgent(agent.id);
            }}
            className="hidden size-[20px] shrink-0 place-items-center rounded-[6px] text-muted-foreground/80 transition-colors hover:bg-[var(--border)] hover:text-[var(--foreground)] group-hover/employee:inline-grid"
          >
            <IconAdd className="size-[12px]!" />
          </button>
        ) : null}
      </div>
      {expanded && (
        <div className="flex flex-col gap-[1px] pb-[4px]">
          {(showAllSessions ? group.sessions : group.sessions.slice(0, SESSION_PREVIEW_LIMIT)).map((session) => (
            <SessionLeafRow
              key={session.id}
              session={session}
              active={session.id === activeSessionId}
              unread={isSessionUnread(session)}
              onOpenSession={onOpenSession}
              onRenameSession={onRenameSession}
              onDeleteSession={onDeleteSession}
            />
          ))}
          {!showAllSessions && group.count > SESSION_PREVIEW_LIMIT && (
            <button
              type="button"
              onClick={(event) => {
                event.stopPropagation();
                onShowAllSessions?.();
              }}
              className="w-full cursor-pointer rounded-[10px] py-[5px] pl-[46px] pr-[8px] text-left text-[11.5px] leading-none text-muted-foreground/60 transition-colors hover:bg-[#f4f5f7] hover:text-muted-foreground"
            >
              显示全部 {group.count} 档
            </button>
          )}
          {!isTeamGroup && agent && onArchiveHistory && group.count > 3 && (
            <button
              type="button"
              onClick={(event) => {
                event.stopPropagation();
                onArchiveHistory(agent.id, title, group.count);
              }}
              className="w-full cursor-pointer rounded-[10px] py-[5px] pl-[46px] pr-[8px] text-left text-[11.5px] leading-none text-muted-foreground/60 transition-colors hover:bg-[#f4f5f7] hover:text-muted-foreground"
            >
              整理历史（隐藏旧档，可恢复）
            </button>
          )}
        </div>
      )}
    </div>
  );
}

function ChatSessionRowSkeleton() {
  return (
    <div className="flex w-full animate-pulse items-center gap-[6px] rounded-[14px] border-[0.5px] border-transparent px-[8px] py-[6px]">
      <span className="size-[42px] shrink-0 rounded-[12px] bg-[#eef0f4]" />
      <span className="flex min-w-0 flex-1 flex-col gap-[6px] pb-[2px]">
        <span className="h-[12px] w-[60%] rounded-full bg-[#eef0f4]" />
        <span className="h-[10px] w-[40%] rounded-full bg-[#f1f2f5]" />
      </span>
    </div>
  );
}

function ChatSessionSkeletonList({ rows = 5 }: { rows?: number }) {
  return (
    <div className="flex flex-col gap-[2px]">
      {Array.from({ length: rows }).map((_, index) => (
        <ChatSessionRowSkeleton key={index} />
      ))}
    </div>
  );
}

function ChatFooterActions({ onOpenAdmin }: { onOpenAdmin: () => void }) {
  const navigate = useNavigate();
  return (
    <div className="flex items-center justify-center gap-[8px] pb-[20px]">
      <button
        type="button"
        onClick={() => navigate(EnterpriseRoute.Handbook)}
        title="使用手册"
        aria-label="使用手册"
        className="flex size-[32px] shrink-0 items-center justify-center rounded-[8px] text-sidebar-foreground transition-colors hover:bg-sidebar-accent hover:text-sidebar-accent-foreground"
      >
        <IconFile className="size-[16px]!" />
      </button>
      <button
        type="button"
        onClick={onOpenAdmin}
        title="管理端"
        className="flex h-[40px] w-[130px] items-center justify-center gap-[6px] rounded-[10px] border-[0.5px] border-[var(--border)] bg-[var(--surface-muted)] px-[20px] py-[4px] text-[14px] text-muted-foreground/80 transition-opacity hover:opacity-70"
      >
        <IconViewMasonry className="size-[16px]!" />
        <span>管理端</span>
      </button>
      <button
        type="button"
        onClick={onOpenAdmin}
        title="切换到管理端"
        aria-label="切换到管理端"
        className="flex size-[32px] shrink-0 items-center justify-center rounded-[8px] rotate-90 text-sidebar-foreground transition-colors hover:bg-sidebar-accent hover:text-sidebar-accent-foreground"
      >
        <IconToggle className="size-[16px]!" />
      </button>
    </div>
  );
}

function CollapsedChatSidebar({
  sessions,
  sessionsLoading = false,
  agents,
  scopeTeams = [],
  activeSessionId,
  sessionFilter,
  onSessionFilterChange,
  sessionFilterOptions,
  isSessionUnread,
  onOpenSession,
  onNewConversation,
  onOpenGallery,
  galleryActive = false,
  handoffCount = 0,
  onOpenHandoffs,
  onOpenAdmin,
  onToggle,
}: Pick<
  AppSidebarChatProps,
  'sessions' | 'sessionsLoading' | 'agents' | 'scopeTeams' | 'activeSessionId' | 'sessionFilter' | 'onSessionFilterChange' | 'sessionFilterOptions' | 'isSessionUnread' | 'onOpenSession' | 'onNewConversation' | 'onOpenGallery' | 'galleryActive' | 'handoffCount' | 'onOpenHandoffs' | 'onOpenAdmin'
> & { onToggle: () => void }) {
  return (
    <div className="flex h-full w-(--sidebar-width-icon) shrink-0 flex-col items-center gap-[32px] px-[20px] pt-[42px] pb-[10px]">
      <div className="flex w-full flex-col items-center gap-[10px]">
        <button type="button" title="数字员工广场" onClick={onOpenGallery} className="flex items-center justify-center p-[10px]">
          <BrandLogo markOnly />
        </button>
        <Tooltip>
          <TooltipTrigger asChild>
            <button
              type="button"
              onClick={onToggle}
              aria-label="展开边栏"
              className="flex size-[16px] items-center justify-center text-sidebar-foreground transition-colors hover:text-sidebar-accent-foreground"
            >
              <IconHeaderCollapse className="size-[16px]! -rotate-90" />
            </button>
          </TooltipTrigger>
          <TooltipContent side="right" align="center">
            展开边栏
          </TooltipContent>
        </Tooltip>
      </div>

      <div className="flex min-h-0 w-full flex-1 flex-col items-center gap-[16px]">
        <Tooltip>
          <TooltipTrigger asChild>
            <button
              type="button"
              onClick={onOpenGallery}
              aria-label="数字员工广场"
              aria-current={galleryActive ? 'page' : undefined}
              className={cn(
                'flex h-[32px] w-full items-center justify-center rounded-[8px] transition-colors',
                galleryActive
                  ? 'bg-sidebar-accent text-sidebar-accent-foreground'
                  : 'text-sidebar-foreground hover:bg-sidebar-accent hover:text-sidebar-accent-foreground',
              )}
            >
              <IconGlobe className="size-[16px]!" />
            </button>
          </TooltipTrigger>
          <TooltipContent side="right" align="center">
            数字员工广场
          </TooltipContent>
        </Tooltip>

        <ChatHandoffButton count={handoffCount} onOpen={onOpenHandoffs} collapsed />

        <div className="h-px w-full bg-sidebar-border" />

        <ChatSessionFilter
          collapsed
          sessionFilter={sessionFilter}
          sessionFilterOptions={sessionFilterOptions}
          onSessionFilterChange={onSessionFilterChange}
        />

        {onNewConversation && (
          <Tooltip>
            <TooltipTrigger asChild>
              <button
                type="button"
                onClick={onNewConversation}
                aria-label="新建对话"
                className="flex h-[32px] w-full items-center justify-center rounded-[8px] bg-[var(--foreground)] text-white transition-colors hover:bg-[#303030]"
              >
                <IconAdd className="size-[16px]!" />
              </button>
            </TooltipTrigger>
            <TooltipContent side="right" align="center">
              新建对话
            </TooltipContent>
          </Tooltip>
        )}

        <span className="text-[10px] leading-none text-[var(--muted-foreground)]">员工</span>

        <div className="no-scrollbar mx-[-8px] flex min-h-0 w-[calc(100%+16px)] flex-1 flex-col items-center gap-[10px] overflow-y-auto py-[2px]">
          {sessionsLoading
            ? Array.from({ length: 5 }).map((_, index) => (
                <span key={index} className="size-[36px] shrink-0 animate-pulse rounded-[10px] bg-[#eef0f4]" />
              ))
            : groupSessionsByEmployee(sessions, { isUnread: isSessionUnread }).map((group) => {
                const agent = group.agentId
                  ? agents.find((item) => item.id === group.agentId) || null
                  : null;
                const team = group.teamId
                  ? scopeTeams.find((item) => item.id === group.teamId) || null
                  : null;
                const active = group.sessions.some((session) => session.id === activeSessionId);
                const unread = group.unreadCount > 0;
                const latestTitle = group.latest.title ? staffdeckDisplayText(group.latest.title) : '新对话';
                const label = group.teamId
                  ? team?.name || group.latest.team_name || '团队群聊'
                  : agent
                    ? employeeDisplayNameWithCreator(agent)
                    : '未分配员工';
                return (
                  <Tooltip key={group.key}>
                    <TooltipTrigger asChild>
                      <button
                        type="button"
                        onClick={() => onOpenSession(group.latest.id)}
                        aria-label={`${label} · ${group.count} 档`}
                        className={cn(
                          'relative flex shrink-0 items-center justify-center overflow-hidden transition-shadow',
                          active
                            ? 'size-[44px] rounded-[14px] border-[0.5px] border-[var(--muted-foreground)] bg-[var(--surface)] shadow-[0px_0px_5px_rgba(0,0,0,0.1)]'
                            : 'size-[36px] rounded-[10px] bg-[#D8D8D8] text-[var(--muted-foreground)]',
                        )}
                      >
                        {group.teamId ? (
                          <TeamGroupAvatar team={team} agents={agents} size={active ? 36 : 32} />
                        ) : agent ? (
                          <EmployeeAvatar agent={agent} size={active ? 34 : 36} radius={10} />
                        ) : (
                          <IconChatBubble className="size-[18px]!" />
                        )}
                        {group.count > 1 && (
                          <span className="absolute bottom-[1px] right-[1px] inline-grid h-[13px] min-w-[13px] place-items-center rounded-full bg-[#18181a] px-[3px] text-[9px] leading-none text-white ring-[1.5px] ring-white">
                            {group.count}
                          </span>
                        )}
                        {unread && (
                          <span className="absolute right-[2px] top-[2px] size-[7px] rounded-full bg-[#f5483b] ring-[1.5px] ring-white" aria-label="未读回复" />
                        )}
                      </button>
                    </TooltipTrigger>
                    <TooltipContent side="right" align="center">
                      {label} · {group.count} 档
                    </TooltipContent>
                  </Tooltip>
                );
              })}
        </div>
      </div>

      <div className="flex items-center justify-center pb-[20px]">
        <Tooltip>
          <TooltipTrigger asChild>
            <button
              type="button"
              onClick={onOpenAdmin}
              aria-label="切换到管理端"
              className="flex size-[32px] shrink-0 items-center justify-center rounded-[10px] border-[0.5px] border-[var(--border)] bg-[var(--surface-muted)] text-muted-foreground/80 transition-opacity hover:opacity-70"
            >
              <IconViewMasonry className="size-[16px]!" />
            </button>
          </TooltipTrigger>
          <TooltipContent side="right" align="center">
            切换到管理端
          </TooltipContent>
        </Tooltip>
      </div>
    </div>
  );
}

function ChatSidebarVariant({
  sessions,
  sessionsLoading = false,
  agents,
  scopeTeams = [],
  activeSessionId,
  sessionFilter,
  onSessionFilterChange,
  sessionFilterOptions,
  isSessionUnread,
  onOpenSession,
  onNewConversation,
  onOpenGallery,
  galleryActive = false,
  handoffCount = 0,
  onOpenHandoffs,
  onRenameSession,
  onDeleteSession,
  onOpenAdmin,
  onNewSessionForAgent,
  onArchiveHistory,
}: AppSidebarChatProps) {
  const { toggleSidebar, state } = useSidebar();
  const collapsed = state === 'collapsed';
  const showSkeleton = sessionsLoading && sessions.length === 0;
  const teamById = new Map(scopeTeams.map((team) => [team.id, team]));
  // One row per employee: the flat session list is folded underneath each person.
  const employeeGroups = groupSessionsByEmployee(sessions, { isUnread: isSessionUnread });
  const [expandedGroups, setExpandedGroups] = useState<Set<string>>(() => new Set());
  const [fullGroups, setFullGroups] = useState<Set<string>>(() => new Set());
  const toggleGroup = (key: string) => {
    setExpandedGroups((current) => {
      const next = new Set(current);
      if (next.has(key)) next.delete(key);
      else next.add(key);
      return next;
    });
  };
  const showAllOfGroup = (key: string) => {
    setFullGroups((current) => new Set(current).add(key));
  };

  if (collapsed) {
    return (
      <Sidebar collapsible="icon" className={SIDEBAR_SHELL_CLASS}>
        <CollapsedChatSidebar
          sessions={sessions}
          sessionsLoading={showSkeleton}
          agents={agents}
          scopeTeams={scopeTeams}
          activeSessionId={activeSessionId}
          sessionFilter={sessionFilter}
          onSessionFilterChange={onSessionFilterChange}
          sessionFilterOptions={sessionFilterOptions}
          isSessionUnread={isSessionUnread}
          onOpenSession={onOpenSession}
          onNewConversation={onNewConversation}
          onOpenGallery={onOpenGallery}
          galleryActive={galleryActive}
          handoffCount={handoffCount}
          onOpenHandoffs={onOpenHandoffs}
          onOpenAdmin={onOpenAdmin}
          onToggle={toggleSidebar}
        />
      </Sidebar>
    );
  }

  return (
    <Sidebar collapsible="icon" className={SIDEBAR_SHELL_CLASS}>
      <div className="flex h-full w-(--sidebar-width) shrink-0 flex-col">
        <SidebarHeader className="gap-[24px] px-[20px] pt-[42px]">
          <div className="flex items-center justify-between">
            <button type="button" title="数字员工广场" onClick={onOpenGallery}>
              <BrandLogo />
            </button>
            <button
              type="button"
              onClick={toggleSidebar}
              title="收起边栏"
              aria-label="收起边栏"
              className="flex size-[28px] shrink-0 items-center justify-center rounded-[8px] text-sidebar-foreground transition-colors hover:bg-sidebar-accent hover:text-sidebar-accent-foreground"
            >
              <IconHeaderCollapse className="size-[14px]! -rotate-90" />
            </button>
          </div>

          <div className="flex flex-col gap-[16px]">
            <button
              type="button"
              onClick={onOpenGallery}
              aria-current={galleryActive ? 'page' : undefined}
              className={cn(
                'flex items-center gap-[12px] rounded-[8px] px-[20px] py-[10px] text-left text-[14px] transition-colors',
                galleryActive
                  ? 'bg-sidebar-accent text-sidebar-accent-foreground'
                  : 'text-muted-foreground/80 hover:bg-sidebar-accent hover:text-sidebar-accent-foreground',
              )}
            >
              <IconGlobe className="size-[16px]! shrink-0" />
              <span className="truncate">数字员工广场</span>
            </button>
            <ChatHandoffButton count={handoffCount} onOpen={onOpenHandoffs} />
            <div className="h-px w-full bg-sidebar-border" />
            <ChatSessionFilter
              sessionFilter={sessionFilter}
              sessionFilterOptions={sessionFilterOptions}
              onSessionFilterChange={onSessionFilterChange}
            />
            {onNewConversation && (
              <button
                type="button"
                onClick={onNewConversation}
                className="flex h-[40px] w-full items-center justify-center gap-[8px] rounded-[10px] bg-[var(--foreground)] px-[16px] text-[14px] font-medium text-white transition-colors hover:bg-[#303030]"
              >
                <IconAdd className="size-[16px]! shrink-0" />
                <span>新建对话</span>
              </button>
            )}
            <span className="text-[12px] leading-none text-muted-foreground/80">员工</span>
          </div>
        </SidebarHeader>

        <SidebarContent className="px-[20px]">
          <div className="flex flex-col gap-[2px] pb-[10px]">
            {showSkeleton ? (
              <ChatSessionSkeletonList />
            ) : employeeGroups.length === 0 ? (
              <div className="flex flex-col items-center gap-[8px] py-[28px] text-center text-[12px] text-muted-foreground/60">
                <StaffdeckIcon name="inbox" size={22} />
                <span>暂无员工对话</span>
              </div>
            ) : (
              <div className="flex flex-col gap-[2px]">
                {employeeGroups.map((group) => (
                  <EmployeeSessionGroupRow
                    key={group.key}
                    group={group}
                    agent={group.agentId ? agents.find((item) => item.id === group.agentId) || null : null}
                    team={group.teamId ? teamById.get(group.teamId) || null : null}
                    agents={agents}
                    activeSessionId={activeSessionId}
                    isSessionUnread={isSessionUnread}
                    expanded={expandedGroups.has(group.key)}
                    onToggleExpanded={() => toggleGroup(group.key)}
                    onOpenSession={onOpenSession}
                    onRenameSession={onRenameSession}
                    onDeleteSession={onDeleteSession}
                    onNewSessionForAgent={onNewSessionForAgent}
                    showAllSessions={fullGroups.has(group.key)}
                    onShowAllSessions={() => showAllOfGroup(group.key)}
                    onArchiveHistory={onArchiveHistory}
                  />
                ))}
              </div>
            )}
          </div>
        </SidebarContent>

        <SidebarFooter className="px-[20px]">
          <ChatFooterActions onOpenAdmin={onOpenAdmin} />
        </SidebarFooter>
      </div>
    </Sidebar>
  );
}

export default function AppSidebar(props: AppSidebarProps) {
  if (props.variant === 'chat') {
    return <ChatSidebarVariant {...props} />;
  }
  return <ManagementSidebar {...props} />;
}
