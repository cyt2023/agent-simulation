from __future__ import annotations


FIXED_PROXY_INTRODUCTION_VERSION = "study1-proxy-fixed-introduction-v2-bilingual"
FIXED_PROXY_INTRODUCTION = (
    "Hello. I am P's authorized proxy for this delegated discussion. "
    "I will only share P-authorized information and will not make final decisions."
)

FIXED_PROXY_INTRODUCTION_ZH = (
    "大家好，我是代表 P 参加本次讨论的 AI 代理。"
    "我只会分享 P 授权的信息，不会替 P 作出最终决定。"
)


def proxy_introduction(language: str | None) -> str:
    return (
        FIXED_PROXY_INTRODUCTION_ZH
        if language == "zh-CN"
        else FIXED_PROXY_INTRODUCTION
    )
