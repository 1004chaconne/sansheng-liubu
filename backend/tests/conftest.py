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

import pytest

from staffdeck_harness.modules.registry import peek_registry, reset_registry


@pytest.fixture(autouse=True)
def _isolate_module_registry():
    yield
    if peek_registry() is not None:
        reset_registry()
