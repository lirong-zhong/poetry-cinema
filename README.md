# 《诗境》Poetry Cinema

> 一首诗，一段人生，一个时代。让千年前的文字，重新成为眼前的世界。
> *One poem, one life, one era — turning thousand-year-old verse back into a world you can see.*

《诗境》是一个面向全中华古诗词库（`chinese-poetry/chinese-poetry`）的东方 35mm 电影级短片标准化生产系统，由 **总指挥 Candyboy + 7 位专业智能体** 按 12 模块（M01–M12 / G0–G6 质量闸门）协同生产。

Poetry Cinema is a standardized multi-agent production system adapting classical Chinese poetry into 35mm real-film aesthetic shorts — from textual scholarship and textbook-accurate pronunciation to dual-voice narration, Concept-First 35mm rendering, voice-synced karaoke subtitles, and automated QC.

![《鹿柴》v5 15 镜实拍质感终版接触表](episodes/wang-wei-lu-zhai/renders/v5-full-92s/v5-full-contact-sheet.png)

---

## 核心架构升级（v5 生产标准）

- **`DEC-006` 教材正音标准**：全库严格遵循现行统编/人教社中小学语文教材口径（如《鹿柴》：**鹿柴 `Lù Zhài`**、**返景 `fǎn jǐng`**、**复照 `fù zhào`**、**青苔 `qīng tái`**、**辋川 `Wǎngchuān`**）。
- **`DEC-007` & `DEC-009` 分级时长与豆包 2.0 双声线**：面向学生与诗词爱好者的启蒙/小学短诗采用 90–120 秒精炼叙事，使用豆包语音 Seed-TTS 2.0 双声线（**渊博小叔 2.0** 旁白讲解 + **天才童声 2.0** 诗文诵读，原生 `pronunciation_dict` 锁定古音）；初高中名篇 150–210 秒单声线沉稳演绎。
- **`DEC-010` 画面与字幕彻底解耦 + 逐字变色卡拉 OK**：渲染一律输出无字幕纯净底片（Clean Plate），后期由 `scripts/build_karaoke_subtitles.py` 基于 `words.json` 精准字级时间戳独立压制 `Noto Serif CJK SC Bold` 大字号字幕、平滑暗墨渐变托底（`scrim-bottom-720p.png`）与「象牙白 `#EAE6DC` → 盛唐暖金 `#FFD166`」逐字平滑高亮（`{\kf}`）。
- **`DEC-012` Concept-First 35mm 实拍双轨渲染管线**：彻底淘汰纯程序化积木 3D 与 CG 糖水塑料光——由 **诗美** 依据 `STYLE-01 v1.1.0` 先行产出 35mm Kodak Vision3 自然光实拍级意境概念图并通过 6 项反 CG 门禁，再由 **诗境引擎** 直驱 **I2V 概念图生视频 + 2.5D 超采样光学缓推 + 统一 35mm 胶片光学后期**（`scripts/render_v5_episode.py`），每 4–7 秒切换景致与景别，零视觉疲劳。

---

## S01E01 首发成品：唐·王维《鹿柴》（已通过 G0–G6 全部终审）

| 指标 | 实测结果 |
|---|---|
| 成片路径（手机预览版） | [`episodes/wang-wei-lu-zhai/output/lu-zhai-v5-mobile-preview.mp4`](episodes/wang-wei-lu-zhai/output/lu-zhai-v5-mobile-preview.mp4) (`31.81 MB`, `<50 MB`) |
| 归档母版（本地高码率） | `episodes/wang-wei-lu-zhai/output/lu-zhai-v5-archive-720p.mp4` (`57.83 MB`, CRF 17, git-ignored) |
| 规格与时长 | `92.333s`（`2,216` 帧 @ `24fps`），`1280×720` H.264 `yuv420p` + AAC `48kHz` 立体声 |
| 镜头与防疲劳节奏 | **15 个完全不重复的 35mm 秦岭/终南山实拍场景**，平均换景间隔 `5.99s`，`0.40s` 电影叠化，片尾 `2.0s` 古琴淡出黑场 |
| 响度与质检 | `-14.1 LUFS` / True Peak `-0.5 dBTP` / 闪帧 `0` / 静帧 `0` / 字幕对比度平均 `15.4:1`（`scripts/qc_render.py --strict-gates` 全项 PASS） |
| 终审归档报告 | [`episodes/wang-wei-lu-zhai/qa/M07-v5-final-qa-archive.md`](episodes/wang-wei-lu-zhai/qa/M07-v5-final-qa-archive.md) |

