"""
AstrBot 插件：思考时显示"正在输入中"状态
- 在 LLM 请求期间通过轮询持续维持输入状态
- 使用 NapCat set_input_status API: { user_id, event_type }
  - event_type: 0 = 对方正在说话..., 1 = 对方正在输入...
"""

import asyncio
from typing import Any

from astrbot.api import logger
from astrbot.api.event import AstrMessageEvent, filter
from astrbot.api.star import Context, Star
from astrbot.core.provider.entities import ProviderRequest


class InputStatusPlugin(Star):
    """在 LLM 思考时显示"正在输入中"状态的插件"""

    def __init__(self, context: Context, config: dict[str, Any]):
        super().__init__(context)
        self.config = config
        self.enabled = config.get("enabled", True)
        self.polling_interval = config.get("polling_interval", 3)
        self._polling_task: asyncio.Task | None = None
        self._stop_event: asyncio.Event | None = None
        logger.info(f"[InputStatusPlugin] 初始化完成，enabled={self.enabled}")

    async def _keep_input_status(self, bot, user_id: int):
        """持续发送输入状态，直到收到停止信号"""
        try:
            while not self._stop_event.is_set():
                try:
                    # NapCat set_input_status 参数：
                    # user_id: 目标用户QQ号
                    # event_type: 0=说话中, 1=输入中
                    await bot.call_action(
                        "set_input_status",
                        user_id=user_id,
                        event_type=1
                    )
                except Exception:
                    # 协议端不支持就放弃
                    break
                try:
                    await asyncio.wait_for(
                        self._stop_event.wait(),
                        timeout=self.polling_interval,
                    )
                    break
                except asyncio.TimeoutError:
                    continue
        except Exception as e:
            logger.debug(f"[InputStatusPlugin] 轮询任务异常退出: {e}")

    @filter.on_llm_request()
    async def on_llm_request(self, event: AstrMessageEvent, req: ProviderRequest):
        """LLM 请求前启动输入状态轮询"""
        if not self.enabled:
            return

        platform_name = event.platform_meta.name if event.platform_meta else ""
        if platform_name != "aiocqhttp":
            return

        # 仅私聊有效，群聊不需要输入状态
        if event.get_group_id():
            return

        try:
            from astrbot.core.platform.sources.aiocqhttp.aiocqhttp_message_event import (
                AiocqhttpMessageEvent,
            )

            if not isinstance(event, AiocqhttpMessageEvent):
                return

            bot = event.bot
            user_id = event.get_sender_id()
            if not bot or not user_id or not user_id.isdigit():
                return
        except Exception:
            return

        self._stop_event = asyncio.Event()
        self._polling_task = asyncio.create_task(
            self._keep_input_status(bot, int(user_id))
        )
        logger.debug(f"[InputStatusPlugin] 启动输入状态轮询 user_id={user_id}")

    @filter.on_llm_response()
    async def on_llm_response(self, event: AstrMessageEvent, resp):
        """LLM 响应完成后停止输入状态轮询"""
        if not self.enabled:
            return

        if self._stop_event and not self._stop_event.is_set():
            self._stop_event.set()

        if self._polling_task:
            self._polling_task.cancel()
            self._polling_task = None
            self._stop_event = None


async def initialize(context: Context, config: dict[str, Any]) -> InputStatusPlugin:
    """插件初始化入口"""
    return InputStatusPlugin(context, config)
