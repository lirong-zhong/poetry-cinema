# T01 · S01E01《鹿柴》G0 考据与 G1 美术定调

- **状态**：`done`
- **所属剧集 / 闸门**：`S01E01` / `G0 & G1`
- **负责人**：诗研 · Poetry Researcher（G0）、诗美 · Poetry LookDev（G1）
- **最近更新**：2026-12-23
- **下一步**：已归档放行，下游 G2（诗导）按只读真值引用。

## 1. 派单指针与验收标准
- **上游真值指针**：
  - `episodes/wang-wei-lu-zhai/poem.json`
  - `episodes/wang-wei-lu-zhai/output/lu-zhai-demo.mp4`（仅作历史参照）
- **必须产出的文件路径**：
  - `episodes/wang-wei-lu-zhai/research/archive.json`
  - `episodes/wang-wei-lu-zhai/research/full-dossier.md`
  - `style-bible/STYLE-01-tang-forest-celadon.json`
  - `style-bible/STYLE-01-tang-forest-celadon.md`
  - `episodes/wang-wei-lu-zhai/art/asset-bible.json`
  - `episodes/wang-wei-lu-zhai/art/lookdev/plate-01-forest-godrays.png`
  - `episodes/wang-wei-lu-zhai/art/lookdev/plate-02-moss-rock-macro.png`
  - `episodes/wang-wei-lu-zhai/art/lookdev/plate-03-tang-wooden-fence.png`
  - `episodes/wang-wei-lu-zhai/art/lookdev/plate-04-wide-valley-mist.png`
  - `episodes/wang-wei-lu-zhai/art/lookdev-board.html`
- **硬性验收标准**：
  - [x] 原典校勘、A–E 分级与正音红线无疏漏
  - [x] 4 张 16:9 高清 LookDev 实图 + 独立 HTML 风格板可直观验收
  - [x] 老板 kobe zhong 明确批准

## 2. 6 字段标准化交接汇报
1. **做了什么**：完成《鹿柴》全本考据档案（258 行）与 A–E 分级数据库；完成 `STYLE-01` 美术规范、7 大核心资产真值表，并按老板退修意见补齐 4 张 1280×720 电影级 LookDev 参考图及交互式 HTML 风格板。
2. **为什么这么做**：锁死古籍读音字形与青绿幽林 × 3800K 夕阳视觉基调，防止下游剧本、配音、3D 渲染发生风格与史实漂移。
3. **对上游需求与约束的理解**：严禁擅改原诗字形（不得改「返影」），美术交付必须提供直观可视成品而非纯 JSON。
4. **实际产出（精确路径）**：见上方 10 个已落盘文件。
5. **遇到的问题与解决方式**：首轮美术仅交文字/JSON 无法肉眼判断（见 `PIT-004`），已补交 4 张实图与 HTML 风格板并固化为 `DEC-002`。
6. **下一步与待审事项**：G0 与 G1 已于 2026-12-23 获老板批准，`episode.json` 对应 gate 已更新为 `approved`。

## 3. 诚实验证状态
- [x] **已抽帧**（4 张 16:9 LookDev 参考图与 HTML 风格板已逐张肉眼检查）
- [ ] **已观看运动**（G0/G1 为静态考据与美术定调阶段，不涉及动态成片）
- [ ] **已听音轨**（G0/G1 阶段不涉及音轨）
- [x] **老板认可**（2026-12-23 kobe zhong 明确回复：「诗美这版视觉定调和诗研考据都过关，继续往下推」）
