from __future__ import annotations

import json
import re
from typing import Any

ARTIFACT_TYPES = ("chapter", "episode_intro", "quote_candidates", "clip_script")

ARTIFACT_TYPE_LABELS = {
    "chapter": "章节",
    "episode_intro": "节目介绍",
    "quote_candidates": "金句候选集",
    "clip_script": "切片脚本",
}

SENSITIVE_MARKER_RE = re.compile(r"\[FLAG:[a-z_]+\]")


def scan_sensitive_flags(content: dict[str, Any]) -> int:
    serialized = json.dumps(content, ensure_ascii=False, sort_keys=True)
    return len(SENSITIVE_MARKER_RE.findall(serialized))


def generate_content(
    artifact_type: str,
    project_name: str,
    guest_display_name: str,
    version: int,
) -> tuple[str, dict[str, Any]]:
    if artifact_type == "chapter":
        title = f"{project_name} · 第 {version} 章"
        body = (
            f"本章记录嘉宾 {guest_display_name} 的一次内部分享，把一场线下路演拆成三段可复用内容。"
            "[FLAG:contact_info] 文中出现的联系方式均为虚构内容，仅用于演示敏感标记统计。"
        )
        return title, {"heading": title, "body": body, "word_count": 860, "scene_count": 3}
    if artifact_type == "episode_intro":
        title = f"{project_name} · 第 {version} 期节目介绍"
        body = (
            f"本期由嘉宾 {guest_display_name} 讲述会员空间的资源连接实践，"
            "包含三个现场案例与一段问答，适合作为节目页的简介文案。"
        )
        return title, {"intro": body, "duration_minutes": 42, "tags": ["会员空间", "资源连接"]}
    if artifact_type == "quote_candidates":
        title = f"{project_name} · 第 {version} 组金句候选"
        candidates = [
            {"text": "把一次路演拆成三份可复用的内容资产", "score": 0.91},
            {"text": "复核不是盖章，而是一条可回溯的决策链 [FLAG:private_quote]", "score": 0.88},
            {"text": "先审核再发布，是对嘉宾最基本的尊重 [FLAG:external_link]", "score": 0.83},
        ]
        return title, {"candidates": candidates, "selection_hint": "取前两条"}
    if artifact_type == "clip_script":
        title = f"{project_name} · 第 {version} 版切片脚本"
        shots = [
            {"no": 1, "visual": "舞台全景推近", "line": "欢迎来到本期内部分享", "seconds": 8},
            {"no": 2, "visual": "嘉宾中景", "line": "我们把一场活动拆成三段内容 [FLAG:guest_phone]", "seconds": 15},
            {"no": 3, "visual": "字幕板", "line": "完整版见会员空间知识库", "seconds": 6},
        ]
        return title, {"shots": shots, "total_seconds": 29, "cta": "预约下一期"}
    raise ValueError(f"unsupported artifact_type: {artifact_type}")


def render_publish_markdown(artifact_type: str, content: dict[str, Any], title: str) -> str:
    if artifact_type == "chapter":
        return f"# {title}\n\n{content.get('body', '')}\n"
    if artifact_type == "episode_intro":
        return f"# {title}\n\n{content.get('intro', '')}\n"
    if artifact_type == "quote_candidates":
        lines = [f"# {title}", ""]
        for item in content.get("candidates", []):
            lines.append(f"- {item['text']}")
        return "\n".join(lines) + "\n"
    if artifact_type == "clip_script":
        lines = [f"# {title}", "", "| 镜头 | 画面 | 台词 | 秒数 |", "| --- | --- | --- | --- |"]
        for shot in content.get("shots", []):
            lines.append(
                f"| {shot['no']} | {shot['visual']} | {shot['line']} | {shot['seconds']} |"
            )
        return "\n".join(lines) + "\n"
    raise ValueError(f"unsupported artifact_type: {artifact_type}")
