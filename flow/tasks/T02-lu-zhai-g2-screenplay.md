# T02 · S01E01《鹿柴》G2 剧本与 24fps 精细化分镜（v2）

- **状态**：`in-progress`
- **所属剧集 / 闸门**：`S01E01` / `G2`
- **负责人**：诗导 · Poetry Director
- **最近更新**：2026-12-23
- **下一步**：待诗导交付 45–60 镜精细化 v2 剧本、5 列分镜协议与 HTML 可视化分镜总表后，先交老板审阅拍板，再放行给诗声（G3）。

## 1. 派单指针与验收标准
- **上游真值指针**（只读）：
  - `episodes/wang-wei-lu-zhai/research/archive.json`
  - `episodes/wang-wei-lu-zhai/research/full-dossier.md`
  - `style-bible/STYLE-01-tang-forest-celadon.json`
  - `episodes/wang-wei-lu-zhai/art/asset-bible.json`
  - `episodes/wang-wei-lu-zhai/art/lookdev-board.html`
- **本次目标与边界**：
  - 将初版 18 镜细化升级为 **45–60 个精细镜头**（每镜约 3–6 秒，禅定长镜拆至每 2–3 秒一个逐拍关键帧），精确标注 `24fps` `startFrame`–`endFrame`、前中后景调度、资产真值 ID、相机路径/缓动曲线、光雾微粒变化、旁白气口与字幕出入点。
  - 严禁修改上位 Demo 文件（`episodes/wang-wei-lu-zhai/storyboard.json` 及 `output/lu-zhai-demo.mp4`）。
- **必须产出的文件路径**：
  - `episodes/wang-wei-lu-zhai/screenplay/script-4min.md`
  - `episodes/wang-wei-lu-zhai/screenplay/storyboard-5col.json`
  - `episodes/wang-wei-lu-zhai/screenplay/storyboard-viewer.html`
- **硬性验收标准**：
  - [ ] 镜头数达到 45–60 镜（含 24fps 精确帧区间）
  - [ ] 100% 绑定 `STYLE-01` 与 `AST-LZ-01`–`AST-LZ-07` 真值资产，零镜头速度红线违规
  - [ ] 零「返影」/「青莓」错字，零 `[D]` 级伪考古史实旁白
  - [ ] 附带浏览器直接可看的 HTML 可视化分镜总表
  - [ ] 获老板 kobe zhong 明确批准后方可放行诗声

## 2. 6 字段标准化交接汇报（待诗导交付时补全）
1. **做了什么**：（进行中：正在按 `DEC-003` 从 18 镜升级为 45–60 镜精细化 v2）
2. **为什么这么做**：见 `PIT-005` 与 `DEC-003`。
3. **对上游需求与约束的理解**：24fps 逐帧渲染要求极高颗粒度的镜头与关键帧定义。
4. **实际产出（精确路径）**：待交付。
5. **遇到的问题与解决方式**：初版 18 镜颗粒度过粗已退回细化。
6. **下一步与待审事项**：交付后由 Candyboy 校验并转交老板审阅。

## 3. 诚实验证状态
- [ ] **已抽帧**
- [ ] **已观看运动**
- [ ] **已听音轨**
- [ ] **老板认可**