---

## 12 模块标准流水线 & 多智能体分工

![《诗境》12 模块标准流水线架构协作图 v5](pipeline/preview-v5.png)

- **总指挥 Candyboy**：总调度、版本决策、用户验收与 GitHub 发布
- **诗研 · Poetry Scholar（M01）**：原典校勘、异文核对、统编教材古音标注（`phoneticGuard`）与 A–E 级史料考据
- **诗美 · Poetry LookDev（M12 / M08）**：东方美学风格真值库（`STYLE-01 v1.1.0`）与 `DEC-012` 35mm 实拍意境概念图主导产出与把关
- **诗导 · Poetry Director（M02 / M03）**：分级时长剧本、旁白诵读词与 24fps 精细 5 列分镜协议（`storyboard-5col.json`）
- **诗声 · Poetry Audio（M06）**：先声后画、豆包 Seed-TTS 2.0 双声线配音、古音强制校正、`-14 LUFS` 混音与 `words.json` 逐字时间轴
- **诗境引擎 · Poetry Engine（M05 / M11）**：通用 v5 概念图直驱渲染与合成引擎（`scripts/render_v5_episode.py`：双轨 I2V/2.5D + 35mm 光学后期 + `DEC-010` 字幕压制 + 双版导出）
- **诗审 · Poetry QA & Cut（M04 / M05 / M07）**：独立质量门禁（`docs/M05-M07-quality-gates.md`、`scripts/qc_render.py --strict-gates`）、两遍回看终审与双版本交付归档
- **诗枢 · Poetry Pipeline（M10 / M09）**：12 模块协作架构图（`pipeline/architecture-graph.html`）、交接协议（`docs/bot-handoff-protocol.md`）与哈希一致性校验（`pipeline/validate.mjs`）

---

## 目录结构 / Repository Layout

| Path | 内容 / Contents |
|---|---|
| `pipeline/` | 12 模块架构图（`architecture-graph.html`、`pipeline-graph.json`、`preview-v5.png`、`validate.mjs`） |
| `docs/` | 协作交接协议（`bot-handoff-protocol.md`）与 M05/M07 质量闸门清单（`M05-M07-quality-gates.md`） |
| `flow/` | 全局项目状态（`project.json`）、决策账本（`decisions.md` `DEC-001`–`DEC-012`）与 TTS 额度台账 |
| `style-bible/` | `STYLE-01` 青绿山水与 `DEC-012` 35mm 实拍风格真值规范（`.json` & `.md` v1.1.0） |
| `scripts/` | 通用生产工具：`render_v5_episode.py`、`build_karaoke_subtitles.py`、`doubao_tts.py`、`qc_render.py`、`resolve_word_cues.py` 等 |
| `episodes/<slug>/` | 单集全生命周期资产：`research/`、`art/`、`screenplay/`、`audio/`、`qa/`、`output/` |
| `engine/` `render/` `viewer/` | 早期 Three.js 离线渲染引擎与预演查看器（保留作技术演进参考） |

---

## 快速上手 / Quick Start

```bash
# 1. 校验 12 模块流水线与产物哈希一致性
node pipeline/validate.mjs

# 2. 生成全集 DEC-010 逐字变色卡拉 OK 字幕与底部暗墨托底
python3 scripts/build_karaoke_subtitles.py

# 3. 校验并运行通用 v5 概念图直驱渲染引擎
python3 scripts/render_v5_episode.py scripts/examples/lu-zhai-v5.manifest.json --validate-only
python3 scripts/render_v5_episode.py scripts/examples/lu-zhai-v5.manifest.json

# 4. 运行 M05/M07 严格门禁质检（含 DEC-010 字幕对比度与 DEC-012 实拍/换景节奏校验）
python3 scripts/qc_render.py episodes/wang-wei-lu-zhai/output/lu-zhai-v5-mobile-preview.mp4 \
  --subtitles episodes/wang-wei-lu-zhai/audio/subtitles-karaoke.ass \
  --strict-gates
```

> **安全说明**：原始渲染帧、WAV 中间文件与 >50 MB 本地高码率母版默认不入库，可由流水线一键重建。API 密钥（如 `VOLC_SPEECH_API_KEY`）仅通过环境变量注入，切勿提交到仓库。
