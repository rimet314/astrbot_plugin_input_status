# 输入状态显示插件

机器人 思考时，给对方显示"正在输入中"状态，避免对方以为你消失了。

## 支持平台

仅支持 aiocqhttp（NapCat / LLOneBot），仅私聊生效。

## 原理

监听 `on_llm_request` 启动轮询，持续调用 `set_input_status` API；收到 `on_llm_response` 后停止。
