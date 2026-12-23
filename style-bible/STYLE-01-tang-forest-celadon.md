# STYLE-01 「青绿幽林 · 电影写意写实」风格规范（简明速查版）

- **风格编号**：`STYLE-01-tang-forest-celadon`（`v1.1.0` · 含 **DEC-012** 35mm 实拍概念图管线升级）
- **状态**：`LOCKED_READ_ONLY`（唯一只读共享风格真值，严禁下游擅自漂移）
- **生效决议**：`DEC-006`（读音口径）、`DEC-010`（字幕与遮罩）、**`DEC-012`（v5 及第 2 首诗起概念图先行 · 35mm 实拍质感管线）**
- **维护角色**：诗美 · Poetry LookDev（M12）
- **机读完整版**：`/workspace/poetry-cinema-demo/style-bible/STYLE-01-tang-forest-celadon.json`
- **适用范围**：《诗境》S01E01 唐·王维《鹿柴》及同类盛唐山水田园幽林题材
- **下游调用方**：诗导（M01–M03）、诗境引擎（M04–M06）、诗审（G4/G5/G7）、诗音

> **DEC-012 最高优先级声明**：自 v5 及第 2 首诗（S01E02）起，全面采用**「概念图先行 · 35mm 实拍质感管线」**——以 Kodak Vision3 实地自然光电影摄影语法（参考侯孝贤《刺客聂隐娘》与真实秦岭/终南山纪录片质感）作为最高视觉真值，彻底摒弃 CG 塑料感与过度丁达尔糖水光。下文一至五节中的 Three.js/WebGL 引擎参数（如 `uGodRayIntensity`）仅作既有引擎向后兼容保留，新剧集 Concept-First 出图一律以**第六节 DEC-012 规范**为准。

---

## 一、核心美学与色板速查表

> **核心对撞轴**：冷调青绿/石青幽暗林影（`195°–215°`） ↔ **3800K 夕阳琥珀金**斜照返光（`30°–42°`）；场景最高饱和度不超过 `0.62`，ACESFilmic 电影色调映射（默认曝光 `uExposure = 1.08`，区间 `0.95–1.18`）。

### 1.1 冷调阴影与环境基底

| 色号 | 名称 | Hex | 线性 RGB（引擎参考） | 核心用途 |
| :--- | :--- | :---: | :--- | :--- |
| `PAL-COOL-01` | 深林墨底 | `#05080A` | `(0.0015, 0.0027, 0.0037)` | 画幅遮幅、极暗暗部基底（禁纯黑 `#000000`） |
| `PAL-COOL-02` | 幽谷靛蓝 / 石青暗部 | `#162A36` | `(0.0086, 0.0232, 0.0369)` | 背光树干暗面、背阴岩壁、远山层叠暗影 |
| `PAL-COOL-03` | 青绿雾底 | `#2E4D59` | `(0.12, 0.22, 0.27)` | 背阳面空气透视雾效（`fogCol` 冷端锚点） |
| `PAL-COOL-04` | 矿石青绿 / 幽林冷灰绿 | `#2B463C` | `(0.0242, 0.0612, 0.0452)` | 背阴油松/华山松针叶、冷调竹林、阴影青苔底色 |
| `PAL-COOL-05` | 湿润花岗岩灰青 | `#3E4A4B` | `(0.0482, 0.0685, 0.0704)` | 秦岭北麓湿润花岗岩/片麻岩体表 |

### 1.2 暖调主光、高光与文字色

| 色号 | 名称 | Hex | 线性 RGB（引擎参考） | 核心用途 |
| :--- | :--- | :---: | :--- | :--- |
| `PAL-WARM-01` | **3800K 夕阳琥珀金** | `#E8A248` | `(0.807, 0.361, 0.065)` | 低仰角夕阳主光、边缘轮廓光、暖色温总锚点 |
| `PAL-WARM-02` | 斜阳暖橙金（光束外晕） | `#F2A852` | `(1.0, 0.64, 0.28)` | 柔和斜阳散射外晕；迎光雾效暖端线性 `(0.76, 0.50, 0.30)` |
| `PAL-WARM-03` | 返景流金（光斑核心） | `#FBE3A4` | `(1.0, 0.88, 0.58)` | 日暮微弱暖光斑核心、极微面积湿苔反光 |
| `PAL-WARM-04` | 苔面透射暖绿 | `#788F3C` | `(0.1878, 0.2747, 0.0452)` | 被夕阳「复照」点亮的青苔次表面暖绿（禁荧光绿） |
| `PAL-WARM-05` | 宣纸暖象牙白 | `#F6EFE2` | `(0.9216, 0.8632, 0.7605)` | 片名书法、原诗字幕、落款主色 |
| `PAL-ACCENT-01` | 印泥朱砂 | `#A83228` | `(0.3916, 0.0319, 0.0212)` | 仅限「诗境」闲章印鉴，严禁进入自然场景 |

