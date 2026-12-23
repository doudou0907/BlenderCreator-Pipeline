# 生产架构与命令行

[返回首页](../README.md) · [安装扩展](quickstart.md) · [审图手册](art-examples.md)

<a id="workflow"></a>
## 从资产到交付

完整生产流程由五个 Agent 分工协作。仓库公开了场景示例和部分执行、质检及交付模块。参考图检索、Blender MCP 建模和五个 Agent 的编排依赖外部环境。

| 环节 | 实现与检查 |
| --- | --- |
| 资产建模 | 建模 Agent 检索高清参考图，通过 Blender MCP 制作模型。 |
| 场景组装 | 组装 Agent 选取 BlenderKit 模型和场景素材，完成布景、材质与灯光配置。参见 [六个场景脚本](../examples/)。 |
| 质量审核 | 质检 Agent 复核模型与场景，问题退回对应环节。仓库提供 [几何相交检查](../src/qa/check_clipping.py) 和 [视觉审核流程](../src/qa/qa_director.py)。 |
| 运镜与渲染 | 运镜 Agent 配置镜头和渲染参数。[轨迹规划](../src/pipeline/auto_plan_scene.py) → [生成四套工程](../src/pipeline/build_cam_variants.py) → [重开核验](../src/qa/verify_delivery.py) → [Cycles 抽帧](../src/pipeline/render_cycles_multicam.py)。 |
| 远端交付 | 上传 Agent 将结果提交到远端。[批量上传模块](../src/storage/batch_uploader.py) 校验文件状态与远端对象。 |

![BlenderCreator 管线架构](images/01_pipeline_architecture.png)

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

- 远端存储和视觉审核按需配置。复制 [配置模板](../config/pipeline_config.example.json) 为本地 `config/pipeline_config.json`，密钥使用环境变量 `BLENDERCREATOR_REVIEW_API_KEY`。运行批量上传前请检查本地清理选项。
- 裁缝工坊和汽车示例会访问 BlenderKit、Poly Haven。资源可用性和授权要求以对应平台为准。仓库不附带第三方模型、贴图包或本地工程。
- 仓库代码采用 [MIT 许可](../LICENSE)。第三方资产、商标与品牌标识不包含在该代码许可内。
