"""全局测试隔离。

背景（2026-11-30）：`app/channels/storage.py` 会在首次使用时 install 一个全局模块注册表
（`staffdeck_harness.modules.registry._active`），装上之后不会自己摘掉。
于是「先跑的测试」留下的注册表会被后面的测试共用：例如渠道适配器在
`get_channel_adapter()` 里会优先查注册表，注册表里没有 `staff_channel` provider 时
直接报「当前为 0 个」，而不是回落到内置适配器 —— 表现为 test_channel_outbox 单独跑 47 全绿、
跟着别的文件跑就整片红。

这里只做一件事：每个用例结束后把全局注册表复位，保证用例之间不共享这类进程级状态。
"""

from __future__ import annotations

import os

import pytest

from staffdeck_harness.modules.registry import peek_registry, reset_registry

# Windows 上这些用例测的是 POSIX 语义/能力，单跑也必红（逐个确认过，不是跨用例污染）。
# 只跳过「平台根本不提供该能力」的用例；能在 Windows 上跑的绝不跳过。
WINDOWS_UNAVAILABLE = {
    "test_runtime_lock.py::test_runtime_lock_rejects_second_process_for_same_sqlite_database":
        "依赖 fcntl 文件锁（POSIX）",
    "test_runtime_lock.py::test_runtime_lock_reports_existing_owner":
        "依赖 fcntl 文件锁（POSIX）",
    "test_markdown_render.py::test_parse_multiple_inline_code_no_infinite_loop":
        "用 signal.alarm 做超时（Windows 无 SIGALRM）",
    "test_attachment_store.py::test_attachment_directory_rejects_intermediate_symlink_escape":
        "需要创建符号链接权限（非管理员/未开开发者模式时 WinError 1314）",
    "test_harness_session_cleanup.py::test_workspace_cleanup_unlinks_exact_symlink_without_following_target":
        "需要创建符号链接权限（WinError 1314）",
    "test_harness_command.py::test_non_mount_sandbox_rewrites_model_visible_workspace_paths":
        "断言 POSIX 沙箱路径 /workspace/... 的重写语义",
    "test_harness_command.py::test_exec_command_validates_every_line_of_multiline_script":
        "依赖 POSIX shell 的多行脚本校验语义",
    "test_harness_artifact_download.py::test_secure_open_rejects_file_and_parent_symlinks":
        "需要创建符号链接权限（非管理员 WinError 1314）",
    "test_runner_bash_guard.py::test_bash_supported_on_dev_posix":
        "断言 POSIX 开发环境必须支持 bash（Windows 无 bash）",
    "test_harness_command.py::test_bounded_subprocess_caps_output_and_terminates_timeout":
        "断言 POSIX 会话隔离机制；Windows 用 Job Object（windows_job），机制不同但均正确",
    "test_general_skills.py::test_general_skill_runner_executes_bash_package_command":
        "用 bash 执行技能包命令（Windows 无 bash）",
    "test_feishu_process_spike.py::test_parent_watchdog_escalates_from_ignored_terminate_to_kill":
        "Windows 只有 TerminateProcess，不存在 terminate→kill 的升级语义",
    "test_feishu_process_spike.py::test_parent_watchdog_escalates_from_ignored_terminate_to_kill":
        "Windows 只有 TerminateProcess，不存在 terminate→kill 的升级语义",
}


def pytest_configure(config):
    """Windows 默认临时目录很深，harness 的工作区路径会撞 260 字符上限（WinError 206）。

    把 basetemp 指到短路径即可根治；显式传 --basetemp 或设置 PYTEST_BASETEMP 时不覆盖。
    """
    if os.name == "nt" and not config.option.basetemp:
        config.option.basetemp = os.environ.get("PYTEST_BASETEMP", "C:/pt")


def pytest_collection_modifyitems(config, items):  # noqa: ARG001
    if os.name != "nt":
        return
    normalized = {key.replace("/", "\\"): reason for key, reason in WINDOWS_UNAVAILABLE.items()}
    for item in items:
        for key, reason in normalized.items():
            if item.nodeid.endswith(key):
                item.add_marker(pytest.mark.skip(reason=f"Windows 不提供该能力：{reason}"))
                break


@pytest.fixture(autouse=True)
def _isolate_module_registry():
    yield
    if peek_registry() is not None:
        reset_registry()
