# BlenderCreator-Pipeline

**Headless Blender Multi-Agent 3D Scene Production, Automated Camera Choreography & VLM Visual QA Pipeline**

基于 **Blender Headless (`bpy`)** 与 **多模态视觉大模型（VLM）** 构建的自动化 3D 场景生产、四机位运镜编排、几何穿模校验、双门禁自动审图打回与原子化交付管线。

---

## 核心架构总览 / System Architecture

![BlenderCreator Pipeline Architecture](docs/images/01_pipeline_architecture.png)

---

## 实机无头渲染与四机位流程展示 / Headless Pipeline Visual Showcase

以下 3 组**完全不同风格、材质与物理尺度**的 3D 场景均由本仓库 `examples/` 中的自动化脚本在 **Blender 5.3 Headless (`-b --factory-startup`, Cycles OptiX GPU)** 下构建（覆盖纯程序化建模、动态液态流体烘焙与外部高精 GLB 资产自动化接入重构），并完整跑通 `check_clipping.py`（三维 BVH 零穿模审计）→ `auto_plan_scene.py`（4 机位 45 秒一镜到底自动规划，`cov = 1.000`）→ `build_cam_variants.py`（`Cam01–Cam04.blend` 生成）→ `verify_delivery.py`（无头重开一致性校验）→ **严格视觉审批（>= 9.5/10 放行，逐轮返工打磨）**全闭环。

### 1. 复古精密机械怀表与钟表匠书房（经典暖调静物 · 9.8 / 10）

> 厘米尺度高精机械建模：18K 压纹金表壳、2K 矢量罗马数字珐琅表盘、双面防眩镀膜蓝宝石表镜（零反光遮挡透视机芯）、8 组啮合齿轮 + 3D 蓝钢游丝 + 7 颗红宝石轴承、复古磨砂黑金锥形鹅颈台灯、博物馆手工玻璃钟罩（内置黄铜擒纵齿轮雕塑）与专利蓝图挂画。

![Horology Workbench Multi-Cam Showcase](docs/images/02_showcase_horology_workbench.jpg)

### 2. 黑金浮雕水晶瓶与动态流金喷溅（高奢商业广告 · 9.8 / 10）

> 高对比黑金商业大片：重型熏黑斜切倒角水晶瓶身 + NumPy 程序化 2K Alpha 浮雕 Art-Deco 香槟金几何花纹字标（原创 `AURELIA`）+ 从瓶口喷涌而出的雕塑级液态流金波浪（高分辨率 Metaballs 自动烘焙为生产网格）与 90 颗悬浮金珠 + 右侧磁吸悬浮水晶拉丝金盖，配合封闭式暗黑摄影棚实现全向 `cov = 1.000` 环绕运镜。

![Luxury Flacon Multi-Cam Showcase](docs/images/03_showcase_luxury_cosmetics.jpg)

### 3. 红色超跑与八边形 LED 光影隧道（高精度 GLB 接入 · 9.8 / 10）

> 真实米制尺度高精资产接入与自动化 Lookdev 管线：自动加载 337,834 顶点 MIT 开源跑车 GLB 并对全部 17 组材质槽进行 Cycles AgX 影视级重构（Rosso Corsa 金属糖果红清漆、缎黑五辐锻造轮毂、碳纤维扩散器、熏黑车窗与宝石红尾灯）+ 自动轮胎贴地零穿模校准；置入 26 道八边形纯白 LED 建筑光环与暗色拼缝地砖倒影隧道。

![Hypercar Light-Tunnel Multi-Cam Showcase](docs/images/04_showcase_hypercar_showroom.jpg)

---

## 核心工程亮点 / Key Engineering Highlights

