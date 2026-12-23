# 重大决策日志（Decisions）

> 仅记录跨任务、跨工种生效的锁定决策。局部实现细节留在对应任务卡中。

## DEC-001 · G0 原典与读音不可逾越红线
- **日期**：2026-12-23
- **决策人**：kobe zhong（终审批准） / 诗研（起草）
- **状态**：LOCKED
- **内容**：
  - 《鹿柴》原典对齐《全唐诗·卷128》及清·赵殿成《王右丞集笺注》。
  - 读音锁死：`鹿柴 Lù Zhài`（严禁读作 Lù Chái）、`返景 fǎn jǐng`（依现行统编教材口径，见 DEC-006）、`麏麚 jūn jiā`。
  - 字幕字形锁死：严禁将「返景」改为「返影」，严禁出现「青莓」等错字。
  - 史实遵循 A–E 五级真实性分级，正片史实旁白严禁采用 `[D]` 级民间附会点位。
- **依据**：`episodes/wang-wei-lu-zhai/research/archive.json`、`episodes/wang-wei-lu-zhai/research/full-dossier.md`

## DEC-002 · G1 美术交付必须附带真实视觉产出物
- **日期**：2026-12-23
- **决策人**：kobe zhong
- **状态**：LOCKED（永久规矩）
- **内容**：
  - **诗美** 的所有 LookDev / 美术规范交付禁止仅提交 JSON 或文字文档，必须附带高清参考图（16:9 PNG 实图）及可在浏览器直接打开的可视化 HTML 风格板，确保老板与下游能直观肉眼定调。
  - S01E01 视觉基调已锁定为 `STYLE-01`：「青绿靛蓝暗部（`#162A36`/`#2B463C`）× 3800K 夕阳琥珀金（`#E8A248`）」，宣纸白宋体字幕，低仰角夕阳，严禁甩镜/手持抖动/360° 炫技。
- **依据**：`style-bible/STYLE-01-tang-forest-celadon.json`、`episodes/wang-wei-lu-zhai/art/lookdev-board.html`

## DEC-003 · M03 分镜必须 24fps 高颗粒度细切
- **日期**：2026-12-23
- **决策人**：kobe zhong
- **状态**：LOCKED（永久规矩）
- **内容**：
  - 因后续采用 `24fps` 逐帧渲染，4 分钟成片不得粗切为十几镜；须细切至 **45–60 个精细镜头**（常规镜约 3–6 秒；必须留白的禅定长镜须细拆到每 2–3 秒一个逐拍关键帧），精确标注 `startFrame`–`endFrame`、前中后景调度、资产真值 ID、机位路径/缓动曲线、光雾微粒变化、旁白气口与字幕出入点，并附独立 HTML 可视化分镜总表。

## DEC-004 · 首集人审闸门与审批锁机制
- **日期**：2026-12-23
- **决策人**：kobe zhong
- **状态**：ACTIVE（首集 S01E01 生效）
- **内容**：
  - 首集制作过程中，诗研（G0）、诗美（G1）、诗导（G2）、诗声（G3）、诗境引擎试拍（G4/G5）等关键交付均须先交老板审阅拍板，待 `episode.json` 对应 gate 标记为 `approved` 后方可放行下游，避免大面积返工。
  - 上游文件发生修改时，通过 `scripts/review_fingerprint.py` 自动检测 `STALE` 并失效旧审批。
  - 流程与效果稳定后，由总指挥 Candyboy 自主把关。

## DEC-005 · 逐词锚定时间轴、像素级复检与根因诊断
- **日期**：2026-12-23
- **决策人**：kobe zhong
- **状态**：ACTIVE
- **内容**：
  - 视觉切点与字幕入出点采用**逐词锚定 + 向下取整到帧**（`floor(sec * fps)`），不再硬编码秒数；热词由 `phoneticGuard` 自动生成。
  - 成片送审前必须先经诗审跑通像素级复检三件套（`qc_render.py` / `motion_check.py` / `text_fit.py`）并输出单文件 `qa/review-sheet.html`。
  - 诗境引擎与诗审遇到同一缺陷连续 2 次修复无效时，强制冻结代码编辑，启用 `.agents/skills/poetry-rca/SKILL.md` 根因诊断流程。

