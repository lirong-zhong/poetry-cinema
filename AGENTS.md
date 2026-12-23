# 诗境 · Poetry Cinema — 仓库入口索引

> 本文件仅作路由与索引，不重复写业务规则或设计正文。所有事实与规范以指针指向的唯一真值文件为准。

## 1. 控制面（Control Plane）
- 机读工作室与剧集注册表：`flow/project.json`
- 重大架构与创作决策日志：`flow/decisions.md`
- 工程与审片试错台账：`flow/踩坑记录.md`
- 任务卡模板与活跃任务：`flow/tasks/TEMPLATE.md`、`flow/tasks/`

## 2. 协作与专项技能（Protocols & Skills）
- 6 位专家统一指针派发与 6 字段交接规范：`docs/bot-handoff-protocol.md`
- 工程根因诊断技能（诗境引擎 & 诗审强制遵守）：`.agents/skills/poetry-rca/SKILL.md`
- M05/M07 质量闸门清单（v5，含 DEC-010 与 DEC-012 强制把关）：`docs/M05-M07-quality-gates.md`

## 3. 自动化校验与 QA 脚本（`scripts/`）
- 控制面与剧集审批闸门校验：`scripts/check_episode.py`
- 语音正音热词表生成：`scripts/build_hotwords.py`
- 逐词锚定帧级时间轴解析：`scripts/resolve_word_cues.py`
- 上游依赖新鲜度指纹校验：`scripts/review_fingerprint.py`
- 单文件 HTML 图文审片表生成：`scripts/build_review_sheet.py`
- 成片像素级与 DEC-010/DEC-012 复检（码率/响度/闪帧/静帧/字幕对比度与截断/35mm质感与4-7s景致节奏）：`scripts/qc_render.py`
- 镜头运动量与静镜稳定性实测：`scripts/motion_check.py`
- 真实字体双画幅字幕宽度实测：`scripts/text_fit.py`

## 4. 活跃剧集（Active Episodes）
- **S01E01 唐·王维《鹿柴》**：
  - 剧集契约与审批锁：`episodes/wang-wei-lu-zhai/episode.json`
  - 原诗元数据：`episodes/wang-wei-lu-zhai/poem.json`
  - 诗研考据（G0 已批准）：`episodes/wang-wei-lu-zhai/research/archive.json`、`episodes/wang-wei-lu-zhai/research/full-dossier.md`
  - 诗美规范与视觉参考（G1 已批准）：`style-bible/STYLE-01-tang-forest-celadon.json`、`episodes/wang-wei-lu-zhai/art/asset-bible.json`、`episodes/wang-wei-lu-zhai/art/lookdev-board.html`
  - 诗导分镜（G2 细化中）：`episodes/wang-wei-lu-zhai/screenplay/`
  - 诗声热词与音频：`episodes/wang-wei-lu-zhai/audio/`
  - 诗审审片表与指纹：`episodes/wang-wei-lu-zhai/qa/`
  - Demo 参照成片（只读）：`episodes/wang-wei-lu-zhai/output/lu-zhai-demo.mp4`