**禁用色红线**：严禁荧光草绿/霓虹色、现代赛博青/洋红、发闷死灰、纯数码黑 `#000000` 与纯数码白 `#FFFFFF`。

---

## 二、光色与雾效参数区间

- **太阳角度（`uSunDir`）**：低仰角 **`8.0°–15.0°`**（默认 `8.34°`，引擎默认向量 `normalize(-0.37, 0.145, -0.92)`），西偏南斜切山谷（方位角 `190°–235°`）。
- **主光色温与光比**：主光 **`3800K`**（允许区间 `3500K–4100K`），明暗光比 `4:1–8:1`；冷天光 `#3C5E6B` 填补暗部细节。
- **体积光束（`uGodRayIntensity` — DEC-012 修订）**：既有 WebGL 引擎兼容值默认 `0.85`（区间 `0.45–1.05`，Mie `g = 0.70–0.86`，单束不透明度 `≤ 0.18`）。**依 DEC-012，概念图先行与 35mm 实拍质感管线一律降级舞台化体积光束**，严禁刻意制造夸张丁达尔光柱或糖水光晕，仅保留真实林冠缝隙透出的克制斜阳斑驳与自然山岚散射。
- **雾效密度（`uFogDensity`）**：指数空气透视（兼容 `FogExp2`），默认 **`0.010`**（允许区间 **`0.006–0.018 m⁻¹`**），最大不透明度封顶 `0.94`；背阳呈青绿 `(0.12, 0.22, 0.27)`，迎光向暖金 `(0.76, 0.50, 0.30)` 柔和过渡。
- **三层景深分层**：前景 `0–8m`（雾 <12%，微距锐利）→ 中景 `8–35m`（雾 12%–55%，林径与斜阳斑驳舞台）→ 远景 `35–220m`（雾 55%–94%，秦岭重峦青绿剪影）。

---

## 三、镜头语言与红线

- **焦段与推进节奏**：垂直 FOV `26°–48°`（等效 `28mm–85mm`，微距可至 `100mm`），遵循「广角入空山（42°–48°）→ 中焦穿深林（34°–40°）→ 长焦观青苔（26°–32°）」的收束逻辑。
- **允许运动**：缓慢前推、微幅平漂、缓升/缓降、禅定静镜；最大平移速度 `≤ 1.8 m/s`，最大角速度 `≤ 4.5°/s`，缓动曲线限 `smoothstep / easeInOutSine / easeInOutCubic / easeOutSine`，呼吸感振幅 `≤ 0.022m`。
- **构图法则**：留白面积 `≥ 35%`，融合郭熙「三远法」与前景自然遮挡框景。
- **镜头红线（一票否决）**：
  1. 严禁快速甩镜（Whip Pan）与急推急拉（Crash Zoom）；
  2. 严禁现代手持抖动（Handheld Jitter）；
  3. 严禁 FPV 穿越机式高速俯冲、滚转或歪斜荷兰角（`> 2°`）；
  4. 严禁围绕主体 360° 炫技环绕旋转；
  5. 严禁穿模树干/巨石或硬切穿过强光束中心。

---

## 四、书法字幕、安全区与文字校勘红线

- **字体规范**：正文字幕锁定 `Noto Serif CJK SC / TC`（衬线宋体）；片名可使用清雅衬线或已授权行楷书法字体，辅以 `#F6EFE2` 暖象牙白文字与柔和暗影（对比度 `≥ 7:1`）。
- **安全区规范**：
  - **16:9 成片**：Action Safe `90%`、Title Safe `80%`（左右各留 `10%`、顶留 `10%`），底端字幕基线距底边 `11%`（若启用 2.35:1 上下 `#05080A` 遮幅，字幕优雅居中于下遮幅或画内安全区之上，不压青苔主景）。
  - **移动端预览**：左右留白 `≥ 8%`，底部避让播放条 `≥ 16%`，单句五言严禁折行。
- **文字与读音校勘红线（对齐 `full-dossier.md`）**：
  - **严禁改字**：原诗第 3 句必须严格写作 **「返景入深林」**，**严禁擅改为「返影」**；第 4 句锁定 **「复照青苔上」**（不改「青莓」）。
  - **读音锁定（`phoneticGuard`）**：
    - **鹿柴** → 必读 **`Lù Zhài`**（通「寨/砦」，木栅/地名，禁读 `chái`）；
    - **返景** → 字形锁死「返景」（景本义为日光，指夕阳余晖），依 `DEC-006` 现行统编语文教材口径，本片配音/朗诵统一锁定 **`fǎn jǐng`**（传统旧读 `fǎn yǐng` 仅作学术注记）；
    - **复照** → `fù zhào`；**青苔** → `qīng tái`；裴迪和诗 **麏麚** → `jūn jiā`。