1. **双门禁 VLM 自动审图与精准归因打回闭环（`src/qa/qa_director.py` + `vision_client.py`）**
   - **Gate 1（母版初审）**：自动调用视觉模型审核场景构图、光照、材质与穿模状态，不达标则自动回写 `qa_report.json` 并派发 `STAGE_REWORK`。
   - **Gate 2（成片终审 + 临界复审）**：结合本地一致性校验与 4x4 / 2x2 拼图总览审片；对处于临界分区间的样本自动触发二次复审；不通过时精准归因到上游阶段（`S2` 场景 / `S3` 动画 / `S4` 运镜），并在连续返工超过阈值时触发熔断转人工（`NEEDS_HUMAN`）。
   - **零第三方依赖 HTTP 客户端**：`vision_client.py` 仅基于 Python 标准库 `urllib` 封装 OpenAI Chat Completions 兼容接口，支持多图 Base64 编码、JSON Schema 模式、指数退避重试与模型回退链。

2. **Blender Headless 几何穿模检测与重开一致性校验（`src/qa/check_clipping.py` + `verify_delivery.py`）**
   - 自动检测闭合网格流形性（Manifoldness）、法线外向性及跨物体几何穿模，区分机械子装配体与真实碰撞。
   - 交付前强制在独立 `blender -b --factory-startup` 进程中重新打开全部 4 个 `Cam01..Cam04.blend`，验证渲染引擎、贴图打包完整性与四机位一致性。

3. **5 重安全门禁原子上传 & boto3 只读白名单拦截（`src/storage/`）**
   - **只读下载器（`readonly_downloader.py`）**：通过 `botocore` 的 `before-parameter-build.s3.*` 事件钩子在发包前硬性拦截所有写/删/改属性 API，仅放行 `HeadObject / GetObject / ListObjectsV2`。
   - **原子化批量上传与安全清理（`batch_uploader.py`）**：只有当本地文件稳定（mtime ≥ 30s）、上传前冻结 `(size, mtime_ns, md5)` 指纹、远端 `head_object` 校验 `ContentLength + ETag`、`list_objects_v2` 二次确认以及高水位账本持久化 **5 重门禁全部通过**后，才允许释放本地空间。

4. **多 Worker 并发调度与磁盘保护熔断（`src/stylized/claim_lock.py` + `s4_worker.py`）**
   - 基于原子文件锁与高水位发号器（`atomic_deliver.py`），支持多 Blender Headless Worker 并发领单、防撞号交付，并在磁盘剩余空间低于安全阈值时自动停机告警。

---

## 目录结构 / Repository Layout

```text
BlenderCreator-Pipeline/
├── config/
│   └── pipeline_config.example.json   # 远端存储、VLM API 与本地运行时配置模板
├── src/
│   ├── config/
│   │   ├── paths.py                   # 环境变量 > JSON > 相对路径统一解析（零硬编码）
│   │   └── remote_config.py           # HTTPS / .invalid 占位符校验与 S3/VLM 客户端工厂
│   ├── storage/
│   │   ├── readonly_downloader.py     # 只读白名单 S3 并发下载器
│   │   └── batch_uploader.py          # 5 重安全门禁原子上传与清理守护进程
│   ├── qa/
│   │   ├── vision_client.py           # 零依赖 OpenAI 兼容视觉/文本模型客户端
│   │   ├── qa_director.py             # 双门禁 VLM 审图与归因打回守护进程
│   │   ├── check_clipping.py          # Blender 网格流形与几何穿模检查脚本
│   │   ├── verify_delivery.py         # Blender Headless 重开与四机位一致性校验
│   │   ├── review_html.py             # 4x4 拼图生成与交互式 HTML 审查看板
│   │   └── review_board.py            # 状态机看板（Markdown / HTML）渲染器
│   ├── pipeline/
│   │   ├── inspect_scene.py           # 场景包围盒、材质与灯光元数据扫描
│   │   ├── auto_plan_scene.py         # 静物/展台四版本差异化运镜规划器
│   │   ├── build_cam_variants.py      # Headless 批量生成 Cam01..Cam04 工程
│   │   ├── render_preview.py          # 单帧 EEVEE 缩略图无头渲染
│   │   ├── deliver_folder.py          # 单套原子校验、编号交付与看板更新
│   │   └── batch_deliver.py           # 全量批处理调度器（支持 --vision-qa 与 --watch）
│   └── stylized/
│       ├── claim_lock.py              # 多 Worker 原子领单锁
│       ├── s4_worker.py               # 动态动画分支运镜 Worker
│       ├── auto_plan_dynamic_cam.py   # 动态主体镜头规划算法
│       ├── check_dynamic_delivery.py  # 动态 6-beat 交付校验
│       └── atomic_deliver.py          # 多源高水位原子发号交付
├── examples/                          # 3 个跨风格 Blender 5.x 自动化场景示例（程序化 + 动态流金 + 高精 GLB 接入）
│   ├── horology_workbench_atelier.py  # 复古精密机械怀表与钟表匠书房（经典暖调静物）
│   ├── luxury_cosmetics_atelier.py    # 黑金浮雕水晶瓶与动态流金喷溅（高奢商业广告）
│   └── hypercar_showroom_atelier.py   # 红色超跑与八边形 LED 光影隧道（337K 高精 GLB 接入）
└── tests/
    ├── test_readonly_guard.py         # 验证 boto3 写操作在发包前 100% 被拦截
    └── test_config_validation.py      # 验证 .invalid 占位地址、HTTP 限制与环境变量密钥校验
```