## DEC-007 · 面向学生群体的分层叙事、弹性时长与纯净声景规范（2026-12-23）
- **决策**：
  1. **受众与叙事分层**：以学生群体为核心受众。启蒙/小学短诗（如《鹿柴》）采用轻盈故事化结构：**简单引入 → 清晰朗读 → 诗意画面 → 动人小故事/余韵**，避免冗长学术考据堆砌。
  2. **弹性时长**：启蒙/小学短诗总时长控制在 **90–120 秒**（《鹿柴》定为约 `105s`）；中长篇古诗词按篇幅与内容密度适当延长，不搞一刀切。
  3. **声音纯净度**：人声追求自然温暖讲故事质感、彻底去 AI 机械味；声景极简克制（仅留清透微风与留白处稀疏单音古琴），人声出现时背景大幅压低，杜绝音色杂乱。
- **审批人**：kobe zhong

## DEC-008: 锁定主配音音色与纯净播音母带链（2026-12-23）
- **决策**：正式锁定 `zh-CN-YunjianNeural` 纯净降噪润色版（验收样带：`episodes/wang-wei-lu-zhai/audio/auditions/sample-yunjian-clean.mp3`）为《诗境》项目默认主配音音色与播音母带基线。
- **参数基线**：叙事 `rate="-6%", pitch="-1Hz"`；诗句 `rate="-14%", pitch="-2Hz"`；按自然气口分段拼装。
- **母带链规范**：`80Hz` 高通 → `afftdn=nr=5:nf=-48:tn=1` 轻度降噪 → `200Hz +1.4dB` 微暖中低频 → `6.4kHz -2.4dB` 去齿音 → 柔和压缩 → 两遍线性响度统一（`-14.0 LUFS` ±0.5，True Peak ≤ `-1.5 dBFS`）；禁止杂乱多层背景音叠加，保持人声绝对清澈主角地位。

## DEC-009 · 正式启用火山引擎豆包语音合成大模型 2.0 分层双声线体系与额度监控规范（2026-12-23，取代 DEC-008）
- **决策**：正式停用免费 Edge-TTS（`DEC-008` 作废），全语料库（全唐诗宋词规模化生产）统一升级为 **火山引擎豆包语音合成大模型 2.0（`seed-tts-2.0`）** HTTP 单向流式接口（`POST https://openspeech.bytedance.com/api/v3/tts/unidirectional`，`X-Api-Key` 单头鉴权，原生 `48kHz` 16-bit PCM）：
  1. **分层声线架构（全语料库锁定）**：
     - **启蒙 / 小学段**（如《鹿柴》）：**`living-poem` 双声线启蒙版** — 叙事讲解用 **渊博小叔 2.0**（`zh_male_yuanboxiaoshu_uranus_bigtts`，`speech_rate=-4`），古诗正文朗诵用 **天才童声 2.0**（`zh_male_tiancaitongsheng_uranus_bigtts`，`speech_rate=-10`）。
     - **初高中及以上学段**：全片单人深读，采用 **渊博小叔 2.0**（`zh_male_yuanboxiaoshu_uranus_bigtts`）独立讲读。
  2. **`ban-ge/living-poem` 古诗停顿与纯净母带规范**：
     - 诗题、朝代、作者严格分开合成（朝代与作者之间留足 `~0.55s` 气口）；每段干声按 `-40 dBFS` 语音边界修剪并加 `12ms` 微淡入淡出，按镜头窗口精准落位。
     - 零激进降噪，仅做温和 `80Hz` 高通 + 立体声前置（`aformat=channel_layouts=stereo`）两遍线性 EBU R128 响度母带（`-14.0 LUFS` ±0.3，True Peak ≤ `-1.5 dBFS`）。
     - 极简干净成片混音仅在留白呼吸镜铺极轻山风与稀疏 D 宫单音古琴泛音，人声出现时平滑余弦压低至 `≤ -34 dB`（实测 `-36 dB`）。
  3. **原生正音字典锁定（遵循 DEC-006）**：
     - 统一通过 `additions.pronunciation_dict.tone` 精准锁音（不走 SSML、不增加计费字符、保持原典纯汉字与 `enable_subtitle: true` 原生字级时间戳），含 `鹿柴/(lu4)(zhai4)`、`柴就是/(zhai4)(jiu4)(shi4)`、`返景/(fan3)(jing3)`、`青苔/(qing1)(tai2)`、`辋川/(wang3)(chuan1)`、`复照/(fu4)(zhao4)`、`拂过/(fu2)(guo4)`。
  4. **试用额度持久化监控**：
     - 可复用 CLI `scripts/doubao_tts.py` 每次成功调用后自动采集服务端 `usage.text_words` 并原子写入 `flow/doubao-tts-usage.json`；默认 20,000 字符试用额度，累计达 **85%（17,000 字符）** 时在 stdout/stderr 触发 `QUOTA_ALERT_85` 预警。