---

## 五、下游只读调用约束

1. 诗导（M01–M03）须在分镜参数中显式引用 `styleId: "STYLE-01-tang-forest-celadon"`，不得突破 FOV、速度与镜头红线。
2. 诗境引擎（M04–M06）须直接读取本 JSON 中的 `colorPalette`、`uSunDir`、`uFogDensity`、`uExposure` 默认值与安全区间，并严格以诗美签核的 Concept-First 概念图作为视觉真值锚点。
3. 诗审（G4/G5/G7）须以本规范的 `conceptFirstPipelineDEC012.conceptPlateQaStandard`、`lookdevKeyframes` 与 `textualFidelityRedlines` 作为自动及人工抽检准绳。

---

## 六、DEC-012 概念图先行 · 35mm 实拍质感管线规范（v5 及第 2 首诗起永久生效）

### 6.1 核心管线指令与美学对标

- **主导权与顺序**：自第 2 首诗起，每集在进入视频生成/引擎渲染/后期合成前，必须先由 **诗美（Poetry LookDev）** 独立主导产出全集 100% 分镜的高清 35mm 实拍概念图（Concept Plates）及整集接触表（`plates-contact-sheet.png`），签核锁定唯一视觉真值后再移交下游。
- **三大美学基准**：
  1. **35mm Kodak Vision3 电影胶片**：`250D (5207)` 用于日光/日暮外景，`500T (5219)` 用于深林背阴与暮色；要求柔和胶片高光滚降、细腻有机银盐颗粒、极克制的自然光学晕影（Halation），杜绝数码锐化与假 HDR。
  2. **侯孝贤《刺客聂隐娘》（摄影：李屏宾）**：极度克制的实地自然光、凝视感构图、真实山岚与前景枝叶层次、质朴未打磨的盛唐原生材质（风化原木、素麻宽袍、湿润花岗岩、唐式直棂窗）。
  3. **真实秦岭 / 终南山生态纪录片**：严格对齐诗研 `full-dossier.md` 的真实海拔物种与地貌，保留枯枝落叶、泥泞腐殖土、地衣苔藓等自然不完美，严禁景区修整感与对称摆拍。
- **体积光 / 丁达尔光束降级令**：彻底摒弃舞台化丁达尔糖水光柱、魔法光晕与镜头炫光；仅允许日落前低仰角 3800K 斜阳穿过真实林冠缝隙形成的自然光斑（dappled slanting sunlight）与微弱山岚漫射。

### 6.2 35mm 实拍概念图提示词标准骨架（6 模块）

每条概念图 Prompt 必须严格按以下 6 段模块化拼接：

```text
[Camera & Film Stock] + [Location & Historical Geography] + [Subject & Natural Imperfections]
+ [Natural Light & Atmospheric Realism] + [Composition & Framing] + [Color & Exposure Discipline]
```

- **推荐镜头库**：`35mm vintage cinema prime`（空山远景/林径）、`50mm vintage spherical prime`（人眼平视/木亭中景）、`85mm vintage prime`（人物背影/林间压缩）、`100mm vintage macro cinema lens`（青苔/松根/鹿蹄印微距）。
- **标准正向通用前缀（EN）**：
  > `On-location 35mm documentary cinema still, shot on Kodak Vision3 250D motion picture film with a vintage spherical cinema prime lens, aesthetic of Hou Hsiao-hsien's The Assassin (2015) and authentic Qinling Mountain nature documentary cinematography.`
- **标准正向通用后缀（EN）**：
  > `Restrained natural late-afternoon light, unforced dappled sunlight through real canopy gaps, matte weathered organic textures with natural imperfections, muted celadon-indigo forest shadows and subtle 3800K warm highlights, gentle organic 35mm film grain, natural highlight roll-off, 16:9 widescreen framing with >=35% quiet negative space, completely photorealistic live-action film frame, no text or watermarks.`
- **标准正向通用前缀（CN）**：
  > `35mm 柯达 Vision3 250D 胶片实地实拍电影静帧，复古球面电影定焦镜头，参考侯孝贤《刺客聂隐娘》与真实秦岭/终南山自然生态纪录片摄影质感。`
- **标准正向通用后缀（CN）**：
  > `极度克制的实地自然光与日暮斜阳斑驳，哑光风化原生材质与自然不完美细节，冷青绿/石青暗部（#162A36/#2B463C）映衬克制 3800K 暖斜阳（#E8A248），细腻有机 35mm 胶片颗粒与柔和胶片高光滚降，16:9 宽银幕留白 ≥ 35%，纯实拍胶片质感，无任何画面文字或水印。`

### 6.3 反 CG / 反糖水禁用词表（严格禁止进入正向 Prompt，并强制写入 Negative Prompt）

