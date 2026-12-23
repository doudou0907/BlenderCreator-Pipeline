# BlenderCreator Pipeline

**面向需求驱动的多智能体（Multi-Agent）Blender 3D 自动化生产管线与美学审查系统。**
根据商业或研发需求，通过多 Agent 协作自动完成 **高质量 3D 模型/场景批量生成、BVH 物理零穿模与贴地检测、四机位 45 秒一镜到底自动运镜、Cycles GPU 无头批量渲染，以及独立美学审查闭环（视觉打分 + 缺陷定位 + 定向打回返工）**；同时将核心几何质检、自动布镜与抽帧能力封装为开箱即用的 **Blender 5.3 原生扩展插件**，本地零 API Key 即可直接运行体验。

[![Blender 5.3+](https://img.shields.io/badge/Blender-5.3%2B-e87d0d)](docs/quickstart.md) [![Release](https://img.shields.io/badge/Preview-v0.1.0-397cca)](https://github.com/doudou0907/BlenderCreator-Pipeline/releases/tag/v0.1.0) [![MIT](https://img.shields.io/badge/License-MIT-52616b)](LICENSE)　[English](README.en.md)

**[下载 Blender 扩展 ZIP](https://github.com/doudou0907/BlenderCreator-Pipeline/releases/download/v0.1.0/blendercreator_pipeline-0.1.0.zip)**　·　[安装与排错](docs/quickstart.md)　·　[全部 6 场景 96 帧运镜](docs/cameras.md)　·　[18 条审图返工手册](docs/art-examples.md)　·　[多智能体管线与架构](docs/pipeline.md)

| 45 秒一镜到底运镜实录（Cycles OptiX） | Blender 5.3 侧栏插件实机界面 |
| :---: | :---: |
| [![45 秒一镜到底运镜实录](docs/images/demo_multicam.gif)](docs/cameras.md) | [![Blender 5.3 BlenderCreator 侧栏实机界面](docs/images/blender_addon_panel.jpg)](docs/images/blender_addon_panel.jpg) |

---

## 独立美学审查闭环：打回初稿 vs 过审终版（一眼看清审美与质检标准）

在 3D 自动化批量生成中，**“工程能打开、不报错”远不等于“能商用交付”**。本管线在生成与运镜之外独立设立 **美学审查（Aesthetic QA）门禁**：每一轮渲染均按 **构图呼吸感、材质与反光分离、色彩层次、主次视觉锚点、物理落地与四机位一致性** 逐项核验，不达标即生成可执行返工工单并定向退回对应环节（建模 / 组装 / 布光 / 运镜）迭代。

### 美妆静物系列 · 多轮美学审查返工实录

| 审查打回（早期初稿 / 探索稿） | 闭环返工（美学过审终版） | 关键美学判定与返工动作 |
| :---: | :---: | :--- |
| [![日光精华瓶初稿](docs/images/qa/cosmetics-before-clutter.jpg)](docs/images/qa/cosmetics-before-clutter.jpg) | [![日光精华瓶终版](docs/images/03_showcase_luxury_cosmetics.jpg)](docs/images/03_showcase_luxury_cosmetics.jpg) | **色彩同质化 & 边缘硬裁 → 色彩锚点与高低节奏重构**：初稿全画面米白泛灰、副罐塑料感重且右侧花器被切半；终版将主台面升级深绿蛇纹大理石、面霜罐改翡翠磨砂玻璃配黑金铭牌、拱门加深赤陶暖棕层次，右前景补低矮洞石浅盘与鎏金勺，主瓶滴管上方留足呼吸空间。 |
| [![黑金浮空探索稿](docs/images/qa/cosmetics-before-floating.jpg)](docs/images/qa/cosmetics-before-floating.jpg) | [![黑金琥珀香水终版](docs/images/06_noir.jpg)](docs/images/06_noir.jpg) | **黑底浮空缺锚点 → 实景建筑光影与背光折射**：初稿为纯黑背景浮空液滴方案，缺乏物理落点且难以支撑 4 机位 45 秒连续环绕；终版重构为黑曜石阶梯 + 透光蜜色云石屏风 + 青铜凹槽罗马柱，用背光穿透琥珀液体清晰分离深色瓶盖与重水晶切面，辅以丝绒红唇膏与金管香氛拉出黄金对角节奏。 |
| [![水花过曝探索稿](docs/images/qa/cosmetics-before-splash.jpg)](docs/images/qa/cosmetics-before-splash.jpg) | [![地中海实景材质终版](docs/images/03_showcase_luxury_cosmetics.jpg)](docs/images/03_showcase_luxury_cosmetics.jpg) | **高光过曝 & 廉价合成感 → 物理真实材质与可控柔光**：水花探索稿中硬白高光压死字标、植物叶片偏卡通塑料且玻璃与液体边界模糊；退回后改用 24 切面微倒角水晶玻璃 + 哑光洞石消光台面 + 可控侧逆日光，玻璃折射、拉丝金属环与纸质标签的材质边界一目了然。 |

### 精密机械系列 · 光影焦点与桌面消光返工实录

| 审查打回（桌面泛白反光抢戏） | 闭环返工（伦勃朗聚光聚焦主体） | 关键美学判定与返工动作 |
| :---: | :---: | :--- |
| [![裁缝工坊初稿](docs/images/qa/tailor-before-glare.jpg)](docs/images/qa/tailor-before-glare.jpg) | [![裁缝工坊终版](docs/images/05_tailor.jpg)](docs/images/05_tailor.jpg) | **桌面高光喧宾夺主 → 伦勃朗窄束聚光与火光分层**：初稿左上方强窗光在老木板上打出大面积灰白反光并令针板过曝；终版压深实拍橡木包浆粗糙度，改用顶部窄束聚光聚焦 51.5 万面铸铁剥落金饰与双把锈铁裁缝剪，辅以 1950K 煤油灯暖火光点亮古书，四周自然隐入电影暗角。 |

> 完整 18 条商业级审图返工边界见 [审图示例手册](docs/art-examples.md) · 同构图 12 套电影布光对比见 [灯光对照](docs/lighting.md) · 评分维度与自动退回规则见 [美术验收规范](docs/art-review.md)。

---

## 六大商业级标杆场景（三大品类 × 零穿模 × 96 帧四机位实测）

全部 6 套场景均在 Blender 5.3.1 无头模式下通过 **BVH 3D 零穿模审计（`Critical Clips = 0`）**、**全景射线覆盖校验（`min_cov = 1.0`）** 与 **四机位独立工程重开检验（`4/4 blends · 24 fps · 1–1080 帧`）**。

| 精密机械 · 结构与微磨损 | 高奢美妆 · 玻璃折射与陈列 | 影视汽车 · 漆面曲面与湿地反射 |
| :---: | :---: | :---: |
| [![怀表](docs/images/02_showcase_horology_workbench.jpg)](docs/art-examples.md#watch) | [![精华瓶](docs/images/03_showcase_luxury_cosmetics.jpg)](docs/art-examples.md#serum) | [![跑车展厅](docs/images/04_showcase_hypercar_showroom.jpg)](docs/art-examples.md#paint) |
| [![古董裁缝工坊](docs/images/05_tailor.jpg)](docs/art-examples.md#tailor) | [![琥珀香水](docs/images/06_noir.jpg)](docs/art-examples.md#noir) | [![GT3 维修区](docs/images/07_gt3.jpg)](docs/art-examples.md#paint) |
| 怀表机芯 / 51.5 万面古董缝纫机 | 地中海赤陶精华 / 黑金云石香氛 | 338 万顶点 Ferrari 296 GTB / 207 万顶点 AMG GT3 Evo |

| 建立环境 · F12 | 推近机芯 · F616 | 回到全景 · F1069 |
| :---: | :---: | :---: |
| [![怀表全景](docs/images/frames/horology-1-1.jpg)](docs/images/frames/horology-1-1.jpg) | [![机芯特写](docs/images/frames/horology-1-3.jpg)](docs/images/frames/horology-1-3.jpg) | [![收尾构图](docs/images/frames/horology-1-4.jpg)](docs/images/frames/horology-1-4.jpg) |

点击上方任意图片查看对应审图判定逻辑；[查看全部 6 套场景的 96 张 Cycles 四机位关键帧 →](docs/cameras.md) · [查看 6 套场景源码与说明 →](docs/gallery.md)

---

## 核心工程架构与 Blender 插件一键体验

| 能力模块 | 核心实现与工程价值 |
| --- | --- |
| **本地 Blender 5.3 原生扩展** | 侧栏一键触发 `Try Watch Demo`（零外部依赖生成怀表场景）、`Check Intersections`（BVH 网格相交报告）、`Build 4 Cameras`（自动规划并重开验证 4 条 45s 一镜到底轨迹）与 `Render 16 Cycles frames`（Cycles GPU 抽帧）。 |
| **多智能体生产管线源码** | 模块化封装于 [src/](docs/pipeline.md)：覆盖资产解包/生成与装配、实时射线碰撞避障布镜（`auto_plan_scene.py`）、原子化并发任务锁与交付验证（`verify_delivery.py`）、独立视觉大模型审图客户端（`qa_director.py` / `vision_client.py`）及只读安全对象存储网关。 |
| **自动化验证与安全门禁** | 内置 11 项单元测试（扩展打包、取消任务、fail-closed 拦截、只读存储写拦截、配置校验），全流程无硬编码凭证与敏感路径。 |

### 3 步快速试用插件（无需 API Key）
1. 下载 [blendercreator_pipeline-0.1.0.zip](https://github.com/doudou0907/BlenderCreator-Pipeline/releases/download/v0.1.0/blendercreator_pipeline-0.1.0.zip)，在 Blender 5.3+ 的 **编辑 → 偏好设置 → 获取扩展 → 右上角菜单 → 从磁盘安装** 选择该 ZIP。
2. 回到 3D 视图，按 **N → BlenderCreator → Try Watch Demo**（可选勾选 **Render 16 Cycles frames**）。
3. 状态变为 **Complete** 后点击 **Open Output**，直接打开 `Cam01.blend`–`Cam04.blend` 按小键盘 `0` 播放 45 秒运镜。[详细安装与自定义场景准备指南 →](docs/quickstart.md)

---

## 开发与许可

[构建与测试](CONTRIBUTING.md)　·　[更新记录](CHANGELOG.md)　·　[多智能体架构文档](docs/pipeline.md)　·　[反馈问题](https://github.com/doudou0907/BlenderCreator-Pipeline/issues/new/choose)　·　[MIT 许可](LICENSE)

代码采用 MIT 许可；示例场景中引用的第三方开源模型、Poly Haven PBR 贴图与品牌标识遵循各自授权协议。
