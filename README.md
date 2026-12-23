# BlenderCreator Pipeline

**在 Blender 中批量搭建产品场景、规划四机位运镜并校验交付工程。**

一套布景生成四条镜头轨迹，分别保存工程并抽帧对比。这样可以固定模型、材质与灯光，单独判断相机运动是否展示了新的产品细节。先审主视角，再审动态镜头，避免把同一个资产问题带进四套渲染任务。

[美术验收与返工](docs/art-review.md) · [四机位关键帧](docs/cameras.md) · [灯光对比](docs/lighting.md) · [生产流程](#workflow) · [本地运行](#start)

### 01　精密机械

| 机械怀表 | 古董裁缝工坊 |
| :--- | :--- |
| [![机械怀表](docs/images/02_showcase_horology_workbench.jpg)](docs/images/02_showcase_horology_workbench.jpg) | [![古董裁缝工坊](docs/images/05_tailor.jpg)](docs/images/05_tailor.jpg) |
| 观察镜头推进时表盘刻度与机芯细节的变化。 [场景脚本](examples/horology_workbench_atelier.py) | 用局部暖光突出缝纫机上的金饰、铸铁磨损与木纹。 [场景脚本](examples/antique_tailor_atelier.py) |

### 02　美妆静物

| 日光精华瓶 | 琥珀香水 |
| :--- | :--- |
| [![日光精华瓶](docs/images/03_showcase_luxury_cosmetics.jpg)](docs/images/03_showcase_luxury_cosmetics.jpg) | [![琥珀香水](docs/images/06_noir.jpg)](docs/images/06_noir.jpg) |
| 用拱廊、石材和侧光衬托透明瓶身与金属滴管。 [场景脚本](examples/luxury_cosmetics_atelier.py) | 通过背光屏风分离深色瓶身、琥珀色液体与背景。 [场景脚本](examples/noir_parfum_atelier.py) |

### 03　汽车

| Ferrari 296 GTB 展厅 | AMG GT3 维修区 |
| :--- | :--- |
| [![Ferrari 296 GTB 展厅](docs/images/04_showcase_hypercar_showroom.jpg)](docs/images/04_showcase_hypercar_showroom.jpg) | [![AMG GT3 维修区](docs/images/07_gt3.jpg)](docs/images/07_gt3.jpg) |
| 用车身轮廓光和地面反射勾勒曲面。 [场景脚本](examples/hypercar_showroom_atelier.py) | 用顶灯和侧向光带呈现金属车漆与湿地反射。 [场景脚本](examples/gt3_motorsport_paddock.py) |

## 一张图为什么会被退回

裁缝工坊要展示缝纫机的铸铁质感和金饰。早期预览中，桌面反光占据了大块前景。最终选片让机身成为画面最醒目的部分，同时保留木纹和工具细节。

| 早期预览 · 桌面亮区分散注意力 | 首页选片 · 局部暖光突出机身 |
| --- | --- |
| [![早期预览](docs/images/lighting/tailor-review.png)](docs/images/lighting/tailor-review.png) | [![暗调聚光](docs/images/05_tailor.jpg)](docs/images/05_tailor.jpg) |

**验收顺序**　先排除穿模、贴图丢失、严重遮挡和镜头穿帮，再检查构图、灯光、材质、场景搭配、色彩与运镜。模型问题退回建模，布光和道具问题退回组装，仅在特定机位出现的问题优先检查相机轨迹。

[六组实图 · 18 条审图示例](docs/art-examples.md) · [评分标准与自动退回条件](docs/art-review.md)

<a id="workflow"></a>
## 从资产到交付

完整生产流程由五个 Agent 分工协作。仓库公开了场景示例和部分执行、质检及交付模块。参考图检索、Blender MCP 建模和五个 Agent 的编排依赖外部环境。

| 环节 | 实现与检查 |
| --- | --- |
| 资产建模 | 建模 Agent 检索高清参考图，通过 Blender MCP 制作模型。 |
| 场景组装 | 组装 Agent 选取 BlenderKit 模型和场景素材，完成布景、材质与灯光配置。参见 [六个场景脚本](examples/)。 |
| 质量审核 | 质检 Agent 复核模型与场景，问题退回对应环节。仓库提供 [几何相交检查](src/qa/check_clipping.py) 和 [视觉审核流程](src/qa/qa_director.py)。 |
| 运镜与渲染 | 运镜 Agent 配置镜头和渲染参数。[轨迹规划](src/pipeline/auto_plan_scene.py) → [生成四套工程](src/pipeline/build_cam_variants.py) → [重开核验](src/qa/verify_delivery.py) → [Cycles 抽帧](src/pipeline/render_cycles_multicam.py)。 |
| 远端交付 | 上传 Agent 将结果提交到远端。[批量上传模块](src/storage/batch_uploader.py) 校验文件状态与远端对象。 |

![BlenderCreator 管线架构](docs/images/01_pipeline_architecture.png)

<a id="start"></a>
## 本地运行

以下以机械怀表为例。使用 Blender 5.3，确保终端可以调用 `blender`。在仓库根目录运行，建议使用独立的 Python 虚拟环境。单元测试无需启动 Blender。

```bash
python -m pip install -r requirements.txt
python -m unittest discover -s tests -v
```

### 1　搭建母版并检查几何

```bash
blender -b --factory-startup --python-exit-code 1 -P examples/horology_workbench_atelier.py -- --output ./workspace/watch --samples 64
blender -b ./workspace/watch/HOROLOGY_WORKBENCH.blend --python-exit-code 1 -P src/qa/check_clipping.py -- --json ./workspace/watch/clip_report.json
```

### 2　规划镜头并生成四套工程

```bash
blender -b ./workspace/watch/HOROLOGY_WORKBENCH.blend --python-exit-code 1 -P src/pipeline/auto_plan_scene.py -- 000001 HOROLOGY_WORKBENCH ./workspace/watch/plan.json
blender -b ./workspace/watch/HOROLOGY_WORKBENCH.blend --python-exit-code 1 -P src/pipeline/build_cam_variants.py -- ./workspace/watch/plan.json ./workspace/watch ./workspace/watch/preview --skip-render
```

### 3　重开工程并抽帧

```bash
blender -b --factory-startup --python-exit-code 1 -P src/qa/verify_delivery.py -- ./workspace/watch ./workspace/watch/verify_report.json
blender -b --factory-startup --python-exit-code 1 -P src/pipeline/render_cycles_multicam.py -- --scene-dir ./workspace/watch --samples 64
```

每一步成功后再运行下一步。若覆盖检查失败，先检查镜头构图和场景边界。四套工程使用 EEVEE 进行一致性检查，抽帧脚本在内存中切换到 Cycles，将结果写入 `workspace/watch/preview_cycles/`。

### 配置与许可

- 远端存储和视觉审核按需配置。复制 [配置模板](config/pipeline_config.example.json) 为本地 `config/pipeline_config.json`，密钥使用环境变量 `BLENDERCREATOR_REVIEW_API_KEY`。运行批量上传前请检查本地清理选项。
- 裁缝工坊和汽车示例会访问 BlenderKit、Poly Haven。资源可用性和授权要求以对应平台为准。仓库不附带第三方模型、贴图包或本地工程。
- 仓库代码采用 [MIT 许可](LICENSE)。第三方资产、商标与品牌标识不包含在该代码许可内。