| 分类 | 禁用关键词（EN） | 对应中文排雷项 |
| :--- | :--- | :--- |
| **CG / 游戏引擎 / 3D 塑料感** | `Unreal Engine`, `UE5`, `Octane Render`, `Blender render`, `3D render`, `CGI`, `ray tracing`, `hyperdetailed 8K`, `PBR showcase`, `plastic sheen`, `glossy wet shader`, `game environment`, `concept art painting`, `digital illustration`, `matte painting` | CG 渲染、虚幻引擎、游戏场景、塑料反光、过度油亮湿滑材质、数字插画、原画笔触 |
| **糖水丁达尔 / 奇幻过度打光** | `epic volumetric god rays`, `dramatic Tyndall beams`, `ethereal glowing light`, `magical forest`, `fairy tale`, `mystical aura`, `golden hour explosion`, `bloom glow`, `lens flare`, `cinematic neon`, `teal and orange blockbuster` | 夸张丁达尔体积光柱、舞台光束、仙侠魔法光晕、过曝泛光、镜头炫光、好莱坞橙青大片调色 |
| **二次元 / 风格化 / AI 俗套** | `anime`, `cel shaded`, `Ghibli`, `watercolor illustration`, `ink wash cartoon`, `AI art`, `trending on ArtStation`, `masterpiece ultra-saturated`, `symmetrical fantasy` | 二次元动漫、吉卜力、水彩水墨卡通、高饱和糖水色、机械对称摆拍 |
| **朝代穿帮与现代泄露** | `modern tourist path`, `paved stone steps`, `painted wood`, `metal nails/screws`, `power lines`, `modern clothing`, `Ming/Qing meandering lattice fretwork`, `text/watermark/subtitles baked in` | 现代景区石阶、高压电线、刷漆木材、金属五金件、现代服饰、明清曲尺回纹/冰裂纹窗格、画面烘焙文字或水印 |

### 6.4 概念图 6 项强制验收标准与放行门禁（诗美 & 诗审共用）

| 编号 | 核验项 | 达标标准（PASS） | 一票否决项（REJECT_RETAKE） |
| :---: | :--- | :--- | :--- |
| `QA-01` | **实拍胶片感核验** | 具备真实 35mm Kodak Vision3 有机颗粒、自然动态范围与柔和胶片高光滚降；树皮、岩石、苔藓、织物均呈哑光/微湿物理质感 | CG 塑料反光、游戏植被切片感、PBR 过度油亮或数码插画笔触 |
| `QA-02` | **自然光克制度** | 实地自然光与日暮 3800K 柔和斜阳斑驳，暗部保留青绿/石青层次，山岚自然无硬边 | 舞台化/糖水式丁达尔光柱、魔法泛光、镜头炫光或橙青大片过调 |
| `QA-03` | **历史/地理与生态真值** | 100% 对齐 `full-dossier.md` 地域地貌、原生植物与朝代形制（如唐代木构用直棂窗/素木柱、素麻宽袍） | 现代景区痕迹、错误物种、明清回纹/冰裂纹窗格等朝代穿帮、违背原诗意境的多余人兽 |
| `QA-04` | **物理与光学合理性** | 透视、景深、倒影、生物形态符合真实物理光学；构图自然非对称 | AI 畸变（扭曲断枝、浮空石、诡异肢体）、机械对称摆拍（如笔直居中排列的动物脚印）、乱码文字/水印 |
| `QA-05` | **全集连戏一致性** | 整集接触表（`plates-contact-sheet.png`）上全镜色温、青绿暗部深度、雾气浓度与颗粒统一，零漏镜 | 单镜跳色/偏艳/偏灰白、颗粒割裂，或接触表缺失任意分镜 |
| `QA-06` | **构图留白与字幕安全区** | 画面留白 `≥ 35%`，底部 `11%–16%` 字幕区干净可读，无画面内烘焙文字/边框 | 主体被底端字幕压盖、画面拥挤无呼吸感，或模型自行烘焙文字/印章 |

- **门禁判定口径**：
  - **`PASS`（达标放行）**：6 项全过，锁定为该镜唯一视觉真值，放行下游。
  - **`MINOR_POLISH`（可用但可微调）**：整体实拍质感达标、无硬伤，仅存轻微瑕疵（如光束略强、绳结略规则、色调微偏），可在后期调色/局部微调或有余量时迭代。
  - **`REJECT_RETAKE`（退修重出）**：命中任意一票否决项，必须退回诗美重出概念图并通过复审后方可进入 G2/G3。
- **接触表强制门禁**：G2/G3 移交前必须产出包含全集 **100% 分镜（零漏镜）** 的 `plates-contact-sheet.png`，经诗美逐镜原图核验并出具书面审计单后方可放行下游。
