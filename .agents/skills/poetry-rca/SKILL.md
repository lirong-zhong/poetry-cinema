---
name: poetry-rca
description: 诗境项目专属工程根因诊断规范（适配 review-cy 方法论），面向诗境引擎（Three.js/GLSL/Blender GLB/无头采集/FFmpeg）与诗审（像素级复检）。同一症状连续修复 2 次无效时强制触发，停止补丁循环，以因果链定位根因。
---

# poetry-rca · 诗境工程根因诊断规范

## 0. 强制触发条件（冻结补丁循环）
当 **诗境引擎** 或 **诗审** 在以下任一环节中，**针对同一症状连续 2 次修改仍未彻底解决**（或修好 A 导致 B 回归）：
- Three.js 场景搭建 / 相机路径 / 景深 / 雾效 / 体积光
- GLSL 片元或顶点着色器（闪烁、噪点、色偏、ACES 色调映射异常）
- Blender GLB 资产导出与材质导入（法线翻转、粗糙度/金属度漂移、UV 错位、Scale 异常）
- 无头浏览器 GPU / SwiftShader 逐帧采集（黑帧、闪帧、静帧卡死、帧率漂移、OOM）
- FFmpeg 合成、音画同步、LUFS 响度与字幕压制

**必须立即冻结代码与参数编辑**，禁止第 3 次盲目打补丁，按以下 6 步完成诊断报告后再动手修复。

---

## 1. 修复尝试账本（Attempt Ledger）
先如实列出此前每一次失败尝试，防止原地打转：
| 次序 | 修改对象与改动 | 预期效果 | 实测结果（附帧号/日志/指标） | 暴露的新事实 |
| :--- | :--- | :--- | :--- | :--- |
| #1 | ... | ... | ... | ... |
| #2 | ... | ... | ... | ... |

---

## 2. 失败契约（Failure Contract）
用可证伪的量化语言写死「什么是错、什么是对」：
- **预期不变量（Expected Invariant）**：例如「`SHOT-14` 在 `t=192.0s–204.0s`（帧 `4608–4896`）内，帧间像素平均绝对差 `MAD <= 0.8/255`，且无单帧亮度突变 `>15/255`」。
- **实际观测（Observed Behavior）**：精确到帧号、像素均值、FFprobe 指标或 WebGL 报错。
- **最小复现命令（Minimal Repro）**：一条可稳定复现问题的单镜头或 2 秒切片命令。

---

## 3. 最小渲染管线状态模型（Minimal Pipeline Model）
画出数据从源头到成片的实际流转边界，标出**第一个非法状态（First Invalid State）**出现的位置：
```
[storyboard-5col.json / cues.resolved.json]
   → [1. 协议与时间轴解析层]
   → [2. Blender GLB 资产与材质层]
   → [3. Three.js 场景与相机插值层]
   → [4. GLSL 着色器与后处理层]
   → [5. Headless Chrome / SwiftShader 抓帧层]
   → [6. FFmpeg 编码 / 混音 / 字幕合成层]
```

---

## 4. 可证伪假设与区分实验（Hypotheses + Discriminators）
列出至少 2–3 个互相竞争的假设，并为每个假设设计**一次实验即可证伪**的区分判据：
- **H1（例：GLSL 伪随机种子未绑定 `frameIndex` 导致静镜噪点抖动）**
  - **区分实验**：将片元着色器中 `uTime` 固定为常量重渲 10 帧，跑 `motion_check.py`。
  - **判据**：若 `MAD` 骤降至 `<0.3/255`，则证实 H1；若仍抖动，则排除 H1。
- **H2（例：SwiftShader 帧缓冲在 `requestAnimationFrame` 未等待纹理上传完成即截屏）**
  - **区分实验**：在 `capture.mjs` 抓帧前插入 `gl.finish()` 与双重 `rAF` 等待。
  - **判据**：若黑帧/残帧归零，则证实 H2。

---

## 5. 六层归因判定（6-Layer Diagnosis）
明确指出根因属于哪一层，拒绝把上游错误留在下游兜底：
1. **L1 协议与时间轴层**：帧号换算错位、非 `floor(sec*fps)` 导致切点晚一帧、轨道关键帧断裂。
2. **L2 资产与材质层**：GLB 法线/切线空间错误、色彩空间未标 Linear/sRGB、贴图未打包。
3. **L3 场景与相机层**：相机缓动导数不连续、near/far 裁剪面精度不足导致 Z-fighting。
4. **L4 着色器与渲染层**：精度溢出（`mediump`）、非确定性随机源、体积光步进带状伪影。
5. **L5 无头采集与环境层**：SwiftShader 内存泄漏、Canvas 尺寸与 DPR 缩放不匹配、异步加载竞态。
6. **L6 编码与音画合成层**：CRF/GOP 导致关键帧呼吸效应、CFR/VFR 混用致音画漂移、字体回退。

---

## 6. 分层修复与防复发（CONTAINMENT / ROOT_CORRECTION / PREVENTION）
诊断报告必须显式拆成三栏，禁止把临时止血伪装成根治：
- **CONTAINMENT（临时止血，可选）**：若需先出审片预览，说明降级手段及其清理期限。
- **ROOT_CORRECTION（根因修正，必选）**：在「第一个非法状态」产生层直接消除故障源。
- **PREVENTION（防复发护栏，必选）**：将检测条件沉淀进 `qc_render.py` / `motion_check.py` / `check_episode.py` 或渲染前断言，**并将完整案例追加记录到 `flow/踩坑记录.md`**。
