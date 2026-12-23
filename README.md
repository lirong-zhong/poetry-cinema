# 《诗境》Poetry Cinema

> 一首诗，一段人生，一个时代。让千年前的文字，重新成为眼前的世界。
> One poem, one life, one era — turning thousand-year-old verse back into a world you can see.

《诗境》把中国古典诗词改编为东方电影级短片：考据 → 剧本分镜 → 配音 → 3D 渲染 → 质检剪辑，全流程标准化、可规模化到全唐诗宋词。
Poetry Cinema adapts classical Chinese poems into cinematic shorts through a standardized, scalable pipeline.

## 12 模块标准流水线 / M01–M12 Pipeline
M01 诗作考据 Research · M02 美术与空间资产 Art & Asset Bible · M03 风格定调 LookDev · M04 剧本与分镜 Screenplay & Storyboard · M05 镜头协议 Shot DSL · M06 配音与混音 Voice & Mix · M07 逐词时间轴 Word Timing · M08 3D 场景搭建 Scene Build · M09 镜头渲染 Shot Render · M10 逐镜质检 Shot QA · M11 剪辑成片 Edit & Conform · M12 交付归档 Delivery
(详见 / see `pipeline/`, `flow/`, `docs/`)

## 7 智能体协作 / 7-Agent Collaboration
总指挥 Candyboy (orchestration) · 诗考 Research · 诗美 Art Direction · 诗导 Director (script & storyboard) · 诗声 Audio · 诗境引擎 Engine (Three.js render) · 诗审 QA & Cut.

## 目录 / Layout
| Path | 内容 / Contents |
|---|---|
| `engine/` `render/` `viewer/` | Three.js 渲染引擎、渲染器与预览器 / engine, renderer, viewer |
| `scripts/` | 流水线工具（热词、逐词对齐、TTS 等）/ pipeline tools |
| `pipeline/` `flow/` `docs/` | 模块规范与流程 / module specs & flow |
| `style-bible/` | STYLE-01 青绿山水视觉规范 / visual style bible |
| `episodes/<slug>/` | 单集：research, art, screenplay, audio, qa, output |

## S01E01 唐·王维《鹿柴》 (vertical slice)
`episodes/wang-wei-lu-zhai/`：学生启蒙版，24 镜分镜（`screenplay/storyboard-5col.json`、`script-4min.md`、`storyboard-viewer.html`），豆包语音 2.0 双声线配音（`audio/preview-mix-v3-tight.mp3`，92.3s），LookDev 定调图与质检报告。正音口径：鹿柴 Lù Zhài、返景 fǎn jǐng。

## 使用 / Usage
```bash
npm install
```
原始帧与 WAV 中间文件不入库，可由流水线重建。Raw frames and WAV intermediates are git-ignored and rebuildable.
API 密钥通过环境变量提供（如 `VOLC_SPEECH_API_KEY`），切勿提交。Provide API keys via env vars; never commit them.