---

## 快速开始 / Quick Start

### 1. 环境准备

```bash
python -m venv .venv
# Windows
.venv\Scripts\activate
# Linux / macOS
source .venv/bin/activate

pip install -r requirements.txt
```

### 2. 配置运行时参数（无需修改代码）

复制配置模板并按需填写本地 Blender 路径、兼容 S3 存储或 OpenAI 兼容视觉 API：

```bash
cp config/pipeline_config.example.json config/pipeline_config.json
```

也可直接通过环境变量覆盖：

```bash
export BLENDER_EXECUTABLE="/path/to/blender"
export BLENDERCREATOR_WORKSPACE="./workspace"
export BLENDERCREATOR_DELIVER_DIR="./workspace/deliveries"
export BLENDERCREATOR_REVIEW_API_KEY="your-api-key"   # 切勿写入配置文件
```

### 3. 运行单元测试（无需 Blender 或网络）

```bash
python -m unittest discover -s tests -v
```

### 4. 在 Blender Headless 中运行程序化场景示例与完整运镜/质检链路

```bash
# 1) 无头生成母版 .blend 并使用 Cycles OptiX 渲染主视角预览
blender -b --factory-startup -P examples/hypercar_showroom_atelier.py -- --output ./renders/hypercar --samples 192

# 2) 运行三维 BVH 网格穿模检测（Critical Clips 必须为 0）
blender -b ./renders/hypercar/HYPERCAR_SHOWROOM.blend -P src/qa/check_clipping.py

# 3) 自动规划 4 机位 45s 一镜到底运镜并生成 Cam01..Cam04.blend
blender -b --factory-startup ./renders/hypercar/HYPERCAR_SHOWROOM.blend -P src/pipeline/auto_plan_scene.py -- 000003 HYPERCAR_SHOWROOM ./renders/hypercar/shot_plan.json
blender -b --factory-startup ./renders/hypercar/HYPERCAR_SHOWROOM.blend -P src/pipeline/build_cam_variants.py -- ./renders/hypercar/shot_plan.json ./renders/hypercar ./renders/hypercar/preview

# 4) 独立无头重开校验四机位工程一致性
blender -b --factory-startup -P src/qa/verify_delivery.py -- ./renders/hypercar ./renders/hypercar/verify_report.json
```

---

## 安全与配置设计 / Security Design

- 所有远端配置默认使用 RFC 2606 保留的 `.invalid` 占位域名，未配置前会在代码层直接拒绝联网请求。
- API Key 强制通过 `BLENDERCREATOR_REVIEW_API_KEY` 环境变量注入，禁止写入 JSON 或代码库。
- `tests/test_readonly_guard.py` 证明下载客户端无法执行任何写/删/覆写操作。

## License

[MIT License](LICENSE)