- **验收样带**：`episodes/wang-wei-lu-zhai/audio/auditions/doubao-audition-3.mp3` 及完整 105s 母带 `vo-master-105s.mp3` / `preview-mix-105s.mp3`。
- **审批人**：kobe zhong

## DEC-010｜纯净底片管线与高对比度逐字变色卡拉OK字幕规范（2026-12-23）
- **决策**：
  1. **3D 底片与字幕解耦**：`viewer/v3.html` / `engine/director-v3.js` 新增 `?clean=1`（兼容 `?nosub=1`）参数，输出无底部字幕的纯净 3D 底片（保留片头竖排书法诗题印章、诗题卡、片尾落款及上下电影黑边），字幕统一由后期 FFmpeg + ASS 独立压制，调样式无需重渲 3D。
  2. **大幅字号与高对比防重叠**：
     - 字体采用 `Noto Serif CJK SC` Bold（叙事旁白 `46px`，古诗正文朗诵 `56px` @ 1280×720），单行不超过 18–20 字，手机端与桌面端均可轻松看清。
     - 底部叠加强平滑暗墨渐变托底 PNG（`scrim-bottom-720p.png`，`y=540..720` 从 0% 渐变至 ~70% 深墨 `#0A0E12`）+ 深墨描边（`Outline=2.8`）+ 柔和投影（`Shadow=1.8`），确保亮色远山天空与深色青苔树林下均零重叠、零糊字。
  3. **人声逐字变色高亮**：
     - 由可复用脚本 `scripts/build_karaoke_subtitles.py` 读取 `words.json` 精准字级时间戳与 `storyboard-5col.json` 标点，生成全片 ASS 卡拉OK字幕（`subtitles-karaoke.ass`），采用平滑扫色标签 `{\kf<cs>}`。
     - 配色遵循青绿唐风高对比方案：未读字为温润象牙白（`#EAE6DC`），人声读到实时渐变为暖唐金（`#FFD166`）。
- **审批人**：kobe zhong

## DEC-012｜v5「概念图先行 · 35mm 实拍质感」全库视觉制作标准（2026-12-23）
- **决策**：
  1. **概念图先行（Concept-First）像素真值管线**：每首古诗先由视觉团队按 35mm 胶片实拍自然光语法产出意境概念图（16:9）并经肉眼去塑料感抽检，再直接作为像素真值驱动下游 720p 图生视频（I2V，首帧锁定）与 2.5D 光学缓推，彻底告别纯程序化积木感与 CG 塑料光泽。
  2. **严格反 CG 提示词规范**：禁用 `volumetric god-rays` / `hyper-detailed` / `lush glowing` / `8k render` / `unreal engine` / `vibrant` 等合成味词汇；统一采用 **Kodak Vision3 500T 35mm 实地纪录片 / 东方艺术电影（侯孝贤《刺客聂隐娘》式克制自然光）** 语法，保留不对称自然构图、潮湿深色树皮、散落枯松针、斑驳野生青苔与灰白地衣。
  3. **防视觉疲劳剪辑与统一光学后期**：全片每 3.5–8.5 秒切换完全不同的秦岭/终南山实景机位与景别，配 `0.40s` 电影叠化转场（`xfade`）、统一 35mm 胶片后期（`saturation=0.92, contrast=1.03, noise=alls=3, vignette=PI/7`）及片尾 `2.0s` 随古琴余韵渐黑收尾，再叠加 `DEC-010` 纯净底片高对比逐字变色卡拉OK字幕与双声线定稿母带。
  4. **双版本交付规范**：统一输出高码率归档母版（`1280×720 @ 24fps`, H.264 CRF 17, AAC 192k, `+faststart`）与 `<50 MB` 手机预览版（CRF 21, AAC 160k, `+faststart`），并附全片逐镜抽帧质检接触表。
- **审批人**：kobe zhong
